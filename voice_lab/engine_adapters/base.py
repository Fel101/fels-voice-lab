"""What every engine adapter answers, and the answer most engines give.

A family module subclasses Adapter for each of its engines and sets what is its own. None means the engine has none (no RAM
rule, no installer, no settings), and the shared tables leave it out. The methods named worker_* run inside the model's worker
process (worker_runtime.EngineWorkerRuntime calls them with itself), so their heavy imports go inside them; everything else
runs in the service, which never imports a model."""


class Adapter:
    engine_id = None

    # Installing and checking: engine_checks.py, engine_install.py, install_sizes.py, ram_needs.py, engine_devices.py
    guided_installer = None  # the launcher in the lab folder that puts its files back, with its arguments
    installer = None  # the script, or the script and its arguments, the Models page's Install runs
    gpu_build = None  # the installer module whose --gpu puts in the GPU build of PyTorch for it
    required_packages = None  # Python packages its environment must hold
    required_files = None  # files its snapshot must hold besides a weight file
    top_level_cache = False  # it reads its snapshot from the top of hf-cache, not hf-cache/hub
    extra_directories = None  # folders its worker adds to its import path, which its installer fetches
    borrowed_packages = None  # the Python of another environment whose packages it may borrow when its own lacks them
    min_free_ram_gb = None  # free RAM, in GB, the Lab wants before it loads the model
    sizes_install = False  # install_size() says what its Install downloads
    profiles = False  # it loads in one of several runtime profiles, which a load names; another one restarts its worker
    uses_torch = True  # its worker runs on PyTorch, so it can be asked for the graphics card
    cpu_only = None  # why the model never uses the graphics card in the Lab, for its card on the Models page
    studio = False  # it has a studio page of its own, whose takes stream through EnginePool.stream_drama3
    gpu_only = None  # why the model never runs on the CPU in the Lab, for its card on the Models page

    # Voices, takes and scenes: cast_store.py, serve.py, scene_store.py, performance_settings.py, output_license.py
    direction_refusal = None  # what a line with an acting direction is told, when the model takes none
    preset_voices = False  # a voice of it is one of the model's preset voices (identity_options)
    reference_voices = False  # a voice of it is a voice recording it clones, with its policy (reference_policy)
    reference_policy = None  # the longest voice recording it takes, why, and the sample rate it wants
    takes_transcript = False  # a voice of it keeps its recording's transcript, which each take sends
    takes_direction = False  # a take of it may carry an acting direction
    clone_check = False  # its Test clones the bundled clip, so the evaluation compares the voices
    saves_designs = False  # a take that designs a voice may be kept as a voice recording (save_voice_as)
    # A model that designs voices: the models that speak its designs afterwards, cloning the clip it made, best first
    # (POST /api/characters/from-design takes the first one installed).
    design_speakers = ()
    streams = False  # it streams its audio as it speaks (POST /api/stream)
    fixed_voices = False  # a voice of it is one or more of the model's fixed voice packs (identity_options)
    sample_voices = None  # the two preset voices of the sample scene's characters, for the one model that has it
    takes_voice_recordings = True  # it reads voice recordings from the library, not only the bundled one
    phonemizes = False  # its worker shows the phonemes it would speak (worker_phonemize)
    voice_per_language = False  # each of its voices speaks one language (the language matrix picks one per column)
    languages = None  # the languages a scene line may ask of it
    upstream_languages = None  # the languages its makers list, beyond those the Lab has checked (the language matrix)
    documented_languages = None  # the languages its documentation says were checked, beyond the scene picker's
    # What cloning an English recording does to its other languages, when the Lab has also tried another one (the language matrix).
    language_reference_note = None
    language_is_metadata = None  # why the language a line names never reaches its speech runtime (the language matrix)
    performance_defaults = None  # the settings a take uses where the line sets none
    control_ui = None  # each setting's label and bounds, for the Perform and scene forms
    output_license = None  # what its code, weights and clips allow, for each take's licence profile
    # What its card on the Models page (model_facts.py) adds about what its audio may be used for, after the catalog's licence
    # rating and reason, drawn from output_license and THIRD_PARTY_NOTICES.md; None when the rating says it all.
    output_use_note = None
    first_model = False  # the Models page marks it as a good first model (model_facts.py)
    acted_markup = None  # the tags it acts instead of saying: "square" ([laugh]) or "round" ((laugh)), for word timing
    converts = False  # it converts a recording into another voice (POST /api/convert) and never speaks text
    default_text = None  # the text its worker is given when a request has none
    generation_mode = "clone"  # what a take records as its mode; mode_for() may say otherwise

    def check_speak(self, req, pool):
        """Refuse a speak request the engine cannot take, before the worker is taken. What it answers goes to speak_params."""
        return None

    def speak_params(self, req, pool, worker, checked):
        """What the worker's generate gets besides the text."""
        return {}

    def performance_request(self, identity, settings, applied, direction, language):
        """What a take of this voice asks of speak(), besides the engine, the text and its voice recording."""
        return {}

    def own_settings(self, settings):
        """A take's settings when the model checks them itself; None leaves them to performance_settings."""
        return None

    def settle_settings(self, settings):
        """A take's settings, with the defaults filled in, as the model takes them."""
        return settings

    def reference_problem(self, seconds):
        """Why a voice recording this long will not do, or None."""
        return None

    def check_reference(self, path):
        """Refuse a voice recording the model cannot clone (resolve_reference_path)."""

    def check_prepare(self, reference_text):
        """Refuse to prepare a voice recording ahead of a take without what the model needs with it."""

    def reference_call(self, reference, reference_text, xvec_only, exaggeration):
        """What the worker's prepare_reference gets when the pool prepares a voice recording ahead of a take."""
        return {"path": str(reference), "exaggeration": exaggeration}

    def mode_for(self, backend_request):
        return self.generation_mode

    def take_record(self, voice_options):
        """What a take of this voice records about its voice, besides the voice itself."""
        return {}

    def identity_options(self, capabilities, req, controls, pool):
        """The options a voice of it keeps for good, from the request that creates it."""
        raise ValueError("This model has no voices of its own to choose from.")

    def smoke_request(self, base, loaded=None, root=None):
        """The shortest request that uses the engine's normal path, for its Test."""
        return base

    def matrix_request(self, request, clip, loaded=None, root=None):
        """The request the language matrix sends for one of its clips (language_matrix.request_for)."""
        return request

    def info(self):
        """Fields it adds to GET /api/info."""
        return {}

    def named_voices(self, loaded):
        """The model's own voices a program may speak with by name (GET /api/voices): dicts with voice_id (the model's name
        for it), label, languages and request (the fields POST /api/speak sends for it besides the engine). `loaded` is what
        the loaded checkpoint reported, or None while the model is not loaded. Read from installed files: nothing loads."""
        return []

    def voice_languages(self, engine_options):
        """The languages a Cast voice of it speaks, from the options it keeps; None leaves them to `languages`."""
        return None

    def checkpoint_missing(self, root):
        """(its checkpoint folder, the files missing from it) when its files are not a snapshot in hf-cache, else None."""
        return None

    def install_size(self, root, nvidia, card, files_bytes):
        """(download bytes, disk bytes) of a first install, when sizes_install."""
        raise NotImplementedError

    # The worker's half

    def worker_load(self, runtime, params):
        raise NotImplementedError

    def worker_prepare_reference(self, runtime, params):
        raise ValueError(f"{self.engine_id} does not take a voice recording.")

    def worker_generate(self, runtime, text, params):
        raise NotImplementedError

    def worker_generate_stream(self, runtime, params, emit_audio):
        raise ValueError("Native worker streaming is currently available only for faster-Qwen checkpoints.")

    def worker_unload(self, runtime):
        """What its own unload reports, besides the memory the worker freed."""
        return {}
