# Setup

## The quick way

Either of these ends with the Lab open and speaking. Neither needs Python, or anything else, installed first.

- **Setup.exe.** Download `FelsVoiceLab-Setup-<version>.exe` from the newest release and run it (Windows SmartScreen asks
  once: **More info**, then **Run anyway**). It opens the Lab when it is done, on **Home**, where you can hear every ready-made
  voice at once. For a line of your own, press **Set up Kokoro to speak it**, then **Install now**; when it finishes, press
  **Speak it as** and the name of your voice on the same page. The README's
  [Quick start](../README.md#quick-start) gives the times this took, and [Setup.exe](#setupexe) says what
  it installs.
- **The ZIP.** Extract the newest release's ZIP into a folder OneDrive does not sync, such as `C:\voice-lab`, and run
  `setup.bat`. Choose **1**, Kokoro and Phonon (about 0.8 GB to download), and type `yes` under their plans. Open **Fel's Voice
  Lab** from the desktop and press **Generate**. [Core and desktop](#core-and-desktop) says what it does.

The rest of this page is reference: what each installer puts where, every model's needs, and the settings.

## What the Lab is made of

This is a Windows program that runs from source, not a bundled
installer with every model. It runs on Python 3.12 (64-bit), and `setup.bat` brings its own when the computer has none.
`setup.bat` sets up the core, the desktop window and the speech models you choose, in one go: [Kokoro](#kokoro-on-the-cpu),
[Phonon](#phonon-on-the-cpu) and [Chatterbox Turbo](#chatterbox-turbo-on-the-cpu), which all speak on an ordinary CPU;
Chatterbox Turbo is the one that clones a voice from a recording. Each has a launcher of its own too (`tools\setup-kokoro.bat`,
`tools\setup-phonon.bat`, `tools\setup-chatterbox.bat`) for adding it later. Every other model has a guided installer and a launcher as
well, and **Install** on its card in **Models & features** runs it:
[Chatterbox 500M and Voice Conversion](#chatterbox-500m-and-voice-conversion), [ZONOS3-Mini](#zonos3-mini-on-the-cpu) and
[Drama 3](#drama-3-on-the-cpu) on the CPU,
and the four [Qwen3-TTS](#qwen3-tts-on-a-graphics-card) models, [VoxCPM2](#voxcpm2-on-a-graphics-card) and
[Breeze TTS 2](#breeze-tts-2-on-a-graphics-card) only on a graphics card, an NVIDIA card or an [AMD Radeon](#amd-radeon-cards).
A core installation without a model opens the studio and its stores, but cannot speak until one is installed.

To pause a model install, open **Show progress** on its card and press **Stop**. The Lab lets the current package command
finish and keeps completed files and resumable downloads. Press **Install** on the same card to continue. Closing the Lab
during a package command also lets that command finish before the Lab stops.

Every model runs in a Python environment of its own (`.venv-kokoro`, `.venv-phonon`, `.venv-chatterbox` and so on), apart from
the service's `.venv`, so no installer can change the packages another model or the service depends on.
[Troubleshooting](TROUBLESHOOTING.md) has a table of what runs on an 8, 16 or 32 GB computer.

## Setup.exe

From 0.3.0 each release has `FelsVoiceLab-Setup-<version>.exe`. It installs the Lab for the current user, with no
administrator prompt, into `%LOCALAPPDATA%\FelsVoiceLab` unless you choose another folder (the Lab writes into its own folder,
so it cannot live in Program Files, and Setup warns about a folder OneDrive syncs). It carries the release's files, the Lab's
own Python 3.12.10 and the packages of the core and the desktop window, sets those two up without the internet, puts **Fel's
Voice Lab** in the Start menu (and on the desktop if you tick it) and opens the Lab. The speech models are installed
afterwards from **Models & features**. If a step fails, it says where its log is (`out\install\setup-exe.log`); run Setup.exe
again, or `setup.bat` in the Lab's folder, to finish. The installed folder is an ordinary Lab: `update.bat`, the launchers and
the rest of this page work in it. Setup.exe is not signed yet: [verify a download](../SECURITY.md#verify-a-download) says how
to check it, and Windows SmartScreen asks once (**More info**, then **Run anyway**).

The rest of this page is for the ZIP. To build Setup.exe yourself, run `tools\build_installer.py` (it needs Inno Setup 6.7 or
later).

## Core and desktop

Download the newest release's ZIP from the repository's Releases page on GitHub and extract it, or clone the repository, into a
writable folder that OneDrive does not sync, such as `C:\voice-lab`. Either way, `update.bat` brings it up to date later
([Updating the Lab](#updating-the-lab)). Windows often syncs the
Desktop and Documents folders to OneDrive, which would upload the gigabytes of packages and
models the Lab installs and can lock its databases while it syncs them; `setup.bat` warns
when the folder is inside OneDrive.

You do not need to install Python. When this computer has no Python 3.12, `setup.bat` downloads one for the Lab alone into
its `python` folder: Python 3.12.10 from nuget.org, where python.org publishes each Windows release as a package (about 14 MB,
checked against its SHA-256 in [catalog/python_runtime.json](../catalog/python_runtime.json)). It installs nothing into
Windows, and nothing else on the computer uses it. When Python 3.12 is installed already (`py -3.12` starts it), setup uses
that and downloads nothing. The newer Python that python.org offers first does not work with the Lab yet; 3.12.10 is the last
3.12 release with a Windows installer
([python-3.12.10-amd64.exe](https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe)), if you would rather
install it yourself.

**Keep the `python` folder, and keep the Lab where it is.** Every environment the Lab makes (`.venv`, `.venv-desktop` and each
model's) is built on that Python and records its full path, so they stop working if the folder is deleted or the Lab's folder
is moved or renamed. `update.bat` never touches it. To move the Lab, see [Moving the Lab](#moving-the-lab).

Run `setup.bat`. It does four things, in order:

1. **The core**, `.venv`: the service's own packages from [requirements/core.txt](../requirements/core.txt).
2. **The desktop window**, `.venv-desktop`: pywebview, and the **Fel's Voice Lab** shortcut on your Desktop. It uses the installed
   [Microsoft WebView2 runtime](https://developer.microsoft.com/microsoft-edge/webview2/). If WebView2 is missing, the window cannot
   open: install it from Microsoft and start the Lab again. The app does not silently change your browser or download a runtime.
   `setup-desktop.bat` does this step on its own.
3. **The speech models you choose.** It asks: Kokoro and Phonon (recommended: about 0.8 GB to download and 2 GB on disk), those
   and Chatterbox Turbo (about 4 GB to download and 7 GB on disk; Turbo wants a computer with 16 GB of RAM or more), or none for
   now. It prints the plan of every model it is about to install, the installers' own `--dry-run`, asks once, and then runs
   them one after another. On a computer with an NVIDIA driver, or one whose graphics card is an AMD Radeon, it also offers
   Kokoro and Chatterbox Turbo the GPU build for that card ([NVIDIA graphics cards](#nvidia-graphics-cards),
   [AMD Radeon cards](#amd-radeon-cards)).
4. **FFmpeg,** when this computer has none that writes every format. It asks whether to put FFmpeg in the Lab's `ffmpeg` folder
   (about 115 MB to download; see [FFmpeg](#ffmpeg)). Say no and **Install FFmpeg** on **System & backups** does it later.

Typed after `setup.bat`, `--models recommended` (or `all`, `none`, or names such as `kokoro chatterbox`) chooses without the
question, `--yes` accepts the plans, `--gpu` takes the GPU builds for this computer's card (`--nvidia` asks for NVIDIA's alone)
`--ffmpeg` installs FFmpeg without asking, and `--no-desktop` skips the window; `--help` lists them. A model that is already installed is left as it is.

If `setup.bat` is interrupted, run it again: it finishes the job. An existing `.venv` that it did not leave unfinished is checked
and preserved rather than repaired or upgraded automatically. If its import check fails, inspect the error and restore its
requirements in a separate environment, or, when nothing else has been installed into it, delete `.venv` and run `setup.bat`
again. Never replace working AMD/model pins by running a generic `pip install --upgrade`.

The shortcut starts a dedicated window and a hidden backend on `127.0.0.1:8765`, or on a free port when another program
has that one. Open **System & backups → Connected apps → Connect other programs** to see the address. **Port for the Lab's
window** changes the port or sets 0 for any free port. The window reads it from `desktop.local.json` the next time it opens. Closing that window
cancels its work and stops its backend/children. Closing just an inner studio panel does not close the app. When this Lab
is already running on the window's port with the same library, started by `serve.bat`, the window opens on that service
instead of starting a second one, leaves it running when it closes, and closes itself if that service stops. A Lab of
another folder or library on that port is not used: the window takes a free port.
Logs are under `out/desktop/session-*/backend.log` and `out/desktop/launcher.log`.
No model preloads; the normal idle unload timeout remains ten minutes.

The shortcut is named **Fel's Voice Lab**. Rerunning desktop setup renames the
old **Voice Lab** shortcut only when it belongs to this installation. Project
folder names and existing voice libraries stay at their current paths.

Choose Light, Dark, Forest or System in the header. Appearance is saved under
`data/ui/preferences.json` inside the selected `--state-root` (the project folder
by default), rather than being tied to a browser port. This local file is not part of
the repository. Separate state roots keep separate theme preferences.

For browser/API mode:

```powershell
.venv\Scripts\python.exe serve.py --device cpu
```

Open `http://127.0.0.1:8765/`, the known port: the window, `serve.bat`, the command-line tool and the API guide use it.
When another program has that port, the service takes a free one and prints why; `--port` chooses another, and `--port 0`
any free one. Started a second time from the same folder for the same library, it says the Lab is already running and
where, and starts nothing. In browser mode the terminal controls the service lifetime; closing a browser tab does not stop
it. `serve.bat` is the foreground fallback.

## Kokoro on the CPU

Kokoro is the quickest way to hear the studio speak: a small model that runs on an ordinary computer. `setup.bat` offers it; to add
it later, run

```powershell
tools\setup-kokoro.bat
```

or `.venv\Scripts\python.exe tools\install_kokoro.py`. It prints its plan and asks before it changes anything.
`--dry-run` shows the plan and runs the checks without changing anything, `--yes` accepts the plan without asking, and `--gpu`
takes the GPU build of PyTorch for this computer's graphics card, [NVIDIA's](#nvidia-graphics-cards) or
[AMD's](#amd-radeon-cards) (`--nvidia` asks for NVIDIA's alone).

The studio can run the same installer for you. Until it has run, the Kokoro card on the **Models & features** page reads
*Not installed yet*, says how much **Install** downloads and how much disk it uses, and keeps the files that are missing under
**Details**. **Install** shows the installer's own plan, the text `--dry-run` prints, with the reasons it would refuse if this
computer cannot take it. **Install now** then runs the installer, and its window shows the end of its output. While it runs nothing else loads a model or speaks, and a page that is
reloaded shows the progress again. **Stop** in its progress pauses it after the current package command, and running it
again continues where it stopped. The whole output of each run is kept in `out\install`. When it ends the card reads *Installed,
not tested*; press **Test**. While no model is installed, **Home** (under the line to speak) and the top of **Model studio** have a
button for each Kokoro build this computer can use and a link to that page, and the studio's model picker marks the models that are not installed. Speaking before the install has run fails with an error that begins by
saying Kokoro is not installed and where to install it; once it has run, **Generate** reads the new voices by itself, so a studio
page that was already open needs no reload.

Kokoro gets a Python environment of its own, `.venv-kokoro`, made from the same Python 3.12 that `setup.bat` used. It installs
into this folder, in `.venv-kokoro`, `hf-cache` and `out\kokoro`:

1. **96 pinned Python packages** from [requirements/kokoro-cpu.txt](../requirements/kokoro-cpu.txt), among them the CPU build of
   PyTorch, Transformers and spaCy, and the core's own NumPy, SciPy and SoundFile at the same versions: 275 MB to download and
   about 1.3 GB installed. pip checks every file against the SHA-256 in that list. The versions are the ones Kokoro was checked
   with on the development machine, except PyTorch, whose CPU build comes from PyPI where the development machine uses a ROCm
   build. pip also keeps its downloads in its usual cache in your user profile.
2. **The Kokoro checkpoint** at the pinned revision of `hexgrad/Kokoro-82M` on Hugging Face, with its model card and 41 voices
   (about 350 MB). Every file is checked against the SHA-256 in [catalog/kokoro_snapshot.json](../catalog/kokoro_snapshot.json).
   An interrupted download resumes where it stopped, and a file that fails its check is deleted rather than kept.
3. **A speech check.** A fresh process in `.venv-kokoro` loads Kokoro without using the network and speaks the sentence the
   Models page uses. The clip stays in `out\kokoro\install-check.wav` beside a small receipt of what was installed. The same
   process makes `reference\af_heart.wav`, the synthetic clip the cloning models' tests clone, when it is not there yet.

Run it again to continue after an interruption or to repair a damaged file: it installs only what is missing. It stops before it
changes anything when it is not run with this folder's own Python, when a package it pins is already in `.venv-kokoro` at another
version, when this folder's path is too long for Windows' 259-character limit (move the lab to a path such as `C:\voice-lab`, or
switch on long paths in Windows), or when the disk is too full. If you made `.venv-kokoro` yourself (with a GPU build of PyTorch
of your own, say), `--checkpoint-only` fetches the model files and leaves its packages alone.

The phoneme preview on the studio page and the lip-sync tracks of aligned takes use Kokoro's English rules (misaki), which live
in `.venv-kokoro`; the Lab asks Kokoro's environment for them, so they work once Kokoro is installed.

`--voices` chooses the voices: `supported` (the default: the 41 voices that work with these packages, in American and British
English, Spanish, French, Hindi, Italian and Brazilian Portuguese), `english` (28), `all` (54), or voice IDs such as `bm_george`.
The 13 Japanese and Mandarin Chinese voices also need Misaki language packages that the installer does not add. More voices can
be added later with the same command.

What it needs here, measured on one computer with only the CPU: one Kokoro worker holds about 1.2 GB once loaded and peaked at
about 1.8 GB while speaking a line of about 1,000 characters (58 seconds of audio, made in 17 seconds). The Lab asks for 3 GB of
free RAM before it loads Kokoro; [`runtime.local.json`](#hardware-and-state-settings) can change that for one computer.

Licences: the Kokoro weights are Apache-2.0. Most of the packages are MIT, BSD or Apache. phonemizer-fork and the espeak-ng
library inside espeakng-loader are GPL-3.0, num2words is LGPL, and certifi and tqdm are MPL-2.0. They are installed on your
computer at your request and are not part of this repository.

To remove Kokoro, press **Uninstall…** on its card in **Models & features**; or by hand, delete `.venv-kokoro`,
`hf-cache\hub\models--hexgrad--Kokoro-82M` and `out\kokoro`.

If an earlier version of the Lab installed Kokoro into `.venv`, the Lab now looks for it in `.venv-kokoro`, and Models & features
says it is not installed until you run `tools\setup-kokoro.bat` again: it keeps the model files already in `hf-cache` and fetches only
the packages. Kokoro's packages left in `.venv` (about 1 GB) do nothing there any more; to clear them, delete `.venv` and run
`setup.bat`, which makes it again with the core packages only.

The recipe was checked from an empty folder on one Windows 11 computer with Python 3.12.10, using only the CPU: the packages and
checkpoint installed, a speech recognizer read the check clip back as the check sentence, and the studio started from that folder
passed **Test**. With its own `.venv-kokoro`, it was checked again from a fresh copy that had only the core: the installer made
the environment and installed the 96 packages in 309 seconds (pip's cache was warm), the speech check spoke 2.7 s of audio in
0.8 s after a 12 s load and made the default reference clip, and the studio passed **Test** (a real-time factor of 0.28) and
showed phonemes through Kokoro's worker. If the speech check fails with a message about a missing DLL, install the
[Microsoft Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe) (x64) and run the installer again.
Other Windows setups have not been tried.

On a computer with an AMD Radeon AI PRO R9700 beside the Radeon 780M of its Ryzen processor, **Install** on the Kokoro card with
its switch on GPU put in [AMD's build](#amd-radeon-cards) for the R9700: 103 packages, 4.9 GB installed, in 377 seconds with
pip's cache warm. **Test** then passed on the R9700: the load, with its warm-up line, took 20 seconds, and the check sentence
2.7 seconds of audio in 0.5 seconds. Once loaded, Kokoro spoke each sentence there in 0.6 to 0.9 seconds, six to ten times faster
than real time.

## Phonon on the CPU

Phonon 31M English is a very small speech model: its checkpoint is 65 MB, and it runs on an ordinary computer without a graphics card
and without PyTorch. It speaks English in 37 preset voices (12 American, 13 British and 12 characters, among them a demon, an ogre and
a snow queen) and takes a seed, a temperature and a pace shift. It cannot clone a recording, design a voice or take an acting direction.
`setup.bat` offers it; to add it later, run

```powershell
tools\setup-phonon.bat
```

or `.venv\Scripts\python.exe tools\install_phonon.py`. It prints its plan and asks before it changes anything. `--dry-run` shows the
plan and runs the checks without changing anything, and `--yes` accepts the plan without asking. The **Install** button on the Phonon
card of **Models & features** runs the same installer, and works the way [Kokoro's does](#kokoro-on-the-cpu).

Phonon gets a Python environment of its own, `.venv-phonon`, made from the same Python 3.12 that `setup.bat` used, so installing it
changes no other model's packages and leaves their tests as they were. It installs into this folder, in `.venv-phonon`, `hf-cache`
and `out\phonon`:

1. **8 pinned Python packages** from [requirements/phonon.txt](../requirements/phonon.txt): the `ptts` runtime, a 7 MB wheel that
   needs only NumPy, and the core's own NumPy, SciPy and SoundFile at the same versions. There is no PyTorch. That is 60 MB to
   download and 240 MB on disk, and pip checks every wheel against the SHA-256 in that file.
2. **The Phonon files** at pinned revisions: the 65 MB model with its tokenizer, configuration and default voice from
   `gradium/phonon-31m-en`, and the 37 English preset voices with their catalog from `gradium/phonon-voices` (10 MB). That is 75 MB to
   download. Every file is checked against the SHA-256 in [catalog/phonon_snapshot.json](../catalog/phonon_snapshot.json). An
   interrupted download resumes where it stopped, and a file that fails its check is deleted rather than kept.
3. **A speech check.** A fresh process in `.venv-phonon` loads Phonon without using the network and speaks the sentence the Models
   page uses. The clip stays in `out\phonon\install-check.wav` beside a small receipt of what was installed.

Run it again to continue after an interruption or to repair a damaged file: it installs only what is missing. It stops before it
changes anything when it is not run with this folder's own Python, when a package it pins is already in `.venv-phonon` at another
version, when this folder's path is too long for Windows' 259-character limit (move the lab to a path such as `C:\voice-lab`, or
switch on long paths in Windows), or when the disk is too full. If you made `.venv-phonon` yourself, `--checkpoint-only` fetches
the model files and leaves its packages alone.

The studio's picker groups the voices as American English, British English and Characters, and **Cast library** can add any of them
as an identity. The larger Phonon models of the family (40M) are licensed CC BY-NC 4.0 and are not offered.

Licences: the model's weights, tokenizer and default voice are Apache-2.0 (its model card says so), and the `ptts` runtime is MIT OR
Apache-2.0. The 37 preset voices come from a separate Gradium repository that has no model card and no LICENSE file, so nothing says
what audio made with them may be used for. Ask Gradium before you publish a recording that uses one. The model card also asks that
Phonon not be used to impersonate a real person, and that listeners be told when speech is synthetic where that matters to them.

What it does here, measured on one computer with only the CPU: it loads in under half a second, and a clip takes about a fifth of its
own length to make (a real-time factor of 0.12 to 0.36 across the 37 voices). One worker holds about 150 MB when loaded and peaked at
about 510 MB while speaking a line of 1,200 characters; the Lab asks for 2 GB of free RAM before it loads it. A pace shift of -0.5 made
one 18-word sentence 22% shorter and +0.5 made it 19% longer.

A seed gives nearly the same clip, not the same file: two clips from one seed differ by about a millionth of full scale, and running
with one thread instead of all of them moved the end of a clip by one 80 ms frame. Do not expect an identical clip on another computer.

To remove Phonon, delete `.venv-phonon`, `hf-cache\hub\models--gradium--phonon-31m-en`, `hf-cache\hub\models--gradium--phonon-voices`
and `out\phonon`. If an earlier version installed `ptts` into `.venv`, run `tools\setup-phonon.bat` again, which makes `.venv-phonon`
and keeps the model files; `ptts` left in `.venv` does nothing there.

The recipe was checked on one Windows 11 computer with Python 3.12.10, using only the CPU, from a copy of the Lab that had only the
core packages: **Install** on the Models page ran the installer in 30 seconds and the card read *Installed, not tested*; **Test**
passed (2.6 s of audio in 0.3 s); and all 37 voices spoke, each a different clip. With its own `.venv-phonon`, the installer ran
again from a fresh copy in 67 seconds and the studio started from it passed **Test** (a real-time factor of 0.17). If the speech check fails with a message about a
missing DLL, install the [Microsoft Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe) (x64) and run the
installer again. Other Windows setups have not been tried.

## Chatterbox Turbo on the CPU

Chatterbox Turbo 350M, from Resemble AI, clones a voice: give it a recording of more than five seconds and it speaks new English
lines in that voice. It also performs tags such as `[laugh]`, `[chuckle]` and `[cough]` written into the text. It runs on an
ordinary computer without a graphics card, though more slowly than it speaks (see below). `setup.bat` offers it; to add it later,
run

```powershell
tools\setup-chatterbox.bat
```

or `.venv\Scripts\python.exe tools\install_chatterbox.py`. It prints its plan and asks before it changes anything. `--dry-run` shows
the plan and runs the checks without changing anything, `--yes` accepts the plan without asking, and `--gpu` takes GPU builds
of PyTorch and torchaudio for this computer's graphics card, [NVIDIA's](#nvidia-graphics-cards) or [AMD's](#amd-radeon-cards)
(`--nvidia` asks for NVIDIA's alone). The **Install** button on the Chatterbox Turbo card of **Models & features** runs the same
installer, and works the way [Kokoro's does](#kokoro-on-the-cpu).

Chatterbox gets a Python environment of its own, `.venv-chatterbox`, as every model does: it needs PyTorch 2.6, and Kokoro's
`.venv-kokoro` has PyTorch 2.12, so the two could not share one. The installer makes it from the same Python 3.12 that `setup.bat`
used, and installs into this folder, in `.venv-chatterbox`, `hf-cache` and `out\chatterbox`:

1. **73 pinned Python packages** from [requirements/chatterbox-cpu.txt](../requirements/chatterbox-cpu.txt), among them PyTorch 2.6
   for the CPU, Transformers, librosa and `chatterbox-tts` 0.1.7 itself: 400 MB to download and 2.0 GB installed. pip checks every
   file against the SHA-256 in that list. They are the versions pip resolved for `chatterbox-tts` 0.1.7 with the core's NumPy and
   SoundFile, less what Turbo never imports: the Gradio demo apps, the Japanese and Chinese text packages of Chatterbox's
   multilingual model, and a developer tool. setuptools stays at 81.0.0, because Chatterbox's watermarker imports `pkg_resources`,
   which later releases dropped. pip also keeps its downloads in its usual cache in your user profile.
2. **The Turbo checkpoint** at the pinned revision (749d1c1) of `ResembleAI/chatterbox-turbo` on Hugging Face: the 1.9 GB language
   model, the 1.1 GB speech decoder, the speaker encoder, the built-in voice, the tokenizer and the model card, 3.0 GB in all. The
   repository's ten-step decoder, another 1.1 GB that Turbo does not use, is left out. Every file is checked against the SHA-256 in
   [catalog/chatterbox_turbo_snapshot.json](../catalog/chatterbox_turbo_snapshot.json). An interrupted download resumes where it
   stopped, and a file that fails its check is deleted rather than kept.
3. **A speech check that clones.** A fresh process in `.venv-chatterbox` loads Turbo without using the network, speaks a paragraph
   in its built-in voice, clones that recording, and speaks the Models page's check sentence in the cloned voice. Both clips stay
   in `out\chatterbox` (`install-reference.wav` and `install-check.wav`) beside a small receipt of what was installed, which also
   records how the voice match scored the clone against its reference.

Run it again to continue after an interruption or to repair a damaged file: it installs only what is missing. It stops before it
changes anything when it is not run with this folder's own Python, when a package it pins is already in `.venv-chatterbox` at
another version, when this folder's path is too long for Windows' 259-character limit (move the lab to a path such as
`C:\voice-lab`, or switch on long paths in Windows), or when the disk is too full: a first install needs about 6 GB free. To run
Chatterbox on a graphics card, use `--gpu` (see [NVIDIA graphics cards](#nvidia-graphics-cards) and
[AMD Radeon cards](#amd-radeon-cards)); for any other GPU build, make `.venv-chatterbox` yourself with PyTorch and
`chatterbox-tts`, then run the installer with `--checkpoint-only`: it fetches the model files and leaves your packages alone. The
CPU recipe and AMD's build have been tried; NVIDIA's has not.

To clone a voice, open **Voice cloning**, choose Chatterbox Turbo, record or choose a recording longer than five seconds, write
down its words, where it came from and what it may be used for, and press **Save the voice and hear it**. **Test** on the Models
page speaks in the built-in voice, unless `reference\af_heart.wav` exists (the synthetic clip Kokoro's installer and Kokoro's first
load make), which it then clones. A call to
`/api/speak` that clones must name its `reference_path` unless that clip exists; with `clone` set to false it uses the built-in
voice.

Licences: the Chatterbox code (`chatterbox-tts`) and the Turbo weights are MIT (Resemble AI; the model card says so), and a few
of its decoder files keep Apache-2.0 headers from CosyVoice. Every clip Chatterbox makes carries Resemble AI's Perth watermark, a
mark you cannot hear that detection tools can find; the Lab does not remove it. Most of the packages are MIT, BSD or Apache. soxr
and the libsndfile library inside SoundFile are LGPL-2.1, and certifi and tqdm are MPL-2.0. They are installed on your computer at
your request and are not part of this repository. The model card asks that it not be used to do harm; read
[responsible use](RESPONSIBLE_USE.md) before you clone anyone's voice.

What it does here, measured on one computer with only the CPU (an 8-core AMD Ryzen 7 PRO 8845HS): it loads in 10 to 30 seconds
(the first load after installing is the slow one, and the Models page's load includes a short warm-up line), prepares a voice
from a recording in one to three seconds, and takes two and a half to three times as long as the speech it makes (a real-time
factor of 2.5 to 3). One worker holds 3.3 GB when loaded, peaked at 6.1 GB while it loaded (the weights are read whole
before they are copied into the model), and held 5.0 GB after speaking a line of 1,200 characters; the Lab asks for 8 GB of free
RAM before it loads it ([`min_free_ram_gb`](#hardware-and-state-settings) changes that for one computer). Keep lines to a few
sentences: given 1,200 characters, it stopped after 30 to 36 seconds of audio, and the
take's checks flag audio much shorter than its text.

On an AMD Radeon AI PRO R9700, `tools\setup-chatterbox.bat --gpu` switched a `.venv-chatterbox` that held the CPU build to
[AMD's build](#amd-radeon-cards) in 174 seconds with the model files in place: pip replaced PyTorch 2.6 and torchaudio 2.6 with
AMD's PyTorch 2.12 and torchaudio 2.11 and added the ROCm runtime and the R9700's code, 4.9 GB installed in all. Its speech check
cloned the built-in voice and spoke 2.5 seconds of audio in 2.0 seconds, and the voice match scored the clone 0.86 against its
reference. **Test** passed on the card: the load took 32 seconds and the check sentence 2.1 seconds of audio in 1.8 seconds.
Once loaded, Turbo took about as long as the speech it made.

To remove Chatterbox, delete `.venv-chatterbox`, `hf-cache\hub\models--ResembleAI--chatterbox-turbo` and `out\chatterbox`. The voice
match then says it is not installed.

If you set Chatterbox up in `.venv` by hand before this installer existed, the Lab now looks for it in `.venv-chatterbox`. Run the
installer, which keeps the checkpoint files already in `hf-cache` and fetches only what is missing, or build `.venv-chatterbox`
yourself with the packages you had (a GPU build of PyTorch, say) and run it with `--checkpoint-only`.

The recipe was checked on one Windows 11 computer with Python 3.12.10, using only the CPU, from fresh clones of the repository
after `setup.bat`. `tools\setup-chatterbox.bat` made `.venv-chatterbox` and installed the 73 packages (pip's cache was warm), and was
stopped part way through the download. Run again, it kept the packages, resumed the half-fetched file where it stopped, and
finished in 252 seconds; its speech check spoke in the built-in voice and cloned it. In the studio started from that folder,
**Test** passed (2.4 s of audio in 6.6 s), and the calls the Voice cloning page makes saved a voice from an 11.5-second recording
and spoke a test line in it: the voice match scored that take 0.92 against the recording and 0.78 against Turbo's built-in
voice. In a second fresh clone, **Install** on the Turbo card ran the installer in 308 seconds with the model files already in
`hf-cache`, and **Test** then passed. If the speech check fails with a message about a missing DLL, install the
[Microsoft Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe) (x64) and run the installer again. Other
Windows setups have not been tried.

### Chatterbox 500M and Voice Conversion

Chatterbox 500M (the original, larger Chatterbox, with exaggeration and pace controls and a built-in voice) and Chatterbox Voice
Conversion (which says a recording again in the voice of another) run in the same `.venv-chatterbox` and read one checkpoint,
`ResembleAI/chatterbox` at revision 5bb1f6e. **Install** on either card, or

```powershell
tools\setup-chatterbox.bat --original
```

installs both: the environment and its 73 packages when Turbo is not installed yet (with `--gpu`, the GPU build), and then the
2.1 GB language model, the 1.1 GB speech decoder that Voice Conversion uses too, the speaker encoder, the built-in voice, the
tokenizer and the model card, 3.2 GB in all, each checked against the SHA-256 in
[catalog/chatterbox_snapshot.json](../catalog/chatterbox_snapshot.json). The repository's multilingual model and its copies of the
same weights in PyTorch's pickle format, another 14 GB, are left out. Its speech check loads Chatterbox 500M without using the
network and speaks the Models page's check sentence in the built-in voice, then Voice Conversion says that clip again, with the
clip itself as the target voice. Both clips stay in `out\chatterbox` (`install-original.wav`, `install-vc.wav`) beside
`installation-original.json`. The weights are MIT, like Turbo's, and its clips carry the same Perth watermark.

What it did here, on the same computer with only the CPU: **Install** on the Chatterbox 500M card took 32 minutes, most of it the
3.2 GB download (pip's cache was warm, and a stalled download resumed by itself); the installer's speech check loaded the model in
12 seconds and spoke 1.9 seconds of audio in 31 seconds, and Voice Conversion said it again in 4 seconds. **Test** then passed:
the load, with its warm-up line, took 41 seconds, and the check sentence 16.5 seconds. Converting a 1.9-second recording into the
voice of a 9-second one took 13 seconds once Voice Conversion was loaded, and 31 seconds with the load. The Lab asks for 10 GB of
free RAM before it loads either of them.

With AMD's build on the R9700, **Test** on the Chatterbox 500M card passed: the load took 36 seconds and the check sentence 2.6
seconds of audio in 6.6 seconds. Once loaded, it took about twice as long as the speech it made. Voice Conversion, loaded on the
card, said a 2-second clip again in the voice of an 8-second one in 2.0 seconds; its first conversion after the load took 20
seconds.

To remove them, delete `hf-cache\hub\models--ResembleAI--chatterbox` and, in `out\chatterbox`, `install-original.wav`,
`install-vc.wav` and `installation-original.json`. `.venv-chatterbox` is Turbo's too: delete it only to remove all three.

## NVIDIA graphics cards

Kokoro and the three Chatterbox models can run on an NVIDIA graphics card with a GPU (CUDA) build of PyTorch instead of the CPU
one, and the Qwen3-TTS models, VoxCPM2 and Breeze TTS 2 run only on a graphics card, NVIDIA's or
[AMD's](#amd-radeon-cards) (their sections follow). **Every NVIDIA build was checked on one laptop**, with a GeForce RTX 5070
Laptop GPU (8 GB) and NVIDIA driver 617.14: each model installed, passed its speech check and passed **Test** (the table
below). On another NVIDIA card, a [hardware report](TROUBLESHOOTING.md#reporting-a-problem) tells the next person how it went.

```powershell
tools\setup-kokoro.bat --gpu
tools\setup-chatterbox.bat --gpu
```

`--gpu` takes the GPU build for this computer's card, which is NVIDIA's when there is an NVIDIA driver; `--nvidia` asks for
NVIDIA's alone. `setup.bat` offers the same when it finds an NVIDIA driver, and so does **Install** on a model's card when its
switch says GPU (below). Before anything is downloaded, each installer asks NVIDIA's own `nvidia-smi` and the driver itself
(`nvcuda.dll`) which card and driver this computer has, and refuses a build that cannot run there: without a driver
(`System32\nvcuda.dll`), when the driver cannot start CUDA on the card (as when a laptop's card is switched off), on a card
older than the build has code for, or with a driver older than 580. Once pip is done, it has the new PyTorch start CUDA
before it fetches the model files, and then it runs its speech check on the card. `setup.bat` asks once for both models and
gives each the build that runs on the card, and says why when one gets its CPU build.

| Model | PyTorch build | Cards | Download, beyond the CPU install |
|---|---|---|---|
| Kokoro | 2.12.0, CUDA 13.0 ([requirements/kokoro-nvidia.txt](../requirements/kokoro-nvidia.txt)) | GeForce GTX 16 and RTX 20 series or newer, RTX 50 included, with an NVIDIA driver of version 580 or later | about 1.8 GB |
| Chatterbox Turbo, 500M and VC | 2.12.0 and torchaudio 2.11.0, CUDA 13.0 ([requirements/chatterbox-nvidia.txt](../requirements/chatterbox-nvidia.txt)) | the same as Kokoro | about 1.7 GB |

On a computer with an NVIDIA driver, the Qwen3-TTS models, VoxCPM2 and Breeze TTS 2 get the same PyTorch and torchaudio files,
and their installers make the same checks. VoxCPM2's and Breeze's also refuse a card with less graphics memory than the model
needs, 7 GB and 8 GB, which `nvidia-smi` or the driver reports; when neither can say, they stop rather than guess. On a
computer whose card is an AMD Radeon they get AMD's build instead ([AMD Radeon cards](#amd-radeon-cards)).

What the models did on the RTX 5070 Laptop GPU, from the Models page's **Test** with the model already loaded (memory is what
`nvidia-smi` showed for the whole card):

| Model | Spoke | Graphics memory at most |
|---|---|---|
| Kokoro | 2.7 s of audio in 0.19 s | 0.8 GB |
| Chatterbox Turbo | 2.4 s in 1.9 s | 3.2 GB |
| Chatterbox 500M | 2.1 s in 4.0 s | 3.6 GB |
| Qwen3-TTS 0.6B Base | 1.8 s in 0.83 s | 2.8 GB |
| Qwen3-TTS 1.7B Base | 2.7 s in 1.4 s | 4.7 GB |
| Qwen3-TTS 1.7B VoiceDesign | 1.9 s in 0.96 s | 4.5 GB |
| Qwen3-TTS 1.7B CustomVoice | 2.6 s in 1.3 s | 4.6 GB |
| VoxCPM2 | 4.0 s in 9.7 s | 5.7 GB |
| Breeze TTS 2 | 2.6 s in 17 s | 7.4 of 8 GB |

Chatterbox Voice Conversion passed its installer's check there too (2.0 s of audio said again in 1.8 s). Breeze's **Test**
passed on this card, where it drives no display, for the short check sentence; its installer takes an 8 GB card and warns
that a long line may run out of memory on one. Loading took 26 to 84 seconds, much of it PyTorch's CUDA 13.0 build preparing code for the RTX 50 card.

On a laptop, a power-saving, Eco or iGPU-only mode can switch the NVIDIA card off while its driver stays installed. The
installers then stop before they download anything and say so; [Troubleshooting](TROUBLESHOOTING.md#graphics-cards) has
the details.

Chatterbox asks for PyTorch 2.6, and PyTorch 2.6 has no build for RTX 50 series cards, so its NVIDIA build is the PyTorch 2.12
that Kokoro's uses (one download serves both, from pip's cache) with torchaudio 2.11, the newest torchaudio. Chatterbox Turbo
loaded, spoke and cloned a voice with those two (their CPU builds) before the list was written. The CUDA builds carry NVIDIA's
CUDA libraries inside them, under NVIDIA's own licence terms; like the other packages they are installed on your computer at
your request and are not part of this repository.

### The GPU/CPU switch

When the service finds an NVIDIA driver, or an AMD card that AMD's ROCm build of PyTorch has code for, it asks its workers for
the card (`cuda`, the name a ROCm build answers to as well), and every card on **Models & features** gets a **Runs on GPU |
CPU** switch. It decides where that model runs from its next load (a loaded model is unloaded when it is
switched), and the choice is kept in `data/engines/devices.json`. A model that was not switched uses the card when its PyTorch
can.

- **A model that is not installed** installs the build its switch shows: **Install** puts in the GPU build for this computer's
  card when it says GPU (NVIDIA's, or [AMD's](#amd-radeon-cards) on a computer with an AMD Radeon), and the CPU build when it
  says CPU. GPU is greyed out, with the reason, when the card or driver cannot run the build.
- **A model installed with the CPU build** runs on the CPU. Switched to GPU, its card offers **Install GPU build**: its
  installer's `--gpu` replaces PyTorch (and torchaudio, for Chatterbox) in its environment, adds AMD's runtime and the code for
  the card's chip on an AMD card, and leaves everything else, then runs the speech check on the card. The installer refuses to
  touch an environment holding any other package at a version it does not pin.
- **A model with a GPU build** can be kept on the CPU with the switch; a CUDA or ROCm build runs on the CPU too.
- Phonon, ZONOS3-Mini and Drama 3 run on the CPU, so their GPU is greyed out.
- The Qwen3-TTS models, VoxCPM2 and Breeze TTS 2 run only on the card, so their switch stays on GPU and CPU is greyed out.
  Their **Install** always puts in the GPU build for this computer's card. Where the app can install neither build (no NVIDIA
  driver or AMD card, a card or driver the build cannot run on, or too little graphics memory), their card has no **Install**
  and says why.

A model whose PyTorch cannot use the card after all (a CUDA build with no code for this card) still runs on the CPU, and its
card says it ran on the CPU. `"device": "cpu"` in `runtime.local.json`, or `--device cpu`, keeps every model on the CPU and
hides the switches. Going back from a GPU build to the CPU build takes deleting the environment folder (`.venv-kokoro` or
`.venv-chatterbox`) and installing again; the model files in `hf-cache` stay.

## AMD Radeon cards

Every model that runs on a graphics card in the Lab runs on an AMD Radeon card too. On a computer without an NVIDIA driver, the
installers of the four Qwen3-TTS models, VoxCPM2 and Breeze TTS 2 (and **Install** on their cards) put in AMD's ROCm 7.14 builds
of PyTorch 2.12 and torchaudio 2.11, from AMD's own index, in place of the CUDA builds, and leave the rest of the model's list as
it is. Kokoro and the three Chatterbox models take the same builds in place of their CPU ones when asked for their GPU build:

```powershell
tools\setup-kokoro.bat --gpu
tools\setup-chatterbox.bat --gpu
```

or **Install** (or **Install GPU build**) on their cards with the switch on GPU, or the question `setup.bat` asks. Nothing needs
setting up by hand beyond AMD's graphics driver (AMD Software: Adrenalin Edition, or PRO Edition for a workstation card).

- **The card's chip.** Before anything is downloaded, the installer asks AMD's OpenCL driver, which comes with every AMD graphics
  driver for Windows, which cards this computer has and which chip each one is: gfx1201 for a Radeon AI PRO R9700 or RX 9070,
  gfx1103 for the Radeon 780M in a Ryzen processor. AMD publishes the code for each chip in packages of its own, so pip fetches
  only this card's. [requirements/amd-rocm.txt](../requirements/amd-rocm.txt) pins every file by its SHA-256: PyTorch,
  torchaudio, the ROCm runtime they load, and the code for 20 chips, those of the Radeon RX 5000, 6000, 7000 and 9000 series,
  the Radeon PRO and AI PRO cards built on them, and the Radeon graphics in Ryzen processors. A card with another chip (a Radeon
  RX 500 or Vega, say) is refused by name before anything changes.
- **Which card, on a computer with two.** The Lab uses one AMD card: the one `HIP_VISIBLE_DEVICES`, or `hip_visible_devices` in
  `runtime.local.json`, names; otherwise a separate card before one built into the processor, then the one with the most
  memory. The plan says which it chose. Once PyTorch is in, the installer asks it which number it gives that card, finding it by
  its PCI bus, and writes the number to `runtime.local.json` as `"hip_visible_devices"`, which every model's worker reads before
  PyTorch starts.
- **Size.** For the R9700, AMD's packages were 1.4 GB to download and took 4.2 GB in each model's environment; each installer's
  plan gives its model's total.
- **One package built from source.** `rocm`, a small part of the runtime, is published by AMD only as source: pip builds it after
  the wheels are in, with the setuptools the model's own list pins, so pip runs nothing the lists do not pin.
- **MIOpen stays off.** On an AMD card every model runs its convolutions and LSTMs with PyTorch's own kernels rather than AMD's
  MIOpen library, which tunes its kernels for every new length of input. On the R9700, with MIOpen, Kokoro took 11 to 53 seconds
  over each sentence of a new length (0.6 to 0.9 seconds without it), Qwen3-TTS's first take after a load took 18 to 25 seconds
  (3 without), and Breeze took 35 to 150% longer over each take of a new length, while allocating the same graphics memory at
  most. The first sentence after a load still takes 10 to 20 seconds while the card's kernels load; the Models page's load
  speaks a warm-up line for that.

AMD's packages carry the ROCm runtime and libraries under AMD's own licence terms; like the other packages they are installed on
your computer at your request and are not part of this repository.

What it did on the development computer, an AMD mini PC with a Radeon AI PRO R9700 (32 GB) beside the Radeon 780M in its Ryzen 7
PRO 8845HS: each installer chose the R9700 (the first wrote `"hip_visible_devices": "1"`, and the others found it there) and
passed its speech check on it (each model's section has the numbers). Qwen3-TTS 1.7B CustomVoice and Kokoro were installed from
their cards on the Models page, a `.venv-chatterbox` that held the CPU build was switched with `tools\setup-chatterbox.bat --gpu`, and
**Test** passed on the R9700 for Qwen3-TTS 1.7B CustomVoice, Kokoro, Chatterbox Turbo and Chatterbox 500M. **No other AMD chip
has been tried yet**: if it works, or does not, a
[hardware report](TROUBLESHOOTING.md#reporting-a-problem) helps the next person.

## Qwen3-TTS on a graphics card

The four Qwen3-TTS models run only on a graphics card in the Lab: their fast decoder, faster-qwen3-tts, records CUDA graphs (HIP
graphs on an AMD card), so there is no CPU build and their switch stays on GPU. **Install** on a Qwen card (it appears when the
computer has an NVIDIA card and driver the build runs on, or an AMD card that [AMD's build](#amd-radeon-cards) has code for), or
the launcher with the model's name:

```powershell
tools\setup-qwen.bat --model 0.6b-base
tools\setup-qwen.bat --model 1.7b-base
tools\setup-qwen.bat --model 1.7b-voice-design
tools\setup-qwen.bat --model 1.7b-custom-voice
```

| Model | What it does | Model files |
|---|---|---|
| Qwen3-TTS 0.6B Base (`0.6b-base`) | clones a voice from a short recording; the smallest and fastest | 2.5 GB |
| Qwen3-TTS 1.7B Base (`1.7b-base`) | clones a voice from a short recording | 4.5 GB |
| Qwen3-TTS 1.7B VoiceDesign (`1.7b-voice-design`) | makes a new voice from a written description | 4.5 GB |
| Qwen3-TTS 1.7B CustomVoice (`1.7b-custom-voice`) | speaks in nine preset voices that take an acting direction | 4.5 GB |

The installer prints its plan and asks first (`--dry-run` and `--yes` work as for the other installers), and installs into this
folder, in `.venv-fqwen`, `hf-cache` and `out\qwen`:

1. **66 pinned Python packages** from [requirements/qwen-nvidia.txt](../requirements/qwen-nvidia.txt) into `.venv-fqwen`, which
   the four models share: the CUDA 13.0 builds of PyTorch 2.12.0 and torchaudio 2.11.0 (the same files as Chatterbox's NVIDIA
   build), faster-qwen3-tts 0.4.0, qwen-tts-hf 0.1.1.post1 and Transformers 5.15.1, the versions the Lab's Qwen worker was
   checked with. About 2.1 GB to download and 5.3 GB installed, once for all four. The upstream Gradio demo app and what only it
   needs are left out. On an AMD card, [AMD's ROCm builds](#amd-radeon-cards) of PyTorch and torchaudio take the place of the
   CUDA ones, with the ROCm runtime and the code for the card's chip: 73 packages for the R9700, which took 4.9 GB installed.
2. **The model's checkpoint** at the revision the catalog pins: the model, the 0.7 GB speech tokenizer that turns its codes into
   sound, the text tokenizer, its settings and the model card, each checked against the SHA-256 in
   `catalog/qwen3_tts_<model>_snapshot.json`.
3. **A speech check on the card**: a fresh process loads the model through the Lab's Qwen worker without using the network,
   warms it up with a short line, and speaks the Models page's check sentence: the Base models clone `reference\af_heart.wav`,
   the clip Kokoro's installer makes (so install Kokoro first), VoiceDesign makes a voice from a description, and CustomVoice
   uses its first preset voice. The clip and a receipt stay in `out\qwen` (`install-<model>.wav`, `installation-<model>.json`),
   with how much graphics memory it used.

Before anything is downloaded it stops on a computer with neither an NVIDIA driver nor an AMD card, with an NVIDIA card older
than the GeForce GTX 16 and RTX 20 series or a driver older than 580, or with an AMD card whose chip AMD's build has no code
for. Each model wants 10 GB of free RAM before it loads. On a GeForce RTX 5070 Laptop GPU (8 GB) all four installed and passed
**Test**, each speaking about twice as fast as real time once loaded, with 2.8 to 4.7 GB of graphics memory ([NVIDIA graphics
cards](#nvidia-graphics-cards)). What it did on one computer with an AMD Radeon AI PRO R9700 (32 GB), installed with AMD's
build: the 1.7B VoiceDesign loaded and warmed up in 50 seconds, spoke 1.9 seconds in 1.3 seconds and used at most 4.5 GB of
graphics memory, and the 1.7B CustomVoice spoke 2.7 seconds in 3.9 seconds with at most 4.6 GB. With MIOpen switched off ([AMD
Radeon cards](#amd-radeon-cards)), **Test** passed for both, after loads of 15 and 17 seconds, and once loaded the CustomVoice
spoke sentences of 1 to 8 seconds about twice as fast as real time (7.8 seconds in 3.7). Earlier, in an environment made by hand
from ROCm builds of the same packages, the 0.6B Base loaded in 40 seconds, used at most 2.8 GB, and its **Test** made 2.2
seconds of speech in 3.8 seconds. An 8 GB card should therefore hold one 1.7B model, with other programs' use of the card on
top; close games and other models if a load runs out of graphics memory.

For a graphics card neither build runs on, make `.venv-fqwen` yourself with a GPU build of PyTorch for it, faster-qwen3-tts
0.4.0 and the other packages, then run the launcher with `--checkpoint-only`: it fetches the model files, leaves the packages
alone and runs the speech check on that card.

Licences: the Qwen3-TTS weights and `qwen-tts-hf` are Apache-2.0 (the Qwen team, Alibaba; the model cards say so), and
`faster-qwen3-tts` is MIT. Most of the other packages are MIT, BSD or Apache; soxr and the libsndfile library inside SoundFile are
LGPL-2.1, certifi and tqdm are MPL-2.0, the CUDA builds carry NVIDIA's CUDA libraries under NVIDIA's own terms, and AMD's builds
carry AMD's ROCm runtime and libraries under AMD's. They are installed on your computer at your request and are not part of this
repository.

To remove one model, delete its folder in `hf-cache\hub` (`models--Qwen--Qwen3-TTS-12Hz-0.6B-Base`, say) and its two files in
`out\qwen`; delete `.venv-fqwen` only when removing all four.

## VoxCPM2 on a graphics card

VoxCPM2 (OpenBMB, 2B) makes a voice from a written description or clones one from a recording, and speaks at 48 kHz. The Lab
runs it only on a graphics card with at least 7 GB of memory. **Install** on its card (it appears when the computer has an
NVIDIA card and driver the build runs on, or an AMD card that [AMD's build](#amd-radeon-cards) has code for), or:

```powershell
tools\setup-voxcpm.bat
```

It prints its plan and asks first, and installs into this folder, in `.venv-voxcpm`, `hf-cache` and `out\voxcpm2`:

1. **62 pinned Python packages** from [requirements/voxcpm-nvidia.txt](../requirements/voxcpm-nvidia.txt) into `.venv-voxcpm`:
   the CUDA 13.0 builds of PyTorch 2.12.0 and torchaudio 2.11.0 (the same files as the other NVIDIA builds), Transformers
   5.15.1, librosa, einops, pydantic, safetensors and tqdm, at the versions the Lab ran VoxCPM2 with. About 2.1 GB to download
   and 5.1 GB installed. On an AMD card, [AMD's ROCm builds](#amd-radeon-cards) take the place of the CUDA ones, with the ROCm
   runtime and the code for the card's chip: 69 packages for the R9700, which took 4.8 GB installed.
2. **VoxCPM's source files**: the 25 files its inference imports, from github.com/OpenBMB/VoxCPM at the commit the Lab was
   checked with (f772e49), into `out\voxcpm2\source`, where the Lab's worker reads them, each checked against the SHA-256 in
   [catalog/voxcpm2_source.json](../catalog/voxcpm2_source.json). VoxCPM is not installed as a package, so the long list of
   packages its own package asks for (a Gradio demo, the ModelScope denoiser, fine-tuning, text normalization) is never needed.
3. **The checkpoint** `openbmb/VoxCPM2` at the pinned revision: the 4.6 GB model, the 0.4 GB audio decoder, the tokenizer,
   settings and model card, 5.0 GB in all, into the top of `hf-cache` (where the worker has always read it), each checked against
   the SHA-256 in [catalog/voxcpm2_snapshot.json](../catalog/voxcpm2_snapshot.json).
4. **A speech check on the card**: the Lab's VoxCPM2 worker loads the model without using the network and speaks the Models
   page's check sentence in a voice made from a description. The clip and a receipt stay in `out\voxcpm2`.

It stops before anything is downloaded on a computer with neither an NVIDIA driver nor an AMD card, with an NVIDIA card or
driver the CUDA 13.0 build cannot run on, or with an AMD card whose chip AMD's build has no code for. On a GeForce RTX 5070
Laptop GPU (8 GB) it installed and passed **Test**: it loaded in 26 seconds and spoke 4.0 seconds in 9.7 once loaded, with at
most 5.7 GB of graphics memory. Installed with AMD's build on a computer with an AMD Radeon AI PRO R9700, it loaded in 22
seconds, and its first take, the check sentence, was 4.6 seconds of speech made in 36 seconds with the warm-up, using at most 5.8
GB of graphics memory. Before the installer could do that, the same computer ran it with `--checkpoint-only` and an empty
`.venv-voxcpm` that borrows the Qwen environment's ROCm packages (below): it fetched
the 25 source files from GitHub, loaded in 27 seconds and used at most 6.3 GB of graphics memory. The check sentence, with the
Models page's fixed seed 42, ran on to 20.8 seconds of audio there, most of it after the sentence ended; the same sentence with
seeds 7 and 1234 took 3.5 and 2.7 seconds, made in 4.6 and 3.3 seconds. The Lab now catches such a take (below). In a clean
environment from the same package list (with PyTorch's CPU build in place of the CUDA one), VoxCPM2 loaded and spoke a
sentence on the CPU, which checks that the list holds everything its inference imports.

**A take that runs on.** VoxCPM2 sometimes keeps going after its text has ended, until it reaches a length cap of about a
second for each text token: six audio patches of 0.16 seconds a token, plus ten, which is VoxCPM's own rule. VoxCPM counted the
voice description or direction the Lab puts in front of the text too, and that raised the cap: it is how the check sentence
reached 20.8 seconds. The Lab now sets the cap by the spoken text alone, and makes a take that reaches it again from a seed
derived from the one asked for, up to three tries; not the next seed, which **Perform** gives its next take. The take keeps
the seed asked for in its settings, and its saved generation details (`backend_result`) name the seed its audio came from and
each try. When all three tries run on, the generation fails rather than save a take that ran on. Checked again on the R9700,
the check sentence with seed 42 ran on in its first try and stopped at 11.2 seconds, and the second try made a 4.6-second
take, the last 2.2 seconds of it quiet; seeds 7 and 1234 made the same 3.5 and 2.7 seconds as before, at their first try.

For a graphics card neither build runs on, make `.venv-voxcpm` yourself with a GPU build of PyTorch and the packages above and
run the launcher with `--checkpoint-only`, which fetches the source and model files and leaves the packages alone. A
`.venv-voxcpm` with no PyTorch at all borrows the packages of `.venv-fqwen` instead, read-only and in VoxCPM2's worker only: that
is how the Lab first ran it, with a ROCm build of PyTorch for an AMD card in `.venv-fqwen`.

Licences: the VoxCPM2 weights and VoxCPM's code are Apache-2.0 (OpenBMB). The packages keep their own licences, as for
Qwen3-TTS above. To remove VoxCPM2, delete `.venv-voxcpm`, `out\voxcpm2` and `hf-cache\models--openbmb--VoxCPM2`.

## Breeze TTS 2 on a graphics card

Breeze TTS 2 (3B) makes a voice from a written description, clones one from a recording and its transcript, and takes
direction such as whispering. **Its weights are not open for commercial use**: they, the converted files the Lab installs and
what you make with them on your own computer are under the
[BreezeBlue Research and Non-Commercial License](https://huggingface.co/BreezeBlue/Breeze-TTS-2/blob/main/LICENSE), and
commercial use needs written permission from RESONIA, INC. Read it before you install; the installer's plan says this first,
and installing the weights means accepting it. Breeze's code, in `breeze\` in this folder, is Apache-2.0.

The Lab runs Breeze only on a graphics card, with its BF16 weights, and it needs one with **8 GB of memory**, and 10 GB or
more is better: it peaked at 7.5 GB for a short line (on an RTX 5090, by its model card, and on the AMD card below), and a
29-second take allocated 9.5 GB. On an 8 GB card keep lines to a sentence or two; a longer one may run out of memory, and the
Lab then says to split it. The repository's
smaller INT8 builds need ComfyUI's own kernels, which the Lab does not have. **Install** on its card appears when the computer
has an NVIDIA card big enough and a driver the build runs on, or an AMD card big enough that [AMD's build](#amd-radeon-cards)
has code for, or:

```powershell
tools\setup-breeze.bat
```

It prints its plan and asks first, and installs into this folder, in `.venv-breeze`, `breeze\models` and `out\breeze`:

1. **41 pinned Python packages** from [requirements/breeze-nvidia.txt](../requirements/breeze-nvidia.txt) into `.venv-breeze`:
   the CUDA 13.0 builds of PyTorch 2.12.0 and torchaudio 2.11.0, Transformers 5.17.0, accelerate, safetensors, NumPy and
   SoundFile, the versions the Lab's Breeze environment was checked with. About 2.0 GB to download and 4.8 GB installed. On an
   AMD card, [AMD's ROCm builds](#amd-radeon-cards) take the place of the CUDA ones, with the ROCm runtime and the code for the
   card's chip: 48 packages for the R9700, which took 4.5 GB installed.
2. **The checkpoint** `drbaph/Breeze-TTS-2-comfyui` (a conversion of `BreezeBlue/Breeze-TTS-2`) at the pinned revision: the
   7.0 GB BF16 model, the 0.7 GB audio tokenizer, the text tokenizer, settings and model card, 7.7 GB in all, into
   `breeze\models\breezetts2\drbaph_Breeze-TTS-2-comfyui`, where Breeze's loader looks, each checked against the SHA-256 in
   [catalog/breeze_tts2_snapshot.json](../catalog/breeze_tts2_snapshot.json).
3. **A speech check on the card**: the Lab's Breeze worker loads the model without using the network (its load speaks a short
   line itself) and speaks the Models page's check sentence in a voice made from a description. The clip and a receipt stay
   in `out\breeze`.

It stops before anything is downloaded on a computer with neither an NVIDIA driver nor an AMD card, or with a card, driver or
amount of graphics memory the build cannot run with (under 7.5 GB, as a 6 GB card has; an 8 GB card reports a little under
8). On a GeForce RTX 5070 Laptop GPU, which has 8 GB, **Test** passed, speaking 2.6 seconds in 17 with 7.4 of the 8 GB in use,
close to the limit for longer lines. Installed with AMD's build on a computer with an AMD Radeon AI PRO R9700 (32 GB), it loaded in 61
seconds, spoke 3.0 seconds in 14.5 seconds and used at most 7.5 GB of graphics memory. With MIOpen switched off ([AMD Radeon
cards](#amd-radeon-cards)), **Test** there loaded it in 31 seconds and spoke the check sentence, 3.0 seconds, in 9.3: Breeze
takes about three times as long as the speech it makes. A 29-second take of 400 characters took 93 seconds and allocated up to
9.5 GB of graphics memory, so on a card with 10 or 12 GB keep lines short. It wants 12 GB of free RAM before it loads. For a
graphics card neither build runs on, make `.venv-breeze` yourself with a GPU build of PyTorch and the packages above, then run
the launcher with `--checkpoint-only`. To remove Breeze, delete `.venv-breeze`, `breeze\models` and `out\breeze`.

## Model runtimes

The [catalog](../catalog/engines.json) records exact checkpoint revisions and
interpreter paths used by the adapters. A catalog entry means integration exists,
not that the corresponding package, model, language frontend or hardware is present. After installing a family, open **Models & features**: it shows whether the environment and checkpoint files are present, and **Test** loads the model and speaks one sentence on the service device. Each card also says how much free RAM the Lab wants before it loads that model, and it refuses to load the model when less is free ([`min_free_ram_gb`](#hardware-and-state-settings) changes that for one computer). A model that is missing files says so when it is asked to speak, and points to **Install** on its card and to its launcher.

Two packages are optional and not part of the core install: `misaki` (English phoneme rules for the lip-sync
tracks of aligned takes; it comes with Kokoro, in `.venv-kokoro`, and the exporter asks Kokoro's environment for them) and
`librosa` (the time-stretch in `fit.py`, which the exporter does not use). The app, Cast and scene export run without them.

| Family | Runtime path | Setup status |
|---|---|---|
| Kokoro | `.venv-kokoro/Scripts/python.exe` | `tools\setup-kokoro.bat` installs the pinned runtime and checkpoint ([above](#kokoro-on-the-cpu)), for the CPU or, with `--gpu`, this computer's NVIDIA or AMD card. |
| Phonon 31M English | `.venv-phonon/Scripts/python.exe` | `tools\setup-phonon.bat` installs the pinned CPU runtime and model files ([above](#phonon-on-the-cpu)). |
| Chatterbox Turbo, 500M and VC | `.venv-chatterbox/Scripts/python.exe` | `tools\setup-chatterbox.bat` installs the pinned runtime and Turbo's checkpoint, and `tools\setup-chatterbox.bat --original` the checkpoint of Chatterbox 500M and Voice Conversion ([above](#chatterbox-turbo-on-the-cpu)), for the CPU or, with `--gpu`, this computer's NVIDIA or AMD card. |
| Qwen3-TTS (four models) | `.venv-fqwen/Scripts/python.exe` | `tools\setup-qwen.bat --model <model>` installs the pinned runtime for this computer's NVIDIA or AMD card and one model's checkpoint ([above](#qwen3-tts-on-a-graphics-card)). Stock qwen-tts is a different comparison runtime, not offered by the service. |
| VoxCPM2 | `.venv-voxcpm/Scripts/python.exe` | `tools\setup-voxcpm.bat` installs the pinned runtime for this computer's NVIDIA or AMD card, VoxCPM's source files and the checkpoint ([above](#voxcpm2-on-a-graphics-card)); needs a card with 7 GB of memory. |
| Breeze TTS 2 | `.venv-breeze/Scripts/python.exe` | `tools\setup-breeze.bat` installs the pinned runtime for this computer's NVIDIA or AMD card and the BF16 checkpoint ([above](#breeze-tts-2-on-a-graphics-card)); needs a card with 8 GB of memory, and 10 GB is better. Its weights are for research and non-commercial use only. |
| Drama 3 | Core environment plus speech.cpp | `tools\setup-drama3.bat` installs the pinned native runtime and the Q4_K model ([below](#drama-3-on-the-cpu)); runs on the CPU with 26 GB of free RAM. |
| ZONOS3-Mini | Core environment plus zonos3-server | `tools\setup-zonos3.bat` installs the program the Lab builds from Zyphra's source and the pinned model files ([below](#zonos3-mini-on-the-cpu)); runs on the CPU with 4 GB of free RAM. |

Do not install a model's dependencies into the core environment. Runtime dependency conflicts are why every model has an
environment of its own and the workers are separate processes. This release does not claim Linux or macOS support, tested NVIDIA
support (the NVIDIA builds are untried) or reproducible builds of the environments you make by hand for another graphics card.
Every model in the catalog now has a guided installer; **Install** on its card in **Models & features** runs it.

### Drama 3 on the CPU

Fish Audio Drama 3 (35B mixture-of-experts, about 3B active) designs voices and clones them from a recording and its exact
transcript. It is under the
[Fish Audio Community License 1.0](https://huggingface.co/fishaudio/drama-3/blob/e0a9218aa48888270f06ef1ed9ea67622c0e17d2/LICENSE):
free for research and non-commercial use; commercial use is allowed only while your annual revenue is under USD 500,000, a
hosted service needs a separate licence from Fish Audio, and anything you publish that uses it must say "Built with Fish
Audio". Read it before you install; the plan says this first, and installing it means accepting it. **Install** on its card, or:

```powershell
tools\setup-drama3.bat
```

It prints its plan and asks first, and installs into `out\drama3`, with nothing installed by pip: the Lab runs Drama 3 through
speech.cpp, a native program (MIT), from the Lab's own `.venv`.

1. **speech.cpp 0.8.10 for Windows x64**, its Vulkan build, which runs on the CPU too, from its GitHub release: a 29 MB archive,
   checked against its SHA-256 and unpacked into `out\drama3\runtime`.
2. **The Q4_K conversion** `sakasegawa/drama-3-GGUF` of `fishaudio/drama-3`, at the pinned revisions: the 20.8 GB model with its
   licence, notice and model card, into `out\drama3\models`, every file checked against a SHA-256. The model comes in 32 MB
   pieces, six at a time, and an interrupted download continues from the pieces already done.
3. **A speech check on the CPU**, after it writes `out\drama3\installation.json`, the receipt the Lab finds the model and the
   runtime through: the Lab's Drama worker loads the model and speaks the Models page's check sentence in a voice made from a
   description. The clip stays in `out\drama3\install-check.wav`.

Drama 3 needs 26 GB of free RAM to load, so the installer stops on a computer with less RAM than that in all, and the studio
refuses to load it while less is free. Allow 22 GB of disk. On the development computer (an 8-core AMD Ryzen 7 PRO 8845HS with
64 GB of RAM), with the model already on disk, the installer fetched speech.cpp and the model's small files, checked them, and
its speech check loaded the model in 28 seconds and spoke 2.3 seconds in 9 seconds, all on the CPU. `--runtime-only` installs
speech.cpp alone. To remove Drama 3, delete `out\drama3`; [DRAMA3.md](DRAMA3.md) says more about how the Lab runs it.

### ZONOS3-Mini on the CPU

Zyphra's ZONOS3-Mini (0.9B) clones a voice from a recording of 1 to 60 seconds and never asks for its words. It has sliders for
pace, breathy to loud, and a calm, happy, sad or angry delivery, and needs no graphics card. Its model card states Apache-2.0.
**Install** on its card, or:

```powershell
tools\setup-zonos3.bat
```

It prints its plan and asks first, and installs into `out\zonos3`, with nothing installed by pip: the Lab runs ZONOS3-Mini
through `zonos3-server`, a native program (MIT), from the Lab's own `.venv`.

1. **zonos3-server for Windows x64.** Zyphra publishes its source and no program for Windows. A workflow of this project
   ([zonos3-runtime.yml](../.github/workflows/zonos3-runtime.yml)) builds it on GitHub from the pinned source, with the two
   small changes [native/zonos3](../native/zonos3/README.md) explains, and publishes it with the licence of everything in it: a
   10 MB archive, checked against its SHA-256 and unpacked into `out\zonos3\runtime`. It needs a 64-bit processor with AVX2,
   which most made since 2013 have.
2. **The model files** of `Zyphra/ZONOS3-Mini` at the pinned revision, 1.2 GB in 4 files, into `out\zonos3\models`, every file
   checked against the SHA-256 in [catalog/zonos3_snapshot.json](../catalog/zonos3_snapshot.json). An interrupted download
   continues where it stopped. The ready-made voices in that repository are left out: they are recordings of real people, one
   of them a named newsreader, and nothing there says those people agreed.
3. **A speech check**, after it writes `out\zonos3\installation.json`, the receipt the Lab finds the program and the model
   through. The clip stays in `out\zonos3\install-check.wav`.

The program answers this computer only, on a port that changes every time, and only to the Lab, which starts it with a new
random key; it ends with the model's worker. It keeps no voice or text on the disk.

It speaks a second of audio in about 0.4 s on the development computer (an 8-core AMD Ryzen 7 PRO 8845HS). Reading a new voice
recording takes 4 to 10 s there, once per recording until the model is unloaded; the voice is read from the recording's first 30
seconds. To build the program yourself, run `python tools\build_zonos3_runtime.py --work <folder>`, which says what it needs.
To remove ZONOS3-Mini, press **Uninstall…** on its card or delete `out\zonos3`.

## Hardware and state settings

`runtime.local.json` optionally supplies `device`, `hip_visible_devices`,
`disable_cudnn` and `drama_design_device`; copy/edit the provided example for your own hardware only. `device` is `auto` (the
default: the graphics card when there is an NVIDIA driver, an AMD card that AMD's ROCm build of PyTorch has code for, or a
service whose own PyTorch can see one), `cpu` or `cuda` (also the name a ROCm build of PyTorch answers to on an AMD card);
`--device` on `serve.py` or `desktop.py` chooses for one run. A model whose PyTorch cannot use the card runs on the CPU whatever
is chosen. `drama_design_device` (default `cpu`) selects the device for single-line Drama design only; `Vulkan1` is the experimental local GPU path. Drama cloning and studio synthesis always use CPU.
`hip_visible_devices` is the number of the AMD card the models use, as PyTorch numbers the cards; on a computer with more than
one AMD card the installers write it ([AMD Radeon cards](#amd-radeon-cards)). Environment `HIP_VISIBLE_DEVICES` takes
precedence. The public default does not hide GPU 0. `--device cpu` avoids GPU selection.

`min_free_ram_gb` changes how much free RAM the Lab wants before it loads an engine, on this computer only, for example
`{"min_free_ram_gb": {"kokoro": 2}}`; 0 turns the check off for that engine. The defaults, in `ram_needs.py`, are the numbers
the Models page shows. A lower number lets a model start on a computer that is short of memory, and Windows may then slow down
or the worker may stop. A name the Lab does not know, or a number below 0, stops the service with a message that says so.

`desktop.local.json` optionally contains `{"state_root":"relative/or/absolute/folder"}`.
Its default is this project directory. A different state root changes the Cast,
Scenes and Evaluation stores; do not move a database without its media. Model
caches and worker logs stay under the source installation. **System & backups**
(and `tools\backup_library.py use`) writes this file when you choose to open a restored library:
it keeps any other setting in it and never overwrites a file it cannot read. See
[back up and restore the library](USER_GUIDE.md#back-up-and-restore-the-library).

### FFmpeg

`ffmpeg` and `ffprobe` are needed for scene export and transcoding, for cleaning a reference, for importing M4A references,
and for MP3 and AAC export (the build needs its `libmp3lame` and `aac` encoders; the usual full build has both). Neither tool
is bundled. **Install FFmpeg**, on **System & backups** and on a scene's export panel while no FFmpeg writes every format,
downloads FFmpeg 9.0.2 (Gyan Doshi's essentials build, about 115 MB) from its GitHub release, checks it against the SHA-256 in
[catalog/ffmpeg_build.json](../catalog/ffmpeg_build.json), tries that it writes every export format, and puts it in the Lab's
`ffmpeg` folder (about 210 MB). The Lab uses it at once, without a restart. An interrupted download continues where it
stopped when you press the button again. `setup.bat` offers the same, and `.venv\Scripts\python.exe tools\install_ffmpeg.py`
does it from a terminal (`--dry-run` shows the plan). `update.bat` never touches the `ffmpeg` folder.

The Lab looks in its `ffmpeg` folder first, then on PATH, then in the folder WinGet unpacks FFmpeg into
(`winget install Gyan.FFmpeg`), so a desktop shortcut works before PATH has been refreshed. Without FFmpeg, WAV, FLAC, OGG
and MP3 references still import, and the export panel and the import errors say what is missing.

### Transcripts and speaker matching

Choose **Install speech recognition** in **System & backups** to set up local transcript drafts and the speech models.
The installer builds `.venv-asr` from `requirements/asr-faster-whisper.txt` and checks the pinned Tiny and Small snapshots
against the file hashes in `catalog/asr_checkpoints.json`. The Tiny path stays compatible with `align_takes.py`.
To see the installer plan from a terminal, run `.venv\Scripts\python.exe tools\install_asr.py --dry-run`.
The UI reports unavailable if they are absent. Speaker matching (the voice match on
takes, the second-voice warning in the reference screen, and the identity checks on
cleaned and imported clips) needs only Chatterbox Turbo's speaker encoder, `ve.safetensors`
in the pinned Turbo snapshot in `hf-cache`, which `tools\setup-chatterbox.bat` fetches. The Lab runs
that encoder itself with NumPy, so neither PyTorch nor Chatterbox has to be in `.venv`; its
tests hold it to embeddings that Chatterbox made. The two bands that label a score
ship in [catalog/speaker_similarity.json](../catalog/speaker_similarity.json), so
nothing needs measuring first. The encoder is not required to start; without it those
checks say they did not run.

The app's default local-only boundary and optional-model limits are described
in [SECURITY.md](../SECURITY.md) and [model capabilities](../MODEL_CAPABILITIES.md).

## Updating the Lab

**System & backups** has a **Check for updates** button. It asks GitHub which release of the Lab is the newest and says whether
it is newer than yours, with a link to what changed. It sends nothing about you or your library; GitHub sees only that this
computer asked. The Lab never asks by itself unless you tick **Check when the Lab opens**, and then at most once a day, with a
note in the page header when a newer version is out.

**Update now**, beside the note that a newer version is out, updates from the page. It first shows what the update will do,
as `update.bat --dry-run` would, and changes nothing until you press **Update now** in that window. Then the Lab closes (the
window, the service and any model), a window of its own shows the update's progress, and the Lab opens again when it is done.
Leave that window open until it has finished. Update now waits while a model or FFmpeg installs, a backup runs or a scene
batch renders, and says so; unsaved scene edits are asked about first. If the update fails, the window says why, everything it
changed is put back, and the old version opens with the same sentence at the top of the page. Started with `serve.bat`, the
Lab closes the same way, and you start it again with `serve.bat` when the window says it has finished. After an update the
page says once which version it is now, with a link to what changed and an **Install** button for each model that needs its
installer run again. **Open the Lab's folder**, on the same page, shows the folder in File Explorer: Setup.exe puts it under
your hidden AppData folder.

Version 0.3.0 has no Update now. To get from 0.3.0 to a newer version, run the new release's Setup.exe, or `update.bat`.

**A newer Setup.exe** run over an installed Lab is an update too. Close the Lab first: Setup checks, and asks you to close it
if it is still open. It finds the Lab in the folder it was installed to and says "update from" the version there to its own,
and it refuses to put an older version over a newer one. It replaces the Lab's files, removes the ones the new version no
longer has (one you changed yourself is left, and named at the end), and brings the core and desktop packages up to date from
the packages it carries, without the internet. Its last page, and the Lab's page the next time it opens, say which models
need installing again, if any. Your library, the models, `runtime.local.json` and `out\` are not touched, as with
`update.bat`. Setup keeps no copy of the files it replaced, so `update.bat --undo` cannot undo its update: to go back,
uninstall the Lab and keep your library, then run the older version's Setup.exe.

The same update without the page: close the Lab and run `update.bat` in its folder:

```powershell
update.bat            # shows what will change, asks, then updates
update.bat --check    # only says whether there is a newer release
update.bat --dry-run  # shows the plan and changes nothing
update.bat --undo     # puts back the version the last update replaced
```

It refuses while the Lab, `serve.bat` or an installer is running from the folder. In a folder that came from a ZIP it downloads
the new release and the one you have from GitHub, replaces the files the Lab ships, removes the ones the new version dropped and
leaves every other file alone: your library, the models, the `.venv` environments, `runtime.local.json` and `out\` are never
touched. It copies every file it replaces or removes to `out\update\<from>-to-<to>` first, which is what `--undo` puts back,
and if a file cannot be written it puts back what it had already changed. A shipped file you had changed yourself is replaced
too, and your copy stays in that folder. In a folder made with `git clone` it moves the checkout to the release's tag as a
fast-forward, and refuses if you have changed tracked files or made commits of your own.

Then the new version finishes the job: it updates the core packages in `.venv` (and the desktop window's) when their lists
changed, and says what to do about each installed model whose pinned packages or files changed. An environment whose packages
changed is named once, with every installed model that uses it (the Qwen3-TTS models share `.venv-fqwen`): delete that folder,
then press **Install** on each model's card or run the command it names, with `--gpu` for the GPU build of Kokoro or
Chatterbox. The model files you already have are kept. Only the lists an environment's build of PyTorch came from count, so a
change to `requirements/amd-rocm.txt` names only models installed with AMD's build. A model whose files changed is named when
its installer would fetch some of them, and Drama 3 when its receipt names other files than its installer pins.

## Moving the Lab

Every environment records the full path of the Python it was built from, and the Lab's own Python lives in its folder. After
the Lab's folder is moved or renamed, its environments cannot start that Python, and the Lab does not start. Move it back, or:

1. In the moved folder, delete `.venv`, `.venv-desktop` and every other `.venv-` folder. Keep `python`, `hf-cache` and `data`.
2. Run `setup.bat`, choosing the models you had. The installers keep the model files already in `hf-cache` once they match
   their SHA-256, and download only what is missing; pip usually has the packages in its own cache.

A Lab set up with a Python you installed yourself still builds on that Python after a move, so this is needed only when the
Lab's own `python` folder moved with it.

## Removing the Lab

**Installed with Setup.exe:** uninstall **Fel's Voice Lab** in Settings, Apps. It asks whether to keep your library (your
voices, takes, scenes, comparisons, exports, backups, the `reference` folder and your settings files) and keeps it unless you
say no. The program, its environments, the models and FFmpeg go either way, and so do the Start menu and desktop shortcuts.
A kept library stays in the Lab's folder, where installing the Lab there again finds it. Close the Lab first, and back up
before you choose to delete the library.

**Unpacked from the ZIP:** that Lab has no installer and writes nothing to the registry, so it does not appear in Settings,
Apps. Nearly everything it adds sits in its own folder, and deleting that folder removes it. In this order:

1. **Close the Lab.** Its window stops its own backend. A service started by hand stops when its console closes. Windows
   will not delete files that a running program holds.
2. **Keep what you want.** Your voices, takes and scenes live in the library, which is this folder unless `desktop.local.json`
   sets a `state_root` (see above). On **System & backups**, press **Back up now** (tick **Saved voices** and **Export
   packages** to include those), then copy the ZIP out of `backups\`. That folder is inside the one you are about to delete.
   [Back up and restore the library](USER_GUIDE.md#back-up-and-restore-the-library) has the details.
3. **Delete the shortcut.** `setup.bat` (or `setup-desktop.bat`) put **Fel's Voice Lab** on your Desktop, outside the folder, and
   it would otherwise be left pointing at nothing.
4. **Delete the Lab folder.** The environments (`.venv`, `.venv-desktop`, `.venv-kokoro`, `.venv-phonon`, `.venv-chatterbox` and
   any other `.venv-` folder), the Lab's own `python` and `ffmpeg`, `hf-cache`, `data` and `out` go with it. A library that `state_root` moved elsewhere stays where it
   is: delete that folder too if you want it gone.

Three things are outside the folder:

- **pip's download cache,** `%LOCALAPPDATA%\pip\Cache`, which can hold a gigabyte or more of PyTorch downloads. pip shares it
  with every other Python project on the computer, so clearing it only makes the next download fresh. Run
  `.venv\Scripts\python.exe -m pip cache purge` before step 4, or delete that folder afterwards.
- **Programs you installed separately:** Python 3.12 if you installed it yourself (the Lab's own is in its `python` folder
  and goes with it), FFmpeg if you installed it yourself (`winget uninstall Gyan.FFmpeg`; the Lab's own is in its `ffmpeg`
  folder) and the Microsoft Visual C++ Redistributable, which other
  programs use too. Remove them from Settings, Apps when nothing else needs them.
- **[Fel's Voice Slate](https://github.com/Fel101/fels-voice-slate),** the companion recorder, which is a separate program in
  its own folder.

The desktop window runs in private mode and deletes its temporary browser data when it closes. What you make stays in the Lab's
own folders. To
remove one model and keep the Lab, press **Uninstall…** on its card in **Models & features**: it shows what it would delete first,
and leaves what another installed model uses. Each model's section above also lists its folders, for removing it by hand.
