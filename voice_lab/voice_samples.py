"""The recorded samples of the ready-made voices: each preset voice of the first model saying who it is, and the sample scene
finished, so a new Lab can be heard before any model is installed (GET /api/voice-samples).

web/voices/ holds them as MP3s beside samples.json, the manifest that names each file with its SHA-256, words, length and
waveform. tools/make_voice_samples.py makes them all with the Lab itself. Only a model whose licence allows its voices'
speech to be passed on may have samples here, and every file says inside that it is AI-generated speech."""

import json

from voice_lab.common import LAB

FOLDER = LAB / "web" / "voices"
MANIFEST_NAME = "samples.json"
SCHEMA = 1
NOTHING = {"engine": None, "engine_name": None, "voices": [], "picks": [], "lines": {}, "scene": None}


def read_manifest(folder=None):
    """The samples' manifest, or None when the folder has none that can be read."""
    try:
        manifest = json.loads(((folder or FOLDER) / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return manifest if isinstance(manifest, dict) and manifest.get("schema") == SCHEMA else None


def files(manifest):
    """The entries of a manifest that name a file: each voice, and the scene."""
    return [*manifest.get("voices", []), *([manifest["scene"]] if manifest.get("scene") else [])]


def public(folder=None):
    """GET /api/voice-samples: the samples whose files are here, each with the address it plays from. A Lab without the folder
    has none, and the page then offers the voices without a play button."""
    folder = folder or FOLDER
    manifest = read_manifest(folder)
    if manifest is None:
        return dict(NOTHING)

    def entry(item):
        shown = {key: value for key, value in item.items() if key not in ("file", "sha256", "bytes")}
        return {**shown, "audio_url": f"/voices/{item['file']}"}

    voices = [entry(item) for item in manifest["voices"] if (folder / item["file"]).is_file()]
    here = {voice["voice"] for voice in voices}
    scene = manifest.get("scene")
    return {
        "engine": manifest["model"]["engine"],
        "engine_name": manifest["model"]["name"],
        "voices": voices,
        "picks": [voice for voice in manifest["picks"] if voice in here],
        "lines": manifest["lines"],
        "scene": entry(scene) if scene and (folder / scene["file"]).is_file() else None,
    }


def path_of(name, folder=None):
    """The file of a sample the manifest names, or None: nothing else in the folder is served."""
    folder = folder or FOLDER
    manifest = read_manifest(folder)
    known = {item["file"] for item in files(manifest)} if manifest else set()
    path = folder / name
    return path if name in known and path.is_file() else None
