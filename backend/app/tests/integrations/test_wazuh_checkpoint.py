"""Unit tests for CheckpointStore.

All tests use pytest's tmp_path fixture for real file I/O — no mocking of
the file system itself, since the atomic write logic depends on real OS calls.
"""

import json
import os
import stat

import pytest

from app.integrations.wazuh.checkpoint import CheckpointStore
from app.integrations.wazuh.exceptions import CheckpointError


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def checkpoint_path(tmp_path):
    return str(tmp_path / "test_checkpoint.json")


@pytest.fixture
def store(checkpoint_path):
    return CheckpointStore(checkpoint_path)


def _write_raw(path: str, content: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)


_DEFAULT_ANCHOR = ["2026-06-27T14:05:00.000Z", "abc123"]


def _valid_payload(search_after=_DEFAULT_ANCHOR):
    return {
        "schema_version": 1,
        "search_after": search_after,
        "updated_at": "2026-06-27T14:05:12+00:00",
        "index_pattern": "wazuh-alerts-*",
    }


# ---------------------------------------------------------------------------
# load() tests
# ---------------------------------------------------------------------------

class TestCheckpointStoreLoad:

    def test_load_returns_none_when_no_file_exists(self, store):
        """Missing file → None (first run behaviour)."""
        result = store.load()
        assert result is None

    def test_load_returns_search_after_from_valid_file(self, store, checkpoint_path):
        """Valid checkpoint file → returns the search_after list."""
        anchor = ["2026-06-27T14:05:00.000Z", "doc123"]
        _write_raw(checkpoint_path, json.dumps(_valid_payload(anchor)))

        result = store.load()
        assert result == anchor

    def test_load_raises_on_empty_file(self, store, checkpoint_path):
        """Zero-byte file → CheckpointError."""
        _write_raw(checkpoint_path, "")
        with pytest.raises(CheckpointError, match="empty"):
            store.load()

    def test_load_raises_on_whitespace_only_file(self, store, checkpoint_path):
        _write_raw(checkpoint_path, "   \n  ")
        with pytest.raises(CheckpointError, match="empty"):
            store.load()

    def test_load_raises_on_corrupted_json(self, store, checkpoint_path):
        """Truncated / invalid JSON → CheckpointError."""
        _write_raw(checkpoint_path, '{"schema_version": 1, "search_after": [')
        with pytest.raises(CheckpointError, match="invalid JSON"):
            store.load()

    def test_load_raises_on_partial_file(self, store, checkpoint_path):
        """Simulates process-killed mid-write → CheckpointError."""
        _write_raw(checkpoint_path, '{"schema_version": 1,')
        with pytest.raises(CheckpointError, match="invalid JSON"):
            store.load()

    def test_load_raises_on_unsupported_schema_version(self, store, checkpoint_path):
        """Unknown schema_version → CheckpointError with 'Manual intervention'."""
        payload = _valid_payload()
        payload["schema_version"] = 99
        _write_raw(checkpoint_path, json.dumps(payload))
        with pytest.raises(CheckpointError, match="Unsupported checkpoint schema_version: 99"):
            store.load()

    def test_load_raises_on_none_schema_version(self, store, checkpoint_path):
        """Missing schema_version → CheckpointError."""
        payload = _valid_payload()
        del payload["schema_version"]
        _write_raw(checkpoint_path, json.dumps(payload))
        with pytest.raises(CheckpointError, match="Unsupported"):
            store.load()

    def test_load_raises_on_missing_search_after_field(self, store, checkpoint_path):
        """Valid schema_version but no search_after key → CheckpointError."""
        payload = _valid_payload()
        del payload["search_after"]
        _write_raw(checkpoint_path, json.dumps(payload))
        with pytest.raises(CheckpointError, match="missing required field 'search_after'"):
            store.load()

    def test_load_raises_on_search_after_not_list(self, store, checkpoint_path):
        """search_after is a string instead of a list → CheckpointError."""
        payload = _valid_payload()
        payload["search_after"] = "not-a-list"
        _write_raw(checkpoint_path, json.dumps(payload))
        with pytest.raises(CheckpointError, match="must be a list"):
            store.load()

    def test_load_accepts_empty_search_after_list(self, store, checkpoint_path):
        """Empty list is valid (first save before any hits)."""
        payload = _valid_payload([])
        _write_raw(checkpoint_path, json.dumps(payload))
        result = store.load()
        assert result == []

    @pytest.mark.skipif(os.name == "nt", reason="chmod 000 unreliable on Windows")
    def test_load_raises_on_permission_denied(self, store, checkpoint_path):
        """Unreadable file → CheckpointError (not raw OSError)."""
        _write_raw(checkpoint_path, json.dumps(_valid_payload()))
        os.chmod(checkpoint_path, 0o000)
        try:
            with pytest.raises(CheckpointError, match="Cannot read"):
                store.load()
        finally:
            os.chmod(checkpoint_path, stat.S_IRUSR | stat.S_IWUSR)


# ---------------------------------------------------------------------------
# save() tests
# ---------------------------------------------------------------------------

class TestCheckpointStoreSave:

    def test_save_creates_file(self, store, checkpoint_path):
        """File is created on first save."""
        assert not os.path.exists(checkpoint_path)
        store.save(["2026-06-27T14:00:00Z", "id1"], "wazuh-alerts-*")
        assert os.path.exists(checkpoint_path)

    def test_save_writes_correct_search_after(self, store, checkpoint_path):
        """Saved anchor matches what is passed."""
        anchor = ["2026-06-27T14:00:00Z", "abc"]
        store.save(anchor, "wazuh-alerts-*")

        with open(checkpoint_path) as fh:
            data = json.load(fh)

        assert data["search_after"] == anchor
        assert data["schema_version"] == 1
        assert data["index_pattern"] == "wazuh-alerts-*"
        assert "updated_at" in data

    def test_save_overwrites_existing_file(self, store, checkpoint_path):
        """Second save replaces the first anchor."""
        store.save(["t1", "id1"], "wazuh-alerts-*")
        store.save(["t2", "id2"], "wazuh-alerts-*")

        with open(checkpoint_path) as fh:
            data = json.load(fh)

        assert data["search_after"] == ["t2", "id2"]

    def test_save_is_readable_by_load(self, store):
        """Round-trip: save then load returns the same anchor."""
        anchor = ["2026-06-27T20:00:00.000Z", "xyz789"]
        store.save(anchor, "wazuh-alerts-*")
        result = store.load()
        assert result == anchor

    @pytest.mark.skipif(os.name == "nt", reason="chmod 000 unreliable on Windows")
    def test_save_raises_on_permission_denied(self, tmp_path):
        """Unwritable directory → CheckpointError."""
        locked_dir = tmp_path / "locked"
        locked_dir.mkdir()
        os.chmod(str(locked_dir), 0o444)
        path = str(locked_dir / "cp.json")
        s = CheckpointStore(path)
        try:
            with pytest.raises(CheckpointError, match="Cannot write"):
                s.save(["t", "id"], "wazuh-alerts-*")
        finally:
            os.chmod(str(locked_dir), 0o755)


# ---------------------------------------------------------------------------
# clear() tests
# ---------------------------------------------------------------------------

class TestCheckpointStoreClear:

    def test_clear_removes_file(self, store, checkpoint_path):
        store.save(["t", "id"], "wazuh-alerts-*")
        assert os.path.exists(checkpoint_path)
        store.clear()
        assert not os.path.exists(checkpoint_path)

    def test_clear_is_noop_when_no_file(self, store, checkpoint_path):
        """Clearing a non-existent checkpoint should not raise."""
        assert not os.path.exists(checkpoint_path)
        store.clear()  # Must not raise

    def test_clear_then_load_returns_none(self, store):
        """After clear, next load returns None (restarts from beginning)."""
        store.save(["t", "id"], "wazuh-alerts-*")
        store.clear()
        assert store.load() is None
