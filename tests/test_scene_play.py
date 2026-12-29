"""Play the scene in a hidden browser: one press makes the lines without a take, puts the scene together and plays it; what is
there already is used; Stop stops it; and a line that cannot be made is named. The model is a stand-in that answers at once
(test_browser_flow.FlowServer)."""

import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_browser_flow import BROWSER, DevToolsPage, FlowServer  # noqa: E402
from voice_lab import kokoro_support, sample_project  # noqa: E402

ROWS = "document.querySelectorAll('#sceneLineEditor .scene-line[data-status=\"{}\"]').length"
PLAYING = "!$('sceneMasteredPlayer').paused && $('sceneMasteredPlayer').currentTime > 0"
LABEL = "$('scenePlay').textContent"


@unittest.skipUnless(BROWSER, "needs headless Microsoft Edge or Google Chrome")
class ScenePlayTests(unittest.TestCase):
    def setUp(self):
        voices = ["af_heart", "am_michael"]
        self.enterContext(mock.patch.object(kokoro_support, "discover_kokoro_voices", lambda: voices))
        root = self.enterContext(tempfile.TemporaryDirectory(prefix="voice-lab-play-", ignore_cleanup_errors=True))
        self.server = FlowServer(Path(root))
        self.addCleanup(self.server.close)
        self.server.engines.install_probe = lambda entry: {"installed": entry["id"] == sample_project.engine()[0]}
        self.page = DevToolsPage(BROWSER)
        self.addCleanup(self.page.close)
        self.page.open(self.server.base + "/#scenes")
        self.page.wait_until("!$('sampleOpen').hidden")
        self.page.click("#sampleOpen")
        self.page.wait_until(f"{ROWS.format('not_rendered')} === 9")

    def press_play(self):
        """The button, pressed with the keyboard: a browser wants a real press before a page may play sound."""
        self.page.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        self.page.evaluate("$('scenePlay').focus()")
        self.page.press("Enter", "Enter", 13, text="\r")

    def test_one_press_makes_the_lines_and_plays_the_scene_and_the_next_plays_it_at_once(self):
        page = self.page
        self.assertEqual(page.evaluate(LABEL), "Play the scene")
        self.press_play()
        page.wait_until(f"{LABEL} === 'Stop'")
        page.wait_until(PLAYING)
        self.assertEqual(page.evaluate(ROWS.format("done")), 9)
        self.assertEqual(len(self.server.engines.requests), 9)
        page.wait_until("document.querySelector('.scene-line.now .scene-number')?.textContent === '2'")
        self.press_play()
        page.wait_until(f"$('sceneMasteredPlayer').paused && {LABEL} === 'Play the scene'")
        self.assertIsNone(page.evaluate("document.querySelector('.scene-line.now')"))
        built = page.evaluate("$('sceneMasteredPlayer').src")
        self.press_play()
        page.wait_until(PLAYING)
        self.assertEqual(
            page.evaluate("$('sceneMasteredPlayer').src"), built, "nothing had changed, so nothing was built again"
        )
        self.assertEqual(len(self.server.engines.requests), 9)

        # One changed line: only that one is made again, and its new take is used.
        self.press_play()
        page.evaluate("changeSceneField(2, 'text', 'Sit down, then.')")
        self.press_play()
        page.wait_until(f"$('sceneMasteredPlayer').src !== {built!r} && {PLAYING}")
        self.assertEqual([request["text"] for request in self.server.engines.requests[9:]], ["Sit down, then."])
        self.assertEqual(page.problems, [])

    def test_an_answer_lost_on_the_way_does_not_stop_the_scene(self):
        page = self.page
        page.evaluate(
            "(() => { const send = window.fetch; window.lost = []; window.fetch = (url, init) => {"
            " if (!/scenes\\/jobs\\/[0-9a-f]+$/.test(String(url)) || lost.length === 2) return send(url, init);"
            " lost.push(url); return Promise.reject(new TypeError('Failed to fetch')); }; })()"
        )
        self.press_play()
        page.wait_until(PLAYING)
        self.assertEqual(page.evaluate("lost.length"), 2)
        self.assertEqual(page.evaluate("$('sceneError').textContent"), "")
        self.assertEqual(page.problems, [])

    def test_stop_ends_the_batch_and_a_line_that_fails_is_named(self):
        page = self.page
        speak, held, asked = self.server.engines.speak, threading.Event(), threading.Event()
        self.addCleanup(held.set)

        def slow(request):
            asked.set()
            held.wait(30)
            return speak(request)

        self.server.engines.speak = slow
        self.press_play()
        self.assertTrue(asked.wait(20))
        page.wait_until(f"{LABEL} === 'Stop' && {ROWS.format('rendering')} === 1")
        self.press_play()
        held.set()
        page.wait_until(f"{LABEL} === 'Play the scene' && {ROWS.format('waiting')} + {ROWS.format('rendering')} === 0")
        job = self.server.scenes.list_jobs(page.evaluate("activeSceneId"))[0]
        self.assertEqual(job["status"], "cancelled")
        self.assertTrue(page.evaluate("$('sceneMasteredPlayer').paused && $('sceneError').textContent === ''"))

        def broken(request):
            if "rattles" in request["text"]:
                raise ValueError("The stand-in cannot say this.")
            return speak(request)

        self.server.engines.speak = broken
        self.press_play()
        page.wait_until("$('sceneError').textContent.startsWith('1 line could not be made')")
        self.assertEqual(page.evaluate(ROWS.format("failed")), 1)
        self.assertEqual(page.evaluate(LABEL), "Play the scene")
        self.server.engines.speak = speak
        self.press_play()
        page.wait_until(PLAYING)
        self.assertEqual(page.evaluate("$('sceneError').textContent"), "")
        self.assertEqual(page.problems, [])


if __name__ == "__main__":
    unittest.main()
