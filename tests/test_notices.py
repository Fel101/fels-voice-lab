"""The Windows notification for a long batch and for a failed automatic backup. No test here shows a real one."""

import threading
import time
import unittest
from unittest import mock

from test_browser_flow import BROWSER, DevToolsPage
from test_export_panel import ExportPanelBase
from voice_lab import serve, windows_notice
from voice_lab.scene_store import SceneBatchRunner


class NoticeTests(ExportPanelBase):
    def setUp(self):
        super().setUp()
        self.start_server()
        self.lab = self.server.RequestHandlerClass.lab
        self.shown = []
        self.lab.notice = lambda title, text: self.shown.append((title, text))

    def run_batch(self, name, finished=None):
        scene = self.scenes.create_scene(self.scene_payload(name))
        self.runner = SceneBatchRunner(self.scenes, self.base)
        told = threading.Event()

        def ended(job, seconds):
            try:
                (finished or self.lab.batch_finished)(job, seconds)
            finally:
                told.set()

        self.runner.finished = ended
        job = self.scenes.create_job(scene["scene_id"])
        self.runner.start()
        # The batch is marked as ended a moment before the runner says so, and a runner that is closed in between says nothing.
        self.assertTrue(told.wait(15), "the batch did not say that it ended")
        self.runner.close(timeout=5)
        return self.scenes.get_job(job["id"])

    def test_a_long_batch_says_it_has_ended_and_a_short_one_does_not(self):
        self.run_batch("Harbor at dawn")
        self.assertEqual(self.shown, [], "it took less than a minute")
        with mock.patch.object(serve, "NOTICE_AFTER_SECONDS", 0):
            self.run_batch("Harbor at dusk")
        self.assertEqual(self.shown, [("Batch finished: Harbor at dusk", "2 lines are ready to hear.")])

    def test_failed_lines_are_counted_and_the_choice_and_language_are_the_pages(self):
        job = {"scene_snapshot": {"name": "Pier {total}"}, "failed": 1, "completed": 39, "total": 40}
        self.lab.batch_finished(job, 90)
        self.lab.preferences.save({"language": "es"})
        self.lab.batch_finished({**job, "failed": 0, "completed": 1}, 90)
        self.lab.preferences.save({"notify": False})
        self.lab.batch_finished(job, 90)
        self.assertEqual(
            self.shown,
            [
                (
                    "Batch ended with problems: Pier {total}",
                    "1 of 40 lines failed. Open Scenes & batch to see why and try it again.",
                ),
                ("Lote terminado: Pier {total}", "1 línea está lista para escuchar."),
            ],
        )

    def test_a_failed_automatic_backup_is_said_once(self):
        self.lab.backup_failed("The backup folder E:\\Backups cannot be reached.", True)
        self.lab.backup_failed("The backup folder E:\\Backups cannot be reached.", False)
        self.assertEqual([title for title, _text in self.shown], ["The automatic backup failed"])
        self.assertIn("E:\\Backups", self.shown[0][1])

    def test_a_notice_that_fails_does_not_stop_the_batch(self):
        def broken(job, seconds):
            raise RuntimeError("no taskbar")

        self.assertEqual(self.run_batch("Night ferry", broken)["status"], "completed")

    def test_a_long_name_with_emoji_fits_the_field_windows_has_for_it(self):
        self.assertEqual(windows_notice._fit("Batch finished: Harbor", 64), "Batch finished: Harbor")
        for name in ("x" * 200, "\U0001f3ad" * 100, "x" + "\U0001f3ad" * 100):
            cut = windows_notice._fit(name, 64)
            self.assertTrue(name.startswith(cut))
            self.assertIn(len(cut.encode("utf-16-le")) // 2, (62, 63), "as much as fits, and no half emoji")

    def test_showing_one_never_raises_or_waits(self):
        with mock.patch.object(windows_notice, "_show", side_effect=OSError("no taskbar")) as show:
            windows_notice.show("Title", "Text")
            deadline = time.monotonic() + 5
            while windows_notice.AVAILABLE and not show.called and time.monotonic() < deadline:
                time.sleep(0.01)
        self.assertEqual(show.called, windows_notice.AVAILABLE)

    @unittest.skipUnless(BROWSER and windows_notice.AVAILABLE, "needs Windows and headless Microsoft Edge or Google Chrome")
    def test_the_box_under_a_batch_keeps_the_choice(self):
        page = DevToolsPage(BROWSER)
        try:
            page.open(self.base + "/#scenes")
            self.assertTrue(page.evaluate("$('batchNotify').checked && !$('batchNotifyWrap').hidden"))
            page.set_checked("#batchNotify", False)
            page.wait_until("fetch('/api/preferences').then((answer) => answer.json()).then((saved) => saved.notify === false)")
            page.open(self.base + "/?again#scenes")
            page.wait_until("document.readyState === 'complete' && $('batchNotify').checked === false")
            self.assertEqual(page.problems, [])
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
