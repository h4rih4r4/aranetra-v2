"""Single-cycle Wazuh alert poller.

Responsibilities
----------------
- Load the current checkpoint.
- Retrieve one or more pages of alerts from the Wazuh Indexer.
- Normalize each alert into EvidenceItem objects.
- Invoke the caller-supplied ingestion callback.
- Advance the checkpoint after each successful page dispatch.
- Return a rich PollResult summarising the cycle.

This module contains NO scheduling, NO threads, and NO infinite loops.
Call ``WazuhPoller.poll()`` directly for deterministic, single-cycle testing
and for future async/CLI use.

Idempotency requirement
-----------------------
The ingestion callback MUST be idempotent or transactional.

Reason: the checkpoint advances *after* the callback returns successfully.
If the callback partially succeeds and then raises, or if the process is
killed before the checkpoint is written, the same page of alerts will be
re-delivered on the next poll cycle.  Duplicate delivery is the failure mode
this system accepts (at-least-once semantics).  The callback must handle
re-delivered alerts without creating duplicate investigations.
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from app.integrations.wazuh.checkpoint import CheckpointStore
from app.integrations.wazuh.client import WazuhIndexerClient
from app.integrations.wazuh.exceptions import (
    CheckpointError,
    WazuhAuthenticationError,
    WazuhValidationError,
)
from app.integrations.wazuh.normalizer import WazuhAlertNormalizer
from app.schemas.correlation import EvidenceItem

logger = logging.getLogger(__name__)

# Type alias for the ingestion callback supplied by the caller.
# The callback MUST be idempotent — see module docstring.
IngestionHook = Callable[[List[EvidenceItem]], None]

_DEFAULT_QUERY: Dict[str, Any] = {"match_all": {}}


@dataclass
class PollResult:
    """Rich summary of one complete poll cycle.

    Designed to be read by ``PollScheduler.last_result()`` for metrics and
    health-check endpoints without requiring a metrics library in Phase C.
    """

    # --- Timing ---
    cycle_started_at: datetime
    """UTC timestamp when poll() was entered.  Use to correlate with Indexer
    access logs and to detect clock drift."""

    cycle_finished_at: datetime
    """UTC timestamp when poll() returned.  Subtract from cycle_started_at to
    get wall-clock duration independent of duration_seconds."""

    duration_seconds: float
    """Wall-clock seconds for this cycle.  Alert operators if this consistently
    exceeds the configured poll interval."""

    # --- Volume ---
    alerts_retrieved: int
    """Total raw hits received from the Indexer across all pages.  A sudden
    drop indicates an Indexer problem; a spike may signal an attack."""

    evidence_produced: int
    """EvidenceItems successfully dispatched to the ingestion callback.  If
    much lower than alerts_retrieved, many alerts had unsupported rule IDs."""

    alerts_skipped: int
    """Alerts that failed WazuhValidationError and were skipped.  A rising
    count signals schema drift in Wazuh rule output format."""

    pages_fetched: int
    """Number of search_after pages fetched.  Consistently > 1 means the
    system is catching up after downtime; tune batch_size accordingly."""

    # --- Checkpoint provenance ---
    checkpoint_before: Optional[List]
    """The search_after anchor loaded at cycle start.  None means this was the
    first cycle (started from the beginning of the index)."""

    checkpoint_after: Optional[List]
    """The search_after anchor written at cycle end.  None means no pages were
    successfully processed (zero hits or callback failure)."""

    # --- Error summary ---
    error: Optional[str] = None
    """Human-readable error message if the cycle terminated early."""

    fatal: bool = False
    """True if the error is non-recoverable (e.g. authentication failure).
    PollScheduler must stop the thread when fatal=True."""


class WazuhPoller:
    """Executes exactly one Wazuh alert polling cycle.

    All dependencies are injected via the constructor — no hidden globals.

    Usage::

        poller = WazuhPoller(client, normalizer, checkpoint, on_evidence)
        result = poller.poll()
    """

    def __init__(
        self,
        client: WazuhIndexerClient,
        normalizer: WazuhAlertNormalizer,
        checkpoint: CheckpointStore,
        on_evidence: IngestionHook,
        *,
        batch_size: Optional[int] = None,
        index_pattern: str = "wazuh-alerts-*",
        query: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Args:
            client: Configured Wazuh Indexer client.
            normalizer: Alert normalizer (Phase B2).
            checkpoint: File-backed checkpoint store.
            on_evidence: Callback invoked with each page of EvidenceItems.
                         MUST be idempotent — see module docstring.
            batch_size: Alerts per page.  Defaults to client page_size config.
            index_pattern: OpenSearch index pattern to query.
            query: OpenSearch query DSL.  Defaults to match_all.
        """
        self._client = client
        self._normalizer = normalizer
        self._checkpoint = checkpoint
        self._on_evidence = on_evidence
        self._batch_size = batch_size
        self._index_pattern = index_pattern
        self._query = query if query is not None else _DEFAULT_QUERY

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def poll(self) -> PollResult:
        """Execute one complete poll cycle.

        Algorithm
        ---------
        1. Load checkpoint → get current search_after anchor.
        2. Loop:
           a. Fetch one page of raw hits from the Indexer.
           b. If no hits: cycle is complete (caught up).
           c. Normalize each hit; skip on WazuhValidationError.
           d. Invoke the ingestion callback with the page's EvidenceItems.
           e. If callback raises: log ERROR, stop cycle, do NOT advance
              checkpoint (the same page re-delivers next cycle).
           f. Advance checkpoint to the sort anchor of the last hit.
        3. Return PollResult.

        WazuhAuthenticationError propagates immediately to the caller
        (PollScheduler treats it as fatal).

        Returns:
            PollResult with full cycle statistics and checkpoint provenance.
        """
        started_at = datetime.now(timezone.utc)
        start_mono = time.monotonic()

        # Counters — exposed in PollResult for metrics
        alerts_retrieved = 0
        evidence_produced = 0
        alerts_skipped = 0
        pages_fetched = 0
        error_msg: Optional[str] = None
        fatal = False

        # Load checkpoint (handles missing file gracefully)
        checkpoint_before = self._load_checkpoint_safe()
        current_anchor: Optional[List] = checkpoint_before
        checkpoint_after: Optional[List] = None

        logger.info(
            "poller.poll: cycle started index_pattern=%s search_after=%s",
            self._index_pattern,
            current_anchor,
        )

        try:
            while True:
                # --- Fetch one page ---
                logger.debug(
                    "poller.poll: fetching page=%d search_after=%s",
                    pages_fetched + 1,
                    current_anchor,
                )
                hits = self._client.search_alerts_raw(
                    query=self._query,
                    indices=self._index_pattern,
                    size=self._batch_size,
                    search_after=current_anchor,
                )

                if not hits:
                    logger.debug(
                        "poller.poll: no more hits — cycle complete after %d pages",
                        pages_fetched,
                    )
                    break

                pages_fetched += 1
                alerts_retrieved += len(hits)
                logger.debug(
                    "poller.poll: page=%d hits=%d index=%s",
                    pages_fetched,
                    len(hits),
                    self._index_pattern,
                )

                # --- Normalize ---
                page_items: List[EvidenceItem] = []
                for hit in hits:
                    source = hit["_source"]
                    try:
                        items = self._normalizer.normalize(source)
                        page_items.extend(items)
                        evidence_produced += len(items)
                    except WazuhValidationError as exc:
                        alerts_skipped += 1
                        logger.warning(
                            "poller.poll: skipping alert raw_alert_id=%s error=%s",
                            source.get("id") or source.get("_id"),
                            exc,
                        )

                # --- Dispatch to callback ---
                # The callback MUST be idempotent — see module docstring.
                if page_items:
                    try:
                        self._on_evidence(page_items)
                    except Exception as exc:  # noqa: BLE001
                        logger.error(
                            "poller.poll: ingestion callback failed page=%d items=%d error=%s",
                            pages_fetched,
                            len(page_items),
                            exc,
                        )
                        error_msg = f"Ingestion callback failed: {exc}"
                        # Do NOT advance checkpoint — re-deliver this page next cycle
                        break

                # --- Advance checkpoint (after successful dispatch) ---
                last_sort = hits[-1].get("sort")
                if last_sort:
                    try:
                        self._checkpoint.save(last_sort, self._index_pattern)
                        current_anchor = last_sort
                        checkpoint_after = last_sort
                        logger.info(
                            "poller.poll: checkpoint saved page=%d search_after=%s",
                            pages_fetched,
                            last_sort,
                        )
                    except CheckpointError as exc:
                        # Log but continue — at-least-once re-delivery on restart
                        logger.error(
                            "poller.poll: checkpoint write failed page=%d error=%s",
                            pages_fetched,
                            exc,
                        )
                else:
                    logger.warning(
                        "poller.poll: hit missing sort values page=%d; "
                        "checkpoint not advanced for this page",
                        pages_fetched,
                    )

        except WazuhAuthenticationError:
            # Fatal — propagate immediately to PollScheduler
            raise

        except Exception as exc:  # noqa: BLE001
            logger.error("poller.poll: unexpected error: %s", exc)
            error_msg = str(exc)

        finished_at = datetime.now(timezone.utc)
        duration = time.monotonic() - start_mono

        result = PollResult(
            cycle_started_at=started_at,
            cycle_finished_at=finished_at,
            duration_seconds=duration,
            alerts_retrieved=alerts_retrieved,
            evidence_produced=evidence_produced,
            alerts_skipped=alerts_skipped,
            pages_fetched=pages_fetched,
            checkpoint_before=checkpoint_before,
            checkpoint_after=checkpoint_after,
            error=error_msg,
            fatal=fatal,
        )

        logger.info(
            "poller.poll: cycle finished alerts_retrieved=%d evidence_produced=%d "
            "alerts_skipped=%d pages=%d duration_s=%.3f error=%s",
            alerts_retrieved,
            evidence_produced,
            alerts_skipped,
            pages_fetched,
            duration,
            error_msg,
        )
        return result

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _load_checkpoint_safe(self) -> Optional[List]:
        """Load checkpoint, recovering gracefully from corrupt/missing files."""
        try:
            return self._checkpoint.load()
        except CheckpointError as exc:
            logger.warning(
                "poller: malformed checkpoint recovered — starting from beginning. error=%s",
                exc,
            )
            return None
