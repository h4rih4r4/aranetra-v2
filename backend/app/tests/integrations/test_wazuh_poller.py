"""Unit tests for WazuhPoller.

All external dependencies (client, normalizer, checkpoint, callback) are
mocked.  Each test covers exactly one logical behaviour of poll().
"""

import sys
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, call, patch

import pytest

from app.integrations.wazuh.checkpoint import CheckpointStore
from app.integrations.wazuh.client import WazuhIndexerClient
from app.integrations.wazuh.exceptions import (
    CheckpointError,
    WazuhAuthenticationError,
    WazuhConnectionError,
    WazuhValidationError,
)
from app.integrations.wazuh.normalizer import WazuhAlertNormalizer
from app.integrations.wazuh.poller import WazuhPoller
from app.schemas.correlation import EvidenceItem
from app.models.evidence import EvidenceType


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_hit(alert_id: str = "alert-1", sort: list = None):
    """Build a minimal raw hit dict as returned by search_alerts_raw."""
    return {
        "_id": alert_id,
        "_index": "wazuh-alerts-4.x-2026.06.27",
        "_source": {
            "id": alert_id,
            "_id": alert_id,
            "timestamp": "2026-06-27T14:00:00.000Z",
            "rule": {"id": "61603", "description": "Test rule"},
            "agent": {"id": "001", "name": "test-agent"},
        },
        "sort": sort or ["2026-06-27T14:00:00.000Z", alert_id],
    }


def _make_evidence_item(alert_id: str = "alert-1") -> EvidenceItem:
    return EvidenceItem(
        source_alert_id=uuid.uuid5(uuid.NAMESPACE_DNS, alert_id),
        type=EvidenceType.process,
        timestamp=datetime(2026, 6, 27, 14, 0, 0, tzinfo=timezone.utc),
        host_id="test-agent",
        data={"rule_id": "61603", "raw_alert_id": alert_id, "raw_payload": {}},
    )


@pytest.fixture
def mock_client():
    return MagicMock(spec=WazuhIndexerClient)


@pytest.fixture
def mock_normalizer():
    return MagicMock(spec=WazuhAlertNormalizer)


@pytest.fixture
def mock_checkpoint():
    cp = MagicMock(spec=CheckpointStore)
    cp.load.return_value = None  # Default: no prior checkpoint
    return cp


@pytest.fixture
def mock_hook():
    return MagicMock()


@pytest.fixture
def poller(mock_client, mock_normalizer, mock_checkpoint, mock_hook):
    return WazuhPoller(
        client=mock_client,
        normalizer=mock_normalizer,
        checkpoint=mock_checkpoint,
        on_evidence=mock_hook,
        batch_size=100,
        index_pattern="wazuh-alerts-*",
    )


# ---------------------------------------------------------------------------
# Basic successful poll
# ---------------------------------------------------------------------------

class TestWazuhPollerSuccess:

    def test_poll_returns_poll_result(self, poller, mock_client, mock_normalizer, mock_hook):
        """Happy path: one page, one hit, one EvidenceItem dispatched."""
        hit = _make_hit("a1")
        item = _make_evidence_item("a1")
        mock_client.search_alerts_raw.side_effect = [[hit], []]  # one page then done
        mock_normalizer.normalize.return_value = [item]

        result = poller.poll()

        assert result.alerts_retrieved == 1
        assert result.evidence_produced == 1
        assert result.alerts_skipped == 0
        assert result.pages_fetched == 1
        assert result.error is None
        assert result.fatal is False

    def test_poll_dispatches_evidence_to_hook(self, poller, mock_client, mock_normalizer, mock_hook):
        hit = _make_hit("a1")
        item = _make_evidence_item("a1")
        mock_client.search_alerts_raw.side_effect = [[hit], []]
        mock_normalizer.normalize.return_value = [item]

        poller.poll()

        mock_hook.assert_called_once_with([item])

    def test_poll_calls_search_with_no_anchor_on_first_run(
        self, poller, mock_client, mock_normalizer, mock_checkpoint, mock_hook
    ):
        """First poll with no checkpoint passes search_after=None."""
        mock_checkpoint.load.return_value = None
        mock_client.search_alerts_raw.return_value = []

        poller.poll()

        mock_client.search_alerts_raw.assert_called_once_with(
            query={"match_all": {}},
            indices="wazuh-alerts-*",
            size=100,
            search_after=None,
        )

    def test_poll_calls_search_with_saved_anchor(
        self, poller, mock_client, mock_checkpoint, mock_hook, mock_normalizer
    ):
        """Subsequent poll passes the saved anchor as search_after."""
        anchor = ["2026-06-27T14:00:00.000Z", "prev-id"]
        mock_checkpoint.load.return_value = anchor
        mock_client.search_alerts_raw.return_value = []

        poller.poll()

        mock_client.search_alerts_raw.assert_called_once_with(
            query={"match_all": {}},
            indices="wazuh-alerts-*",
            size=100,
            search_after=anchor,
        )

    def test_poll_advances_checkpoint_after_successful_dispatch(
        self, poller, mock_client, mock_normalizer, mock_checkpoint, mock_hook
    ):
        """After hook returns, checkpoint.save is called with the hit's sort."""
        sort_vals = ["2026-06-27T14:00:00.000Z", "a1"]
        hit = _make_hit("a1", sort=sort_vals)
        mock_client.search_alerts_raw.side_effect = [[hit], []]
        mock_normalizer.normalize.return_value = [_make_evidence_item("a1")]

        poller.poll()

        mock_checkpoint.save.assert_called_once_with(sort_vals, "wazuh-alerts-*")

    def test_poll_checkpoint_before_reflects_loaded_anchor(
        self, poller, mock_client, mock_checkpoint, mock_hook, mock_normalizer
    ):
        anchor = ["t0", "id0"]
        mock_checkpoint.load.return_value = anchor
        mock_client.search_alerts_raw.return_value = []

        result = poller.poll()

        assert result.checkpoint_before == anchor

    def test_poll_checkpoint_after_is_none_on_empty_result(
        self, poller, mock_client, mock_checkpoint, mock_hook, mock_normalizer
    ):
        """No hits → checkpoint_after remains None."""
        mock_client.search_alerts_raw.return_value = []
        result = poller.poll()
        assert result.checkpoint_after is None

    def test_poll_result_timing_fields_populated(
        self, poller, mock_client, mock_normalizer, mock_hook
    ):
        mock_client.search_alerts_raw.return_value = []
        result = poller.poll()
        assert result.cycle_started_at < result.cycle_finished_at
        assert result.duration_seconds >= 0.0


# ---------------------------------------------------------------------------
# Multi-page pagination
# ---------------------------------------------------------------------------

class TestWazuhPollerPagination:

    def test_poll_fetches_multiple_pages(
        self, poller, mock_client, mock_normalizer, mock_checkpoint, mock_hook
    ):
        """Two pages of hits → search_alerts_raw called three times (3rd returns [])."""
        page1 = [_make_hit("a1", sort=["t1", "a1"])]
        page2 = [_make_hit("a2", sort=["t2", "a2"])]
        mock_client.search_alerts_raw.side_effect = [page1, page2, []]
        mock_normalizer.normalize.return_value = []

        result = poller.poll()

        assert result.pages_fetched == 2
        assert result.alerts_retrieved == 2
        assert mock_client.search_alerts_raw.call_count == 3

    def test_poll_advances_anchor_between_pages(
        self, poller, mock_client, mock_normalizer, mock_checkpoint, mock_hook
    ):
        """Second page call uses the sort values of the last hit in page 1."""
        sort1 = ["t1", "a1"]
        sort2 = ["t2", "a2"]
        page1 = [_make_hit("a1", sort=sort1)]
        page2 = [_make_hit("a2", sort=sort2)]
        mock_client.search_alerts_raw.side_effect = [page1, page2, []]
        mock_normalizer.normalize.return_value = []

        poller.poll()

        calls = mock_client.search_alerts_raw.call_args_list
        assert calls[1].kwargs["search_after"] == sort1
        assert calls[2].kwargs["search_after"] == sort2

    def test_poll_saves_checkpoint_per_page(
        self, poller, mock_client, mock_normalizer, mock_checkpoint, mock_hook
    ):
        """checkpoint.save called once per successful page, not once per cycle."""
        page1 = [_make_hit("a1", sort=["t1", "a1"])]
        page2 = [_make_hit("a2", sort=["t2", "a2"])]
        mock_client.search_alerts_raw.side_effect = [page1, page2, []]
        mock_normalizer.normalize.return_value = []

        poller.poll()

        assert mock_checkpoint.save.call_count == 2


# ---------------------------------------------------------------------------
# Alert-level validation failures
# ---------------------------------------------------------------------------

class TestWazuhPollerValidationErrors:

    def test_poll_skips_invalid_alert_and_continues(
        self, poller, mock_client, mock_normalizer, mock_checkpoint, mock_hook
    ):
        """WazuhValidationError on one alert → skipped; cycle continues."""
        hit1 = _make_hit("a1")
        hit2 = _make_hit("a2")
        mock_client.search_alerts_raw.side_effect = [[hit1, hit2], []]
        mock_normalizer.normalize.side_effect = [
            WazuhValidationError("bad alert"),
            [_make_evidence_item("a2")],
        ]

        result = poller.poll()

        assert result.alerts_skipped == 1
        assert result.evidence_produced == 1
        assert result.error is None

    def test_poll_skips_all_invalid_alerts_on_page(
        self, poller, mock_client, mock_normalizer, mock_checkpoint, mock_hook
    ):
        """All alerts on page invalid → hook not called; checkpoint still advances."""
        hit = _make_hit("a1", sort=["t1", "a1"])
        mock_client.search_alerts_raw.side_effect = [[hit], []]
        mock_normalizer.normalize.side_effect = [WazuhValidationError("bad")]

        result = poller.poll()

        mock_hook.assert_not_called()
        # Checkpoint still advances past the page
        mock_checkpoint.save.assert_called_once_with(["t1", "a1"], "wazuh-alerts-*")
        assert result.alerts_skipped == 1


# ---------------------------------------------------------------------------
# Callback (hook) failures
# ---------------------------------------------------------------------------

class TestWazuhPollerHookFailures:

    def test_poll_does_not_advance_checkpoint_on_hook_failure(
        self, poller, mock_client, mock_normalizer, mock_checkpoint, mock_hook
    ):
        """Hook failure → checkpoint.save NOT called; same page re-delivers next cycle."""
        hit = _make_hit("a1")
        item = _make_evidence_item("a1")
        mock_client.search_alerts_raw.side_effect = [[hit], []]
        mock_normalizer.normalize.return_value = [item]
        mock_hook.side_effect = RuntimeError("DB unavailable")

        result = poller.poll()

        mock_checkpoint.save.assert_not_called()
        assert result.error is not None
        assert "Ingestion callback failed" in result.error
        assert result.checkpoint_after is None

    def test_poll_stops_cycle_on_hook_failure(
        self, poller, mock_client, mock_normalizer, mock_checkpoint, mock_hook
    ):
        """Hook fails on page 1 → page 2 is never fetched."""
        page1 = [_make_hit("a1")]
        item = _make_evidence_item("a1")
        mock_client.search_alerts_raw.return_value = page1
        mock_normalizer.normalize.return_value = [item]
        mock_hook.side_effect = RuntimeError("fail")

        result = poller.poll()

        # search_alerts_raw called once for page 1; no second call for page 2
        assert mock_client.search_alerts_raw.call_count == 1
        assert result.pages_fetched == 1

    def test_duplicate_delivery_on_hook_failure_then_retry(
        self, poller, mock_client, mock_normalizer, mock_checkpoint, mock_hook
    ):
        """
        At-least-once guarantee: if hook fails, next poll re-delivers the same page.

        Simulates:
        - Cycle 1: page 1 hook succeeds (checkpoint saves t1/a1),
                   page 2 hook fails (checkpoint NOT saved).
        - Cycle 2: starts from t1/a1, re-delivers page 2.
        """
        sort1 = ["t1", "a1"]
        sort2 = ["t2", "a2"]
        page1 = [_make_hit("a1", sort=sort1)]
        page2 = [_make_hit("a2", sort=sort2)]
        item1 = _make_evidence_item("a1")
        item2 = _make_evidence_item("a2")

        # Cycle 1 setup
        mock_checkpoint.load.return_value = None
        mock_client.search_alerts_raw.side_effect = [page1, page2]
        mock_normalizer.normalize.side_effect = [[item1], [item2]]
        mock_hook.side_effect = [None, RuntimeError("DB fail")]

        result1 = poller.poll()

        # Page 1 succeeded → checkpoint saved with sort1
        mock_checkpoint.save.assert_called_once_with(sort1, "wazuh-alerts-*")
        assert result1.pages_fetched == 2  # Both pages were fetched

        # Cycle 2: checkpoint starts from sort1 (page 2 re-delivered)
        mock_checkpoint.reset_mock()
        mock_client.reset_mock()
        mock_normalizer.reset_mock()
        mock_hook.reset_mock()

        mock_checkpoint.load.return_value = sort1
        mock_client.search_alerts_raw.side_effect = [page2, []]
        mock_normalizer.normalize.return_value = [item2]

        result2 = poller.poll()

        # Page 2 re-delivered
        mock_client.search_alerts_raw.assert_called_once_with(
            query={"match_all": {}},
            indices="wazuh-alerts-*",
            size=100,
            search_after=sort1,
        )


# ---------------------------------------------------------------------------
# Authentication failure (fatal)
# ---------------------------------------------------------------------------

class TestWazuhPollerAuthFailure:

    def test_poll_propagates_auth_error(
        self, poller, mock_client, mock_checkpoint, mock_hook
    ):
        """WazuhAuthenticationError propagates; PollScheduler must stop."""
        mock_client.search_alerts_raw.side_effect = WazuhAuthenticationError("401 Unauthorized")

        with pytest.raises(WazuhAuthenticationError):
            poller.poll()

    def test_poll_does_not_catch_auth_error(
        self, poller, mock_client, mock_checkpoint, mock_hook, mock_normalizer
    ):
        """Confirm auth error is not swallowed into PollResult.error."""
        mock_client.search_alerts_raw.side_effect = WazuhAuthenticationError("forbidden")

        with pytest.raises(WazuhAuthenticationError):
            poller.poll()

        mock_checkpoint.save.assert_not_called()


# ---------------------------------------------------------------------------
# Checkpoint load failures (recovered gracefully)
# ---------------------------------------------------------------------------

class TestWazuhPollerCheckpointLoadFailure:

    def test_poll_recovers_from_corrupt_checkpoint(
        self, poller, mock_client, mock_checkpoint, mock_normalizer, mock_hook
    ):
        """Corrupt checkpoint → WARN + start from beginning (None anchor)."""
        mock_checkpoint.load.side_effect = CheckpointError("invalid JSON")
        mock_client.search_alerts_raw.return_value = []

        result = poller.poll()

        # Should start from beginning (search_after=None)
        mock_client.search_alerts_raw.assert_called_once_with(
            query={"match_all": {}},
            indices="wazuh-alerts-*",
            size=100,
            search_after=None,
        )
        assert result.checkpoint_before is None
        assert result.error is None  # Recovery is not an error


# ---------------------------------------------------------------------------
# Empty result
# ---------------------------------------------------------------------------

class TestWazuhPollerEmptyResults:

    def test_poll_handles_zero_hits_gracefully(
        self, poller, mock_client, mock_hook, mock_normalizer, mock_checkpoint
    ):
        mock_client.search_alerts_raw.return_value = []

        result = poller.poll()

        assert result.alerts_retrieved == 0
        assert result.evidence_produced == 0
        assert result.pages_fetched == 0
        assert result.error is None
        mock_hook.assert_not_called()
        mock_checkpoint.save.assert_not_called()
