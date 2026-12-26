"""ZONOS3-Mini (zonos3_runtime.py and engine_adapters/zonos.py) against a stand-in for its program: what the Lab asks of it, who
may talk to it, how a voice recording is read, and the sound it cuts off after a line's last word."""

import http.client
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voice_lab import engine_adapters, engine_checks, ram_needs  # noqa: E402
from voice_lab import worker_pool  # noqa: E402
from voice_lab import zonos3_runtime as zr  # noqa: E402
from tools import install_zonos3  # noqa: E402

STAND_IN = ROOT / "tests" / "fixtures" / "zonos3_stand_in.py"
ADAPTER = engine_adapters.get("zonos3-mini")
CATALOG = json.loads((ROOT / "catalog" / "engines.json").read_text(encoding="utf-8"))
ENTRY = next(entry for entry in CATALOG["engines"] if entry["id"] == "zonos3-mini")


def tone(path, seconds, rate=24000, channels=1):
    wave = 0.3 * np.sin(np.arange(int(seconds * rate)) * 0.05).astype(np.float32)
    sf.write(path, np.stack([wave] * channels, axis=1) if channels > 1 else wave, rate)
    return Path(path)


class SettingsTests(unittest.TestCase):
    def test_every_setting_is_filled_in_and_its_range_checked(self):
        self.assertEqual(zr.controls(), {**zr.SAMPLING, **dict.fromkeys(zr.SLIDERS, 0.0)})
        self.assertEqual(zr.controls({"seed": 7.0, "pace": -1})["seed"], 7)
        for wrong in ({"pace": 1.01}, {"happy": -0.1}, {"seed": 1.5}, {"seed": True}, {"calm": float("nan")}, {"sad": "1"}):
            with self.subTest(wrong), self.assertRaisesRegex(ValueError, "ZONOS3-Mini"):
                zr.controls(wrong)
        with self.assertRaisesRegex(ValueError, "takes only these settings: seed, temperature, pace"):
            zr.controls({"scared": 1})

    def test_a_slider_at_zero_asks_nothing_and_each_end_asks_its_own(self):
        self.assertEqual(zr.steering(zr.controls()), {})
        self.assertEqual(zr.steering({"pace": 0.5, "projection": -1, "calm": 0.5}),
                         {"delivery.tempo": 1.0, "delivery.whisper": 1.5, "emotions.serene": 3.0})  # fmt: skip
        self.assertEqual(zr.steering({"pace": -1, "projection": 1}), {"delivery.tempo": -1.0, "delivery.loud": 2.0})

    def test_the_catalog_the_adapter_and_the_runtime_name_the_same_settings_and_files(self):
        capabilities = ENTRY["capabilities"]
        self.assertEqual([item["id"] for item in capabilities["acting_controls"]], list(zr.SLIDERS))
        self.assertEqual(capabilities["sampling_controls"]["controls"], list(zr.SAMPLING))
        self.assertEqual(capabilities["native_sample_rate"]["hz"], zr.SAMPLE_RATE)
        self.assertEqual((ENTRY["checkpoint"], ENTRY["local_revision"]), (zr.REPO, zr.REVISION))
        self.assertEqual(ENTRY["backend"]["package_version"], zr.RUNTIME_VERSION)
        self.assertEqual(ENTRY["backend"]["source_commit"], zr.SOURCE_COMMIT)
        self.assertEqual(set(ADAPTER.control_ui), set(ADAPTER.performance_defaults))
        self.assertLessEqual(ADAPTER.languages, set(zr.LANGUAGE_CODES))
        self.assertEqual(ram_needs.MIN_FREE_RAM_GB["zonos3-mini"], 4)
        pinned = install_zonos3.manifest(ROOT)
        self.assertEqual((pinned["repo"], pinned["revision"]), (zr.REPO, zr.REVISION))
        self.assertEqual({Path(item["path"]).name: item["size"] for item in pinned["files"]}, zr.MODEL_FILES)

    def test_a_speak_request_is_refused_before_the_model_is_loaded(self):
        pool = mock.Mock()
        pool._resolve_reference_path.return_value = Path("voice.wav")
        good = {"engine": "zonos3-mini", "text": "Hi.", "reference_path": "reference/voice.wav", "happy": 0.5}
        self.assertEqual(ADAPTER.check_speak(good, pool)["settings"]["happy"], 0.5)
        self.assertNotIn("reference_path", ADAPTER.check_speak({"engine": "zonos3-mini", "text": "Hi.", "clone": False}, pool))
        for change, words in (
            ({"reference_path": ""}, "give reference_path, or set clone to false"),
            ({"direction": "sadly"}, r"Unsupported ZONOS3-Mini parameter\(s\): direction"),
            ({"language": "Klingon"}, "no language called 'Klingon'"),
            ({"clone": "yes"}, "clone must be true or false"),
            ({"happy": 2}, "happy must be a number from 0.0 to 1.0"),
        ):
            with self.subTest(change), self.assertRaisesRegex(ValueError, words):
                ADAPTER.check_speak({**good, **change}, pool)
        pool.speak.assert_not_called()


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_a_recording_becomes_the_wav_the_program_reads_itself(self):
        import io

        ready = zr.ready_recording(tone(self.folder / "a.wav", 2, rate=24000, channels=2))
        info = sf.info(io.BytesIO(ready))
        self.assertEqual((info.samplerate, info.channels, info.subtype, info.frames), (44100, 1, "PCM_16", 88200))

    def test_only_the_first_30_seconds_are_read_and_the_length_has_limits(self):
        import io

        self.assertEqual(sf.info(io.BytesIO(zr.ready_recording(tone(self.folder / "long.wav", 45)))).duration, zr.READ_SECONDS)
        for seconds in (0.5, 61):
            with self.subTest(seconds), self.assertRaisesRegex(ValueError, "must last 1 to 60 seconds"):
                zr.ready_recording(tone(self.folder / "b.wav", seconds))


class StrayEndTests(unittest.TestCase):
    rate = 44100

    def sound(self, *parts):
        """Tone and silence in turn, beginning with tone, in seconds."""
        return np.concatenate([
            (0.3 * np.sin(np.arange(int(seconds * self.rate)) * 0.05) if index % 2 == 0 else np.zeros(int(seconds * self.rate)))
            for index, seconds in enumerate(parts)
        ]).astype(np.float32)  # fmt: skip

    def test_a_sound_after_a_pause_after_the_text_was_read_is_cut_off(self):
        whole = self.sound(2.0, 0.5, 0.4, 0.05)
        kept = zr.without_stray_end(whole, self.rate, 1.8)
        self.assertAlmostEqual(len(kept) / self.rate, 2.12, delta=0.03)
        self.assertEqual(float(np.abs(kept[-1])), 0.0)
        np.testing.assert_array_equal(kept[: 2 * self.rate], whole[: 2 * self.rate])
        self.assertEqual(len(whole), int(2.0 * self.rate) + int(0.5 * self.rate) + int(0.4 * self.rate) + int(0.05 * self.rate))

    def test_a_last_word_that_comes_after_a_pause_is_kept(self):
        # "And the winner is... Anna.": the reading reached the last word while it was being said.
        whole = self.sound(1.0, 0.6, 0.5, 0.3)
        self.assertIs(zr.without_stray_end(whole, self.rate, 1.75), whole)

    def test_a_short_stop_inside_the_last_word_and_a_quiet_end_are_left(self):
        whole = self.sound(1.0, 0.12, 0.4, 0.8)
        self.assertIs(zr.without_stray_end(whole, self.rate, 0.9), whole)

    def test_without_the_moment_nothing_is_cut(self):
        whole = self.sound(1.0, 0.5, 0.4)
        self.assertIs(zr.without_stray_end(whole, self.rate, None), whole)
        self.assertIs(zr.without_stray_end(whole, self.rate, -1.0), whole)


class RuntimeTests(unittest.TestCase):
    """The runtime with the stand-in started in the program's place."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        models = self.root / "out/zonos3/models/gguf"
        models.mkdir(parents=True)
        sizes = {name: index + 1 for index, name in enumerate(zr.MODEL_FILES)}
        for name, size in sizes.items():
            (models / name).write_bytes(b"x" * size)
        self.enterContext(mock.patch.object(zr, "MODEL_FILES", sizes))
        (self.root / "catalog").mkdir()
        shutil.copy(ROOT / install_zonos3.MANIFEST, self.root / install_zonos3.MANIFEST)
        self.program = self.root / "out/zonos3/runtime/zonos3-server.exe"
        self.program.parent.mkdir()
        self.program.write_bytes(b"stand-in")
        install_zonos3.write_receipt(self.root, self.program)
        self.requests = self.root / "requests.jsonl"
        self.real_command = zr.Zonos3Runtime.command
        self.enterContext(
            mock.patch.object(zr.Zonos3Runtime, "command", lambda _: [sys.executable, str(STAND_IN), str(self.requests)])
        )
        self.voice = tone(self.root / "voice.wav", 3)

    def runtime(self):
        runtime = zr.Zonos3Runtime(root=self.root)
        self.addCleanup(runtime.close)
        return runtime

    def asked(self):
        return [json.loads(line) for line in self.requests.read_text(encoding="utf-8").splitlines()]

    def test_a_line_is_asked_for_with_the_voice_the_sliders_and_the_guard(self):
        runtime = self.runtime()
        audio, rate, info = runtime.speak("Hello.", reference=self.voice, language="French", settings={"seed": 5, "happy": 0.5})
        self.assertEqual((rate, audio.dtype, info["device"]), (44100, np.dtype("float32"), "cpu"))
        self.assertNotIn("stray_end_cut_s", info)
        self.assertEqual([item["path"] for item in self.asked()], ["/v2/speakers", "/v2/speakers/s1/embedding", "/v2/generate"])
        body = self.asked()[-1]["body"]
        voice = body.pop("speaker_embedding_base64")
        self.assertEqual(
            body,
            {"text": "Hello.", "language": "fr_fr", "stream": False, "format": "wav", "seed": 5, "temperature": 0.75,
             "laci": True, "speaker_mode": "embedding", "controls": {"emotions.happy": 2.0}},
        )  # fmt: skip
        self.assertTrue(voice.startswith("k05VTVBZ"))  # a .npy file
        self.assertIn("voice_s", info)  # reading the recording, which is not part of total_s
        again = runtime.speak("Again.", reference=self.voice)[2]  # the voice is kept: the recording is not sent again
        self.assertNotIn("voice_s", again)
        self.assertEqual([item["path"] for item in self.asked()][3:], ["/v2/generate"])
        runtime.speak("A voice of its own.")
        self.assertNotIn("speaker_mode", self.asked()[-1]["body"])

    def test_a_sound_after_the_last_word_is_cut_and_the_take_says_how_much(self):
        audio, rate, info = self.runtime().speak("STRAY")
        self.assertAlmostEqual(len(audio) / rate, 0.92, delta=0.03)
        self.assertAlmostEqual(info["stray_end_cut_s"], 0.63, delta=0.03)

    def test_nobody_without_the_key_is_answered(self):
        runtime = self.runtime()
        runtime.load()
        for headers in ({}, {"Authorization": "Bearer guess"}):
            connection = http.client.HTTPConnection("127.0.0.1", runtime.port, timeout=10)
            self.addCleanup(connection.close)
            connection.request("POST", "/v2/generate", json.dumps({"text": "Hi"}), headers)
            self.assertEqual(connection.getresponse().status, 403)
        first = runtime.key
        runtime.close()
        runtime.load()
        self.assertNotEqual(runtime.key, first)

    def test_the_program_is_told_to_stay_on_this_computer_and_given_no_ready_made_voices(self):
        runtime = self.runtime()
        command = self.real_command(runtime)
        self.assertEqual(command[0], str(self.program))
        self.assertEqual(command[command.index("--host") + 1], "127.0.0.1")
        self.assertEqual(command[command.index("--port") + 1], "0")
        self.assertEqual(command[command.index("--tts-default-voices-dir") + 1], "")
        self.assertIn("--cpu", command)
        self.assertEqual(command.count("--laci-heads"), len(set(zr.LANGUAGE_CODES.values())))
        with mock.patch.dict(os.environ, {"ZONOS3_ANYTHING": "1"}):
            environment = runtime.environment()
        self.assertNotIn("ZONOS3_ANYTHING", environment)
        self.assertEqual(environment["ZONOS3_LACI_UNREAD_TOKENS"], "0")

    def test_the_program_is_started_again_after_a_number_of_recordings_and_the_voices_stay(self):
        with mock.patch.object(zr, "RECORDINGS_PER_START", 2):
            runtime = self.runtime()
            for number in range(3):
                runtime.prepare_voice(tone(self.root / f"voice{number}.wav", 1.5 + number))
            self.assertEqual((runtime.recordings, len(runtime.voices)), (1, 3))
            self.assertEqual(len({item["pid"] for item in self.asked()}), 2)
            runtime.speak("Hello.", reference=self.root / "voice0.wav")
            self.assertEqual(self.asked()[-1]["path"], "/v2/generate")

    def test_a_refusal_is_the_callers_error_and_a_crash_says_so_and_starts_again(self):
        runtime = self.runtime()
        with self.assertRaisesRegex(ValueError, "ZONOS3-Mini: text is too long"):
            runtime.speak("REFUSE")
        with self.assertRaisesRegex(RuntimeError, "ZONOS3-Mini stopped answering"):
            runtime.speak("CRASH")
        self.assertIsNone(runtime.proc)
        self.assertGreater(len(runtime.speak("Hello.")[0]), 0)

    def test_closing_ends_the_program(self):
        runtime = self.runtime()
        pid = runtime.load()["native_pid"]
        self.assertTrue(worker_pool.process_is_running(pid))
        runtime.close()
        deadline = time.monotonic() + 10
        while worker_pool.process_is_running(pid) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertFalse(worker_pool.process_is_running(pid))

    def test_a_program_that_does_not_start_says_what_it_said(self):
        broken = [sys.executable, "-c", "import sys; sys.exit('no such model')"]
        with mock.patch.object(zr.Zonos3Runtime, "command", lambda _: broken):
            with self.assertRaisesRegex(RuntimeError, "did not start: no such model"):
                self.runtime().load()

    def test_an_install_that_is_not_the_pinned_one_is_refused(self):
        self.assertEqual(zr.missing_files(self.root), [])
        self.program.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "program changed since it was installed"):
            zr.assets(self.root)
        install_zonos3.write_receipt(self.root, self.program)
        model = self.root / "out/zonos3/models/gguf" / next(iter(zr.MODEL_FILES))
        model.write_bytes(b"cut short")
        with self.assertRaisesRegex(ValueError, "not the size it should be"):
            zr.assets(self.root)
        model.unlink()
        self.assertEqual(engine_checks.installation(ENTRY, self.root)["missing"][-1], model.relative_to(self.root).as_posix())
        with mock.patch.object(zr, "REVISION", "another"), self.assertRaisesRegex(ValueError, "is missing"):
            zr.assets(self.root)
        (self.root / zr.RECEIPT).unlink()
        self.assertEqual(zr.missing_files(self.root), [zr.RECEIPT])


if __name__ == "__main__":
    unittest.main()
