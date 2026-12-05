"""A stopped worker gets a moment to end before the Lab says it did not stop (the RTX 5070 laptop, 2026-12-04: unloading
Breeze TTS 2 once answered "did not stop" just before its process ended, and worked when asked again)."""

import sys
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from voice_lab import worker_pool  # noqa: E402


class Ending:
    """A worker whose launcher is still there for `polls` looks."""

    def __init__(self, polls):
        self.polls = polls

    @property
    def alive(self):
        self.polls -= 1
        return self.polls >= 0


class StopTests(unittest.TestCase):
    def test_a_worker_that_ends_a_moment_later_counts_as_stopped(self):
        with mock.patch.object(worker_pool, "process_is_running", return_value=False):
            self.assertTrue(worker_pool.stopped(Ending(3), 1234, seconds=5))
            started = time.monotonic()
            self.assertFalse(worker_pool.stopped(Ending(10**6), 1234, seconds=0.3))
            self.assertLess(time.monotonic() - started, 2)

    def test_the_runtime_process_that_outlives_its_launcher_is_waited_for_too(self):
        running = iter([True, True, False])
        with mock.patch.object(worker_pool, "process_is_running", side_effect=lambda pid: next(running)):
            self.assertTrue(worker_pool.stopped(Ending(0), 1234, seconds=5))
        with mock.patch.object(worker_pool, "process_is_running", return_value=True):
            self.assertFalse(worker_pool.stopped(Ending(0), 1234, seconds=0.2))

    def test_the_wait_is_the_one_the_lab_uses_unless_told(self):
        self.assertGreaterEqual(worker_pool.STOP_GRACE_SECONDS, 5)
        with (
            mock.patch.object(worker_pool, "STOP_GRACE_SECONDS", 0.2),
            mock.patch.object(worker_pool, "process_is_running", return_value=True),
        ):
            started = time.monotonic()
            self.assertFalse(worker_pool.stopped(Ending(0), 1234))
            self.assertLess(time.monotonic() - started, 2)


if __name__ == "__main__":
    unittest.main()
