"""The start page in a hidden browser: hearing a voice before any model is there, setting the model up from the page, a line
spoken and kept, a voice given to a character, and the page in small windows, by keyboard and in Spanish. The models are
stand-ins (test_browser_flow.FlowServer); tests/home_page.test.cjs checks what the page chooses."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_browser_flow import BROWSER, DevToolsPage, FlowServer, wav_bytes  # noqa: E402
from voice_lab import kokoro_support, sample_project, serve  # noqa: E402
from voice_lab.engine_install import EngineInstaller  # noqa: E402

MODEL = sample_project.engine()[0]
DRAWN = "document.querySelectorAll('#homeVoices .voice-tile').length >= 12"
READY = f"{DRAWN} && !$('homeSpeak').hidden && !$('homeSpeak').disabled"
PLAYING = "[samplePlayer.key, document.querySelectorAll('.voice-tile.playing').length]"
JOB = {"engine": MODEL, "name": "Kokoro 82M", "nvidia": False, "seconds": 65, "exit_code": None, "lines": [], "log": "x"}


def status_of(installed=False):
    """GET /api/engines/status with the first model installed or not, as a computer without an NVIDIA card has it."""
    row = {
        "id": MODEL,
        "name": "Kokoro 82M",
        "state": "not_checked" if installed else "not_installed",
        "installation": {"installed": installed, "missing": [], "installer": "tools\\setup-kokoro.bat"},
        "install_variants": {"cpu": {"download_bytes": 623_000_000}},
    }
    return {"device": "cpu", "busy": False, "speed": [], "engines": [row]}


@unittest.skipUnless(BROWSER, "needs headless Microsoft Edge or Google Chrome")
class HomePageTests(unittest.TestCase):
    def start(self, installed=False):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="voice-lab-home-", ignore_cleanup_errors=True)))
        self.on_disk = []  # Kokoro's voices, whatever this computer has
        for module in (kokoro_support, serve):
            self.enterContext(mock.patch.object(module, "discover_kokoro_voices", lambda: list(self.on_disk)))
        self.server = FlowServer(self.root)
        self.addCleanup(self.server.close)
        self.install(installed)
        self.page = DevToolsPage(BROWSER)
        self.addCleanup(self.page.close)

    def install(self, installed, job=None):
        """What the service says of the first model from now on: whether it is there, and the install that runs or ran."""
        self.server.engines.engine_status = lambda: status_of(installed)
        self.server.engines.install_probe = lambda entry: {"installed": installed and entry["id"] == MODEL}
        self.on_disk[:] = ["af_heart", "bf_emma", "bm_george"] if installed else []
        self.job = job

    def press(self, selector):
        """A click with the mouse, which a browser wants before a page may play sound."""
        at = self.page.evaluate(
            f"(() => {{ const box = document.querySelector({json.dumps(selector)}); box.scrollIntoView({{block: 'center'}});"
            " const at = box.getBoundingClientRect(); return {x: at.x + at.width / 2, y: at.y + at.height / 2}; })()"
        )
        for kind in ("mousePressed", "mouseReleased"):
            self.page.call("Input.dispatchMouseEvent", {"type": kind, "button": "left", "clickCount": 1, **at})

    def text(self, name):
        return self.page.evaluate(f"$({json.dumps(name)}).innerText")

    def window(self, width, height=900):
        self.page.call(
            "Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": False}
        )

    def test_a_new_lab_can_be_heard_before_anything_is_installed_and_then_set_up_from_the_same_page(self):
        self.start()
        page = self.page
        page.open(self.server.base + "/#home")
        page.wait_until(f"{DRAWN} && !$('firstRun').hidden")
        self.assertEqual(page.evaluate("[scrollY, document.title]"), [0, "Fel's Voice Lab · Home"])
        self.assertTrue(page.evaluate("$('homeSpeak').hidden && $('homeContinue').hidden && $('homeSampleOpen').hidden"))
        self.assertEqual(self.text("firstRunButton"), "Set up Kokoro to speak it · 0.6 GB")
        self.assertIn("before you install anything", self.text("homeLead"))
        self.assertIn("not recordings of people", self.text("homeVoicesFoot"))

        self.press('[data-voice="bf_emma"]')
        page.wait_until("samplePlayer.audio.currentTime > 0")
        self.assertEqual(page.evaluate(PLAYING), ["voice bf_emma", 1])
        self.assertEqual(self.text("homeChosenName"), "Emma")
        self.press("#homeScenePlay")
        page.wait_until("document.querySelector('#homeSceneLines .now') !== null")
        self.assertEqual(page.evaluate(PLAYING), ["scene", 0])
        self.assertEqual(self.text("homeScenePlay").strip(), "Stop")
        page.show("models")
        self.assertEqual(page.evaluate("[samplePlayer.key, samplePlayer.audio.paused]"), [None, True])

        # The install window opens over the page; when the install is done, the page is ready to speak and stays.
        self.enterContext(mock.patch.object(EngineInstaller, "snapshot", lambda *_, **__: self.job))
        page.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        page.show("home")
        self.press("#firstRunButton")
        page.wait_until("$('installDialog').open")
        self.install(False, {**JOB, "state": "running"})
        page.evaluate("refreshEngineStatus()")
        page.wait_until("$('firstRunTitle').textContent.startsWith('Installing')")
        self.install(True, {**JOB, "state": "finished", "exit_code": 0})
        page.wait_until(READY)
        ready = "[location.hash, $('installDialog').open, document.activeElement.id]"
        self.assertEqual(page.evaluate(ready), ["#home", False, "homeSpeak"])
        self.assertEqual(self.text("homeSpeak").strip(), "Speak it as Emma")
        self.assertIn("Press the button and hear your line", self.text("firstRunText"))
        self.press("#homeSpeak")
        page.wait_until("!$('homePlayer').hidden")
        self.assertTrue(page.evaluate("$('firstRun').hidden"))
        self.assertEqual(page.problems, [])

    def test_a_line_can_be_written_while_the_model_installs(self):
        """An install takes minutes, in which a newcomer writes a line. The page looks at the install every second and a half,
        and put its own line back into a box just emptied. When the install was done the keyboard left the box for the button,
        where the next space would have spoken half a line."""
        self.start()
        page = self.page
        page.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        self.enterContext(mock.patch.object(EngineInstaller, "snapshot", lambda *_, **__: self.job))
        page.open(self.server.base + "/")
        page.wait_until(f"{DRAWN} && !$('firstRun').hidden")
        self.press("#firstRunButton")
        page.wait_until("$('installDialog').open")
        self.install(False, {**JOB, "state": "running"})
        page.evaluate("refreshEngineStatus()")
        page.wait_until("$('firstRunTitle').textContent.startsWith('Installing')")
        page.click("#installClose")
        page.wait_until("!$('installDialog').open")
        suggested = page.evaluate("$('homeLine').value")
        page.set_value("#homeLine", "")
        look = "refreshEngineStatus().then(() => $('homeLine').value)"
        self.assertEqual(page.evaluate(look), "", "the box stays empty for one's own words")
        self.press('[data-voice="bf_emma"]')
        self.assertEqual(page.evaluate(look), suggested, "another voice brings the line to try along")
        page.set_value("#homeLine", "The tide")
        page.evaluate("$('homeLine').focus()")
        self.install(True, {**JOB, "state": "finished", "exit_code": 0})
        page.wait_until(f"{READY} && firstRun.ready !== null")
        self.assertEqual(page.evaluate("[document.activeElement.id, $('homeLine').value]"), ["homeLine", "The tide"])
        self.assertEqual(page.problems, [])

    def test_a_line_is_spoken_kept_with_the_recent_clips_and_its_voice_given_to_a_character(self):
        self.start(installed=True)
        page = self.page
        page.open(self.server.base + "/")
        page.wait_until(READY)
        page.set_value("#homeLine", "")
        self.press("#homeSpeak")
        self.assertEqual(self.text("homeSpeakStatus"), "Write a line first.")
        self.assertEqual(self.server.engines.requests, [])
        page.set_value("#homeLine", "The tide is turning.")
        self.press('[data-voice="bm_george"]')
        self.assertEqual(page.evaluate("$('homeLine').value"), "The tide is turning.", "one's own words stay")
        self.press("#homeSpeak")
        page.wait_until("!$('homePlayer').hidden && !homePage.request")
        asked = self.server.engines.requests[-1]
        self.assertEqual(
            {key: asked[key] for key in ("engine", "voice", "language", "text")},
            {"engine": MODEL, "voice": "bm_george", "language": "British English", "text": "The tide is turning."},
        )
        self.assertEqual(self.text("homeSpeakStatus"), "0.50 s of speech, made in 0.50 s.")
        self.assertEqual(page.evaluate("$('homeSave').download"), "George.wav")
        clips = "fetch('/api/recent-clips').then((r) => r.json()).then((j) => j.clips.map((c) => c.request.voice))"
        page.wait_until(f"{clips}.then((voices) => voices.length === 1)")
        self.assertEqual(page.evaluate(clips), ["bm_george"])
        page.screenshot("home-spoken", "#home")

        self.press("#homeGiveOpen")
        self.assertEqual(page.evaluate("document.activeElement.id"), "homeCharacter")
        page.set_value("#homeCharacter", "Tobin")
        self.press("#homeGiveSave")
        page.wait_until("document.querySelector('#homeVoices .voice-tile .name').textContent === 'Tobin'")
        self.assertIn("Tobin is in the Cast library now", self.text("homeSpeakStatus"))
        character = self.server.cast.list_cast()[0]
        voice = character["identities"][0]
        self.assertEqual((character["name"], voice["label"], voice["status"]), ("Tobin", "George", "approved"))
        self.assertEqual(voice["engine_options"]["voice"], "bm_george")

        # The new voice speaks by its name, and takes its line along to Perform lines.
        own = f'[data-voice="{voice["id"]}"]'
        self.press(own)
        self.assertEqual(
            page.evaluate(PLAYING), [f"voice {voice['id']}", 1], "its preset voice's recording, until it has a take"
        )
        page.wait_until("!$('homeSpeak').disabled && !$('homePerformWith').hidden")
        self.press("#homeSpeak")
        page.wait_until("!$('homePlayer').hidden && !homePage.request")
        self.assertEqual(self.server.engines.requests[-1]["voice"], "bm_george")
        self.assertEqual(self.server.cast.list_takes(), [], "a line tried on the start page is no take")
        self.press("#homePerformWith")
        page.wait_until("!$('perform').hidden && $('performText').value === 'The tide is turning.'")
        self.assertEqual(page.evaluate("$('performIdentity').value"), voice["id"])
        self.assertEqual(page.problems, [])

    def test_the_clip_on_the_page_is_always_the_chosen_voices(self):
        """Nobody had pressed a voice, and the page had chosen Heart. After a line in that voice, another filter chose another
        one over Heart's clip, so a character made from the clip got a voice nobody had heard."""
        self.start(installed=True)
        page = self.page
        page.open(self.server.base + "/")
        page.wait_until(READY)
        self.press('[data-filter="Spanish"]')
        page.wait_until("$('homeChosenName').textContent === 'Dora'")
        self.assertIn("setup-kokoro.bat --voices ef_dora", self.text("homeWhyNot"), "this Kokoro was installed without Dora")
        self.assertTrue(page.evaluate("$('homeSpeak').disabled && $('firstRun').hidden"))
        self.press('[data-filter="picks"]')
        page.wait_until(READY)
        self.press("#homeSpeak")
        page.wait_until("!$('homePlayer').hidden && !homePage.request")
        self.press('[data-filter="Spanish"]')
        page.wait_until("$('homeVoices').children.length === 3")
        shown = "[$('homeChosenName').textContent, $('homeSave').download, $('homePlayer').hidden]"
        self.assertEqual(page.evaluate(shown), ["Heart", "Heart.wav", False])
        self.press("#homeGiveOpen")
        page.set_value("#homeCharacter", "Vera")
        self.press("#homeGiveSave")
        page.wait_until("$('homeSpeakStatus').textContent.startsWith('Vera is in the Cast library now')")
        vera = self.server.cast.list_cast()[0]
        self.assertEqual(vera["identities"][0]["engine_options"]["voice"], "af_heart")

        # A voice that leaves the library takes its clip from the page.
        own = f'[data-voice="{vera["identities"][0]["id"]}"]'
        self.press('[data-filter="picks"]')
        page.wait_until(f"document.querySelector({json.dumps(own)}) !== null")
        self.press(own)
        page.wait_until(READY)
        self.press("#homeSpeak")
        page.wait_until("!$('homePlayer').hidden && !homePage.request")
        self.assertEqual(page.evaluate(shown), ["Vera", "Vera.wav", False])
        self.server.cast.retire("character", vera["id"])
        page.evaluate("VoiceLabLibrary.refresh()")
        page.wait_until("$('homeChosenName').textContent === 'Heart'")
        self.assertTrue(page.evaluate("$('homePlayer').hidden && $('homeClipTools').hidden"))
        self.assertEqual(page.problems, [])

    def test_voices_of_ones_own_open_the_page_and_play_their_recording(self):
        self.start(installed=True)
        for name in ("Ada · Innkeeper", "Ben", "Cleo", "Dag"):
            character = self.server.cast.create_character(name, "")
            voice = self.server.cast.create_identity(character["id"], "voxcpm2", "Calm")
            recording = self.server.cast.add_reference(
                voice["id"], "clip.wav", wav_bytes(6.0), transcript="The gate is open.", origin="My own", allowed_use="Any"
            )
            self.server.cast.update_identity(voice["id"], {"status": "approved", "reference_version_id": recording["id"]})
        preset = self.server.cast.create_identity(
            self.server.cast.create_character("Emil", "")["id"], MODEL, "George", {"voice": "bm_george"}
        )
        self.server.cast.update_identity(preset["id"], {"status": "approved"})
        page = self.page
        page.open(self.server.base + "/")
        page.wait_until("document.querySelectorAll('#homeVoices .voice-tile').length === 5")
        self.assertEqual(page.evaluate("document.querySelector('[data-filter=own]').getAttribute('aria-pressed')"), "true")
        self.assertEqual(
            page.evaluate(
                "[...document.querySelector('#homeVoices .voice-tile').querySelectorAll('.name, .kind')].map((e) => e.textContent)"
            ),
            ["Ada", "Innkeeper · VoxCPM2 2B"],
        )
        self.assertEqual(self.text("homeChosenName"), "Emil", "the one whose model is there is chosen first")
        page.wait_until("!$('homeSpeak').disabled")
        page.wait_until("VoiceLabLibrary.voices().length === 5 && Object.keys(homePage.bars).length === 4")
        self.press("#homeVoices .voice-tile")
        page.wait_until("samplePlayer.audio.currentTime > 0")
        self.assertTrue(self.text("homeWhyNot").startswith("VoxCPM2 2B is not installed"))
        self.assertTrue(page.evaluate("$('homeSpeak').disabled && $('firstRun').hidden"))
        self.press('[data-filter="picks"]')
        page.wait_until(DRAWN)
        self.assertEqual(page.evaluate("document.activeElement.dataset.filter"), "picks", "the keyboard stays where it was")
        self.assertTrue(page.evaluate("$('homeShowAll').hidden"))

        # A Lab with many voices shows the first twelve, and the others at the press of a button.
        for number in range(9):
            character = self.server.cast.create_character(f"Extra {number + 1}", "")
            self.server.cast.create_identity(character["id"], MODEL, "George", {"voice": "bm_george"})
        page.evaluate("VoiceLabLibrary.refresh()")
        page.wait_until("document.querySelector('[data-filter=own] small').textContent === '14'")
        self.press('[data-filter="own"]')
        page.wait_until("$('homeShowAll').innerText === 'Show all 14' && !$('homeShowAll').hidden")
        self.assertEqual(page.evaluate("$('homeVoices').children.length"), 12)
        self.press("#homeShowAll")
        self.assertEqual(
            page.evaluate(
                "[$('homeVoices').children.length, document.activeElement.innerText.split('\\n')[0], $('homeShowAll').hidden]"
            ),
            [14, "Extra 8", True],
            "the keyboard goes on with the first voice that was hidden",
        )
        self.assertEqual(page.problems, [])

    def test_the_keyboard_reaches_every_voice_and_the_lists_elsewhere_can_be_heard(self):
        self.start()
        page = self.page
        page.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        self.window(1440)
        page.open(self.server.base + "/")
        page.wait_until(DRAWN)
        page.evaluate("document.querySelector('.voice-tile').focus()")
        page.press("ArrowRight", "ArrowRight", 39)
        self.assertEqual(page.evaluate("document.activeElement.dataset.voice"), "am_michael")
        across = page.evaluate(
            "(() => { const all = [...document.querySelectorAll('.voice-tile')]; return all.filter((e) => e.offsetTop === all[0].offsetTop).length; })()"
        )
        page.press("ArrowDown", "ArrowDown", 40)
        below = page.evaluate("[...document.querySelectorAll('.voice-tile')].indexOf(document.activeElement)")
        self.assertEqual(below, across + 1)
        page.press("Enter", "Enter", 13, text="\r")
        self.assertEqual(page.evaluate("samplePlayer.key"), "voice " + page.evaluate("document.activeElement.dataset.voice"))

        # Model studio lists the same voices to hear, although none can speak yet.
        page.show("studio")
        page.wait_until("!$('voiceWrap').hidden && $('voice').options.length === 41")
        page.set_value("#voice", "bf_emma")
        self.assertEqual(self.text("voiceHear").strip(), "Hear Emma")
        self.press("#voiceHear")
        page.wait_until("samplePlayer.audio.currentTime > 0")
        self.assertTrue(page.evaluate("samplePlayer.audio.src").endswith("/voices/bf_emma.mp3"))
        self.press("#voiceHear")
        self.assertIsNone(page.evaluate("samplePlayer.key"))
        self.assertEqual(page.problems, [])

    def test_the_page_fits_small_windows_and_speaks_spanish(self):
        self.start()
        page = self.page
        for width in (1280, 900, 700, 390):
            with self.subTest(width=width):
                self.window(width)
                page.open(self.server.base + "/")
                page.wait_until(f"{DRAWN} && !$('firstRun').hidden")
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
        self.window(1280)
        page.set_value("#languageChoice", "es")
        page.wait_until(
            f"document.documentElement.lang === 'es' && typeof homePage === 'object' && {DRAWN} && !$('firstRun').hidden"
        )
        self.assertEqual(page.evaluate("document.querySelector('.voice-tile').dataset.voice.slice(0, 1)"), "e")
        self.assertTrue(page.evaluate("$('homeLine').value").startswith("Hola"))
        self.assertEqual(page.evaluate("$('homeLine').lang"), "es")
        self.assertNotRegex(self.text("home"), r"\b(home|studio|shell)\.[a-z_]+")
        self.assertEqual(page.problems, [])


if __name__ == "__main__":
    unittest.main()
