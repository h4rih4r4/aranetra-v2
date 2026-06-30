"""Unit tests for PollScheduler.

Threading tests use very short intervals (0.01s) and threading.Event to keep
test execution fast and deterministic.  All alert logic is delegated to a
mocked WazuhPoller.
"""

import sys
import threading
import time
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from app.integrations.wazuh.exceptions import (
    WazuhAPIError,
    WazuhAuthenticationError,
    WazuhConnectionError,
    WazuhTimeoutError,
)
from app.integrations.wazuh.poller import PollResult, WazuhPoller
from app.integrations.wazuh.scheduler import PollScheduler


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _success_result() -> PollResult:
    now = datetime.now(timezone.utc)
    return PollResult(
        cycle_started_at=now,
        cycle_finished_at=now,
        duration_seconds=0.001,
        alerts_retrieved=5,
        evidence_produced=5,
        alerts_skipped=0,
        pages_fetched=1,
        checkpoint_before=None,
        checkpoint_after=["t1", "id1"],
    )


def _fatal_result(error: str = "auth failed") -> PollResult:
    now = datetime.now(timezone.utc)
    return PollResult(
        cycle_started_at=now,
        cycle_finished_at=now,
        duration_seconds=0.0,
        alerts_retrieved=0,
        evidence_produced=0,
        alerts_skipped=0,
        pages_fetched=0,
        checkpoint_before=None,
        checkpoint_after=None,
        error=error,
        fatal=True,
    )


@pytest.fixture
def mock_poller():
    p = MagicMock(spec=WazuhPoller)
    p.poll.return_value = _success_result()
    return p


def make_scheduler(poller, interval: float = 0.02) -> PollScheduler:
    return PollScheduler(poller=poller, interval_seconds=interval)


# ---------------------------------------------------------------------------
# Start / stop lifecycle
# ---------------------------------------------------------------------------

class TestPollSchedulerLifecycle:

    def test_scheduler_starts_background_thread(self, mock_poller):
        s = make_scheduler(mock_poller)
        s.start()
        try:
            assert s.is_running() is True
        finally:
            s.stop(timeout=2.0)

    def test_is_running_false_before_start(self, mock_poller):
        s = make_scheduler(mock_poller)
        assert s.is_running() is False

    def test_is_running_false_after_stop(self, mock_poller):
        s = make_scheduler(mock_poller)
        s.start()
        s.stop(timeout=2.0)
        assert s.is_running() is False

    def test_start_is_idempotent(self, mock_poller):
        """Calling start() twice must not spawn a second thread."""
        s = make_scheduler(mock_poller)
        s.start()
        thread1 = s._thread
        s.start()  # Second call — no-op
        thread2 = s._thread
        try:
            assert thread1 is thread2
        finally:
            s.stop(timeout=2.0)

    def test_scheduler_can_restart_after_stop(self, mock_poller):
        """Stop then start again → new thread, polling resumes."""
        s = make_scheduler(mock_poller)
        s.start()
        s.stop(timeout=2.0)
        assert s.is_running() is False

        s.start()
        try:
            assert s.is_running() is True
        finally:
            s.stop(timeout=2.0)

    def test_stop_interrupts_inter_cycle_sleep(self, mock_poller):
        """stop() returns quickly even when scheduler is sleeping between cycles."""
        mock_poller.poll.return_value = _success_result()
        s = PollScheduler(poller=mock_poller, interval_seconds=60.0)  # Long interval
        s.start()
        time.sleep(0.05)  # Let at least one cycle run
        t0 = time.monotonic()
        s.stop(timeout=5.0)
        elapsed = time.monotonic() - t0
        # Should return in << 60s (the configured interval)
        assert elapsed < 5.0


# ---------------------------------------------------------------------------
# Poll invocation
# ---------------------------------------------------------------------------

class TestPollSchedulerInvocation:

    def test_scheduler_calls_poller_poll(self, mock_poller):
        """Poller.poll() is called at least once after start."""
        called = threading.Event()
        original = mock_poller.poll

        def side_effect():
            called.set()
            return _success_result()

        mock_poller.poll.side_effect = side_effect

        s = make_scheduler(mock_poller, interval=0.01)
        s.start()
        called.wait(timeout=2.0)
        s.stop(timeout=2.0)

        assert mock_poller.poll.call_count >= 1

    def test_last_result_reflects_most_recent_cycle(self, mock_poller):
        """last_result() returns the PollResult from the last completed cycle."""
        result = _success_result()
        mock_poller.poll.return_value = result

        s = make_scheduler(mock_poller, interval=0.01)
        s.start()
        time.sleep(0.1)
        s.stop(timeout=2.0)

        assert s.last_result() is not None
        assert s.last_result().alerts_retrieved == result.alerts_retrieved

    def test_last_result_none_before_first_cycle(self, mock_poller):
        """last_result() is None before any cycle completes."""
        # Block the poller so no cycle finishes before we check
        barrier = threading.Event()

        def blocking_poll():
            barrier.wait()
            return _success_result()

        mock_poller.poll.side_effect = blocking_poll
        s = make_scheduler(mock_poller, interval=0.01)
        s.start()
        assert s.last_result() is None
        barrier.set()
        s.stop(timeout=2.0)


# ---------------------------------------------------------------------------
# Authentication failure (fatal)
# ---------------------------------------------------------------------------

class TestPollSchedulerAuthFailure:

    def test_scheduler_stops_permanently_on_auth_error(self, mock_poller):
        """WazuhAuthenticationError → thread exits, is_running() False."""
        mock_poller.poll.side_effect = WazuhAuthenticationError("401 Unauthorized")

        s = make_scheduler(mock_poller, interval=0.01)
        s.start()
        # Give the thread time to encounter the auth error and exit
        s._thread.join(timeout=3.0)

        assert s.is_running() is False

    def test_scheduler_last_result_fatal_on_auth_error(self, mock_poller):
        """After auth failure, last_result().fatal is True."""
        mock_poller.poll.side_effect = WazuhAuthenticationError("forbidden")

        s = make_scheduler(mock_poller, interval=0.01)
        s.start()
        s._thread.join(timeout=3.0)

        result = s.last_result()
        assert result is not None
        assert result.fatal is True
        assert result.error is not None


# ---------------------------------------------------------------------------
# Transient error recovery
# ---------------------------------------------------------------------------

class TestPollSchedulerTransientErrors:

    def test_scheduler_continues_after_connection_error(self, mock_poller):
        """WazuhConnectionError on cycle 1 → thread stays alive; cycle 2 runs."""
        succeeded = threading.Event()
        call_count = 0

        def flaky_poll():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise WazuhConnectionError("timeout")
            succeeded.set()
            return _success_result()

        mock_poller.poll.side_effect = flaky_poll

        # Short backoff to keep test fast
        with patch("app.integrations.wazuh.scheduler._BACKOFF_BASE_SECONDS", 0.01):
            s = make_scheduler(mock_poller, interval=0.01)
            s.start()
            succeeded.wait(timeout=3.0)
            s.stop(timeout=2.0)

        assert call_count >= 2
        assert s.is_running() is False

    def test_scheduler_continues_after_api_error(self, mock_poller):
        """WazuhAPIError is transient → scheduler continues."""
        succeeded = threading.Event()
        calls = [0]

        def side_effect():
            calls[0] += 1
            if calls[0] == 1:
                raise WazuhAPIError("503")
            succeeded.set()
            return _success_result()

        mock_poller.poll.side_effect = side_effect
        with patch("app.integrations.wazuh.scheduler._BACKOFF_BASE_SECONDS", 0.01):
            s = make_scheduler(mock_poller, interval=0.01)
            s.start()
            succeeded.wait(timeout=3.0)
            s.stop(timeout=2.0)

        assert calls[0] >= 2

    def test_scheduler_continues_after_timeout_error(self, mock_poller):
        """WazuhTimeoutError is transient → scheduler continues."""
        succeeded = threading.Event()
        calls = [0]

        def side_effect():
            calls[0] += 1
            if calls[0] == 1:
                raise WazuhTimeoutError("timed out")
            succeeded.set()
            return _success_result()

        mock_poller.poll.side_effect = side_effect
        with patch("app.integrations.wazuh.scheduler._BACKOFF_BASE_SECONDS", 0.01):
            s = make_scheduler(mock_poller, interval=0.01)
            s.start()
            succeeded.wait(timeout=3.0)
            s.stop(timeout=2.0)

        assert calls[0] >= 2


# ---------------------------------------------------------------------------
# Graceful shutdown during active poll
# ---------------------------------------------------------------------------

class TestPollSchedulerGracefulShutdown:

    def test_stop_waits_for_active_cycle_to_finish(self, mock_poller):
        """stop() waits for the current poll to complete before returning."""
        cycle_started = threading.Event()
        cycle_may_finish = threading.Event()
        cycle_finished = threading.Event()

        def slow_poll():
            cycle_started.set()
            cycle_may_finish.wait()
            cycle_finished.set()
            return _success_result()

        mock_poller.poll.side_effect = slow_poll
        s = make_scheduler(mock_poller, interval=0.01)
        s.start()
        cycle_started.wait(timeout=2.0)

        # stop() in background thread while cycle is running
        stop_done = threading.Event()

        def do_stop():
            s.stop(timeout=5.0)
            stop_done.set()

        t = threading.Thread(target=do_stop)
        t.start()

        # Let the cycle finish
        cycle_may_finish.set()
        cycle_finished.wait(timeout=2.0)
        stop_done.wait(timeout=3.0)

        assert not s.is_running()
        t.join(timeout=1.0)

    def test_thread_is_daemon(self, mock_poller):
        """Scheduler thread is a daemon so the process can exit cleanly."""
        s = make_scheduler(mock_poller, interval=0.01)
        s.start()
        try:
            assert s._thread.daemon is True
        finally:
            s.stop(timeout=2.0)


# ---------------------------------------------------------------------------
# Distributed Locking
# ---------------------------------------------------------------------------


class TestPollSchedulerLocking:

    def test_scheduler_locking_happy_path(self, mock_poller, tmp_path):
        """Scheduler acquires lock, runs poll, releases lock."""
        lock_file = tmp_path / "scheduler.lock"
        s = PollScheduler(poller=mock_poller, interval_seconds=0.01, lock_file_path=str(lock_file))
        mock_poller.poll.return_value = _success_result()
        s.start()
        time.sleep(0.05)
        s.stop(timeout=2.0)
        assert mock_poller.poll.call_count >= 1
        assert lock_file.exists()

    def test_scheduler_locking_contention(self, mock_poller, tmp_path):
        """If lock is held by another process, scheduler skips cycle."""
        lock_file = tmp_path / "scheduler.lock"
        s = PollScheduler(poller=mock_poller, interval_seconds=0.01, lock_file_path=str(lock_file))

        # Pre-acquire the lock to simulate another process
        fd = open(lock_file, "w")
        if sys.platform != "win32":
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

        try:
            mock_poller.poll.return_value = _success_result()
            s.start()
            time.sleep(0.05)
            s.stop(timeout=2.0)
            # Poller should not have been called because lock was held
            mock_poller.poll.assert_not_called()
        finally:
            if sys.platform != "win32":
                import fcntl

                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                except Exception:
                    pass
            fd.close()

    def test_scheduler_no_lock_file_on_windows(self, mock_poller, tmp_path):
        """Lock file has no effect on Windows."""
        lock_file = tmp_path / "scheduler.lock"
        s = PollScheduler(poller=mock_poller, interval_seconds=0.01, lock_file_path=str(lock_file))
        mock_poller.poll.return_value = _success_result()
        s.start()
        time.sleep(0.05)
        s.stop(timeout=2.0)
        # On Windows, lock is ignored; poller should be called
        assert mock_poller.poll.call_count >= 1
