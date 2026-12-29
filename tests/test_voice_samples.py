"""The recorded samples of the ready-made voices: what web/voices holds, what the page is told of it, and what the tool that
makes them does with a clip. Nothing here speaks: the tool's own run needs Kokoro and FFmpeg."""

import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import api_service  # noqa: E402
from voice_lab import sample_project, voice_samples  # noqa: E402
from voice_lab.kokoro_support import KOKORO_LANGUAGES, voice_language  # noqa: E402
from tools import make_voice_samples as tool  # noqa: E402

RATE = 24000


def manifest_of(folder, **more):
    """A small folder of samples: two voices and the scene."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "af_heart.mp3").write_bytes(b"ID3 heart")
    (folder / "scene.mp3").write_bytes(b"ID3 scene")
    entry = {"sha256": "0" * 64, "bytes": 9, "seconds": 3.0}
    manifest = {
        "schema": voice_samples.SCHEMA,
        "model": {"engine": "kokoro", "name": "Kokoro 82M"},
        "label": "AI-generated speech: a synthetic voice",
        "picks": ["af_heart", "af_gone"],
        "lines": {"American English": "Hey."},
        "voices": [
            {"voice": "af_heart", "file": "af_heart.mp3", "text": "Hello.", **entry},
            {"voice": "af_gone", "file": "af_gone.mp3", "text": "Hello.", **entry},
        ],
        "scene": {"file": "scene.mp3", "name": "The parcel", "lines": [], **entry},
        **more,
    }
    (folder / voice_samples.MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")
    return manifest


class ShippedSamplesTests(unittest.TestCase):
    """The files in web/voices themselves."""

    def setUp(self):
        self.manifest = voice_samples.read_manifest()

    def test_the_manifest_names_every_file_and_nothing_else(self):
        for item in voice_samples.files(self.manifest):
            with self.subTest(file=item["file"]):
                data = (voice_samples.FOLDER / item["file"]).read_bytes()
                self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (item["bytes"], item["sha256"]))
                self.assertIn(b"AI-generated speech", data[:2048], "the label is inside the file")
        named = {item["file"] for item in voice_samples.files(self.manifest)} | {voice_samples.MANIFEST_NAME}
        self.assertEqual({path.name for path in voice_samples.FOLDER.iterdir()}, named)

    def test_every_supported_voice_has_one_and_the_page_can_order_and_draw_them(self):
        pinned = tool.load_manifest(ROOT / tool.MANIFEST)
        supported = {Path(item["path"]).stem for item in tool.choose_voices(pinned, ["supported"])}
        voices = {item["voice"]: item for item in self.manifest["voices"]}
        self.assertEqual(set(voices), supported)
        self.assertEqual(list(voices), tool.order(supported))
        self.assertEqual(self.manifest["model"]["engine"], sample_project.engine()[0])
        self.assertEqual(self.manifest["picks"], tool.PICKS)
        self.assertLessEqual(set(tool.PICKS), set(voices))
        for name, item in voices.items():
            with self.subTest(voice=name):
                self.assertEqual(item["language"], voice_language(name))
                self.assertIn(item["language"], self.manifest["lines"])
                self.assertEqual(item["gender"], {"f": "female", "m": "male"}[name[1]])
                self.assertEqual(len(item["bars"]), tool.BARS)
                self.assertEqual((max(item["bars"]), min(item["bars"]) > 0), (1.0, True))
                self.assertNotIn("](/", item["text"], "the words as they are read, not as they are pronounced")
        self.assertLess(sum(item["bytes"] for item in voice_samples.files(self.manifest)), 2_500_000, "a small download")

    def test_the_scene_is_the_sample_scene_and_its_lines_follow_each_other(self):
        scene = self.manifest["scene"]
        script = [row.split(": ", 1) for row in sample_project.SCRIPT.strip().splitlines()]
        self.assertEqual([(line["speaker"].upper(), line["text"]) for line in scene["lines"]], [tuple(row) for row in script])
        ends = 0
        for line in scene["lines"]:
            self.assertLessEqual(ends, line["start"])
            self.assertLess(line["start"], line["end"])
            ends = line["end"]
        self.assertLessEqual(ends, scene["seconds"] + 0.5)


class PublicSamplesTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / "voices"

    def test_only_samples_whose_file_is_here_are_offered_each_with_its_address(self):
        manifest_of(self.folder)
        shown = voice_samples.public(self.folder)
        self.assertEqual((shown["engine"], shown["engine_name"]), ("kokoro", "Kokoro 82M"))
        self.assertEqual([voice["voice"] for voice in shown["voices"]], ["af_heart"])
        self.assertEqual(shown["picks"], ["af_heart"])
        self.assertEqual(shown["voices"][0]["audio_url"], "/voices/af_heart.mp3")
        self.assertEqual(shown["scene"]["audio_url"], "/voices/scene.mp3")
        self.assertFalse({"file", "sha256", "bytes"} & set(shown["voices"][0]))

    def test_a_lab_without_them_or_with_ones_it_cannot_read_has_none(self):
        self.assertEqual(voice_samples.public(self.folder), voice_samples.NOTHING)
        manifest_of(self.folder, schema=voice_samples.SCHEMA + 1)
        self.assertEqual(voice_samples.public(self.folder), voice_samples.NOTHING)
        (self.folder / voice_samples.MANIFEST_NAME).write_text("{", encoding="utf-8")
        self.assertEqual(voice_samples.public(self.folder), voice_samples.NOTHING)
        self.assertIsNone(voice_samples.path_of("af_heart.mp3", self.folder))
        manifest_of(self.folder, scene=None)
        (self.folder / "scene.mp3").unlink()
        self.assertIsNone(voice_samples.public(self.folder)["scene"])

    def test_only_a_file_the_manifest_names_is_served(self):
        manifest_of(self.folder)
        (self.folder / "other.mp3").write_bytes(b"ID3 someone's recording")
        self.assertEqual(voice_samples.path_of("af_heart.mp3", self.folder), self.folder / "af_heart.mp3")
        for name in ("other.mp3", "af_gone.mp3", "samples.json", "../voices/af_heart.mp3"):
            with self.subTest(name=name):
                self.assertIsNone(voice_samples.path_of(name, self.folder))


class SampleRouteTests(unittest.TestCase):
    def test_the_page_reads_the_list_and_plays_a_part_of_a_sample(self):
        service = api_service.Service(self)
        listed = service.get_json("/api/voice-samples")
        self.assertEqual(len(listed["voices"]), 41)
        first = listed["voices"][0]
        whole = (voice_samples.FOLDER / f"{first['voice']}.mp3").read_bytes()
        status, headers, raw = service.request("GET", first["audio_url"])
        self.assertEqual((status, headers["Content-Type"], raw), (200, "audio/mpeg", whole))
        status, headers, raw = service.request("GET", listed["scene"]["audio_url"], headers={"Range": "bytes=0-99"})
        self.assertEqual((status, len(raw)), (206, 100), "a player can jump in it")
        for path in ("/voices/af_nobody.mp3", "/voices/samples.json", "/voices/..%2fserve.html"):
            with self.subTest(path=path):
                self.assertEqual(service.request("GET", path)[0], 404)


class ToolTests(unittest.TestCase):
    def test_every_voice_has_words_in_its_language_and_a_line_to_try(self):
        self.assertEqual(set(tool.LINES), {voice_language(f"{letter}f_x") for letter in tool.LANGUAGE_ORDER})
        self.assertLessEqual(set(tool.LANGUAGE_ORDER), set(KOKORO_LANGUAGES))
        self.assertEqual(tool.words("af_kore"), "Hello, I'm Kore. Write a line for me, and I'll read it out loud.")
        self.assertIn("(/kˈɔɹi/)", tool.words("af_kore", spoken=True))
        self.assertTrue(tool.words("hf_beta").endswith("सुनाऊँगी।"))
        self.assertTrue(tool.words("hm_psi").endswith("सुनाऊँगा।"))
        self.assertTrue(tool.words("pm_alex").startswith("Olá, eu sou o Alex."))
        self.assertTrue(tool.words("am_liam").startswith("Hi, I'm Liam."))

    def test_the_best_voices_come_first_and_the_languages_in_order(self):
        self.assertEqual(
            tool.order(["pf_dora", "am_adam", "bf_emma", "af_alloy", "af_heart", "am_echo"]),
            ["af_heart", "af_alloy", "am_adam", "am_echo", "bf_emma", "pf_dora"],
        )

    def test_a_clip_is_cut_to_its_speech_with_a_little_room(self):
        quiet, tone = np.zeros(RATE), 0.5 * np.sin(np.arange(RATE) * 0.1)
        breath = 0.004 * np.sin(np.arange(RATE // 10) * 0.9)  # the soft start of an "H"
        cut = tool.speech_only(np.concatenate([quiet, breath, tone, quiet]).astype(np.float32), RATE)
        self.assertAlmostEqual(len(cut) / RATE, tool.ROOM_BEFORE + 0.1 + 1 + tool.ROOM_AFTER, delta=0.005)
        with self.assertRaisesRegex(RuntimeError, "silence"):
            tool.speech_only(np.zeros(RATE), RATE)

    def test_a_waveform_is_drawn_from_34_heights(self):
        heights = tool.bars(np.concatenate([np.zeros(RATE), 0.5 * np.sin(np.arange(RATE) * 0.1)]))
        self.assertEqual(len(heights), tool.BARS)
        self.assertEqual((heights[0], max(heights)), (0.07, 1.0))

    def test_a_line_starts_where_the_scene_reaches_it(self):
        lines = [
            {"line_id": "a", "pause_before_ms": 0, "pause_after_ms": 250},
            {"line_id": "b", "pause_before_ms": 500, "pause_after_ms": 250},
        ]
        self.assertEqual(tool.line_times({"lines": lines}, {"a": 2.0, "b": 1.5}), [(0.0, 2.0), (2.75, 4.25)])

    def test_a_missing_model_or_ffmpeg_stops_before_anything_starts(self):
        def run():
            error = io.StringIO()
            with contextlib.redirect_stderr(error), mock.patch.object(tool, "Service") as service:
                status = tool.main(["--out", str(ROOT / "out" / "never-written")])
            service.assert_not_called()
            return status, error.getvalue()

        with mock.patch.object(tool, "discover_kokoro_voices", return_value=["af_heart"]):
            status, error = run()
        self.assertEqual(status, 2)
        self.assertIn("af_alloy", error)
        self.assertNotIn("af_heart", error)
        everything = tool.choose_voices(tool.load_manifest(ROOT / tool.MANIFEST), ["supported"])
        with (
            mock.patch.object(tool, "discover_kokoro_voices", return_value=[Path(item["path"]).stem for item in everything]),
            mock.patch.object(tool.ffmpeg_tools, "find_ffmpeg", return_value=None),
        ):
            status, error = run()
        self.assertEqual(status, 2)
        self.assertIn("FFmpeg was not found", error)
        self.assertFalse((ROOT / "out" / "never-written").exists())


if __name__ == "__main__":
    unittest.main()
