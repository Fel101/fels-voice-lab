"""Bringing exported speech to a loudness target: one measured gain for each clip, written down.

`line` gives every line the gain that brings it to the target, so lines from different voices and models play equally loud,
and builds the scene again from those. `scene` gives the whole scene one gain, so its lines keep their differences: a
whisper stays quieter than a shout. The gain is the same from the first sample to the last, and the sample rate stays as it
was. Where it would lift the true peak over the ceiling, the peaks are limited (loudness.hold_true_peak) and the reading
afterwards says how close the clip came. Loudness is read over the part the export's trims leave.
"""

from pathlib import Path
import statistics

import numpy as np
import soundfile as sf

from voice_lab import loudness

MATCH = ("line", "scene")
MAX_GAIN_DB = 24.0  # past this a clip is room noise more than speech
CLOSE_ENOUGH_LU = 0.2
MAX_MAKE_UP_DB = 3.0  # what limiting took from the loudness is given back up to here; more would only flatten the speech


def _factor(gain_db):
    return 10 ** (gain_db / 20)


def step(level):
    """The processing step a manifest lists for a clip."""
    words = f"gain {level['gain_db']:+.1f} dB for {level['target_lufs']:.1f} LUFS"
    if level["source_lufs"] is None:
        words += " (this clip has no loudness reading of its own)"
    return words + (f", peaks limited to {level['true_peak_ceiling_dbtp']:.1f} dBTP" if level["peaks_limited"] else "")


class Levels:
    def __init__(self, target, ceiling, match="line", *, trim=(0.0, 0.0), folder):
        self.target, self.ceiling, self.match = float(target), float(ceiling), match
        self.trim, self.folder = trim, Path(folder)
        self.gains, self.readings, self.peaks = {}, {}, {}
        self.lines, self.scene_level = {}, None
        self._files = 0

    def _kept(self, audio, rate):
        """The part the export's trims leave."""
        start, end = round(self.trim[0] * rate), len(audio) - round(self.trim[1] * rate)
        return slice(start, end) if end > start else slice(None)

    def _read(self, audio, rate):
        return loudness.measure(audio[self._kept(audio, rate)], rate)

    def _gain(self, lufs):
        return None if lufs is None else min(MAX_GAIN_DB, self.target - lufs)

    def plan(self, lines, scene):
        """Choose every line's gain. `lines` holds (line_id, audio, rate) for each and `scene` the raw mix as (audio, rate)."""
        for line_id, audio, rate in lines:
            reading = self._read(audio, rate)
            self.readings[line_id] = reading["integrated_lufs"]
            self.peaks[line_id] = reading["sample_peak_dbfs"]
        if self.match == "scene":
            gain = self._gain(self._read(*scene)["integrated_lufs"]) or 0.0
            self.gains = dict.fromkeys(self.readings, gain)
            return
        own = {line_id: self._gain(lufs) for line_id, lufs in self.readings.items()}
        measured = [gain for gain in own.values() if gain is not None]
        # A line too short or too quiet to read, such as a single "Oh!", gets what the scene's other lines needed.
        usual = statistics.median(measured) if measured else 0.0
        self.gains = {line_id: usual if gain is None else gain for line_id, gain in own.items()}

    def _bring(self, source, gain, own_target):
        """Write `source` at its gain as a 32-bit file and say what was done. With `own_target`, loudness lost to limiting is
        made up for."""
        audio, rate = sf.read(source, dtype="float64", always_2d=True)
        kept = self._kept(audio, rate)  # peaks in a part that is trimmed away hold nothing back
        before = loudness.measure(audio[kept], rate)
        make_up = 0.0
        for attempt in range(4):
            louder = audio[kept] * _factor(gain + make_up)
            peak = loudness.measure(louder, rate)["true_peak_dbtp"]
            limited, taken = peak is not None and peak > self.ceiling, 0.0
            if limited:
                louder, taken = loudness.hold_true_peak(louder, rate, self.ceiling)
            after = loudness.measure(louder, rate)
            short = None if after["integrated_lufs"] is None else self.target - after["integrated_lufs"]
            if not (own_target and limited and gain < MAX_GAIN_DB and short is not None and short > CLOSE_ENOUGH_LU):
                break
            if attempt == 3 or make_up >= MAX_MAKE_UP_DB:
                break
            make_up = min(MAX_MAKE_UP_DB, make_up + short)
        self._files += 1
        path = self.folder / f"level-{self._files}.wav"
        audio[kept] = louder  # the file keeps its length: FFmpeg makes the trims
        sf.write(path, audio.astype(np.float32), rate, subtype="FLOAT")
        return path, {
            "target_lufs": self.target,
            "true_peak_ceiling_dbtp": self.ceiling,
            "match": self.match,
            "gain_db": round(gain + make_up + taken, 2),
            "peaks_limited": limited,
            "source_lufs": before["integrated_lufs"],
            "source_true_peak_dbtp": before["true_peak_dbtp"],
            "result_lufs": after["integrated_lufs"],
            "result_true_peak_dbtp": after["true_peak_dbtp"],
            "note": before["note"],
        }

    def line(self, line_id, source):
        path, self.lines[line_id] = self._bring(
            source, self.gains[line_id], self.match == "line" and self.readings[line_id] is not None
        )
        return path, self.lines[line_id]

    def scene_factors(self):
        """What each line is multiplied by before the scene is assembled again, when lines are matched. Only the differences
        between them matter, since scene() sets the level, so all are turned down together if one would clip."""
        if self.match == "scene":
            return None
        highest = max((peak + self.gains[line_id] for line_id, peak in self.peaks.items() if peak is not None), default=0.0)
        down = max(0.0, highest + 1.0)
        return {line_id: _factor(gain - down) for line_id, gain in self.gains.items()}

    def scene(self, source):
        audio, rate = sf.read(source, dtype="float64", always_2d=True)
        path, self.scene_level = self._bring(source, self._gain(self._read(audio, rate)["integrated_lufs"]) or 0.0, True)
        return path, self.scene_level

    def report(self):
        return {
            "target_lufs": self.target,
            "true_peak_ceiling_dbtp": self.ceiling,
            "match": self.match,
            "lines": self.lines,
            "scene": self.scene_level,
        }

    def summary(self):
        """One line for the export's log."""
        gains = [level["gain_db"] for level in self.lines.values()]
        text = (
            f"Loudness: {'each line' if self.match == 'line' else 'the scene'} brought to {self.target:.1f} LUFS; "
            f"gains from {min(gains):+.1f} to {max(gains):+.1f} dB."
        )
        if self.match == "line":
            missed = [
                line_id
                for line_id, level in self.lines.items()
                if level["result_lufs"] is None or abs(level["result_lufs"] - self.target) > 0.5
            ]
            if missed:
                text += f" Not within 0.5 of it, because of short speech or high peaks: {', '.join(missed[:10])}" + (
                    f" and {len(missed) - 10} more." if len(missed) > 10 else "."
                )
        return text
