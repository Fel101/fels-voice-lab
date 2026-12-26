"""Build the native program that runs ZONOS3-Mini on Windows, and pack it with its licences into one archive.

    python tools\\build_zonos3_runtime.py --work D:\\build\\zonos3
    python tools\\build_zonos3_runtime.py --work D:\\build\\zonos3 --output D:\\build

Zyphra publishes the source of zonos3-server and no program for Windows, so the Lab builds it: the pinned commit, with the
changes in native/zonos3 (its README.md says what each one is for). It needs Git, CMake, Visual Studio's C++ build tools
(19.44 or newer) and Rust, and takes ten to twenty minutes. The archive holds zonos3-server.exe, which needs no other file
of Windows' C++ runtime, the alignment data it follows a reading with, and the licence of everything linked into it. It holds
no model and no voice. The workflow zonos3-runtime.yml runs this on GitHub, where the archive the installer fetches is made.

It builds for any 64-bit Intel or AMD processor with AVX2 (about 2013 and later), without graphics card code.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from voice_lab.zonos3_runtime import RUNTIME_VERSION, SOURCE_COMMIT  # noqa: E402

SOURCE = "https://github.com/Zyphra/ZONOS3-Mini"
SUBMODULES = {
    "servers/ggml/ggml": "a05c9922613c6a2230dbb1d0de679519ecafb4f0",
    "third_party/zyphra-textnorm": "bc3157c0e213bed7ee608c36c4e102f76994383b",
}
CHANGES = ROOT / "native" / "zonos3"
TEXTNORM = "third_party/zyphra-textnorm"
ARCHIVE = f"zonos3-server-{RUNTIME_VERSION}-windows-x64.zip"
CMAKE_OPTIONS = (
    "-DBUILD_SHARED_LIBS=OFF",
    "-DGGML_NATIVE=OFF",  # AVX2, not whatever the building computer has
    "-DGGML_OPENMP=OFF",  # its runtime would be one more DLL to carry
    "-DCMAKE_POLICY_DEFAULT_CMP0091=NEW",
    "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded",
)
# The licence files of what is linked in, by the name they get in the archive.
LICENCES = {
    "LICENSE": "ZONOS3-MIT.txt",
    "servers/ggml/ggml/LICENSE": "ggml-MIT.txt",
    "servers/ggml/vendor/json-schema-validator/LICENSE": "json-schema-validator-MIT.txt",
    "servers/ggml/vendor/lmdb/LICENSE": "lmdb-OpenLDAP.txt",
    "servers/ggml/vendor/lmdb/COPYRIGHT": "lmdb-COPYRIGHT.txt",
    f"{TEXTNORM}/LICENSE": "zyphra-textnorm-MIT.txt",
    f"{TEXTNORM}/NOTICE": "zyphra-textnorm-NOTICE.txt",
}
# Libraries that come as one header, whose notice is the comment it begins with; the two MIT ones name the licence only.
HEADERS = {
    "servers/ggml/vendor/httplib.h": ("cpp-httplib-MIT.txt", "Copyright (c) 2024 Yuji Hirose"),
    "servers/ggml/vendor/json.hpp": ("nlohmann-json-MIT.txt", "Copyright (c) 2013-2023 Niels Lohmann"),
    "servers/ggml/vendor/pocketfft_hdronly.hpp": ("pocketfft-BSD-3-Clause.txt", None),
}
MIT = """MIT License

{owner}

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation
files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy,
modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE,
ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""


def run(*command, cwd=None, env=None):
    print("+", " ".join(map(str, command)), flush=True)
    subprocess.run([str(part) for part in command], cwd=cwd, env=env, check=True)


def output(*command, cwd=None):
    return subprocess.run([str(part) for part in command], cwd=cwd, check=True, capture_output=True, text=True,
                          encoding="utf-8").stdout  # fmt: skip


def fetch_source(source):
    """The pinned commit and the two submodules the server is built from, each at the commit written here."""
    if not (source / ".git").exists():
        source.mkdir(parents=True)
        run("git", "init", "-q", cwd=source)
        run("git", "remote", "add", "origin", SOURCE, cwd=source)
        run("git", "-c", "core.autocrlf=false", "fetch", "-q", "--depth", "1", "origin", SOURCE_COMMIT, cwd=source)
        run("git", "-c", "core.autocrlf=false", "checkout", "-q", "FETCH_HEAD", cwd=source)
        run("git", "-c", "core.autocrlf=false", "submodule", "update", "--init", "--depth", "1", *SUBMODULES, cwd=source)
    found = {".": output("git", "rev-parse", "HEAD", cwd=source).strip()}
    found |= {path: output("git", "rev-parse", "HEAD", cwd=source / path).strip() for path in SUBMODULES}
    wanted = {".": SOURCE_COMMIT, **SUBMODULES}
    if found != wanted:
        raise SystemExit(f"error: the source is not the pinned one: {found} instead of {wanted}")


def apply_changes(source):
    """Apply native/zonos3/*.patch; one that is already in is left."""
    for change in sorted(CHANGES.glob("*.patch")):
        applied = subprocess.run(["git", "apply", "--reverse", "--check", str(change)], cwd=source, capture_output=True)
        if applied.returncode:
            run("git", "apply", "--whitespace=nowarn", change, cwd=source)
        print(f"  {change.name}: {'applied' if applied.returncode else 'already in'}")


def build(source, folder):
    env = {
        **os.environ,
        "RUSTFLAGS": "-C target-feature=+crt-static",
        # The full link-time optimisation upstream asks for takes far longer and made no difference to the speed.
        "CARGO_PROFILE_RELEASE_LTO": "off",
        "CARGO_PROFILE_RELEASE_CODEGEN_UNITS": "16",
        "CL": "-MP",
    }
    run("cmake", "-S", source / "servers" / "ggml", "-B", folder, "-A", "x64", *CMAKE_OPTIONS, env=env)
    run("cmake", "--build", folder, "--config", "Release", "--parallel", "4", "--target", "zonos3-server", env=env)
    return folder / "Release" / "zonos3-server.exe"


def crate_licences(source):
    """{name in the archive: text} for the Rust packages linked in: what the text normalizer's library needs, and what that
    needs, without the Python binding and the build tools."""
    data = json.loads(output("cargo", "metadata", "--format-version", "1", "--locked", "--filter-platform",
                             "x86_64-pc-windows-msvc", cwd=source / TEXTNORM))  # fmt: skip
    packages = {package["id"]: package for package in data["packages"]}
    nodes = {node["id"]: node for node in data["resolve"]["nodes"]}
    (start,) = [key for key, package in packages.items() if package["name"] == "zyphra-textnorm"]
    seen, waiting = set(), [start]
    while waiting:
        key = waiting.pop()
        if key in seen:
            continue
        seen.add(key)
        waiting += [dep["pkg"] for dep in nodes[key]["deps"] if any(kind["kind"] is None for kind in dep["dep_kinds"])]
    texts = {}
    for package in sorted((packages[key] for key in seen - {start}), key=lambda item: item["name"]):
        folder = Path(package["manifest_path"]).parent
        files = sorted(item for item in folder.iterdir() if re.match(r"(?i)(licen[cs]e|copying|unlicense|notice)", item.name))
        if not files:
            raise SystemExit(f"error: the Rust package {package['name']} has no licence file")
        head = f"{package['name']} {package['version']}: {package['license']}\n{package['repository'] or ''}\n"
        texts[f"rust-{package['name']}.txt"] = head + "".join(
            f"\n----- {item.name} -----\n\n{item.read_text(encoding='utf-8', errors='replace')}"
            for item in files
            if item.is_file()
        )
    return texts


def licence_texts(source):
    texts = {name: (source / path).read_text(encoding="utf-8") for path, name in LICENCES.items()}
    for path, (name, owner) in HEADERS.items():
        head = (source / path).read_text(encoding="utf-8")
        if owner is None:
            texts[name] = head[head.index("/*") + 2 : head.index("*/")].strip() + "\n"
        else:
            texts[name] = MIT.format(owner=owner)
    for item in sorted((source / TEXTNORM / "licenses").iterdir()):
        texts[item.name] = item.read_text(encoding="utf-8")
    return {**texts, **crate_licences(source)}


def pack(source, program, archive):
    """The archive, the same bytes for the same files: fixed order, dates and compression."""
    files = {"zonos3-server.exe": program.read_bytes()}
    for item in sorted((source / "assets" / "laci_heads").glob("zonos3_mini_heads*.json")):
        files[f"laci_heads/{item.name}"] = item.read_bytes()
    for name, text in licence_texts(source).items():
        files[f"licences/{name}"] = text.replace("\r\n", "\n").encode("utf-8")
    for item in sorted(CHANGES.iterdir()):
        files[f"changes/{item.name}"] = item.read_bytes().replace(b"\r\n", b"\n")
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name in sorted(files):
            entry = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            bundle.writestr(entry, files[name])
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work", type=Path, required=True, help="a folder for the source and the build")
    parser.add_argument("--output", type=Path, help="where the archive goes (default: the work folder)")
    parser.add_argument("--source", type=Path, help="an existing copy of the pinned source, instead of fetching it")
    parser.add_argument("--build", type=Path, help="the build folder (default: build in the work folder)")
    args = parser.parse_args(argv)
    for tool in ("git", "cmake", "cargo"):
        if shutil.which(tool) is None:
            raise SystemExit(f"error: {tool} is not on PATH")
    work = args.work.resolve()
    source = (args.source or work / "source").resolve()
    fetch_source(source)
    apply_changes(source)
    program = build(source, (args.build or work / "build").resolve())
    archive = (args.output or work).resolve() / ARCHIVE
    files = pack(source, program, archive)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    print(f"{archive}\n  {len(files)} files, {archive.stat().st_size} bytes, sha256 {digest}")
    print(f"  zonos3-server.exe: {len(files['zonos3-server.exe'])} bytes, sha256 "
          f"{hashlib.sha256(files['zonos3-server.exe']).hexdigest()}")  # fmt: skip


if __name__ == "__main__":
    main()
