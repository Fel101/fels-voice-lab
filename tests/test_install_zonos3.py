"""tools/install_zonos3.py and tools/build_zonos3_runtime.py: ZONOS3-Mini's program and model, what the plan says, what is
unpacked and written down, and that the program the installer fetches is the one the build script makes."""

import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voice_lab import engine_checks, engine_install, ram_needs  # noqa: E402
from voice_lab import zonos3_runtime as zr  # noqa: E402
from tools import build_zonos3_runtime as build  # noqa: E402
from tools import install_kokoro as base  # noqa: E402
from tools import install_zonos3 as iz  # noqa: E402

CHECK = {"problem": None, "load_seconds": 1.2, "total_seconds": 0.9, "audio_seconds": 2.4, "cloned": True}


def archive(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        for name, data in files.items():
            bundle.writestr(name, data)
    return buffer.getvalue()


class PlanTests(unittest.TestCase):
    def test_the_plan_says_what_comes_from_where_and_what_is_left_out(self):
        files = iz.manifest(ROOT)["files"]
        text = " ".join(iz.plan_text(ROOT, runtime_needed=True, pending=files).split())
        self.assertIn("a 10 MB archive from github.com/Fel101/fels-voice-lab", text)
        self.assertIn("1.2 GB in 4 files", text)
        self.assertIn("4 GB of free RAM", text)
        self.assertEqual(ram_needs.MIN_FREE_RAM_GB["zonos3-mini"], 4)
        self.assertIn("recordings of real people", text)
        self.assertIn("Apache-2.0", text)
        done = " ".join(iz.plan_text(ROOT, runtime_needed=False, pending=[]).split())
        self.assertIn("Already in place.", done)
        self.assertIn("Everything is already in place.", done)

    def test_only_the_four_model_files_are_fetched_and_no_voice(self):
        paths = [item["path"] for item in iz.manifest(ROOT)["files"]]
        self.assertEqual(sorted(Path(path).name for path in paths), sorted(zr.MODEL_FILES))
        self.assertFalse([path for path in paths if "voice" in path.lower() or path.endswith((".wav", ".mp3", ".flac"))])
        for item in iz.manifest(ROOT)["files"]:
            self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")

    def test_the_program_is_the_one_this_project_builds(self):
        self.assertEqual((iz.RUNTIME_VERSION, iz.RUNTIME_ARCHIVE), (zr.RUNTIME_VERSION, build.ARCHIVE))
        self.assertIn(f"/zonos3-runtime-{zr.RUNTIME_VERSION}/{build.ARCHIVE}", iz.RUNTIME_URL)
        self.assertRegex(iz.RUNTIME_SHA256, r"^[0-9a-f]{64}$")
        workflow = (ROOT / ".github/workflows/zonos3-runtime.yml").read_text("utf-8")
        self.assertIn("tools/build_zonos3_runtime.py", workflow)
        self.assertIn("--prerelease --latest=false", workflow)  # Check for updates asks for the latest release
        self.assertNotIn("push:", workflow)
        self.assertEqual(engine_install.INSTALLERS["zonos3-mini"], "tools/install_zonos3.py")
        self.assertNotIn("zonos3-mini", engine_install.GPU_BUILDS)
        self.assertEqual(engine_checks.GUIDED_INSTALLERS["zonos3-mini"], "tools\\setup-zonos3.bat")
        launcher = (ROOT / "tools/setup-zonos3.bat").read_bytes()
        self.assertIn(b'".venv\\Scripts\\python.exe" tools\\install_zonos3.py %*', launcher)
        self.assertIn(b"\r\n", launcher)

    def test_a_computer_or_python_it_cannot_run_on_is_named(self):
        good = {"system": "win32", "machine": "AMD64", "bits": 64, "prefix": str(ROOT / ".venv"), "avx2": True}
        self.assertEqual(iz.interpreter_problems(ROOT, **good), [])
        for change, words in (
            ({"machine": "ARM64"}, "64-bit Windows on an Intel or AMD processor"),
            ({"system": "linux"}, "64-bit Windows"),
            ({"avx2": False}, "no AVX2 instructions"),
            ({"prefix": "C:/Python312"}, "this folder's own Python"),
        ):
            with self.subTest(change):
                (problem,) = iz.interpreter_problems(ROOT, **{**good, **change})
                self.assertIn(words, problem)


class InstallTests(unittest.TestCase):
    """The installer in a folder of its own, with a program and model files of a few bytes and no network."""

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.files = {"gguf/backbone-ptq.gguf": b"backbone", "gguf/steer.gguf": b"steer"}
        items = [
            {"path": path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()} for path, data in self.files.items()
        ]
        manifest = {"repo": "z/z", "revision": "r1", "license": "Apache-2.0", "folder": "out/zonos3/models", "files": items}
        self.pin(archive({"zonos3-server.exe": b"program", "licences/ZONOS3-MIT.txt": b"MIT"}))
        for target, name, value in (
            (iz, "ROOT", self.root),
            (iz, "manifest", lambda *_: manifest),
            (iz, "interpreter_problems", lambda *_: []),
            (iz, "run_speech_check", self.speech_check),
            (base, "fetch", self.fetch),
        ):
            self.enterContext(mock.patch.object(target, name, value))
        self.fetched, self.said = [], []

    def pin(self, data):
        self.archive = data
        self.enterContext(mock.patch.object(iz, "RUNTIME_SIZE", len(data)))
        self.enterContext(mock.patch.object(iz, "RUNTIME_SHA256", hashlib.sha256(data).hexdigest()))

    def fetch(self, url, destination, size, sha256, **_):
        if Path(destination).is_file() and base.sha256_file(destination) == sha256:
            return False
        data = self.archive if url == iz.RUNTIME_URL else next(data for path, data in self.files.items() if path in url)
        self.fetched.append(url)
        Path(destination).parent.mkdir(parents=True, exist_ok=True)
        Path(destination).write_bytes(data)
        return True

    def speech_check(self, root):
        return {**CHECK, "wav": root / "out/zonos3/install-check.wav"}

    def install(self, **options):
        args = argparse.Namespace(**{"yes": True, "dry_run": False, **options})
        return iz.run(args, say=self.said.append, ask=lambda _: "no", interactive=True)

    def test_it_installs_writes_the_receipt_and_the_second_run_fetches_nothing(self):
        self.assertEqual(self.install(), 0)
        self.assertEqual(len(self.fetched), 3)
        self.assertEqual((self.root / "out/zonos3/runtime/licences/ZONOS3-MIT.txt").read_bytes(), b"MIT")
        receipt = json.loads((self.root / "out/zonos3/installation.json").read_text("utf-8"))
        self.assertEqual(
            (receipt["runtime"], receipt["models"]), ("out/zonos3/runtime/zonos3-server.exe", "out/zonos3/models/gguf")
        )
        self.assertEqual(receipt["runtime_sha256"], hashlib.sha256(b"program").hexdigest())
        self.assertEqual(receipt["speech_check"]["audio_seconds"], 2.4)
        self.assertNotIn(str(self.root), json.dumps(receipt))  # the folder can be moved
        self.assertTrue(iz.runtime_done(self.root))
        self.assertEqual(self.install(), 0)
        self.assertEqual(len(self.fetched), 3)

    def test_a_dry_run_and_a_no_change_nothing(self):
        self.assertEqual(self.install(dry_run=True), 0)
        self.assertEqual(self.install(yes=False), 1)
        self.assertEqual((self.fetched, list(self.root.iterdir())), ([], []))

    def test_a_program_that_changed_is_put_back(self):
        self.install()
        (self.root / "out/zonos3/runtime/zonos3-server.exe").write_bytes(b"changed")
        self.assertFalse(iz.runtime_done(self.root))
        self.install()
        self.assertEqual((self.root / "out/zonos3/runtime/zonos3-server.exe").read_bytes(), b"program")

    def test_an_archive_that_names_a_path_outside_its_folder_is_refused_before_anything_is_unpacked(self):
        self.pin(archive({"zonos3-server.exe": b"program", "../../escaped.exe": b"no"}))
        with self.assertRaisesRegex(iz.InstallError, "names a path outside its folder"):
            self.install()
        self.assertFalse((self.root / "out/zonos3/runtime").exists())
        self.assertFalse(list(self.root.rglob("escaped.exe")))


class SpeechCheckTests(unittest.TestCase):
    def check(self, returncode=0, stdout="", stderr="", error=None):
        def runner(command, **options):
            self.assertEqual(options["env"]["HF_HUB_OFFLINE"], "1")
            if error:
                raise error
            return subprocess.CompletedProcess(command, returncode, stdout, stderr)

        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "out/zonos3").mkdir(parents=True)
            return iz.run_speech_check(Path(folder), runner=runner)

    def test_it_says_what_went_wrong(self):
        self.assertEqual(self.check(stdout=json.dumps(CHECK))["audio_seconds"], 2.4)
        with self.assertRaisesRegex(iz.InstallError, "the check clip was not speech: it is silent"):
            self.check(stdout=json.dumps({**CHECK, "problem": "it is silent"}))
        with self.assertRaisesRegex(iz.InstallError, "Close other programs to free memory"):
            self.check(1, stderr="ZONOS3-Mini wants 4 GB of RAM free")
        with self.assertRaisesRegex(iz.InstallError, "took more than 10 minutes"):
            self.check(error=subprocess.TimeoutExpired("python", 600))

    def test_the_script_it_runs_uses_the_runtime_as_it_is(self):
        compile(iz.SPEECH_CHECK, "check", "exec")
        for name in re.findall(r"runtime\.(\w+)\(", iz.SPEECH_CHECK):
            self.assertTrue(callable(getattr(zr.Zonos3Runtime, name)), name)


class BuildTests(unittest.TestCase):
    def test_the_same_files_make_the_same_archive_with_every_licence_and_change(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder)
            (source / "assets/laci_heads").mkdir(parents=True)
            for code in {"", *(zr.HEAD_FILES.get(code, "_" + code) for code in zr.LANGUAGE_CODES.values())}:
                (source / f"assets/laci_heads/zonos3_mini_heads{code}.json").write_text("{}", "utf-8")
            program = source / "zonos3-server.exe"
            program.write_bytes(b"program")
            digests = set()
            with mock.patch.object(build, "licence_texts", lambda _: {"ZONOS3-MIT.txt": "MIT\r\n"}):
                for name in ("one.zip", "two.zip"):
                    build.pack(source, program, source / name)
                    digests.add(hashlib.sha256((source / name).read_bytes()).hexdigest())
            self.assertEqual(len(digests), 1)
            with zipfile.ZipFile(source / "one.zip") as bundle:
                names = set(bundle.namelist())
        changes = {f"changes/{item.name}" for item in build.CHANGES.iterdir()}
        self.assertEqual(len([name for name in changes if name.endswith(".patch")]), 2)
        self.assertLessEqual({"zonos3-server.exe", "licences/ZONOS3-MIT.txt", "changes/README.md"} | changes, names)
        # The alignment data of every language the Lab offers, by the names the runtime gives the program.
        for code in set(zr.LANGUAGE_CODES.values()):
            self.assertIn(f"laci_heads/zonos3_mini_heads{zr.HEAD_FILES.get(code, '_' + code)}.json", names)

    def test_the_changes_only_touch_the_files_their_readme_is_about(self):
        touched = set()
        for change in build.CHANGES.glob("*.patch"):
            touched |= set(re.findall(r"^\+\+\+ b/(\S+)", change.read_text("utf-8"), re.M))
        self.assertTrue(all(path.startswith("servers/ggml/src/") for path in touched), touched)
        self.assertIn("ZONOS3_LACI_UNREAD_TOKENS=0", (build.CHANGES / "README.md").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
