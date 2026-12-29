"""The samples the start page plays before any model is installed: every ready-made voice of Kokoro 82M saying who it is, and the
sample scene, finished.

    .venv\\Scripts\\python.exe tools\\make_voice_samples.py                 writes web\\voices\\*.mp3 and samples.json
    .venv\\Scripts\\python.exe tools\\make_voice_samples.py --out <folder>

It starts serve.py on a library of its own in a temporary folder and has it speak: one sentence in each voice through
/api/speak, then the sample scene rendered and put together as Scenes does it. Each clip is cut to its speech, brought to the
same loudness (its highest peaks held under a ceiling) and written as an MP3 that says inside that it is AI-generated speech.
samples.json records the model and its revision, the words, the lengths, the waveforms and every file's SHA-256;
tools/check_repo.py refuses an MP3 in that folder that the manifest does not vouch for.

Only Kokoro has samples: its weights and voices are Apache-2.0. Do not add a model whose voices state no licence, such as
Phonon's preset voices (docs/VOICE_ASSET_RIGHTS.md).

Needs Kokoro with its 41 supported voices, and FFmpeg. Listen to the result before you commit it.

Exit status: 0 when every file was written; 1 when the Lab could not make one; 2 when something is missing; 3 when the service
did not start.
"""

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from voice_lab import ffmpeg_tools, loudness, sample_project, synthetic_label, voice_samples  # noqa: E402
from voice_lab.kokoro_support import KOKORO_REPO, discover_kokoro_voices, kokoro_snapshot_dir, voice_language  # noqa: E402
from tools import lab_cli  # noqa: E402
from tools.install_kokoro import MANIFEST, choose_voices, load_manifest  # noqa: E402
from tools.readme_shots import Service  # noqa: E402
from tools.real_model_smoke import NO_WINDOW, NotStarted  # noqa: E402

TARGET_LUFS = -20.0
CEILING_DB = -1.5
BITRATE = "64k"
BARS = 34
SPEECH = 0.005  # of the clip's peak: quiet enough for the breath an "H" starts with
ROOM_BEFORE, ROOM_AFTER = 0.1, 0.25  # seconds kept around the speech

# What a voice says, by the first letters of its id: who it is, and what the page is for.
WORDS = {
    "a": "Hello, I'm {name}. Write a line for me, and I'll read it out loud.",
    "b": "Hello, I'm {name}. Write a line for me, and I'll read it out loud.",
    "e": "Hola, soy {name}. Escribe una frase y yo la leeré en voz alta.",
    "f": "Bonjour, je suis {name}. Écrivez une phrase, et je la lirai à voix haute.",
    "hf": "नमस्ते, मैं {name} हूँ। मेरे लिए एक वाक्य लिखिए, मैं उसे पढ़कर सुनाऊँगी।",
    "hm": "नमस्ते, मैं {name} हूँ। मेरे लिए एक वाक्य लिखिए, मैं उसे पढ़कर सुनाऊँगा।",
    "i": "Ciao, sono {name}. Scrivi una frase e la leggerò ad alta voce.",
    "pf": "Olá, eu sou a {name}. Escreva uma frase e eu leio em voz alta para você.",
    "pm": "Olá, eu sou o {name}. Escreva uma frase e eu leio em voz alta para você.",
}
# The line the page puts in the text box until something else is typed, in the language of the chosen voice.
LINES = {
    "American English": "Hey, you're back. I was hoping you'd stop by tonight. How was your day?",
    "British English": "Hey, you're back. I was hoping you'd stop by tonight. How was your day?",
    "Spanish": "Hola, has vuelto. Esperaba que pasaras por aquí esta noche. ¿Qué tal tu día?",
    "French": "Tiens, te revoilà. J'espérais que tu passerais ce soir. Comment s'est passée ta journée ?",
    "Hindi": "अरे, तुम वापस आ गए। मुझे उम्मीद थी कि तुम आज शाम आओगे। तुम्हारा दिन कैसा रहा?",
    "Italian": "Ehi, sei tornato. Speravo che passassi stasera. Com'è andata la giornata?",
    "Brazilian Portuguese": "Oi, você voltou. Eu esperava que você aparecesse hoje à noite. Como foi o seu dia?",
}
# Names written in the voice's own script, and names said as they are meant ([word](/phonemes/) is Kokoro's own notation).
WRITTEN = {"hf_alpha": "अल्फ़ा", "hf_beta": "बीटा", "hm_omega": "ओमेगा", "hm_psi": "साई"}
SAID = {"af_aoede": "[Aoede](/Aˈidi/)", "af_kore": "[Kore](/kˈɔɹi/)", "ff_siwis": "Siwisse"}
SAYS_HI = {"am_liam"}  # its "Hello" comes out as "To low"
# Best first, by the overall grade Kokoro's makers give each voice (VOICES.md of the pinned revision); the rest follow by id.
GRADED = (
    "af_heart af_bella af_nicole af_aoede af_kore af_sarah am_fenrir am_michael am_puck af_alloy af_nova af_sky "
    "bf_emma bf_isabella bm_fable bm_george bm_lewis"
).split()
# The first twelve the page shows: graded C or better, women and men in turn, American and British.
PICKS = (
    "af_heart am_michael bf_emma bm_george af_bella am_fenrir af_nicole am_puck bf_isabella bm_fable af_sarah af_kore"
).split()
LANGUAGE_ORDER = "abefhip"


class Problem(Exception):
    """Something the tool needs is missing (exit status 2)."""


def name_of(voice):
    return voice.split("_", 1)[1].replace("_", " ").title()


def words(voice, spoken=False):
    """The sentence of a voice as it is written, or, with `spoken`, as it is sent to be said."""
    name = WRITTEN.get(voice) or (SAID.get(voice) if spoken else None) or name_of(voice)
    sentence = (WORDS.get(voice[:2]) or WORDS[voice[0]]).format(name=name)
    return sentence.replace("Hello,", "Hi,") if voice in SAYS_HI else sentence


def order(voices):
    def place(voice):
        return (LANGUAGE_ORDER.index(voice[0]), GRADED.index(voice) if voice in GRADED else len(GRADED), voice)

    return sorted(voices, key=place)


def speech_only(audio, sample_rate):
    """The clip without the silence around its speech, but for a little room."""
    loud = np.flatnonzero(np.abs(audio) > SPEECH * np.max(np.abs(audio)))
    if not loud.size:
        raise RuntimeError("The Lab answered with silence.")
    start = max(0, loud[0] - round(ROOM_BEFORE * sample_rate))
    return audio[start : loud[-1] + round(ROOM_AFTER * sample_rate)]


def bars(audio, count=BARS):
    """The clip's waveform as `count` heights from 0 to 1, for the small picture on a voice's card."""
    heights = np.array([np.sqrt(np.mean(part**2)) for part in np.array_split(np.asarray(audio, dtype=np.float64), count)])
    return [round(float(max(0.07, height)), 2) for height in (heights / heights.max()) ** 0.75]


def encode(audio, sample_rate, target, *, engine_id):
    """Write the clip as a labelled MP3 at the common loudness. Returns its record for the manifest."""
    measured = loudness.measure(audio, sample_rate)["integrated_lufs"]
    if measured is None:
        raise RuntimeError(f"{target.name} is too quiet or too short to measure.")
    limit = 10 ** (CEILING_DB / 20)
    filters = f"volume={TARGET_LUFS - measured:.2f}dB,alimiter=limit={limit:.4f}:attack=3:release=60:level=disabled"
    wav = io.BytesIO()
    sf.write(wav, audio, sample_rate, format="WAV", subtype="FLOAT")
    command = [ffmpeg_tools.find_ffmpeg(), "-y", "-v", "error", "-f", "wav", "-i", "pipe:0", "-af", filters, "-ac", "1",
               "-c:a", "libmp3lame", "-b:a", BITRATE, *synthetic_label.ffmpeg_args(engine_id), str(target)]  # fmt: skip
    done = subprocess.run(command, input=wav.getvalue(), capture_output=True, timeout=120, creationflags=NO_WINDOW)
    if done.returncode:
        raise RuntimeError(f"FFmpeg could not write {target.name}: {done.stderr.decode('utf-8', 'replace').strip()}")
    data = target.read_bytes()
    return {
        "file": target.name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "seconds": round(len(audio) / sample_rate, 2),
    }


def get(service, path):
    return lab_cli.get_json(service.base, path, 60)


def fetch_audio(service, path):
    data = lab_cli.call(service.base, "GET", path, timeout=60)[1]
    return sf.read(io.BytesIO(data), dtype="float32")


def make_voice(service, voice, folder, engine_id):
    request = {"engine": engine_id, "voice": voice, "language": voice_language(voice), "text": words(voice, spoken=True)}
    audio, rate = sf.read(io.BytesIO(service.call("/api/speak", request, timeout=600, raw=True)), dtype="float32")
    audio = speech_only(audio, rate)
    return {
        "voice": voice,
        "name": name_of(voice),
        "language": voice_language(voice),
        "gender": {"f": "female", "m": "male"}[voice[1]],
        "text": words(voice),
        **encode(audio, rate, folder / f"{voice}.mp3", engine_id=engine_id),
        "bars": bars(audio),
    }


def line_times(scene, durations):
    """When each line of a scene is heard, in seconds: the pauses and takes in order, as SceneStore.assemble_preview joins
    them. `durations` is the length of each line's chosen takes."""
    at, times = 0.0, []
    for line in scene["lines"]:
        at += line["pause_before_ms"] / 1000
        end = at + durations[line["line_id"]]
        times.append((round(at, 2), round(end, 2)))
        at = end + line["pause_after_ms"] / 1000
    return times


def make_scene(service, folder, engine_id, *, wait=time.sleep):
    """The sample scene, rendered and put together as the Scenes page does it."""
    scene_id = service.call("/api/sample", {})["sample"]["scene_id"]
    job = service.call(f"/api/scenes/{scene_id}/jobs", {})["job"]
    while job["status"] in ("queued", "running"):
        wait(0.5)
        job = get(service, f"/api/scenes/jobs/{job['id']}")["job"]
    if job["status"] != "completed":
        raise RuntimeError(f"The sample scene's batch ended as {job['status']}.")
    scene = service.call(f"/api/scenes/{scene_id}/choose-newest", {})["scene"]
    preview = service.call(f"/api/scenes/{scene_id}/preview", {}, timeout=300)["preview"]
    durations = {}
    for part in preview["lines"]:
        durations[part["line_id"]] = durations.get(part["line_id"], 0.0) + part["duration_seconds"]
    audio, rate = fetch_audio(service, preview["mastered_audio_url"])
    speakers = [row.split(":", 1)[0].title() for row in sample_project.SCRIPT.strip().splitlines()]
    return {
        "name": sample_project.SCENE_NAME.split(": ", 1)[1],
        **encode(audio, rate, folder / "scene.mp3", engine_id=engine_id),
        "lines": [
            {"speaker": speaker, "text": line["text"], "start": start, "end": end}
            for speaker, line, (start, end) in zip(speakers, scene["lines"], line_times(scene, durations), strict=True)
        ],
    }


def needed():
    """The voices to record; Problem when Kokoro, one of them or FFmpeg is not here."""
    pinned = load_manifest(ROOT / MANIFEST)
    voices = order(Path(item["path"]).stem for item in choose_voices(pinned, ["supported"]))
    missing = sorted(set(voices) - set(discover_kokoro_voices()))
    if missing:
        raise Problem(
            f"Kokoro or some of its voices are not installed: {', '.join(missing)}. Run tools\\setup-kokoro.bat first."
        )
    if not ffmpeg_tools.find_ffmpeg():
        raise Problem(f"FFmpeg was not found. {ffmpeg_tools.INSTALL_HINT}")
    return voices


def make(service, voices, folder, say=print):
    engine_id = sample_project.engine()[0]
    say(f"Speaking with {len(voices)} voices ...")
    recorded = [make_voice(service, voice, folder, engine_id) for voice in voices]
    say("The sample scene ...")
    scene = make_scene(service, folder, engine_id)
    return {
        "schema": voice_samples.SCHEMA,
        "made_with": f"{synthetic_label.SOFTWARE}, tools/make_voice_samples.py: POST /api/speak for each voice, and the sample "
        f"scene rendered and put together; brought to {TARGET_LUFS:.0f} LUFS",
        "model": {
            "engine": engine_id,
            "name": synthetic_label.engine_name(engine_id),
            "checkpoint": KOKORO_REPO,
            "revision": kokoro_snapshot_dir().name,
        },
        "licence": "Apache-2.0: the Kokoro-82M weights and its preset voices (hexgrad/Kokoro-82M model card). The voice ff_siwis "
        "was trained on the SIWIS French Speech Synthesis Database, CC BY 4.0 (https://datashare.ed.ac.uk/handle/10283/2353).",
        "synthetic": "Every voice in them is a preset voice of the model; no person's recording was used or cloned.",
        "label": synthetic_label.comment(engine_id),
        "picks": [voice for voice in PICKS if voice in voices],
        "lines": LINES,
        "voices": recorded,
        "scene": scene,
    }


def write(manifest, folder):
    text = json.dumps(manifest, ensure_ascii=False, indent=1)
    # One line for each waveform: 34 numbers on 34 lines would hide the rest.
    for item in manifest["voices"]:
        text = text.replace(json.dumps(item["bars"], indent=1).replace("\n", "\n   "), json.dumps(item["bars"]))
    (folder / voice_samples.MANIFEST_NAME).write_text(text + "\n", encoding="utf-8", newline="\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=voice_samples.FOLDER, help="where to write (default: web\\voices)")
    args = parser.parse_args(argv)
    try:
        voices = needed()
    except Problem as problem:
        print(problem, file=sys.stderr)
        return 2
    folder = args.out.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="voice-lab-samples-", ignore_cleanup_errors=True) as temporary:
        service = Service(Path(temporary) / "library", temporary)
        try:
            service.start()
            manifest = make(service, voices, folder)
        except NotStarted as problem:
            print(problem, file=sys.stderr)
            return 3
        except (RuntimeError, lab_cli.Failed) as problem:
            print(f"The samples are not complete: {problem}", file=sys.stderr)
            return 1
        finally:
            service.stop()
    write(manifest, folder)
    total = sum(item["bytes"] for item in voice_samples.files(manifest))
    print(f"{len(manifest['voices'])} voices and the scene in {folder}: {total / 1e6:.2f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
