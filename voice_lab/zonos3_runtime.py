"""ZONOS3-Mini for Fel's Voice Lab: Zyphra's zonos3-server, a native program, run on the CPU by the model's worker.

tools/install_zonos3.py puts the program and the pinned model files into out/zonos3 and writes the receipt this module reads
(assets()). The server listens on this computer only (127.0.0.1), on a free port it picks itself, and answers nobody without
the random key it is started with: its own replies allow any website, so the key is what keeps a page in a browser out. It is
kept in a Windows job, so it ends when the worker does.

A voice recording becomes 192 numbers (the model's speaker embedding), made once per recording and kept in memory. The model
gets those numbers with each line and never the words of the recording, so it needs no transcript. Every line is read with
the server's alignment guard, which follows the reading through the text and takes a part again when words were skipped or the
end was left out (native/zonos3/README.md).

Zyphra's repository also has ready-made voices. They are recordings of real people, one of them a named newsreader, with
nothing that says those people agreed, so the installer leaves them out and the server is started without any.
"""

import base64
import hashlib
import http.client
import io
import json
import math
import os
import re
import secrets
import subprocess
import threading
import time
from math import gcd
from pathlib import Path

from voice_lab.drama3_runtime import ChildJob

ROOT = Path(__file__).resolve().parents[1]
FOLDER = "out/zonos3"
RECEIPT = f"{FOLDER}/installation.json"
REPO = "Zyphra/ZONOS3-Mini"
REVISION = "8843977b1f3340c2bd8d7082692809ad5189e33c"
# The program the Lab builds from Zyphra's source (native/zonos3, tools/build_zonos3_runtime.py).
SOURCE_COMMIT = "9d9dfaae33f8b8303f22966e7b047fb976f261b2"
RUNTIME_VERSION = "9d9dfaa-lab1"
MODEL_FILES = {
    "backbone-ptq.gguf": 663150624,
    "zac-keep2.gguf": 452325440,
    "spk-encoder.gguf": 45385728,
    "steer.gguf": 204960,
}
SAMPLE_RATE = 44100
MAX_REFERENCE_SECONDS = 60.0
MIN_REFERENCE_SECONDS = 1.0
# How much of a recording the voice is read from. Reading takes about a third of its length on a 16-thread processor, and the
# first 30 s of a minute gave the same voice as the whole minute (0.994 alike).
READ_SECONDS = 30.0
# The pause after which a sound that comes when the text has been read is not part of the last word.
STRAY_PAUSE_SECONDS = 0.2
START_TIMEOUT = 180
SPEAK_TIMEOUT = 900
KEPT_VOICES = 256
# The server keeps every recording it was given until it ends, at most 10 MB each, and has no way to drop one. It is started
# again (about a second) once it holds this many; the voices themselves are kept here.
RECORDINGS_PER_START = 24
# One step above the usual priority. The program's four threads wait for each other all the time, and at the usual priority a
# computer busy with something else kept taking one of them away: with every thread of a 16-thread processor busy, a line that
# takes 1 s took over a minute. One step up it took 1.5 s, and nothing changed on an idle computer (measured 2026-12-25).
PRIORITY = getattr(subprocess, "ABOVE_NORMAL_PRIORITY_CLASS", 0)

# The Lab's name for a language, the server's code for it, and the alignment data that follows a reading in it.
LANGUAGE_CODES = {
    "English": "en_us",
    "American English": "en_us",
    "British English": "en_gb",
    "Spanish": "es",
    "French": "fr_fr",
    "German": "de",
    "Italian": "it",
    "Portuguese": "pt_br",
    "Brazilian Portuguese": "pt_br",
    "Russian": "ru",
    "Chinese": "cmn",
    "Mandarin Chinese": "cmn",
    "Japanese": "ja",
    "Korean": "ko",
    "Hindi": "hi",
    "Arabic": "ar",
}
HEAD_FILES = {"en_us": "", "en_gb": "", "fr_fr": "_fr", "pt_br": "_pt", "cmn": "_zh"}

SAMPLING = {"seed": 42, "temperature": 0.75}
# Each slider: its label, its lowest and highest value (0 leaves the voice as it is), and what one end or the other asks of
# the model: a steering direction and its strength at the end of the slider, which is the makers' own safe limit. The model has
# more; these are the ones that changed two test voices the way they say (2026-12-25). Pitch and liveliness worked on one of the
# two, and fear made it another voice.
SLIDERS = {
    "pace": ("Slower to faster", -1.0, 1.0, {"-": ("delivery.tempo", -1.0), "+": ("delivery.tempo", 2.0)}),
    "projection": ("Breathy to loud", -1.0, 1.0, {"-": ("delivery.whisper", 1.5), "+": ("delivery.loud", 2.0)}),
    "calm": ("Calm", 0.0, 1.0, {"+": ("emotions.serene", 6.0)}),
    "happy": ("Happy", 0.0, 1.0, {"+": ("emotions.happy", 4.0)}),
    "sad": ("Sad", 0.0, 1.0, {"+": ("emotions.sad", 6.0)}),
    "angry": ("Angry", 0.0, 1.0, {"+": ("emotions.angry", 4.0)}),
}
DEFAULTS = {**SAMPLING, **dict.fromkeys(SLIDERS, 0.0)}
CONTROL_UI = {
    "seed": ("Seed", 0, 2147483647, 1),
    "temperature": ("Temperature", 0.05, 1.5, 0.05),
    **{name: (label, low, high, 0.05) for name, (label, low, high, _) in SLIDERS.items()},
}


def controls(values=None):
    """The settings of a line, defaults filled in and every range checked."""
    values = {} if values is None else values
    if not isinstance(values, dict) or set(values) - set(DEFAULTS):
        raise ValueError(f"ZONOS3-Mini takes only these settings: {', '.join(DEFAULTS)}.")
    result = {**DEFAULTS, **values}
    for name, value in result.items():
        _label, low, high, _step = CONTROL_UI[name]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or not low <= value <= high
        ):
            raise ValueError(f"ZONOS3-Mini {name} must be a number from {low} to {high}.")
        if name == "seed":
            if value != int(value):
                raise ValueError("ZONOS3-Mini seed must be a whole number.")
            result[name] = int(value)
    return result


def steering(settings):
    """What the sliders ask of the model: {direction: strength}, empty when none is moved."""
    asked = {}
    for name, (_label, _low, _high, ends) in SLIDERS.items():
        value = float(settings.get(name, 0.0))
        if value:
            direction, strength = ends["+" if value > 0 else "-"]
            asked[direction] = round(abs(value) * strength, 4)
    return asked


def language_code(language):
    if not isinstance(language, str) or language not in LANGUAGE_CODES:
        raise ValueError(
            f"ZONOS3-Mini has no language called {language!r} in the Lab. Choose one of: {', '.join(LANGUAGE_CODES)}."
        )
    return LANGUAGE_CODES[language]


def missing_files(root=ROOT):
    """What is missing from an install, as the Models page lists it."""
    root = Path(root)
    try:
        receipt = json.loads((root / RECEIPT).read_text(encoding="utf-8"))
        program, models = root / receipt["runtime"], root / receipt["models"]
    except FileNotFoundError:
        return [RECEIPT]
    except (OSError, ValueError, KeyError, TypeError):
        return [f"{RECEIPT} (unreadable)"]
    wanted = [program, *(models / name for name in MODEL_FILES)]
    return [path.relative_to(root).as_posix() for path in wanted if not path.is_file()]


def assets(root=ROOT):
    """(the receipt, the program, the folder with the model files), checked against what this version of the Lab was made for."""
    root = Path(root)
    if missing := missing_files(root):
        raise ValueError(
            f"ZONOS3-Mini is not installed completely ({missing[0]} is missing). Install it from Models & features."
        )
    receipt = json.loads((root / RECEIPT).read_text(encoding="utf-8"))
    program, models = root / receipt["runtime"], root / receipt["models"]
    if receipt.get("revision") != REVISION or receipt.get("runtime_version") != RUNTIME_VERSION:
        raise ValueError("This version of the Lab uses another build of ZONOS3-Mini than the one installed. Install it again.")
    for name, size in MODEL_FILES.items():
        if (models / name).stat().st_size != size:
            raise ValueError(f"The ZONOS3-Mini file {name} is not the size it should be. Install it again.")
    if hashlib.sha256(program.read_bytes()).hexdigest() != receipt.get("runtime_sha256"):
        raise ValueError("The ZONOS3-Mini program changed since it was installed. Install it again.")
    return receipt, program, models


def ready_recording(path):
    """The part of a voice recording the voice is read from, as the server takes it without any other program: a mono 16-bit WAV
    at 44.1 kHz."""
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly

    audio, rate = sf.read(str(path), dtype="float32", always_2d=True)
    seconds = len(audio) / rate
    if not MIN_REFERENCE_SECONDS <= seconds <= MAX_REFERENCE_SECONDS + 0.05:
        raise ValueError(
            f"A voice recording for ZONOS3-Mini must last {MIN_REFERENCE_SECONDS:g} to {MAX_REFERENCE_SECONDS:g} seconds "
            f"(this one lasts {seconds:.1f} s)."
        )
    mono = audio.mean(axis=1)
    if rate != SAMPLE_RATE:
        common = gcd(SAMPLE_RATE, rate)
        mono = resample_poly(mono, SAMPLE_RATE // common, rate // common)
    if not np.isfinite(mono).all():
        raise ValueError("The voice recording holds samples that are not numbers.")
    buffer = io.BytesIO()
    limit = int(READ_SECONDS * SAMPLE_RATE)
    sf.write(buffer, np.clip(mono[:limit], -1.0, 1.0), SAMPLE_RATE, format="WAV", subtype="PCM_16")
    return buffer.getvalue()


def without_stray_end(audio, rate, read_seconds):
    """The clip without a sound that starts after its text has been read. In about one short line of six the model went on, after
    a pause, with the beginning of a word that is not in the text ("... the station. I-"). The server says when its reading
    reached the end of the text; a last word always began before that moment and every such sound at least 0.4 s after it
    (measured 2026-12-25), so the clip ends in the first pause after that moment that has a sound after it."""
    import numpy as np

    step = max(1, round(0.02 * rate))
    count = len(audio) // step
    if read_seconds is None or read_seconds < 0 or count < 2:
        return audio
    level = np.sqrt(np.mean(np.square(audio[: count * step], dtype=np.float64).reshape(count, step), axis=1))
    loud = level > max(1e-3, 0.05 * float(np.percentile(level, 95)))
    pause = 0
    for index in range(int(read_seconds / 0.02), count):
        if not loud[index]:
            pause += 1
        elif pause * 0.02 >= STRAY_PAUSE_SECONDS:
            end = (index - pause) * step + round(0.12 * rate)  # the last word's own fading is kept
            clip = np.array(audio[:end])
            fade = min(len(clip), round(0.02 * rate))
            clip[len(clip) - fade :] *= np.linspace(1.0, 0.0, fade, dtype=clip.dtype)
            return clip
        else:
            pause = 0
    return audio


class Zonos3Runtime:
    """One running zonos3-server and what it knows of the voices used with it."""

    def __init__(self, *, root=ROOT):
        self.root = Path(root)
        self.receipt, self.program, self.models = assets(self.root)
        self.folder = self.root / FOLDER
        self.proc = self.job = self.log = self.port = None
        self.key = ""
        self.voices = {}  # a recording's SHA-256: its speaker embedding, as the .npy file the server takes
        self.recordings = 0  # how many the running server was given
        self.load_seconds = None
        self.read_seconds = None  # when the last line's text had been read, as the server said

    # The program

    def command(self):
        heads = []
        for code in sorted(set(LANGUAGE_CODES.values())):
            data = self.program.parent / "laci_heads" / f"zonos3_mini_heads{HEAD_FILES.get(code, '_' + code)}.json"
            heads += ["--laci-heads", f"{code}={data}"]
        return [
            str(self.program),
            str(self.models / "backbone-ptq.gguf"),
            "--cpu",
            "--host",
            "127.0.0.1",
            "--port",
            "0",
            "--batch",
            "1",
            "--tts-default-voices-dir",
            "",
            *heads,
        ]

    def environment(self):
        kept = {name: value for name, value in os.environ.items() if not name.upper().startswith("ZONOS3_")}
        return {
            **kept,
            "ZONOS3_ACCESS_TOKEN": self.key,
            # A take that ends before its reading was on the last piece of the text is taken again from there.
            "ZONOS3_LACI_UNREAD_TOKENS": "0",
            # Reading a voice would use every thread, and stood still when another program wanted some of them.
            "SPK_THREADS": str(max(1, (os.cpu_count() or 2) // 2)),
        }

    def load(self):
        if self.proc is not None and self.proc.poll() is None:
            return self.identity()
        self.close()
        self.key = secrets.token_urlsafe(32)
        self.job = ChildJob()
        started = time.monotonic()
        # One log, begun again at each start: the server writes no text of a line into it.
        self.log = (self.folder / "server.log").open("w", encoding="utf-8")
        try:
            self.proc = subprocess.Popen(
                self.command(),
                cwd=self.folder,
                env=self.environment(),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | PRIORITY,
            )
            self.job.add(self.proc)
            self._wait_for_port(self.proc)
        except BaseException:
            self.close()
            raise
        self.load_seconds = round(time.monotonic() - started, 3)
        return self.identity()

    def _wait_for_port(self, process):
        """The port the server chose, from the line it writes when it is ready."""
        ready, tail = threading.Event(), []

        def read():
            for line in process.stderr:
                tail[:] = [*tail, line.rstrip()][-6:]
                found = re.search(r"listening on http://127\.0\.0\.1:(\d+)", line)
                if found:
                    self.port = int(found[1])
                    ready.set()
                try:
                    self.log.write(line)
                    self.log.flush()
                except ValueError:  # closed while the server was ending
                    break
            ready.set()

        threading.Thread(target=read, daemon=True).start()
        if not ready.wait(START_TIMEOUT):
            raise TimeoutError(f"ZONOS3-Mini did not start within {START_TIMEOUT} seconds.")
        if self.port is None:
            raise RuntimeError(f"ZONOS3-Mini did not start: {' | '.join(tail) or 'it said nothing'}")

    def identity(self):
        return {
            "backend": "zonos3-server",
            "backend_version": RUNTIME_VERSION,
            "checkpoint": REPO,
            "checkpoint_revision": REVISION,
            "runtime_sha256": self.receipt["runtime_sha256"],
            "device": "cpu",
            "sample_rate": SAMPLE_RATE,
            "native_pid": self.proc.pid if self.proc else None,
            "load_seconds": self.load_seconds,
        }

    def _call(self, method, path, body=None, *, timeout=SPEAK_TIMEOUT):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            connection.request(
                method,
                path,
                None if body is None else json.dumps(body).encode("utf-8"),
                {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json", "X-TTS-Session-ID": "voice-lab"},
            )
            reply = connection.getresponse()
            data = reply.read()
        except OSError as exc:
            code = self.proc.poll() if self.proc else None
            ended = f" (it ended with code {code})" if code is not None else ""
            self.close()
            raise RuntimeError(f"ZONOS3-Mini stopped answering{ended}: {exc}") from exc
        finally:
            connection.close()
        if reply.status >= 400:
            try:
                reason = json.loads(data)["detail"]
            except (ValueError, KeyError, TypeError):
                reason = data[:200].decode("utf-8", "replace")
            raise (ValueError if reply.status < 500 else RuntimeError)(f"ZONOS3-Mini: {reason}")
        self.read_seconds = reply.getheader("X-Text-Read-Seconds")
        return data

    # Speaking

    def known(self, path):
        """The key of a recording whose voice is kept, or None."""
        key = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        return key if key in self.voices else None

    def prepare_voice(self, path):
        """The key of a recording's voice, made once and kept while the model is loaded."""
        import numpy as np

        recording = Path(path)
        key = hashlib.sha256(recording.read_bytes()).hexdigest()
        if key in self.voices:
            self.voices[key] = self.voices.pop(key)  # the last used stays longest
            return key
        audio = base64.b64encode(ready_recording(recording)).decode("ascii")
        if self.recordings >= RECORDINGS_PER_START:
            self.close()
        self.load()
        self.recordings += 1
        speaker = json.loads(
            self._call("POST", "/v2/speakers", {"label": "v", "speaker_audio_name": "voice.wav", "speaker_audio_base64": audio})
        )["id"]
        numbers = json.loads(self._call("GET", f"/v2/speakers/{speaker}/embedding"))["embedding"]
        voice = np.asarray(numbers, dtype=np.float32)
        if voice.ndim != 1 or voice.size == 0 or not np.isfinite(voice).all():
            raise RuntimeError("ZONOS3-Mini could not read a voice from this recording.")
        buffer = io.BytesIO()
        np.save(buffer, voice)
        self.voices[key] = base64.b64encode(buffer.getvalue()).decode("ascii")
        while len(self.voices) > KEPT_VOICES:
            self.voices.pop(next(iter(self.voices)))
        return key

    def speak(self, text, *, reference=None, language="English", settings=None):
        """(samples, sample rate, info) of one line, in a recording's voice, or in a voice of the model's own choosing (one per
        seed) when there is none. info's total_s is the speaking alone, which the Lab's speed hints go by; reading a recording
        for the first time is its voice_s."""
        import soundfile as sf

        self.load()
        settings = controls(settings)
        started = time.perf_counter()
        new = reference is not None and self.known(reference) is None
        voice = None if reference is None else self.voices[self.prepare_voice(reference)]
        voice_seconds = time.perf_counter() - started
        body = {
            "text": text,
            "language": language_code(language),
            "stream": False,
            "format": "wav",
            "seed": settings["seed"],
            "temperature": settings["temperature"],
            "laci": True,
        }
        if voice is not None:
            body.update(speaker_mode="embedding", speaker_embedding_base64=voice)
        if asked := steering(settings):
            body["controls"] = asked
        started = time.perf_counter()
        whole, rate = sf.read(io.BytesIO(self._call("POST", "/v2/generate", body)), dtype="float32")
        audio = without_stray_end(whole, rate, None if self.read_seconds is None else float(self.read_seconds))
        info = {"total_s": round(time.perf_counter() - started, 3), "device": "cpu", "steering": asked}
        if new:
            info["voice_s"] = round(voice_seconds, 3)
        if len(audio) < len(whole):
            info["stray_end_cut_s"] = round((len(whole) - len(audio)) / rate, 2)
        return audio, rate, info

    def close(self):
        process, self.proc, self.port = self.proc, None, None
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        if self.job is not None:
            self.job.close()
            self.job = None
        if self.log is not None:
            self.log.close()
            self.log = None
        self.recordings = 0
