"""ZONOS3-Mini: Zyphra's 0.9B model, which clones a voice recording without its transcript and has sliders for pace, delivery
and mood, on the CPU. A native program in out/zonos3 speaks; zonos3_runtime.py runs it from the model's worker, in the Lab's
own .venv, and holds its settings and languages.

It takes no written direction: the sliders are how its delivery is changed. tools/install_zonos3.py installs it."""

import os
import time

from voice_lab import zonos3_runtime as zr
from voice_lab.common import strip_tags
from voice_lab.engine_adapters.base import Adapter

FIELDS = {"engine", "text", "language", "reference_path", "clone", *zr.DEFAULTS}


class Zonos3Mini(Adapter):
    engine_id = "zonos3-mini"
    guided_installer = "tools\\setup-zonos3.bat"
    installer = "tools/install_zonos3.py"
    sizes_install = True
    # The program peaked at 2.2 GB on a long line, in the Lab's own measurement.
    min_free_ram_gb = 4
    uses_torch = False
    cpu_only = "ZONOS3-Mini runs on the CPU in the Lab: its Windows program is built without graphics card code."
    direction_refusal = (
        "ZONOS3-Mini takes no written direction. Its sliders change the delivery: pace, breathy to loud, calm, happy, "
        "sad and angry."
    )
    reference_voices = True
    reference_policy = {
        "max_seconds": zr.MAX_REFERENCE_SECONDS,
        "limit_basis": "the model's own limit for a voice recording",
        "recommended_rate": zr.SAMPLE_RATE,
        "requires_transcript_for_cast": False,
    }
    clone_check = True
    # What the pickers offer: the languages the Lab's screen understood, all or in part, and French, which it did not with its
    # English recording but nearly always did with a French one (docs/LANGUAGE_MATRIX.md). The API takes Russian and Hindi too.
    languages = frozenset({
        "English", "American English", "British English", "Spanish", "French", "German", "Italian", "Portuguese", "Chinese",
        "Japanese", "Korean", "Arabic",
    })  # fmt: skip
    # The languages its server takes, by its own list at the pinned commit.
    upstream_languages = (
        "Arabic", "Bengali", "Bulgarian", "Chinese", "Czech", "Danish", "Dutch", "English", "Finnish", "French",
        "Georgian", "German", "Greek", "Gujarati", "Hebrew", "Hindi", "Hungarian", "Indonesian", "Italian", "Japanese",
        "Kannada", "Korean", "Malay", "Malayalam", "Marathi", "Norwegian", "Odia", "Polish", "Portuguese", "Punjabi",
        "Romanian", "Russian", "Slovak", "Spanish", "Swedish", "Tagalog", "Tamil", "Telugu", "Thai", "Turkish",
        "Ukrainian", "Urdu", "Vietnamese",
    )  # fmt: skip
    language_reference_note = (
        "it clones the bundled English recording for every language here, and that recording decides much of the result. Tried "
        "apart from this screen on 25 December 2026, with the larger faster-whisper small recognizer, two sentences and three "
        "seeds: with a French recording it read 5 of 6 French clips without an error, with a Spanish one all 6 Spanish clips, "
        "and with a Hindi one a Hindi sentence at 0.00 to 0.11 and another at 0.38 to 0.62. Use a recording in the language it "
        "will speak."
    )
    performance_defaults = dict(zr.DEFAULTS)
    control_ui = dict(zr.CONTROL_UI)
    output_use_note = "The Lab leaves out the ready-made voices in its repository: they are recordings of real people."
    output_license = {
        "code_license": "MIT zonos3-server, built by the Lab from Zyphra's source with two small changes (native/zonos3).",
        "weights_license": "Apache-2.0 per the Zyphra/ZONOS3-Mini model card.",
        "output_use": "The licences set no condition on the audio. Review the rights in the voice recording it clones.",
        "status": "unknown",
        "evidence": "THIRD_PARTY_NOTICES.md; the model card at the pinned revision; the licences in out/zonos3/runtime.",
    }

    # The service's half

    def check_speak(self, req, pool):
        if set(req) - FIELDS:
            raise ValueError(
                f"Unsupported ZONOS3-Mini parameter(s): {', '.join(sorted(set(req) - FIELDS))}. It takes reference_path, "
                f"language, clone and {', '.join(zr.DEFAULTS)}."
            )
        clone = req.get("clone", True)
        if not isinstance(clone, bool):
            raise ValueError("clone must be true or false.")
        params = {
            "language": req.get("language") or "English",
            "settings": zr.controls({name: req[name] for name in zr.DEFAULTS if name in req}),
        }
        zr.language_code(params["language"])
        if clone:
            if not req.get("reference_path"):
                raise ValueError(
                    "ZONOS3-Mini clones a voice recording: give reference_path, or set clone to false for a voice the model "
                    "makes up from the seed."
                )
            params["reference_path"] = str(pool._resolve_reference_path(self.engine_id, req["reference_path"]))
        return params

    def speak_params(self, req, pool, worker, checked):
        return checked

    def performance_request(self, identity, settings, applied, direction, language):
        return {"language": language, **applied}

    def own_settings(self, settings):
        return zr.controls(settings)

    def reference_call(self, reference, reference_text, xvec_only, exaggeration):
        return {"path": str(reference)}

    def smoke_request(self, base, loaded=None, root=None):
        from pathlib import Path

        from voice_lab.common import LAB

        # The clip Kokoro makes, when it is there; without it the model speaks in a voice it makes up.
        bundled = Path(root or LAB) / "reference" / "af_heart.wav"
        return {**base, "reference_path": str(bundled)} if bundled.is_file() else {**base, "clone": False}

    def matrix_request(self, request, clip, loaded=None, root=None):
        return {**self.smoke_request(request, loaded, root=root), "language": clip["label"], "seed": clip["seed"]}

    def checkpoint_missing(self, root):
        return zr.FOLDER, zr.missing_files(root)

    def install_size(self, root, nvidia, card, files_bytes):
        from tools import install_zonos3 as iz

        return iz.download_bytes(), iz.disk_bytes()

    # The worker's half: zonos3_runtime.Zonos3Runtime, in the Lab's own .venv

    def worker_load(self, runtime, params):
        started = time.perf_counter()
        print(f"Loading {runtime.engine_id} on the CPU (worker {os.getpid()}) ...", flush=True)
        backend = zr.Zonos3Runtime()
        runtime.model_info = {**backend.load(), "supported_languages": list(zr.LANGUAGE_CODES)}
        runtime.backend = runtime.engine = backend
        runtime.sample_rate = zr.SAMPLE_RATE
        runtime.loaded_at = time.time()
        runtime.last_memory = runtime._memory()
        return {
            "already_loaded": False,
            "engine_id": runtime.engine_id,
            "model_loaded": True,
            **runtime.model_info,
            "load_seconds": round(time.perf_counter() - started, 3),
            "pid": os.getpid(),
            "parent_pid": os.getppid(),
            "memory": runtime.last_memory,
        }

    def worker_prepare_reference(self, runtime, params):
        from voice_lab.reference_paths import resolve_reference_path

        path = resolve_reference_path(self.engine_id, params.get("path"))
        runtime.backend.prepare_voice(path)
        return {"prepared": True, "engine_id": self.engine_id, "path": str(path)}

    def worker_generate(self, runtime, text, params):
        from voice_lab.reference_paths import resolve_reference_path

        reference = params.get("reference_path")
        return runtime.backend.speak(
            strip_tags(text.strip()),
            reference=resolve_reference_path(self.engine_id, reference) if reference else None,
            language=params.get("language", "English"),
            settings=params.get("settings"),
        )

    def worker_unload(self, runtime):
        if runtime.backend is not None:
            runtime.backend.close()
            runtime.backend = None
        return {}


ADAPTERS = {Zonos3Mini.engine_id: Zonos3Mini()}
