"""File-backed checkpoint store for Wazuh alert poll position.

The checkpoint records the OpenSearch ``search_after`` anchor so that a
restarted process resumes exactly where it left off, without re-delivering
already-processed alerts or skipping unprocessed ones.

Delivery guarantee: at-least-once.  If a write fails after a successful
callback invocation, the next cycle will re-deliver the last page.  The
ingestion callback MUST therefore be idempotent or transactional.

Atomic write strategy: write to a temp file in the same directory, fsync,
then os.replace().  This is POSIX-atomic and survives process kills mid-write.
"""

import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from typing import List, Optional

from app.integrations.wazuh.exceptions import CheckpointError

logger = logging.getLogger(__name__)

# Only version 1 is supported.  Unknown versions raise CheckpointError rather
# than silently migrating — silent migration risks data loss or re-ingestion.
SUPPORTED_SCHEMA_VERSIONS = frozenset({1})


class CheckpointStore:
    """Persists and retrieves the Wazuh poll position as a JSON file.

    File format (schema_version 1)::

        {
          "schema_version": 1,
          "search_after": ["2026-06-27T14:05:00.000Z", "abc123def456"],
          "updated_at": "2026-06-27T14:05:12.345678+00:00",
          "index_pattern": "wazuh-alerts-*"
        }

    ``search_after`` matches the OpenSearch DSL sort anchor terminology.
    """

    def __init__(self, path: str) -> None:
        """
        Args:
            path: Absolute path to the JSON checkpoint file.  The parent
                  directory must exist and be writable.  The file itself is
                  created on the first :meth:`save` call.
        """
        self._path = path

    @property
    def path(self) -> str:
        """Return the configured checkpoint file path."""
        return self._path

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def load(self) -> Optional[List]:
        """Read and validate the checkpoint file.

        Returns:
            The ``search_after`` list, or ``None`` if no checkpoint file exists
            (i.e., first run — poll starts from the beginning of the index).

        Raises:
            CheckpointError: If the file exists but is unreadable, empty,
                contains invalid JSON, is missing the ``search_after`` field,
                or declares an unsupported ``schema_version``.
        """
        if not os.path.exists(self._path):
            logger.debug("checkpoint.load: no file at %s — starting from beginning", self._path)
            return None

        try:
            with open(self._path, "r", encoding="utf-8") as fh:
                raw = fh.read()
        except OSError as exc:
            raise CheckpointError(
                f"Cannot read checkpoint file '{self._path}': {exc}"
            ) from exc

        if not raw.strip():
            raise CheckpointError(
                f"Checkpoint file is empty: '{self._path}'. "
                "Delete the file to start from the beginning."
            )

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CheckpointError(
                f"Checkpoint file contains invalid JSON: '{self._path}': {exc}. "
                "Delete the file to start from the beginning."
            ) from exc

        version = data.get("schema_version")
        if version not in SUPPORTED_SCHEMA_VERSIONS:
            raise CheckpointError(
                f"Unsupported checkpoint schema_version: {version!r}. "
                f"Supported versions: {sorted(SUPPORTED_SCHEMA_VERSIONS)}. "
                f"Manual intervention required. Path: '{self._path}'"
            )

        search_after = data.get("search_after")
        if search_after is None:
            raise CheckpointError(
                f"Checkpoint file is missing required field 'search_after': '{self._path}'."
            )

        if not isinstance(search_after, list):
            raise CheckpointError(
                f"Checkpoint 'search_after' must be a list, got {type(search_after).__name__}: "
                f"'{self._path}'."
            )

        logger.debug(
            "checkpoint.load: loaded search_after=%s from %s",
            search_after,
            self._path,
        )
        return search_after

    def save(self, search_after: List, index_pattern: str) -> None:
        """Atomically persist the new poll position.

        Uses temp-file + ``os.replace()`` for POSIX-atomic durability.
        The checkpoint only advances once the caller has confirmed that the
        ingestion callback completed successfully.

        Args:
            search_after: Sort anchor list from the last successfully processed
                          OpenSearch hit (``hit['sort']``).
            index_pattern: Index pattern queried during this cycle; stored for
                           human readability and mismatch detection.

        Raises:
            CheckpointError: If the file cannot be written.
        """
        payload = {
            "schema_version": 1,
            "search_after": search_after,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "index_pattern": index_pattern,
        }

        dir_path = os.path.dirname(os.path.abspath(self._path))
        tmp_path: Optional[str] = None
        try:
            fd, tmp_path = tempfile.mkstemp(dir=dir_path, suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh, indent=2)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp_path, self._path)
                tmp_path = None  # rename succeeded; no cleanup needed
            except Exception:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass
                raise
        except OSError as exc:
            raise CheckpointError(
                f"Cannot write checkpoint file '{self._path}': {exc}"
            ) from exc

        logger.info(
            "checkpoint.save: search_after=%s index_pattern=%s path=%s",
            search_after,
            index_pattern,
            self._path,
        )

    def clear(self) -> None:
        """Remove the checkpoint file.

        The next poll cycle will start from the beginning of the index.
        Does nothing if the file does not exist.

        Raises:
            CheckpointError: If the file exists but cannot be removed.
        """
        try:
            os.unlink(self._path)
            logger.info("checkpoint.clear: removed %s", self._path)
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise CheckpointError(
                f"Cannot remove checkpoint file '{self._path}': {exc}"
            ) from exc
