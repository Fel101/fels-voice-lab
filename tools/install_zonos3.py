"""Install ZONOS3-Mini on the CPU: the program that runs it and the pinned model files, then a speech check.

    .venv\\Scripts\\python.exe tools\\install_zonos3.py
    .venv\\Scripts\\python.exe tools\\install_zonos3.py --dry-run
    .venv\\Scripts\\python.exe tools\\install_zonos3.py --yes

It prints what it will do and asks before it changes anything (--yes accepts the plan, --dry-run only shows it). Run it with
the lab's own Python, which setup.bat creates; tools\\setup-zonos3.bat does that for you. Nothing is installed with pip.
Zyphra publishes the program's source and no build for Windows, so the installer fetches the build made from that source by
this project's own workflow (native/zonos3, tools/build_zonos3_runtime.py) from its GitHub releases, and unpacks it into
out\\zonos3\\runtime. The model files in catalog/zonos3_snapshot.json come from Hugging Face at the pinned revision into
out\\zonos3\\models. Every file resumes after an interruption and is kept only when its SHA-256 matches. The ready-made voices
in the model's repository are left out: they are recordings of real people. It then writes out\\zonos3\\installation.json,
which the Lab reads to find both, and speaks one sentence. Running it again installs only what is missing.
"""

import argparse
import ctypes
import json
import os
import platform
import subprocess
import sys
import textwrap
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

try:
    from tools import install_kokoro as base
except ImportError:  # run as a script, which puts tools\ first on the path and not the lab folder
    import install_kokoro as base

InstallError = base.InstallError
ROOT = Path(__file__).resolve().parents[1]
INSTALL = "out/zonos3"
MANIFEST = "catalog/zonos3_snapshot.json"
# The program, built from the pinned source by .github/workflows/zonos3-runtime.yml.
RUNTIME_VERSION = "9d9dfaa-lab1"  # zonos3_runtime.RUNTIME_VERSION
RUNTIME_ARCHIVE = f"zonos3-server-{RUNTIME_VERSION}-windows-x64.zip"
RUNTIME_URL = f"https://github.com/Fel101/fels-voice-lab/releases/download/zonos3-runtime-{RUNTIME_VERSION}/{RUNTIME_ARCHIVE}"
RUNTIME_SIZE = 10394676
RUNTIME_SHA256 = "7aae9a3f11282bb723e25afc2d2d111533333b03fa8c6d63c57f2de793facd9b"
RUNTIME_DISK = 31_000_000  # what the archive unpacks to
PROGRAM = "zonos3-server.exe"
SPACE_MARGIN_MB = 200
CHECK_TIMEOUT = 600
AVX2 = 40  # Windows' PF_AVX2_INSTRUCTIONS_AVAILABLE

# Loads ZONOS3-Mini through the Lab's own runtime, which finds the files through the receipt, and speaks the Models page's
# check sentence, as its Test does.
SPEECH_CHECK = """
import json, sys, time
from pathlib import Path
root, wav_path = Path(sys.argv[1]), sys.argv[2]
sys.path.insert(0, str(root))
import soundfile
from voice_lab import engine_checks
from voice_lab.common import require_ram
from voice_lab.ram_needs import MIN_FREE_RAM_GB
from voice_lab.zonos3_runtime import Zonos3Runtime

require_ram(MIN_FREE_RAM_GB["zonos3-mini"], "ZONOS3-Mini")
runtime = Zonos3Runtime(root=root)
try:
    started = time.perf_counter()
    runtime.load()
    load_seconds = time.perf_counter() - started
    request = engine_checks.smoke_request("zonos3-mini", root=root)
    wav, rate, info = runtime.speak(request["text"], reference=request.get("reference_path"))
finally:
    runtime.close()
soundfile.write(wav_path, wav, rate)
print(json.dumps({"problem": engine_checks.audible(wav, rate), "load_seconds": load_seconds, "total_seconds": info["total_s"],
                  "audio_seconds": wav.size / rate, "cloned": "reference_path" in request}))
"""


def has_avx2():
    """Whether this processor has AVX2, which the program is built for; True where Windows cannot be asked."""
    if sys.platform != "win32":
        return True
    return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(AVX2))


def interpreter_problems(root, *, system=None, machine=None, bits=None, prefix=None, avx2=None):
    """Why this computer or this Python is not the one to run the installer with."""
    system, machine = system or sys.platform, (machine or platform.machine()).lower()
    bits, prefix = bits or (64 if sys.maxsize > 2**32 else 32), prefix or sys.prefix
    problems = []
    if system != "win32" or machine not in {"amd64", "x86_64"} or bits != 64:
        problems.append("This installer is for 64-bit Windows on an Intel or AMD processor: the program is built for those.")
    elif not (has_avx2() if avx2 is None else avx2):
        problems.append(
            "This computer's processor has no AVX2 instructions, which the program needs (most since 2013 have them)."
        )
    if Path(prefix).resolve() != (Path(root) / ".venv").resolve():
        problems.append(
            "Run it with this folder's own Python, which ZONOS3-Mini runs from: .venv\\Scripts\\python.exe "
            "tools\\install_zonos3.py (setup.bat creates that environment)."
        )
    return problems


def manifest(root=ROOT):
    return base.load_manifest(Path(root) / MANIFEST)


def model_bytes(root=ROOT):
    return sum(item["size"] for item in manifest(root)["files"])


def download_bytes(root=ROOT):
    return RUNTIME_SIZE + model_bytes(root)


def disk_bytes(root=ROOT):
    # The archive is kept beside what it unpacks to, so a second run need not fetch it.
    return RUNTIME_SIZE + RUNTIME_DISK + model_bytes(root)


def folder(root):
    return Path(root) / INSTALL


def read_receipt(root):
    try:
        return json.loads((folder(root) / "installation.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def runtime_done(root):
    """Whether the program in place is the pinned one, by the receipt that names it."""
    receipt, program = read_receipt(root) or {}, folder(root) / "runtime" / PROGRAM
    return (
        receipt.get("runtime_archive_sha256") == RUNTIME_SHA256
        and program.is_file()
        and base.sha256_file(program) == receipt.get("runtime_sha256")
    )


def plan_text(root, *, runtime_needed, pending):
    def step(number, text):
        return textwrap.fill(
            f"{number}. {text}", width=110, break_on_hyphens=False, initial_indent="  ", subsequent_indent="     "
        )

    files = manifest(root)
    first = (
        f"The program that runs the model, zonos3-server for 64-bit Windows, a {RUNTIME_SIZE / 1e6:.0f} MB archive from "
        "github.com/Fel101/fels-voice-lab: built there from Zyphra's own source, which comes without a Windows program, and "
        "unpacked into out\\zonos3\\runtime with the licence of everything in it. "
        + ("To download." if runtime_needed else "Already in place.")
    )
    second = (
        f"ZONOS3-Mini, revision {files['revision'][:7]}, from huggingface.co/{files['repo']}: "
        f"{model_bytes(root) / 1e9:.1f} GB in {len(files['files'])} files, into out\\zonos3\\models. "
        + (
            f"{base.size_text(sum(item['size'] for item in pending))} to download."
            if pending
            else "Everything is already in place."
        )
        + " Every file is checked against a SHA-256 written in catalog/zonos3_snapshot.json."
    )
    third = "A speech check: loads the model without using the network and speaks one sentence, which you can play afterwards."
    notes = [
        "Licences: the model is Apache-2.0 (its model card) and the program is MIT; neither sets a condition on the audio you "
        "make. Clone only a voice you have the right to use.",
        "Not installed: the ready-made voices in the model's repository. They are recordings of real people, one of them a "
        "named newsreader, and nothing there says those people agreed.",
    ]
    intro = textwrap.fill(
        "This adds Zyphra's ZONOS3-Mini, which clones a voice from a recording without needing its transcript, with sliders "
        "for pace, delivery and mood. It runs on an ordinary processor with 4 GB of free RAM and needs no graphics card. "
        "Everything goes into out\\zonos3 and nothing system-wide; nothing is installed with pip.",
        width=110,
        break_on_hyphens=False,
    )
    return (
        "\n\n".join(
            [
                "Fel's Voice Lab: ZONOS3-Mini on the CPU",
                intro,
                "\n".join([step(1, first), step(2, second), step(3, third)]),
                *(textwrap.fill(note, width=110, break_on_hyphens=False) for note in notes),
            ]
        )
        + "\n"
    )


def install_runtime(root, *, say=base.say_now):
    """Fetch the archive and unpack it, member by member, into out/zonos3/runtime; returns the program."""
    archive = folder(root) / RUNTIME_ARCHIVE
    if not base.fetch(RUNTIME_URL, archive, RUNTIME_SIZE, RUNTIME_SHA256, say=say):
        say("      already in place")
    base.phase("unpacking")
    runtime = folder(root) / "runtime"
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.infolist():
            if runtime.resolve() not in (runtime / member.filename).resolve().parents:
                raise InstallError(f"The program's archive names a path outside its folder: {member.filename}")
        for member in bundle.infolist():
            destination = runtime / member.filename
            if member.is_dir():
                continue
            data = bundle.read(member)
            if destination.is_file() and destination.read_bytes() == data:
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(destination.name + ".new")
            temporary.write_bytes(data)
            base.replace_file(temporary, destination)
    program = runtime / PROGRAM
    if not program.is_file():
        raise InstallError(f"The program's archive holds no {PROGRAM}.")
    return program


def write_receipt(root, program, check=None):
    """out/zonos3/installation.json: the Lab finds the program and the model through it (zonos3_runtime.assets). Its paths are
    inside the lab folder, so the folder can be moved."""
    files = manifest(root)
    receipt = {
        "schema": 1,
        "installed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repo": files["repo"],
        "revision": files["revision"],
        "models": f"{files['folder']}/{Path(files['files'][0]['path']).parent.as_posix()}",
        "model_bytes": model_bytes(root),
        "license": files["license"],
        "runtime": program.relative_to(root).as_posix(),
        "runtime_version": RUNTIME_VERSION,
        "runtime_sha256": base.sha256_file(program),
        "runtime_archive_sha256": RUNTIME_SHA256,
    }
    if check:
        receipt["speech_check"] = {key: check.get(key) for key in ("load_seconds", "total_seconds", "audio_seconds", "cloned")}
    path = folder(root) / "installation.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    base.replace_file(temporary, path)
    return path


def run_speech_check(root, *, runner=subprocess.run):
    """In the lab's .venv, which ZONOS3-Mini runs from: load the model and speak the Models page's check sentence."""
    wav = folder(root) / "install-check.wav"
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "PYTHONUTF8": "1"}
    try:
        done = runner(
            [str(Path(root) / ".venv" / "Scripts" / "python.exe"), "-c", SPEECH_CHECK, str(root), str(wav)],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CHECK_TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        raise InstallError(
            f"The speech check took more than {CHECK_TIMEOUT // 60} minutes, so it was stopped. The files are in place: press "
            "Test on its card in Models & features to try again."
        ) from exc
    result = base.last_json_line(done.stdout or "")
    if done.returncode or not isinstance(result, dict):
        output = (done.stdout or "") + (done.stderr or "")
        hint = (
            "\nClose other programs to free memory, then press Test on its card in Models & features."
            if "RAM free" in output
            else ""
        )
        raise InstallError(
            "The program and model are in place, but ZONOS3-Mini did not load or speak:\n"
            + base.check_output(output, wav.with_suffix(".log"), root=root)
            + hint
        )
    if result["problem"]:
        raise InstallError(f"ZONOS3-Mini loaded but the check clip was not speech: {result['problem']}.")
    return {**result, "wav": wav}


def run(args, *, say=base.say_now, ask=input, interactive=None):
    root = ROOT
    files = manifest(root)
    pending = base.pending_files(root, files, files["files"])
    runtime_needed = not runtime_done(root)
    need = base.checkpoint_space(root, files, pending) + SPACE_MARGIN_MB * 10**6
    if runtime_needed:
        need += RUNTIME_DISK + base.remaining_bytes(folder(root) / RUNTIME_ARCHIVE, RUNTIME_SIZE)
    problems = interpreter_problems(root) + base.space_problems(root, need)
    say(plan_text(root, runtime_needed=runtime_needed, pending=pending))
    if problems:
        raise InstallError(
            "This computer cannot take the plan yet:\n"
            + "\n".join(
                textwrap.fill(problem, width=110, break_on_hyphens=False, initial_indent="  - ", subsequent_indent="    ")
                for problem in problems
            )
        )
    if args.dry_run:
        say("Checks passed. This was a dry run, so nothing was changed.")
        return 0
    if not base.confirmed(args, ask=ask, interactive=interactive):
        say("Nothing was changed.")
        return 1
    started = time.monotonic()
    folder(root).mkdir(parents=True, exist_ok=True)
    say("Fetching and unpacking the program:")
    program = install_runtime(root, say=say)
    say("Fetching the ZONOS3-Mini model files:")
    base.download_checkpoint(root, files, files["files"], say=say)
    receipt = write_receipt(root, program)  # the Lab, and the speech check, find the program and the model through it
    say("Checking that ZONOS3-Mini speaks:")
    base.phase("checking")
    check = run_speech_check(root)
    base.phase("finishing")
    write_receipt(root, program, check)
    say("")
    say(
        f"ZONOS3-Mini is installed and spoke a test sentence ({check['audio_seconds']:.1f} s of audio in "
        f"{check['total_seconds']:.1f} s after a {check['load_seconds']:.1f} s load). The whole install took "
        f"{time.monotonic() - started:.0f} s."
    )
    say(f"  Listen to it: {Path(check['wav']).relative_to(root)}")
    say(f"  Receipt: {receipt.relative_to(root)}")
    say("  Next: start the studio (the Fel's Voice Lab shortcut, or serve.bat), open Voice cloning and choose ZONOS3-Mini.")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--yes", action="store_true", help="accept the plan without asking")
    parser.add_argument("--dry-run", action="store_true", help="show the plan and run the checks; change nothing")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except (InstallError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Run the installer again to continue; files already downloaded are kept.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
