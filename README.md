# Fel's Voice Lab

Make character dialogue for an audio drama or narrate a book on your Windows PC. Design a voice from a description or
clone a recording you have permission to use, save the voice in your Cast, and turn scripts into audio you can review and export.

> **Part of Fel's Studio.** Four free apps that run on your own PC and work together. [Voice Slate](https://github.com/Fel101/fels-voice-slate)
> records voices with consent, [Voice Lab](https://github.com/Fel101/fels-voice-lab) designs and clones voices,
> [NPC Forge](https://github.com/Fel101/fels-npc-forge) makes characters for games, and [Altera](https://github.com/Fel101/fels-altera)
> lets you talk with them. Each one also works on its own.

**Start with Kokoro 82M** for ready-made voices, even without a graphics card. To **clone a voice without a graphics card**,
add ZONOS3-Mini: it does not ask for the words of the recording, and speaks faster than real time on an 8-core processor. It
is new and marked Experimental. Kokoro, Chatterbox Turbo and the three Qwen3-TTS 1.7B models (VoiceDesign, Base and
CustomVoice) are tested for every release. See the [model table](#models) for support levels and licence badges.

**Connect your apps.** Game makers can give NPC Forge characters a Cast voice, and Altera can use Cast voices for replies.
Chat apps can use the [OpenAI-style speech route](docs/CONNECT.md#apps-that-use-openais-speech-api), and assistants like
Claude Code can connect through [MCP](docs/CONNECT.md#claude-code). See [Connected apps](docs/CONNECT.md#the-other-apps-of-fels-studio)
for the suite setup.

[Quick start](#quick-start) · [Hear a sample](#hear-it) · [Responsible use](docs/RESPONSIBLE_USE.md)

## Quick start

On Windows 10 or 11, with nothing installed first (not even Python):

1. Download `FelsVoiceLab-Setup-<version>.exe` (74 MB) from the newest release on the
   [Releases page](https://github.com/Fel101/fels-voice-lab/releases) and run it. It is not signed yet, so Windows SmartScreen
   warns about it: press **More info**, then **Run anyway**.
2. Press **Next** until **Install**. It installs for you alone, with no administrator prompt and no internet, and opens the Lab
   when it is done. It took 70 seconds here.
3. The Lab opens on **Home**, with 41 ready-made voices. Press one to hear it. You can do that before you install a model.
   **Play the scene**, further down, plays two characters in a finished scene.
4. To hear a line of your own, press **Set up Kokoro to speak it**, read what it will do, and press **Install now**. It downloads
   0.6 GB and took 5 minutes here, most of it unpacking Python packages. On a computer with a graphics card, **Set up Kokoro
   for the graphics card** stands beside it: 2.0 to 2.4 GB, which took 7 minutes here. The one for the CPU is enough to start
   with.
5. When it finishes, the same page is ready: press **Speak it as** and the name of your voice. The first sentence took 11
   seconds here, most of it loading the model (26 seconds with the GPU build); after that a sentence takes about a second.

From starting Setup.exe to the first sentence of one's own took about 6½ minutes with the CPU build and 9 with the GPU build,
measured on 12 November 2026 on the development PC (an AMD mini PC with a Radeon AI PRO R9700, Windows 11), with nothing in
pip's cache. A slower connection or disk takes longer.

**For Windows 10 and 11.** Python comes with the Lab: Setup.exe carries its own, and `setup.bat` downloads one for the Lab
alone when the computer has none. It runs from source: Setup.exe or `setup.bat` sets up the core and the desktop window, the
speech models install from the page or with `setup.bat`, and each model runs apart from the others, in a Python environment
or a program of its own. It was built and checked on one Windows machine with an AMD GPU, and every NVIDIA build the
installers offer was checked on a laptop with a GeForce RTX 5070 Laptop GPU (8 GB). There are no Linux or macOS results.
Original application code is MIT; borrowed code and optional models keep their own licenses. See
[third-party terms](THIRD_PARTY_NOTICES.md). Several of the Lab's workspaces draw on the workflows of
[VoiceStudio](https://github.com/debpalash/voicestudio) by Palash Debnath and its contributors.

## Hear it

[**Listen to a 40-second scene**](docs/demo/kokoro-demo.mp3) (MP3, 250 KB) in six of Kokoro 82M's preset voices: American,
British, Spanish and French. The Lab spoke every line on a mini PC's processor, with no graphics card and no cloud service; no
person's recording was used or cloned. Its [manifest](docs/demo/kokoro-demo.json) lists the lines, the voices, the model's pinned revision
and the file's SHA-256. Like every file the Lab makes, the clip says inside it that it is AI-generated speech.

[**Listen to a cloned voice**](docs/demo/designed-voice-demo.mp3) (MP3, 31 seconds, 250 KB) with no person in it. Qwen3-TTS
VoiceDesign invented the voice from a description, "a woman in her forties with a low, warm, slightly husky voice", and
speaks the first 13 seconds. The Lab saved that clip in Cast as the voice recording of a VoxCPM2 voice, and from 0:14 VoxCPM2
clones it for two new lines. Its [manifest](docs/demo/designed-voice-demo.json) has the whole description, the words, both
models' pinned revisions, the seeds, and how close the Lab's voice match finds each line to the recording.

## A look at it

The film shows the real page and service of Voice Lab, driven by a script. Every voice in it is synthetic: one of Kokoro's
ready-made ones, or designed from a written description. No person was cloned. The screenshots below it use two Kokoro
82M presets for Mira and Tobin.

### The whole path

![Voice Lab in a loop: ready-made voices play on Home, a typed line is spoken, a voice is described in words, and a five-line scene plays with the spoken line marked](docs/images/lab-tour.gif)

Hear the ready-made voices, type a line and have it spoken. Describe a voice of your own and keep it. Paste a script, give
every speaker a voice and play the scene. Change a line, and only that one is spoken again.

The two-minute film has all of it with sound, and a glance at an audiobook and a dubbed clip. Kokoro 82M speaks for Heart,
George, Dora, Siwis and Alex. Qwen3-TTS VoiceDesign makes Orrin, an old ferryman, from sixteen words, and ZONOS3-Mini then
speaks as him on the processor. Tess was designed the same way and is spoken by VoxCPM2, which also made Ash, the narrator. The
waits for the models are left out, and small print says how long they were.

https://github.com/user-attachments/assets/6ef3abfb-cbd3-4e12-ae23-94bd6dfba907

**Home** plays every ready-made voice, also on a computer with no model yet. Choose one, type a line and press the button under
it. Voices you have saved come first, and the strip at the top opens your newest scene, dub or book again.

![Home: the newest scene to continue, two saved voices and ten ready-made ones to hear, and a line spoken by Emma with its player](docs/images/home.png)

The pictures that follow are made by [`tools/readme_shots.py`](tools/readme_shots.py), with `af_heart` for Mira and
`bm_george` for Tobin.

### Cast library

![The Cast library with two approved Kokoro voice cards, Mira and Tobin, each with its licence rating, audition player and buttons](docs/images/cast-library.png)

Every saved voice is a card that shows how it was made, which model will speak for it, its licence rating, a saved audition
to play, and either the preset voices it uses or how many saved versions its voice recording has. A
version of a recording never changes once saved, and keeps its transcript, origin and allowed use.
For a cloned voice, review and rate the recording’s allowed use in **Edit voice**. The voice and its
takes show the stricter rating from the recording and model. [Licence ratings](docs/USER_GUIDE.md#read-or-set-a-licence-rating).

### Perform lines

![Perform lines: Mira's Kokoro voice and a take with its licence rating, loudness and waveform check](docs/images/perform.png)

Pick a character and voice, write or paste a line, optionally add an acting instruction, and make a
set of takes on consecutive seeds. Every take is saved with the text, model, reference and settings
that produced it, shows its loudness and peak readings, and carries automatic waveform checks for
silence, clipping, long pauses and audio much shorter than its text. The checks never judge the
words, the likeness or the acting: you still listen.

### Edit a take

![The take editor open under a take: a waveform of speech with the kept part tinted, trim times, silence, fades and gain, and the edited clip's length](docs/images/take-editor.png)

**Edit take…** opens an editor under the take. Drag across the waveform or type times to trim, cut
the silence at both ends, add fades and a gain, listen with **Hear the edit**, then **Save as new
take**. The original is never changed, and the new take records what was done to it.

### Scenes and batch

![Scenes and batch: the button Play the scene, a four-line scene for Mira and Tobin with every line done, the first open with its chosen take and its form, then the finished batch and the assembled scene](docs/images/scene.png)

A scene is a script of lines, shown as a table: each line has its own character, voice, voice
recording, language, pauses and settings, and a status that says whether it is rendered, chosen, failed
or out of date. **Play the scene** makes the lines that have no take yet, puts the scene together and plays it,
with the line being spoken marked. Or take it one step at a time: **Render all**, **Render ticked** or a row's
**Render** makes the takes as a batch that
runs one take at a time, can be paused, cancelled and retried, and picks up again after a restart. You
choose the take for each line, or the newest for every line at once, and assemble a preview. Undo, redo
and the usual shortcuts work on the script. A script you already have, in plain text (`NAME: words`)
or Fountain, becomes a scene once you give each speaker a voice.

### Export package

![The export panel after a package was written and verified](docs/images/export.png)

The export panel writes WAV, FLAC, Ogg, MP3 or AAC (M4A) line files, the raw scene mix, captions, a
transcript and a manifest of checksums into `out/exports/`, and never overwrites an existing package.
A loudness target makes every line play equally loud, or gives the whole scene one gain, so that a whisper stays
quieter than a shout. FFmpeg writes the files; the original Cast takes are copied byte for byte. **Verify** reads the
package back and checks every hash, the captions, and each file's codec and length.

## What it does

- **Model studio:** fixed voices, supported voice blends, descriptions, cloning, presets, playable
  reference details and model-specific controls.
- **Voice cloning:** browse for a recording or record one locally, listen, document its source and
  allowed use, save it as a named Cast candidate and generate a test line. ZONOS3-Mini and Chatterbox Turbo
  clone on an ordinary processor; ZONOS3-Mini needs only the recording, not its words.
- **Languages:** every voice model speaks English, and several speak eight to ten languages, among them VoxCPM2 and
  ZONOS3-Mini. Each model's card lists its own, and the [language screen](docs/LANGUAGE_MATRIX.md) says which of them a
  speech recognizer understood. For a cloned voice, use a recording in the language it will speak.
- **Cast and Perform:** voice cards with audio previews and model labels, a search box, approvals and licence ratings
  for one voice or several at once, voice recordings that never change once saved, with transcripts and provenance,
  pronunciation, saved performances, seed variants, take review with loudness and peak readings, and a take editor that
  saves each edit as a new take.
- **Scenes and batch:** script import from plain text and Fountain, line names, long lines split
  into parts, one button that makes what is missing and plays the scene, sequential jobs with pause, resume, cancel
  and retry, stale-take protection, undo and redo, previews, and a Windows notification when a long batch ends.
- **Home:** 41 ready-made voices to hear before any model is installed, a line of yours for the chosen voice, a sample scene
  to play, and the five things you worked on last.
- **Stories and audiobooks:** narrate a text or Markdown file with one voice or several, and export chapter files and an
  audiobook with chapter marks.
- **Subtitles and dubbing:** an SRT or WebVTT file becomes a timed scene. Attach a video, speed a line up to fit, and
  export the audio, the captions and an MP4.
- **Projects and voice files:** find scenes, dubs and books, archive the finished ones, move a checked copy to another
  library, and share an approved voice as a file.
- **Automation:** recipes that repeat speaking, transcription, translation, mastering, conversion and dubbing
  ([automation](docs/AUTOMATION.md)). Nothing goes to an outside provider until you approve it.
- **Speech recognition and audio tools:** transcripts and subtitles drafted on your computer, sound effects, and
  mastering to a target loudness.
- **Compare and export:** blind A/B listening on saved Cast takes, measurements, optional transcript
  and speaker proxies, packages in five formats with manifests and captions, and lip-sync tracks.
  Every file the Lab makes is labelled inside it as AI-generated speech; your own recordings never are.
- **Drama studio:** up to sixteen reference speakers, inline cues, long scripts, incremental PCM
  audition, retained jobs and mixed-audio packages.
- **System and backups:** the version, FFmpeg, free disk space and model states in one place, a
  report to paste into a bug report, folder sizes with a cleanup, and a one-file library backup that
  is read back and checked when it is written and restored into a new folder without touching the
  library in use. While it is open, the Lab can also make one by itself every day or week, on another drive if you
  have one.
- **Retire, or delete for good:** stop a voice, recording or take, and everything made from it, from being
  used again without deleting its audio, or delete it for good after a confirmation.
- **Connect other apps:** an MCP server for Claude Code and other MCP apps, an OpenAI-style speech route, a documented
  local HTTP API and a small command-line tool ([connecting other apps](docs/CONNECT.md)).
- **Page language:** English, or Spanish as a draft not yet checked by a speaker.
- **Other tools:** voice conversion, [importing clips from Voice Slate](docs/RECORDER_BRIDGE.md), and dataset preparation.
  Nothing here trains or fine-tunes a model.

## Models

In **Models & features → Which model fits?**, filter by language, voice cloning, making a voice from a description, whether
you need a graphics card, and whether the model is tested for every release. Each model card shows what the model needs, what its audio may be used for,
and how to install and test it on your PC. Once a model has spoken there, the lists where you choose one also say how fast
it is, such as "10 s of speech takes about 5 s". See [capabilities and limits](MODEL_CAPABILITIES.md) and the
[language screen](docs/LANGUAGE_MATRIX.md) for the devices and languages tried.

- **Supported** models are tested for every release on the Lab's test GPU and on the CPU where they run.
- **Works** models are tested when they change.
- **Experimental** models may break or have limits. Their cards explain what to watch for.

| Model | Support level | Output licence badge |
|---|---|---|
| Kokoro 82M | Supported | ✓ Commercial use allowed |
| Phonon 31M English | Experimental | ? Not cleared for catalog voices |
| Chatterbox Turbo 350M | Supported | ✓ Commercial use allowed |
| Chatterbox 500M | Works | ✓ Commercial use allowed |
| Chatterbox Voice Conversion | Works | ✓ Commercial use allowed |
| Breeze TTS 2 BF16 | Works | ✕ Non-commercial only |
| Qwen3-TTS 1.7B VoiceDesign | Supported | ✓ Commercial use allowed |
| Qwen3-TTS 1.7B Base | Supported | ✓ Commercial use allowed |
| Qwen3-TTS 0.6B Base | Works | ✓ Commercial use allowed |
| Qwen3-TTS 1.7B CustomVoice | Supported | ✓ Commercial use allowed |
| VoxCPM2 2B | Works | ✓ Commercial use allowed |
| Fish Audio Drama 3 (35B MoE / Q4_K) | Experimental | ! Allowed, with conditions |
| ZONOS3-Mini 0.9B | Experimental | ✓ Commercial use allowed |

Cast voices and takes use the stricter of the model licence and the recording's allowed use. Review the
[licence badges and consent guidance](docs/RESPONSIBLE_USE.md) before sharing your audio.

## Other ways to set it up

1. Setup.exe ([Quick start](#quick-start)) installs into `%LOCALAPPDATA%\FelsVoiceLab` unless you choose
   another folder, with its own Python and the packages of the core and the desktop window.
   [Verify a download](SECURITY.md#verify-a-download) says how to check the file first. Or download the release's ZIP, or
   clone the repository, into a folder OneDrive does not sync, such as `C:\voice-lab`, and run `setup.bat`. There is no Python
   to install first: when the computer has no Python 3.12, setup downloads one for the Lab alone (about 14 MB) into its
   `python` folder.
2. Setup.exe opens the Lab when it is done; install the speech models from **Models & features**. `setup.bat` sets up the
   core and the desktop window, then asks which speech models to install: **Kokoro and Phonon**, which speak
   in 78 preset voices on any computer (about 0.8 GB to download and 2 GB on disk), or those and **Chatterbox Turbo**, which
   also speaks in the voice of any recording longer than five seconds (about 4 GB to download and 7 GB on disk, for a computer
   with 16 GB of RAM or more). It shows every model's plan and asks once. On a computer with an NVIDIA driver, or an AMD
   Radeon card, it offers the GPU builds too, each where it runs on the card.
3. Open **Fel's Voice Lab** from the Start menu (Setup.exe) or the desktop icon (`setup.bat`). Its dedicated window runs
   without a console; closing it stops its backend.

To add a model later, press **Install** on its card in **Models & features**, or run its launcher, such as `tools\setup-kokoro.bat`,
`tools\setup-phonon.bat` or `tools\setup-chatterbox.bat`. Every model has one; the Qwen3-TTS models, VoxCPM2 and Breeze TTS 2 install only
for a graphics card, an NVIDIA card or an AMD Radeon. The core alone opens the studio and manages its stores, but it cannot speak
without a model.
[Setup](docs/SETUP.md) covers every installer and the other models, and [troubleshooting](docs/TROUBLESHOOTING.md) says what
runs on an 8, 16 or 32 GB computer and what to do when something stops.

FFmpeg is not bundled. Scene export, reference cleaning and M4A references need it: **Install FFmpeg** on **System &
backups** puts a pinned build in the Lab's own `ffmpeg` folder, and an FFmpeg you installed yourself
(`winget install Gyan.FFmpeg`) works too. Choose **Light**, **Dark** (neutral grey), **Forest** (dark green) or **System** from
the header's **Theme** menu; the choice is saved locally. **Check for updates** on **System & backups** says when a newer
release is out, and **Update now** installs it: the Lab closes, updates in a window of its own and opens again, keeping your
library and models. Running a newer release's Setup.exe over the Lab updates it the same way
([Updating the Lab](docs/SETUP.md#updating-the-lab)). To remove the Lab, see [Removing the Lab](docs/SETUP.md#removing-the-lab).

Browser mode, without the desktop window:

```powershell
.venv\Scripts\python.exe serve.py
```

Open `http://127.0.0.1:8765/`. Closing a browser tab does not stop a foreground service. The desktop
window listens on the same address; when this Lab is already running there, started by `serve.bat`, the window opens on it
and leaves it running when it closes. Open **System & backups → Connected apps → Connect other programs** for the Lab's
address and test command, the settings for Claude Code and other MCP apps, and the address for apps that use OpenAI's
speech API. See [connecting other apps](docs/CONNECT.md) and [the API guide](docs/API.md).
Read [desktop and state behavior](docs/SETUP.md).

## The MCP server on Glama

[![Fel101/fels-voice-lab MCP server](https://glama.ai/mcp/servers/Fel101/fels-voice-lab/badges/score.svg)](https://glama.ai/mcp/servers/Fel101/fels-voice-lab)

Voice Lab's MCP server is listed on [Glama](https://glama.ai/mcp/servers/Fel101/fels-voice-lab), where you can read its
tools and their quality score before you install anything. Glama starts the server without a Lab, so it shows the tools but
cannot speak; [Claude Code](docs/CONNECT.md#claude-code) and [other MCP apps](docs/CONNECT.md#other-mcp-apps) say how to
connect it to the Lab on your PC.

## Roadmap

What is planned, and what anyone can pick up, is in the pinned
[Roadmap issue](https://github.com/Fel101/fels-voice-lab/issues?q=label%3Aroadmap) and the issues labelled
[help wanted](https://github.com/Fel101/fels-voice-lab/labels/help%20wanted) and
[good first issue](https://github.com/Fel101/fels-voice-lab/labels/good%20first%20issue). Questions and ideas go to
[Discussions](https://github.com/Fel101/fels-voice-lab/discussions).

## Documentation

| Guide | Purpose |
|---|---|
| [Setup](docs/SETUP.md) | Environments, hardware, desktop launch, known installation limits, updating and removing the Lab |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | What runs on which computer, setup and RAM problems, graphics cards, updates, FFmpeg, reporting a problem |
| [User guide](docs/USER_GUIDE.md) | Design through delivery, stopping and backups |
| [Connect other apps](docs/CONNECT.md) | Claude Code and other MCP apps, apps that use OpenAI's speech API, the command-line tool, your own programs |
| [Automation](docs/AUTOMATION.md) | Recipes, the dubbing queue and outside providers |
| [Architecture](docs/ARCHITECTURE.md) | For contributors: the processes and environments, a request's path, where things are decided |
| [Capabilities](MODEL_CAPABILITIES.md) | Integrated features versus trials and blocked models |
| [Language screen](docs/LANGUAGE_MATRIX.md) | Languages each engine was screened in, with word error rates and the hardware used |
| [Drama](docs/DRAMA3.md) / [production studio](docs/DRAMA3_EXPANSION.md) | Native runtime, cast, streaming and editing limits |
| [Voice Slate bridge](docs/RECORDER_BRIDGE.md) | Importing clips kept by Fel's Voice Slate: consent and identity checks |
| [Scene schema](docs/scenes/scene-schema-v1.md) | Scripts, stable IDs and selection rules |
| [HTTP API](docs/API.md) | Calls for scripts and other programs: speak, speak as a Cast voice, the command-line tool, and [`openapi.json`](openapi.json) |
| [Responsible use](docs/RESPONSIBLE_USE.md) | Recording/voice rights and output restrictions |
| [Changelog](CHANGELOG.md) | What changed in each version, and its known limits; [every change in detail](docs/releases/) |

## Verify

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
node --test "tests/*.test.cjs"
.venv\Scripts\python.exe tools/check_repo.py
```

The last command checks the repository's files: it fails on obvious secrets, personal home paths, recordings, databases, logs and
model files, and on Markdown links to pages that are not in the repository.
The browser flow test in `tests/test_browser_flow.py` drives the page in headless Microsoft Edge or Google Chrome
when one is installed, and is skipped otherwise. Set `VOICE_LAB_BROWSER` to a browser path, and
`VOICE_LAB_BROWSER_SHOTS` to a folder to keep a picture of the working part of the page at each stage.
The screenshots above, in `docs/images/`, are made by `tools/readme_shots.py`, which drives the same page
against the real service with Kokoro installed.
See [contributing](CONTRIBUTING.md) and [security](SECURITY.md). Optional-model tests report skips when assets are absent;
passing contract tests do not establish voice quality on every device/language.

## License

[MIT](LICENSE) for original application code, with [Apache notices](NOTICE) for
adapted components. Model licensing is separate: Breeze weights/self-hosted outputs
are non-commercial, and Drama has conditional commercial and hosted-service terms.
Check the full upstream licenses and recording permissions for your use. No model
weights or source voice recordings are bundled. The voices you hear on Home before installing a model are synthetic samples
that the Lab made with Kokoro ([`web/voices`](docs/VOICE_ASSET_RIGHTS.md#the-samples-on-home)). The [two demos](#hear-it) use
Kokoro presets or voices designed from descriptions, with the models and settings listed in their manifests. No affiliation with
or endorsement by the model publishers is implied.
