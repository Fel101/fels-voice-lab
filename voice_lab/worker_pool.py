"""Broker-side scheduler, worker lifecycle, and audio handoff for the local HTTP service."""

import contextlib
import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path

from voice_lab.worker_process import (ModelNotInstalled, WorkerCancelled, WorkerError, WorkerProcess, WorkerRequestError,
                            WorkerTimeout, WorkerUnavailable)
from voice_lab.kokoro_support import resolve_kokoro_language
from voice_lab import engine_adapters
from voice_lab.reference_paths import resolve_reference_path, REFERENCE_ROOTS_ENV, CONVERSION_SOURCE_ROOTS_ENV
from voice_lab.local_ownership import LocalOwnership
from voice_lab.job_queue import JobQueue, Ticket, WorkerBusy  # noqa: F401 (WorkerBusy is imported from here)
from voice_lab import engine_checks
from voice_lab import engine_devices
from voice_lab import fels_suite

LAB = Path(__file__).resolve().parents[1]
OUT = LAB / "out"
CATALOG_PATH = LAB / "catalog" / "engines.json"


def process_is_running(pid):
    if not pid:
        return False
    if os.name == "nt":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
        if not handle:
            return False
        try:
            return kernel32.WaitForSingleObject(handle, 0) == 0x00000102  # WAIT_TIMEOUT = still running
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


# How long a stopped worker gets to end before the Lab says it did not stop. Its launcher can be gone a moment before the
# Python it started (the runtime process), which is still letting go of the model: unloading Breeze TTS 2 once answered
# "did not stop" just before it ended, and worked when asked again (the RTX 5070 laptop, 2026-12-04).
STOP_GRACE_SECONDS = 10


def stopped(worker, runtime_pid, seconds=None):
    """True once the worker and its runtime process have both ended, after waiting up to `seconds`
    (STOP_GRACE_SECONDS); False when either still runs then."""
    deadline = time.monotonic() + (STOP_GRACE_SECONDS if seconds is None else seconds)
    while worker.alive or process_is_running(runtime_pid):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)
    return True


def drop_scratch(key, pid):
    """Remove a stopped worker's temporary-audio folder. The audio handoff deletes its own files, so the folder is
    empty; rmdir refuses anything else, and whatever a crash left behind stays for the sweep in housekeeping.py."""
    if pid:
        try:
            (OUT / "workers" / f"{key}-{pid}").rmdir()
        except OSError:
            pass


def read_catalog():
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    if catalog.get("catalog_version") != 1 or catalog.get("worker_protocol_version") != 1:
        raise RuntimeError("Unsupported engine catalog or worker protocol version.")
    engines = catalog.get("engines")
    if not isinstance(engines, list) or not engines:
        raise RuntimeError("The engine catalog is empty or malformed.")
    ids = [engine.get("id") for engine in engines]
    if len(ids) != len(set(ids)) or any(not isinstance(key, str) or not key for key in ids):
        raise RuntimeError("The engine catalog contains missing or duplicate engine IDs.")
    return catalog


# The pause between the parts of a long text that EnginePool.speak joins into one clip.
PART_PAUSE_SECONDS = 0.25

# What the Lab is doing, as the end of "Voice Lab is ...", for each kind of work in the line (job_queue.Ticket.what). The
# other apps of Fel's Studio show it while they wait for the graphics card (POST /api/unload's refusal).
DOING = {"Clip": "making a clip with {model}", "Live clip": "speaking a live clip with {model}",
         "Take": "recording a take with {model}", "Load": "loading {model}", "Model test": "testing {model}",
         "Voice recording": "preparing a voice recording for {model}", "Voice conversion": "converting a voice",
         "Pronunciation preview": "previewing a pronunciation", "Drama studio take": "recording a Drama studio take",
         "Device switch": "moving a model between the GPU and the CPU", "Unload": "unloading its models",
         "Idle unload": "unloading a model it has not used for a while"}


class GpuBusy(WorkerBusy):
    """Another app of Fel's Studio has the graphics card to itself: NPC Forge, while its One model at a time switch is on
    (contract 8). Refused at once, as a busy worker is, with code gpu_busy and the holder. A request that waits in line does
    not wait for the card, so the line stays free for work on the CPU."""

    error_code = "gpu_busy"

    def __init__(self, holder):
        sentence = fels_suite.holder_sentence(holder) if holder else "Another app has the graphics card to itself."
        super().__init__(f"{sentence} Try again when it is done.")
        self.answer_fields = {"holder": holder} if holder else {}


def designs_voice(adapter, req):
    """Whether a speak request invents its voice from a description (design mode), which comes out differently each time.
    Breeze, VoxCPM2 and Drama 3 design unless a request names another mode; Qwen VoiceDesign always does."""
    if adapter is None:
        return False
    try:
        return adapter.mode_for({"mode": "design", **req}) == "design"
    except (KeyError, TypeError):
        return False


def joined_info(infos):
    """What a clip made of several parts reports: the last part's facts, the time all of them took, when the first audio came,
    and how many parts there were. Phoneme times are left out, since each part's start from zero."""
    info = {key: value for key, value in infos[-1].items() if key != "timing"}
    totals = [part.get("total_s") for part in infos]
    if all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in totals):
        info["total_s"] = round(sum(totals), 3)
    info["first_chunk_s"] = infos[0].get("first_chunk_s")
    info["parts"] = len(infos)
    return info

class EnginePool:
    """Keep compatible model workers separate and allow one load/generation job at a time."""

    # What the service was asked for (--device, "auto" unless told) and, when it could not use what it found, why
    # (common.pick_device's notes). The service sets them; health and the Models page report them beside `device`.
    device_asked = "auto"
    device_note = None

    def __init__(self, device, idle_minutes, *, worker_factory=None, resource_check=None,
                 catalog=None, worker_timeouts=None, idle_poll_seconds=30,
                 residency_lock_path=None, reference_roots=(), conversion_source_roots=(), media_guard=None,
                 check_store=None, install_probe=None, fingerprint_probe=None, ram_needs=None, ram_probe=None,
                 device_store=None, build_probe=None, gpu_lock=None):
        self.device = device
        self.catalog = catalog or read_catalog()
        self.entries = {entry["id"]: entry for entry in self.catalog["engines"]}
        self.api_entries = {key: value for key, value in self.entries.items()
                            if value.get("integration", {}).get("service_api") is True}
        self.workers = {}
        self.last_used = time.time()
        self.idle = idle_minutes * 60
        self.worker_factory = worker_factory
        self.resource_check = resource_check
        self.worker_timeouts = worker_timeouts or {}
        self.idle_poll_seconds = idle_poll_seconds
        self.reference_roots = tuple(Path(root).expanduser().resolve() for root in reference_roots)
        self.conversion_source_roots = tuple(Path(root).expanduser().resolve() for root in conversion_source_roots)
        self.media_guard = media_guard  # Called with each resolved reference path; Cast uses it to refuse retired recordings.
        self.check_store = check_store  # Optional EngineCheckStore for check results and clip timings.
        self.install_probe = install_probe or (lambda entry: engine_checks.installation(entry, LAB))
        # Names the model pin and installed packages a check was made against; a stored check is out of date once they change.
        self.fingerprint_probe = fingerprint_probe or (lambda entry: engine_checks.engine_fingerprint(entry, LAB))
        # The free RAM in GB the Lab wants before it loads each engine, and a call that reports this computer's RAM. The Models
        # page shows them on the cards; neither changes what a load does (resource_check does that).
        self.ram_needs = dict(ram_needs or {})
        self.ram_probe = ram_probe
        # Each engine's GPU or CPU choice from its card (engine_devices.EngineDeviceStore), the PyTorch build its environment
        # holds, and whether the app can install a GPU build of it here: (ok, reason). serve.py sets gpu_install to the
        # installer's answer once both exist.
        self.device_store = device_store
        self.build_probe = build_probe or self._torch_build
        self.gpu_install = None
        # One load, clip, test or install at a time; the others wait in line or are refused (job_queue.py).
        self._queue = JobQueue()
        self._context = threading.local()  # the current request's place in line, from queued()
        self._hold_ticket = None
        # Model residency, not just individual calls, is exclusive across local services.
        lock_path = residency_lock_path or (OUT / "runtime-locks" / "model-residency.lock")
        self._residency = LocalOwnership(lock_path) if worker_factory is None or residency_lock_path else None
        # The GPU lock of Fel's Studio (fels_suite.GpuLock), held shared while a model is on the graphics card, so NPC Forge's
        # One model at a time knows to wait for it. The model lock above stays: it keeps two copies of the Lab apart.
        self._gpu = gpu_lock if gpu_lock is not None else fels_suite.GpuLock("voice-lab") if worker_factory is None else None
        self._state_lock = threading.RLock()
        self._starting_workers = set()
        self._closed = threading.Event()
        self._last_error = None
        self._last_unload = []
        self._reaper = threading.Thread(target=self._reap_idle, name="voice-worker-reaper", daemon=True)
        self._reaper.start()

    @property
    def busy(self):
        return self._queue.busy

    @contextlib.contextmanager
    def queued(self, request_id=None, what=None, wait_seconds=0, priority="normal", alive=None):
        """Within this block, work this thread asks of the pool takes its place in line as this request: its id (for
        cancel_request), what it is, how long it will wait (0 refuses at once with WorkerBusy, as before), its priority
        ("low" for scene batch rows), and a function that says whether its caller is still there."""
        previous = getattr(self._context, "spec", None)
        self._context.spec = {"request_id": request_id, "what": what, "wait_seconds": wait_seconds,
                              "priority": priority, "alive": alive}
        try:
            yield
        finally:
            self._context.spec = previous

    def queue(self):
        """What is running and what is waiting, in order (GET /api/queue)."""
        return self._queue.snapshot()

    def cancel_request(self, request_id):
        """Take a waiting request out of the line, or stop a running one by ending its model's process. Answers "waiting" or
        "running"; raises KeyError when no request has that id, ValueError when the running one cannot be stopped."""
        return self._queue.cancel(request_id)

    def _resolve_reference_path(self, key, path):
        resolved = resolve_reference_path(key, path, extra_roots=self.reference_roots)
        if self.media_guard is not None:
            self.media_guard(resolved)
        return resolved

    @property
    def loaded(self):
        with self._state_lock:
            return sorted(key for key, record in self.workers.items() if record["loaded"])

    def loaded_model_info(self, key):
        """Return the last checkpoint-discovered metadata without loading a new worker."""
        with self._state_lock:
            record = self.workers.get(key)
            if not record or not record.get("loaded"):
                return None
            return dict(record.get("load_result") or {})

    @staticmethod
    def _torch_build(entry):
        try:
            return engine_devices.torch_build(LAB, entry)
        except (KeyError, TypeError):    # a catalog entry without a runtime, as in some tests
            return None, None

    def device_for(self, key):
        """The device a worker for this engine is asked for: the service's, unless the engine's card keeps it on the CPU or its
        environment holds the CPU build of PyTorch (see engine_devices). Phonon and Drama 3 keep the service's device."""
        if self.device != "cuda" or key in engine_devices.CPU_ONLY or key in engine_devices.GPU_ONLY or key not in self.entries:
            return self.device
        if self.device_store is not None and self.device_store.get(key) == "cpu":
            return "cpu"
        build, _version = self.build_probe(self.entries[key])
        return "cpu" if build == "cpu" else "cuda"

    def device_facts(self, entry, installed):
        """What an engine's card shows on its GPU/CPU switch: engine_devices.device_facts for this service."""
        gpu_install = self.gpu_install(entry["id"]) if self.gpu_install else (
            False, "The app cannot install a GPU build of this model here.")
        build, _version = self.build_probe(entry) if installed else (None, None)
        choice = self.device_store.get(entry["id"]) if self.device_store is not None else None
        return engine_devices.device_facts(entry["id"], service_device=self.device, installed=installed, build=build,
                                           choice=choice, gpu_install=gpu_install)

    def choose_device(self, key, choice):
        """Keep an engine on the CPU ("cpu") or let it use the graphics card ("gpu") from its next load, as its card's switch
        says. A loaded model is unloaded so that the next request loads it on the new device. Raises ValueError for an engine
        that cannot be switched, and WorkerBusy while a load, a clip, a test or an install holds the worker."""
        self._require_api_engine(key)
        if choice not in engine_devices.CHOICES:
            raise ValueError("Choose gpu or cpu.")
        if key in engine_devices.CPU_ONLY:
            raise ValueError(engine_devices.CPU_ONLY[key])
        if key in engine_devices.GPU_ONLY:
            raise ValueError(engine_devices.GPU_ONLY[key])
        if choice == "gpu" and self.device != "cuda":
            raise ValueError(engine_devices.NO_GPU)
        if self.device_store is None:
            raise ValueError("This service does not keep device choices.")
        self._acquire_job(what="Device switch", can_stop=False)
        try:
            self.device_store.set(key, choice)
            with self._state_lock:
                loaded = key in self.workers
            if loaded:
                self._unload_locked()
                self.last_used = time.time()
        finally:
            self._release_job()
        return {"engine": key, "choice": choice, "device": self.device_for(key), "unloaded": loaded}

    def _new_worker(self, key, entry):
        if self.worker_factory is not None:
            return self.worker_factory(entry)
        python_path = LAB / entry["runtime"]["python"]
        if not python_path.is_file():
            raise WorkerUnavailable(f"Configured Python environment is missing for {key}: {python_path}")
        command = [str(python_path), "-u", "-m", "voice_lab.engine_worker", "--engine", key, "--device", self.device_for(key)]
        env = os.environ.copy()
        # Replace any inherited allowlist; only this service's configured roots apply.
        env[REFERENCE_ROOTS_ENV] = json.dumps([str(root) for root in self.reference_roots])
        env[CONVERSION_SOURCE_ROOTS_ENV] = json.dumps([str(root) for root in self.conversion_source_roots])
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env.setdefault("HF_HOME", str(LAB / "hf-cache"))
        env.setdefault("PYTHONIOENCODING", "utf-8")
        log_dir = OUT / "logs" / "workers" / key
        log_path = log_dir / f"worker-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.log"
        return WorkerProcess(command, log_path, cwd=LAB, env=env, timeouts=self.worker_timeouts)

    def _record_clip(self, key, info, samples, sample_rate):
        """Add one finished clip's own generation time to the speed table."""
        if self.check_store is None or not isinstance(info, dict):
            return
        total = info.get("total_s")
        if isinstance(total, bool) or not isinstance(total, (int, float)) or not samples or not sample_rate:
            return
        self.check_store.record_clip(key, engine_checks.clip_device(info, self.device_for(key)), total, samples / sample_rate)

    def _require_api_engine(self, key):
        if not isinstance(key, str) or key not in self.api_entries:
            if isinstance(key, str) and key in self.entries:
                raise ValueError(f"Engine {key!r} is catalog-only; it is not enabled by this service.")
            raise ValueError(f"Unknown engine {key!r}.")

    def _raise_with_install_pointer(self, entry, exc):
        """Re-raise a failure to bring an engine up. When the engine has a launcher and its files are missing, the same
        kind of error leads with a sentence saying where to install it, so the first thing someone who has not installed it
        sees says what to do, and is ModelNotInstalled, which the HTTP API answers with 503."""
        pointer = None
        if isinstance(exc, WorkerError):
            try:
                pointer = engine_checks.install_pointer(entry, self.install_probe)
            except Exception:
                pass  # a probe that fails must not hide the error it would have explained
        if pointer:
            raise ModelNotInstalled(f"{pointer} {exc}") from exc
        raise exc

    def _ensure_loaded_locked(self, key, load_params=None):
        if self._closed.is_set():
            raise WorkerUnavailable("Voice service is shutting down.")
        self._require_api_engine(key)
        if self._residency and not self._residency.acquire():
            raise WorkerBusy("Another voice-lab service owns the model worker. Unload its model or wait for idle unload.")
        entry = self.api_entries[key]
        load_params = dict(load_params or {})
        record = self.workers.get(key)
        if record and record["loaded"] and record["worker"].alive:
            requested_profile = load_params.get("profile")
            if requested_profile is None or record.get("profile") == requested_profile:
                return record["worker"]
        on_gpu = self._on_gpu(key, load_params)
        if on_gpu:
            self._take_gpu(key)
        if record:
            self._discard_locked(key, record["worker"], release_ownership=False)
        if self.workers:
            self._unload_locked(release_ownership=False)
        if not on_gpu and self._gpu is not None:
            self._gpu.release()  # the model before it was on the graphics card; this one is not
        try:
            if self.resource_check:
                self.resource_check(key)
            worker = self._new_worker(key, entry)
        except Exception as exc:
            self._let_go()
            self._raise_with_install_pointer(entry, exc)
        with self._state_lock:
            if self._closed.is_set():
                worker.close(force=True)
                self._let_go()
                raise WorkerUnavailable("Voice service is shutting down.")
            self._starting_workers.add(worker)
        try:
            worker.start()
            result = worker.call("load", **load_params)
        except Exception as exc:
            with self._state_lock:
                self._starting_workers.discard(worker)
            worker.close(force=True)
            failed_pid = getattr(worker, "runtime_pid", None) or worker.pid
            if worker.alive or process_is_running(failed_pid):
                with self._state_lock:
                    self.workers[key] = {"worker": worker, "loaded": False,
                        "runtime_pid": failed_pid, "profile": None, "load_result": {}, "last_result": {}}
            else:
                self._let_go()
            self._last_error = {"engine": key, "message": "worker failed to start/load", "log": str(getattr(worker, "log_path", ""))}
            self._raise_with_install_pointer(entry, exc)
        with self._state_lock:
            self._starting_workers.discard(worker)
            shutting_down = self._closed.is_set()
            if not shutting_down:
                self.workers[key] = {"worker": worker, "loaded": True,
                                     "runtime_pid": result.get("pid", worker.pid),
                                     "profile": result.get("profile", load_params.get("profile")),
                                     "load_result": result, "last_result": result}
        if shutting_down:
            worker.close(force=True)
            raise WorkerUnavailable("Voice service shut down while the worker was loading.")
        self._last_error = None
        return worker

    def _discard_locked(self, key, worker, release_ownership=True):
        with self._state_lock:
            current = self.workers.get(key)
        worker.close(force=True)
        runtime_pid = (current or {}).get("runtime_pid") or getattr(worker, "runtime_pid", None) or worker.pid
        if not stopped(worker, runtime_pid):
            raise WorkerUnavailable(f"Worker {key} did not stop; model ownership is retained until its process exits.")
        drop_scratch(key, runtime_pid)
        with self._state_lock:
            if current and self.workers.get(key) is current and current["worker"] is worker:
                del self.workers[key]
        if release_ownership and not self.workers:
            self._let_go()

    def _let_go(self):
        """No model is loaded any more: let go of the model lock and of the GPU lock of Fel's Studio."""
        if self._residency:
            self._residency.release()
        if self._gpu is not None:
            self._gpu.release()

    def _on_gpu(self, key, load_params=None):
        """Whether this engine's worker would put its model on the graphics card, so it holds the GPU lock while loaded."""
        return (self.device == "cuda" and key not in engine_devices.CPU_ONLY and self.device_for(key) == "cuda"
                and not (load_params or {}).get("cpu_only"))

    def _take_gpu(self, key):
        """Hold the GPU lock shared for this engine's model, or refuse at once with GpuBusy while another app has the card
        to itself or is clearing it (gpu/alone.json). Held already, it only says which model is loaded now. A refusal
        leaves loaded what was loaded, and lets go of the model lock when nothing is."""
        if self._gpu is None or self._gpu.acquire(self.entries[key].get("name") or key, timeout=0):
            return
        holder = self._gpu.alone_wanted() or next((entry for entry in self._gpu.holders() if entry.get("alone")), None)
        if not self.workers:
            self._let_go()
        raise GpuBusy(holder)

    @property
    def holds_gpu(self):
        """True while a model of this service is on the graphics card, holding the GPU lock of Fel's Studio."""
        return self._gpu is not None and self._gpu.held

    def gpu_state(self):
        """The GPU lock of Fel's Studio, for GET /api/gpu and the page's light: who holds it, shared or alone, who wants it
        alone, and whether this service holds it."""
        status = fels_suite.gpu_status(self._gpu.environ if self._gpu is not None else None)
        here = (self._gpu.app, self._gpu.pid) if self._gpu is not None else None

        def shown(item):
            if item is None:
                return None
            entry = {key: item.get(key) for key in ("app", "pid", "what", "since")}
            entry["alone"] = bool(item.get("alone", True))  # alone.json's entry is always alone
            entry["name"] = fels_suite.short_name(item["app"])
            entry["this_service"] = (item["app"], item["pid"]) == here
            return entry

        return {"device": self.device, "held": self.holds_gpu, "holders": [shown(item) for item in status["holders"]],
                "alone": shown(status["alone"])}

    def doing(self):
        """What the model worker is doing now, as the end of "Voice Lab is ...", or None when it is free."""
        running = self._queue.running
        if running is None:
            return None
        if running.doing:
            return running.doing
        what = running.what or ""
        model = (self.entries.get(running.engine) or {}).get("name") or "a model"
        if running.priority == "low":
            return f"speaking a line of a scene with {model}"
        phrase = DOING.get(what)
        return phrase.format(model=model) if phrase else f"busy with model work ({what or 'unnamed'})"

    @staticmethod
    def _refusal(running):
        if running is not None and running.held_for:
            return f"The model worker is busy while {running.held_for}."
        return "The model worker is busy with another load or generation request."

    def _acquire_job(self, engine=None, what="Model work", can_stop=True):
        """Take the worker for this thread's request, in its place in line (see queued()). The ticket's stop ends the
        engine's process, so cancel_request can stop it while it runs."""
        spec = getattr(self._context, "spec", None) or {}
        ticket = Ticket(spec.get("request_id"), spec.get("what") or what, priority=spec.get("priority") or "normal",
                        engine=engine, can_stop=can_stop and engine is not None, alive=spec.get("alive"))
        self._queue.take(ticket, spec.get("wait_seconds") or 0, refusal=self._refusal)
        if ticket.can_stop:
            ticket.stop = lambda: self._stop_ticket(ticket)
        stack = getattr(self._context, "tickets", None)
        if stack is None:
            stack = self._context.tickets = []
        stack.append(ticket)
        return ticket

    def _release_job(self):
        """Give the worker back. Called in a finally block: when the request was stopped (cancel_request) and is failing
        because its process was ended, it ends as WorkerCancelled (499) instead of the error the ended process caused."""
        ticket = self._context.tickets.pop()
        self._queue.finish(ticket)
        failing = sys.exc_info()[1]
        if ticket.cancelled and failing is not None and not isinstance(failing, WorkerCancelled):
            self._last_error = {"engine": ticket.engine, "message": "stopped by request; the next request loads the model again"}
            raise WorkerCancelled("Stopped. The model will load again for the next request.") from failing

    def _stop_ticket(self, ticket):
        """End the processes of the request that holds the worker: the engine's worker, or one still starting."""
        with self._state_lock:
            owned = list(self._starting_workers)
            record = self.workers.get(ticket.engine)
            if record:
                owned.append(record["worker"])
        for worker in owned:
            worker.close(force=True)

    def hold(self, reason, request_id=None, doing=None):
        """Keep every load, test and clip out while something long changes what is installed, such as an install from the
        Models page. `reason` finishes the sentence "The model worker is busy while ..." in the refusals, and the queue shows it
        to those waiting; `doing` finishes "Voice Lab is ..." (doing()). Raises WorkerBusy at once when a request already
        holds the worker; release_hold() gives it back."""
        ticket = Ticket(request_id, "Install", can_stop=False)
        ticket.held_for = reason
        ticket.doing = doing or "installing or removing a model"
        self._queue.take(ticket, 0, refusal=self._refusal)
        self._hold_ticket = ticket

    def release_hold(self):
        ticket, self._hold_ticket = self._hold_ticket, None
        if ticket is not None:
            self._queue.finish(ticket)

    def load(self, key, profile=None):
        self._acquire_job(key, "Load")
        try:
            self.last_used = time.time()
            load_params = {"profile": profile or "eager"} if getattr(engine_adapters.get(key), "profiles", False) else None
            worker = self._ensure_loaded_locked(key, load_params)
            record = self.workers[key]
            result = record.get("load_result") or {}
            return {"engine": key, "loaded": True, "worker_pid": record.get("runtime_pid"),
                    "launcher_pid": worker.pid,
                    "sample_rate": result.get("sample_rate"), "load_seconds": result.get("load_seconds"),
                    "memory": result.get("memory", {}), "profile": record.get("profile"),
                    "backend": result.get("backend"),
                    "checkpoint_revision": result.get("checkpoint_revision"),
                    "checkpoint": result.get("checkpoint"),
                    "runtime_identity": result.get("runtime_identity"),
                    "supported_speakers": result.get("supported_speakers", []),
                    "supported_languages": result.get("supported_languages", [])}
        finally:
            self._release_job()

    def check(self, key):
        """Ask whether one engine can speak now on this device: its files first, then a real load and one short clip."""
        self._require_api_engine(key)
        entry = self.api_entries[key]
        if entry.get("integration", {}).get("task_only") is True:
            raise ValueError("Voice conversion is a source-audio task with no speech check; use Voice conversion.")
        installed = self.install_probe(entry)
        device = self.device_for(key)
        if not installed["installed"]:
            return {"status": "not_installed", "device": device, "missing": installed["missing"],
                    "checked_at": engine_checks.utc_now()}
        fingerprint = self.fingerprint_probe(entry)  # taken before the load, so it names what the check ran against
        try:
            loaded = self.load(key)
            wav, sample_rate, info = self.speak(engine_checks.smoke_request(key, loaded, root=LAB))
        except WorkerBusy:
            raise
        except Exception as exc:
            record = engine_checks.check_record(status="failed", device=device,
                                                reason=engine_checks.failure_reason(exc), fingerprint=fingerprint)
        else:
            problem = engine_checks.audible(wav, sample_rate)
            record = engine_checks.check_record(
                status="failed" if problem else "passed", device=device,
                ran_on=engine_checks.clip_device(info, device), reason=problem,
                load_seconds=loaded.get("load_seconds"), total_s=info.get("total_s"),
                audio_seconds=wav.size / sample_rate, fingerprint=fingerprint)
        if self.check_store is not None:
            self.check_store.record_check(key, device, record)
        return record

    def engine_status(self):
        """Installed, usable and measured state for every catalog engine, with each one's GPU/CPU switch. Reads files and
        stored results only."""
        status = engine_checks.status_payload(self.entries, device=self.device, busy=self.busy,
                                              store=self.check_store, probe=self.install_probe,
                                              fingerprint_of=self.fingerprint_probe, ram_needs=self.ram_needs,
                                              ram=self.ram_probe() if self.ram_probe else None,
                                              device_of=self.device_facts)
        return {**status, "device_asked": self.device_asked, "device_note": self.device_note}

    def phonemize(self, text, language="English"):
        """The phonemes Kokoro would speak for a text. Kokoro's language rules live in its own environment, so its worker
        answers, and it is loaded first when it is not already. A text or language it cannot take is refused here, before
        any worker starts."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Text must contain at least one non-whitespace character.")
        if len(text) > 1200:
            raise ValueError("Keep it under 1200 characters.")
        resolve_kokoro_language(language, [])
        key = engine_adapters.only("phonemizes")
        self._acquire_job(key, "Pronunciation preview")
        try:
            self.last_used = time.time()
            worker = self._ensure_loaded_locked(key)
            return worker.call("phonemize", text=text, language=language)
        except ModelNotInstalled:
            raise  # nothing was running to discard, and its error says what to do
        except (WorkerUnavailable, WorkerTimeout):
            record = self.workers.get(key)
            if record:
                self._discard_locked(key, record["worker"])
            raise
        finally:
            self._release_job()

    def prepare_reference(self, key, path, *, exaggeration=0.5, profile=None,
                          reference_text="", xvec_only=False):
        self._acquire_job(key, "Voice recording")
        try:
            self.last_used = time.time()
            self._require_api_engine(key)
            if self.api_entries[key].get("capabilities", {}).get("voice_cloning", {}).get("status") == "unsupported":
                raise ValueError(f"Engine {key!r} does not support reference audio.")
            reference = self._resolve_reference_path(key, path)
            if engine_adapters.get(key) is not None:
                engine_adapters.get(key).check_prepare(reference_text)
            load_params = {"profile": profile or "eager"} if getattr(engine_adapters.get(key), "profiles", False) else None
            worker = self._ensure_loaded_locked(key, load_params)
            adapter = engine_adapters.get(key)
            if adapter is not None:
                return worker.call("prepare_reference",
                                   **adapter.reference_call(reference, reference_text, xvec_only, exaggeration))
            return worker.call("prepare_reference", path=str(reference), exaggeration=exaggeration)
        except ModelNotInstalled:
            raise  # nothing was running to discard, and its error says what to do
        except (WorkerUnavailable, WorkerTimeout):
            record = self.workers.get(key)
            if record:
                self._discard_locked(key, record["worker"])
            raise
        finally:
            self._release_job()

    def speak(self, req):
        """One clip of the request's text, as (samples, sample rate, info). Text longer than one part (1,200 characters) is
        split where Scenes splits a long line, spoken part by part in this one turn of the model worker and joined with a
        short pause, up to a scene line's 10,000 characters. Between parts the request stops when it was cancelled or its
        caller has gone; a voice invented from a description is refused, since it would change from part to part."""
        if not isinstance(req, dict):
            raise ValueError("Request body must be a JSON object.")
        key = req.get("engine", engine_adapters.DEFAULT_ENGINE)
        self._require_api_engine(key)
        adapter = engine_adapters.get(key)
        if adapter is not None and adapter.converts:
            raise ValueError("Chatterbox Voice Conversion is a source-audio task; use POST /api/convert.")
        text = req.get("text") or ""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Type something to say.")
        from voice_lab.scene_store import MAX_LINE_TEXT, MAX_SEGMENT_TEXT, segment_text  # the service has it loaded already
        if len(text) > MAX_LINE_TEXT:
            raise ValueError(f"Keep it to {MAX_LINE_TEXT:,} characters; send longer text in pieces.")
        parts = segment_text(text, MAX_SEGMENT_TEXT)
        if len(parts) > 1 and designs_voice(adapter, req):
            raise ValueError(f"Text over {MAX_SEGMENT_TEXT:,} characters is spoken in parts, and a voice invented from a "
                             "description would change from one part to the next. Keep the text to "
                             f"{MAX_SEGMENT_TEXT:,} characters, or save the voice (save_voice_as) and speak as that recording.")
        # What the engine's adapter checks before the worker is taken, and hands to speak_params() after.
        checked = adapter.check_speak(req, self) if adapter is not None else None
        ticket = self._acquire_job(key, "Clip")
        output_file = None
        try:
            self.last_used = time.time()
            profile = str(req.get("profile", "eager") or "eager") if adapter is not None and adapter.profiles else None
            load_params = {"profile": profile} if profile is not None else None
            worker = self._ensure_loaded_locked(key, load_params)
            own = adapter.speak_params(req, self, worker, checked) if adapter is not None else {}
            runtime_pid = self.workers[key].get("runtime_pid", worker.pid)
            worker_root = OUT / "workers" / f"{key}-{runtime_pid}"
            worker_root.mkdir(parents=True, exist_ok=True)
            import numpy as np
            pieces, rate, infos = [], None, []
            for number, part in enumerate(parts, 1):
                if number > 1 and (ticket.cancelled or (ticket.alive is not None and not ticket.alive())):
                    raise WorkerCancelled(f"Stopped after part {number - 1} of {len(parts)}.")
                params = {"text": part}
                params.update(own)
                output_file = worker_root / f"{uuid.uuid4().hex}.npy"
                result = worker.call("generate", output_file=str(output_file), **params)
                reported_path = Path(result.get("audio_file", "")).resolve()
                if reported_path != output_file.resolve() or not reported_path.is_file():
                    raise WorkerUnavailable("Worker returned an invalid temporary audio path.")
                wav = np.load(reported_path, allow_pickle=False)
                if wav.ndim != 1 or wav.size == 0 or not np.isfinite(wav).all():
                    raise WorkerRequestError("Worker returned invalid audio samples.")
                output_file.unlink(missing_ok=True)
                output_file = None
                if rate is not None and int(result["sample_rate"]) != rate:
                    raise WorkerRequestError("The parts of the text came back at different sample rates.")
                rate = int(result["sample_rate"])
                self.last_used = time.time()
                self.workers[key]["last_result"] = result
                infos.append(result.get("info") or {})
                self._record_clip(key, infos[-1], wav.size, rate)
                pieces.append(wav.astype(np.float32, copy=False))
            self._last_error = None
            info = infos[0]
            if len(pieces) > 1:
                pause = np.zeros(round(rate * PART_PAUSE_SECONDS), dtype=np.float32)
                pieces = [piece for index, clip in enumerate(pieces) for piece in ((pause, clip) if index else (clip,))]
                info = joined_info(infos)
            from voice_lab.evaluation_diagnostics import with_headroom  # a clip at full scale would be cut off when written
            return with_headroom(np.concatenate(pieces)), rate, info
        except ModelNotInstalled:
            raise  # nothing was running to discard, and its error says what to do
        except (WorkerUnavailable, WorkerTimeout):
            record = self.workers.get(key)
            if record:
                self._discard_locked(key, record["worker"])
            self._last_error = {"engine": key, "message": "worker exited or timed out; next request will restart it"}
            raise
        finally:
            if output_file is not None:
                try:
                    output_file.unlink(missing_ok=True)
                except OSError:
                    pass
            self._release_job()

    def stream_drama3(self, req, references, on_audio, cancel):
        """CPU production path, with owned-worker cancellation during load or prefill."""
        from voice_lab.drama3_production import script
        from voice_lab.drama3_runtime import controls
        key = engine_adapters.only("studio")  # the engine the Drama studio speaks with
        script(req['text'])
        controls(req.get('settings'))
        refs=[{'path':str(self._resolve_reference_path(key,ref['path'])),
               'text':ref['text'],'speaker':ref['speaker']} for ref in references]
        self._acquire_job(key, 'Drama studio take')
        watching=threading.Event()
        def watch():
            while not watching.wait(.1):
                if cancel.is_set():
                    with self._state_lock:
                        owned=list(self._starting_workers)
                        record=self.workers.get(key)
                        if record:owned.append(record['worker'])
                    for worker in owned:worker.close(force=True)
                    return
        monitor=threading.Thread(target=watch,daemon=True);monitor.start()
        try:
            if cancel.is_set():raise WorkerCancelled('Take stopped.')
            worker=self._ensure_loaded_locked(key,{'cpu_only':True})
            worker.timeouts['generate_stream']=3600
            def chunk(packet):
                if cancel.is_set():return False
                on_audio(packet['pcm'],packet['sample_rate'])
                return True
            result=worker.call_stream('generate_stream',chunk,text=req['text'],references=refs,
                mode='cast' if refs else 'design',cpu_only=True,direction=req.get('direction',''),
                voice_description=req.get('description',''),**controls(req.get('settings')))
            return result
        finally:
            watching.set();monitor.join(6)
            try:self._unload_locked()
            finally:self._release_job()

    def stream_qwen(self, req, on_start, on_chunk):
        """Stream a faster-Qwen native generator through the existing serialized worker."""
        if not isinstance(req, dict):
            raise ValueError("Request body must be a JSON object.")
        key = req.get("engine", "")
        self._require_api_engine(key)
        adapter = engine_adapters.get(key)
        if adapter is None or not adapter.streams:
            raise ValueError("Native streaming is currently available only for faster-Qwen checkpoints.")
        adapter.check_mode(req)
        mode = adapter.mode
        text = req.get("text") or ""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Type something to say.")
        if len(text) > 1200:
            raise ValueError("Keep it under 1200 characters (split long replies into sentences).")
        adapter.check_speak(req, self)
        if not callable(on_start) or not callable(on_chunk):
            raise TypeError("Streaming start and chunk callbacks must be callable.")
        params = {"text": text.strip(), **adapter.request_params(req, self)}
        reference = params.get("reference_path")

        self._acquire_job(key, "Live clip")
        try:
            self.last_used = time.time()
            worker = self._ensure_loaded_locked(key)
            load = self.workers[key].get("load_result") or {}
            on_start({"engine": key, "mode": mode, "sample_rate": int(load.get("sample_rate") or 24000),
                      "streaming_kind": "native_generator", "sample_format": "pcm_s16le"})
            result = worker.call_stream("generate_stream", on_chunk, **params)
            if reference is not None:
                result.setdefault("reference_path", str(reference))
            self.last_used = time.time()
            self.workers[key]["last_result"] = result
            self._last_error = None
            self._record_clip(key, result, result.get("sample_count"), result.get("sample_rate"))
            return result
        except WorkerCancelled as exc:
            record = self.workers.get(key)
            if record:
                self._discard_locked(key, record["worker"])
            self._last_error = {"engine": key, "message": "stream cancelled; next request will restart the worker"}
            raise exc
        except ModelNotInstalled:
            raise  # nothing was running to discard, and its error says what to do
        except (WorkerUnavailable, WorkerTimeout):
            record = self.workers.get(key)
            if record:
                self._discard_locked(key, record["worker"])
            self._last_error = {"engine": key, "message": "worker exited or timed out; next request will restart it"}
            raise
        finally:
            self._release_job()

    def convert(self, source_path, target_reference_path):
        """Run the isolated Chatterbox VC task with distinct source and target assets."""
        key = engine_adapters.only("converts")
        self._require_api_engine(key)
        if str(source_path) == str(target_reference_path):
            raise ValueError("Source performance and target voice reference must be separate files.")
        self._acquire_job(key, "Voice conversion")
        output_file = None
        try:
            self.last_used = time.time()
            worker = self._ensure_loaded_locked(key)
            runtime_pid = self.workers[key].get("runtime_pid", worker.pid)
            worker_root = OUT / "workers" / f"{key}-{runtime_pid}"
            worker_root.mkdir(parents=True, exist_ok=True)
            output_file = worker_root / f"{uuid.uuid4().hex}.npy"
            result = worker.call("generate", source_path=str(source_path),
                                 target_reference_path=str(target_reference_path),
                                 output_file=str(output_file))
            reported_path = Path(result.get("audio_file", "")).resolve()
            if reported_path != output_file.resolve() or not reported_path.is_file():
                raise WorkerUnavailable("Voice conversion worker returned an invalid temporary audio path.")
            import numpy as np
            wav = np.load(reported_path, allow_pickle=False)
            if wav.ndim != 1 or wav.size == 0 or not np.isfinite(wav).all():
                raise WorkerRequestError("Voice conversion worker returned invalid audio samples.")
            self.last_used = time.time()
            self.workers[key]["last_result"] = result
            self._last_error = None
            info = result.get("info") or {}
            self._record_clip(key, info, wav.size, int(result["sample_rate"]))
            from voice_lab.evaluation_diagnostics import with_headroom  # a clip at full scale would be cut off when written
            return with_headroom(wav.astype(np.float32, copy=False)), int(result["sample_rate"]), info
        except ModelNotInstalled:
            raise  # nothing was running to discard, and its error says what to do
        except (WorkerUnavailable, WorkerTimeout):
            record = self.workers.get(key)
            if record:
                self._discard_locked(key, record["worker"])
            self._last_error = {"engine": key, "message": "worker exited or timed out; next request will restart it"}
            raise
        finally:
            if output_file is not None:
                try:
                    output_file.unlink(missing_ok=True)
                except OSError:
                    pass
            self._release_job()

    def _unload_locked(self, release_ownership=True):
        with self._state_lock:
            current = list(self.workers.items())
        unloaded = []
        for key, record in current:
            worker = record["worker"]
            result = None
            try:
                if worker.alive and record["loaded"]:
                    result = worker.call("unload")
                    record["loaded"] = False
                worker.close(force=False)
            except Exception:
                worker.close(force=True)
            runtime_pid = record.get("runtime_pid", worker.pid)
            stopped(worker, runtime_pid)
            unloaded.append({"engine": key, "pid": runtime_pid, "launcher_pid": worker.pid,
                             "process_alive": worker.alive, "runtime_process_alive": process_is_running(runtime_pid),
                             "memory_release": result})
            if worker.alive or process_is_running(runtime_pid):
                self._last_unload = unloaded
                raise WorkerUnavailable(f"Worker {key} did not stop; cannot admit another model while its process is alive.")
            drop_scratch(key, runtime_pid)
            with self._state_lock:
                if self.workers.get(key) is record:
                    del self.workers[key]
        self._last_unload = unloaded
        if release_ownership:
            self._let_go()

    def unload_held(self):
        """Unload every model while hold() keeps the worker, as uninstalling one does before it deletes the model's files."""
        if self._hold_ticket is None:
            raise RuntimeError("unload_held() needs the hold.")
        self._unload_locked()

    def unload(self):
        self._acquire_job(what="Unload", can_stop=False)
        try:
            self._unload_locked()
            self.last_used = time.time()
        finally:
            self._release_job()

    def health(self):
        with self._state_lock:
            workers = []
            for key, record in self.workers.items():
                worker = record["worker"]
                last = record.get("last_result") or {}
                runtime_pid = record.get("runtime_pid", worker.pid)
                workers.append({"engine": key, "pid": runtime_pid, "launcher_pid": worker.pid,
                                "process_alive": worker.alive,
                                "runtime_process_alive": process_is_running(runtime_pid),
                                "model_loaded": bool(record["loaded"] and worker.alive),
                                "profile": record.get("profile"),
                                "load_seconds": (record.get("load_result") or {}).get("load_seconds"),
                                # where the model really is: the CPU when the worker's PyTorch cannot use the card
                                "device": (record.get("load_result") or {}).get("device"),
                                "memory": last.get("memory", {}),
                                "model_info": {key: value for key, value in (record.get("load_result") or {}).items()
                                               if key in {"backend", "checkpoint", "checkpoint_revision", "mode",
                                                          "supported_speakers", "supported_languages", "runtime_identity"}},
                                "log_path": str(worker.log_path)})
        return {"status": "busy" if self.busy else "ready", "busy": self.busy,
                "device": self.device, "device_asked": self.device_asked, "device_note": self.device_note,
                "workers": sorted(workers, key=lambda item: item["engine"]),
                "last_worker_error": self._last_error, "last_unload": self._last_unload}

    def _reap_idle(self):
        while not self._closed.wait(self.idle_poll_seconds):
            if not self.idle or time.time() - self.last_used <= self.idle:
                continue
            ticket = Ticket(None, "Idle unload", can_stop=False)
            try:
                self._queue.take(ticket, 0)
            except WorkerBusy:
                continue
            try:
                if time.time() - self.last_used > self.idle and self.workers:
                    print("Idle: unloading and stopping voice model workers.", flush=True)
                    try:
                        self._unload_locked()
                    except WorkerError as exc:
                        self._last_error = {"message": str(exc)}
            finally:
                self._queue.finish(ticket)

    def close(self):
        if self._closed.is_set():
            return
        self._closed.set()
        with self._state_lock:
            workers = [record["worker"] for record in self.workers.values()]
            workers.extend(self._starting_workers)
            scratch = [(key, record.get("runtime_pid", record["worker"].pid)) for key, record in self.workers.items()]
            self.workers.clear()
            self._starting_workers.clear()
        # Force-stop only Popen handles created and owned by this pool, even during startup or a long request.
        for worker in set(workers):
            worker.close(force=True)
        for key, pid in scratch:
            drop_scratch(key, pid)
        self._let_go()
