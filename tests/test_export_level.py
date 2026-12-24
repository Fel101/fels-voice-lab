"""The gain an export gives each line, or its scene, for a loudness target."""

from pathlib import Path
import tempfile
import unittest

import numpy as np
import soundfile as sf

from voice_lab import export_level, loudness

RATE = 24_000


def speech(seconds, level, seed=1):
    """Noise that swells and falls about three times a second, as loud speech does, with its highest sample at `level`."""
    at = np.arange(round(seconds * RATE)) / RATE
    wave = np.random.default_rng(seed).normal(0, 1, at.size) * (0.1 + np.abs(np.sin(np.pi * 3 * at)) ** 2)
    return (wave / np.abs(wave).max() * level).astype(np.float32)


class LevelTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="voice-lab-level-")))

    def levels(self, clips, target=-20.0, ceiling=-1.0, match="line", trim=(0.0, 0.0)):
        """Plan the clips, bring each to its level and return (levels, {line_id: reading of the result})."""
        levels = export_level.Levels(target, ceiling, match, trim=trim, folder=self.folder)
        mix = np.concatenate(list(clips.values()))
        levels.plan([(name, audio, RATE) for name, audio in clips.items()], (mix, RATE))
        heard = {}
        for name, audio in clips.items():
            source = self.folder / f"{name}.wav"
            sf.write(source, audio, RATE, subtype="FLOAT")
            path, _level = levels.line(name, source)
            heard[name] = loudness.measure_file(path)
        sf.write(self.folder / "mix.wav", mix, RATE, subtype="FLOAT")
        heard["scene"] = loudness.measure_file(levels.scene(self.folder / "mix.wav")[0])
        return levels, heard

    def test_quiet_and_loud_lines_reach_the_target_with_a_gain_that_changes_nothing_else(self):
        clips = {"quiet": speech(3, 0.04), "loud": speech(3, 0.9, 2)}
        levels, heard = self.levels(clips)
        for reading in heard.values():
            self.assertAlmostEqual(reading["integrated_lufs"], -20, delta=0.3)
        source, _rate = sf.read(self.folder / "loud.wav", dtype="float32")
        done, _rate = sf.read(self.folder / "level-2.wav", dtype="float32")
        self.assertFalse(levels.lines["loud"]["peaks_limited"])
        np.testing.assert_allclose(done, source * 10 ** (levels.lines["loud"]["gain_db"] / 20), atol=2e-3)

    def test_peaks_stay_under_the_ceiling_and_the_reading_says_how_close_it_came(self):
        spiky = speech(3, 0.05)
        spiky[RATE :: RATE // 2] = 0.9
        levels, heard = self.levels({"spiky": spiky}, target=-14.0)
        self.assertTrue(levels.lines["spiky"]["peaks_limited"])
        self.assertLessEqual(heard["spiky"]["true_peak_dbtp"], -1.0)
        self.assertEqual(levels.lines["spiky"]["result_lufs"], heard["spiky"]["integrated_lufs"])
        self.assertIn("peaks limited to -1.0 dBTP", export_level.step(levels.lines["spiky"]))

    def test_a_line_too_short_to_read_gets_what_the_others_needed(self):
        levels, _heard = self.levels({"a": speech(2, 0.1), "oh": speech(0.2, 0.1, 5), "b": speech(2, 0.1, 3)})
        gains = {name: row["gain_db"] for name, row in levels.lines.items()}
        self.assertAlmostEqual(gains["oh"], (gains["a"] + gains["b"]) / 2, delta=0.1)
        self.assertEqual((levels.lines["oh"]["source_lufs"], levels.lines["oh"]["note"]), (None, "too_short"))
        self.assertIn("no loudness reading of its own", export_level.step(levels.lines["oh"]))
        self.assertIn("oh", levels.summary())

    def test_silence_and_room_noise_are_not_blown_up(self):
        levels, _heard = self.levels({"silent": np.zeros(RATE, np.float32), "hiss": speech(2, 0.004)})
        self.assertEqual(levels.lines["hiss"]["gain_db"], export_level.MAX_GAIN_DB)
        self.assertIsNone(levels.lines["silent"]["result_lufs"])

    def test_the_scene_keeps_the_differences_between_its_lines(self):
        clips = {"whisper": speech(3, 0.03), "shout": speech(3, 0.6, 2)}
        before = {name: loudness.measure(audio, RATE)["integrated_lufs"] for name, audio in clips.items()}
        levels, heard = self.levels(clips, match="scene")
        self.assertAlmostEqual(heard["scene"]["integrated_lufs"], -20, delta=0.3)
        self.assertAlmostEqual(
            heard["shout"]["integrated_lufs"] - heard["whisper"]["integrated_lufs"],
            before["shout"] - before["whisper"],
            delta=0.3,
        )
        self.assertIsNone(levels.scene_factors())

    def test_loudness_is_read_over_what_the_trims_leave(self):
        clip = np.concatenate([speech(2, 0.9), speech(3, 0.05, 2)])
        levels, _heard = self.levels({"clip": clip}, trim=(2.0, 0.0))
        self.assertAlmostEqual(
            levels.lines["clip"]["source_lufs"], loudness.measure(clip[2 * RATE :], RATE)["integrated_lufs"], delta=0.1
        )
        self.assertAlmostEqual(levels.lines["clip"]["result_lufs"], -20, delta=0.3)

    def test_matched_lines_cannot_clip_when_the_scene_is_put_together(self):
        clips = {"quiet": speech(3, 0.04), "loud": speech(3, 0.9, 2)}
        levels, _heard = self.levels(clips, target=-10.0)
        factors = levels.scene_factors()
        self.assertLess(max(np.abs(audio).max() * factors[name] for name, audio in clips.items()), 1.0)


if __name__ == "__main__":
    unittest.main()
