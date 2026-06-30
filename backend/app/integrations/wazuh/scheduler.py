"""Background thread scheduler for WazuhPoller.

Responsibilities
----------------
- Start and stop a daemon background thread.
- Call WazuhPoller.poll() at a configurable interval.
- Apply exponential backoff on transient failures.
- Stop permanently on authentication failures (non-recoverable).
- Expose the most recent PollResult for health checks and metrics.

This module contains NO alert processing logic.  All business logic lives in
WazuhPoller.  The scheduler only controls *when* the poller runs.

Threading model
---------------
A single daemon thread runs the poll loop.  ``threading.Event`` provides an
interruptible sleep so ``stop()`` returns immediately without waiting for the
full interval to expire.

Backoff policy
--------------
Transient errors (connection, timeout, API):
- Base backoff: 5 seconds.
- Max backoff: 300 seconds (5 minutes).
- Multiplier: 2x per consecutive failure.
- Reset to zero on any successful cycle.

Authentication errors:
- CRITICAL log with explicit operator action.
- Thread exits immediately (no retry — retrying 401s causes Indexer audit noise
  and masks the root cause).
"""

import logging
import os
import sys
import threading
import time
from datetime import datetime, timezone
from typing import Optional

from app.integrations.wazuh.exceptions import (
    WazuhAPIError,
    WazuhAuthenticationError,
    WazuhConnectionError,
    WazuhTimeoutError,
)
from app.integrations.wazuh.poller import PollResult, WazuhPoller

logger = logging.getLogger(__name__)

_BACKOFF_BASE_SECONDS: float = 5.0
_BACKOFF_MAX_SECONDS: float = 300.0
_BACKOFF_FACTOR: float = 2.0


class PollScheduler:
    """Runs WazuhPoller on a fixed-interval schedule in a background thread.

    All dependencies (the poller and interval) are injected via the
    constructor.  PollScheduler has no knowledge of alerts, normalisation, or
    checkpoints — it only knows how to call poller.poll() and when to sleep.

    Usage::

        scheduler = PollScheduler(poller, interval_seconds=30.0)
        scheduler.start()
        # ... application runs ...
        scheduler.stop()
    """

    def __init__(
        self,
        poller: WazuhPoller,
        *,
        interval_seconds: float = 30.0,
        lock_file_path: Optional[str] = None,
    ) -> None:
        """
        Args:
            poller: Fully configured WazuhPoller instance.
            interval_seconds: Target seconds between the start of successive
                              cycles.  If a cycle takes longer than this value,
                              the next cycle begins immediately (no overlap,
                              no skip — delay-based scheduling).
            lock_file_path: Optional path to a POSIX flock file.  When set,
                            the scheduler acquires an exclusive non-blocking
                            lock before each poll cycle.  If the lock is held
                            by another process (e.g. a second replica), the
                            cycle is skipped until the next interval.  Has no
                            effect on Windows.
        """
        self._poller = poller
        self._interval = interval_seconds
        self._lock_file_path = lock_file_path
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_result: Optional[PollResult] = None
        self._result_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Launch the background polling thread.

        Idempotent: calling start() on an already-running scheduler is a no-op.
        """
        if self._thread is not None and self._thread.is_alive():
            logger.debug("scheduler.start: already running — no-op")
            return

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="wazuh-poll-scheduler",
            daemon=True,
        )
        self._thread.start()
        logger.info(
            "scheduler.start: polling thread started interval_seconds=%.1f",
            self._interval,
        )

    def stop(self, timeout: float = 30.0) -> None:
        """Signal the scheduler to stop and wait for the thread to finish.

        If the thread is in the middle of a poll cycle, it will complete the
        current cycle before stopping (thread checks the stop event between
        pages, not within a single HTTP request).

        Args:
            timeout: Maximum seconds to wait for clean shutdown.  After this
                     the thread is abandoned (daemon, so process can exit).
        """
        logger.info("scheduler.stop: signalling stop")
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
            if self._thread.is_alive():
                logger.warning(
                    "scheduler.stop: thread did not exit within %.1fs timeout", timeout
                )
        logger.info("scheduler.stop: complete")

    def is_running(self) -> bool:
        """Return True if the background thread is alive."""
        return self._thread is not None and self._thread.is_alive()

    def last_result(self) -> Optional[PollResult]:
        """Return the most recent PollResult, or None if no cycle has completed.

        Thread-safe.  Callers can use this to expose cycle metrics without
        requiring a metrics library.
        """
        with self._result_lock:
            return self._last_result

    # ------------------------------------------------------------------
    # Internal thread loop
    # ------------------------------------------------------------------

    def _run(self) -> None:
        """Main loop executed in the background thread."""
        consecutive_failures = 0

        while not self._stop_event.is_set():
            cycle_start_mono = time.monotonic()

            try:
                if self._lock_file_path and sys.platform != "win32":
                    result = self._poll_with_lock()
                else:
                    result = self._poller.poll()
                with self._result_lock:
                    self._last_result = result

                consecutive_failures = 0

                if result.error:
                    logger.warning(
                        "scheduler: cycle completed with error consecutive_failures=%d error=%s",
                        consecutive_failures,
                        result.error,
                    )

            except WazuhAuthenticationError as exc:
                # Non-recoverable — stop immediately.
                logger.critical(
                    "scheduler: CRITICAL — authentication rejected by Wazuh Indexer. "
                    "Scheduler is stopping permanently. "
                    "operator_action='Verify WAZUH_USERNAME and WAZUH_PASSWORD, "
                    "then restart the Aranetra process.' "
                    "error=%s",
                    exc,
                )
                fatal_result = PollResult(
                    cycle_started_at=datetime.now(timezone.utc),
                    cycle_finished_at=datetime.now(timezone.utc),
                    duration_seconds=0.0,
                    alerts_retrieved=0,
                    evidence_produced=0,
                    alerts_skipped=0,
                    pages_fetched=0,
                    checkpoint_before=None,
                    checkpoint_after=None,
                    error=str(exc),
                    fatal=True,
                )
                with self._result_lock:
                    self._last_result = fatal_result
                return  # Exit thread — no restart

            except (WazuhConnectionError, WazuhTimeoutError, WazuhAPIError) as exc:
                consecutive_failures += 1
                backoff = min(
                    _BACKOFF_BASE_SECONDS * (_BACKOFF_FACTOR ** (consecutive_failures - 1)),
                    _BACKOFF_MAX_SECONDS,
                )
                logger.warning(
                    "scheduler: transient error consecutive_failures=%d "
                    "backoff_seconds=%.1f error=%s",
                    consecutive_failures,
                    backoff,
                    exc,
                )
                self._stop_event.wait(backoff)
                continue

            except Exception as exc:  # noqa: BLE001
                consecutive_failures += 1
                backoff = min(
                    _BACKOFF_BASE_SECONDS * (_BACKOFF_FACTOR ** (consecutive_failures - 1)),
                    _BACKOFF_MAX_SECONDS,
                )
                logger.error(
                    "scheduler: unexpected error consecutive_failures=%d "
                    "backoff_seconds=%.1f error=%s",
                    consecutive_failures,
                    backoff,
                    exc,
                )
                self._stop_event.wait(backoff)
                continue

            # Delay-based interval: sleep for (interval - elapsed), minimum 0.
            elapsed = time.monotonic() - cycle_start_mono
            sleep_time = max(0.0, self._interval - elapsed)
            logger.debug(
                "scheduler: cycle done elapsed_s=%.3f sleeping_s=%.3f",
                elapsed,
                sleep_time,
            )
            self._stop_event.wait(sleep_time)

    def _poll_with_lock(self) -> PollResult:
        """Acquire an exclusive POSIX flock then delegate to the poller.

        If the lock is already held by another process (a second replica),
        the cycle is skipped and a PollResult with a descriptive error is
        returned so the caller can store it in last_result() without
        counting it as a fatal or transient failure.

        Only called on non-Windows platforms when lock_file_path is set.
        """
        import fcntl

        lock_dir = os.path.dirname(self._lock_file_path)
        if lock_dir and not os.path.exists(lock_dir):
            os.makedirs(lock_dir, exist_ok=True)

        lock_fd = open(self._lock_file_path, "w")  # noqa: WPS515
        try:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                logger.info(
                    "scheduler: lock held by another process — skipping cycle. "
                    "lock_file=%s",
                    self._lock_file_path,
                )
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
                    error="Skipped: lock held by another process",
                    fatal=False,
                )

            return self._poller.poll()

        finally:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                lock_fd.close()
            except Exception:
                pass
