# Rigora

**Rig, animate and perform with 2D characters.**

Rigora turns an illustration into a character you can move. Import a PNG, a
layered PSD or a Cubism model, rig it, record or edit its motions, then drive it
live from a webcam, export it as video, or let it live on your desktop.

[![Imeru waves, comes apart into 36 parts, turns her head with a slider and changes her expression](docs/assets/intro.webp)](https://jeffrey-tool-projects.github.io/Rigora/assets/intro.mp4)

Watch the film (37 seconds, no sound): [English](https://jeffrey-tool-projects.github.io/Rigora/assets/intro.mp4) ·
[繁體中文](https://jeffrey-tool-projects.github.io/Rigora/assets/intro-zh-tw.mp4) · [简体中文](https://jeffrey-tool-projects.github.io/Rigora/assets/intro-zh-cn.mp4)

[Handbook](https://jeffrey-tool-projects.github.io/Rigora/) ·
[Getting started](https://jeffrey-tool-projects.github.io/Rigora/getting-started/) ·
[繁體中文入門](https://jeffrey-tool-projects.github.io/Rigora/getting-started-zh-tw/) ·
[Changelog](CHANGELOG.md) ·
[Issues](https://github.com/Jeffrey-Tool-Projects/Rigora/issues)

## What you can do

| | |
| --- | --- |
| **Rig** | Meshes, bone weights, rotation and warp deformers, physics chains, ready-made part templates, and a rig doctor that finds problems and previews the fixes. |
| **Animate** | Record a performance, edit its keys on a timeline, arrange motions in compositions, and export PNG sequences, GIF, MP4 or WebM. |
| **Perform** | Webcam and microphone tracking with calibration profiles, a VTube Studio-compatible input API, and virtual camera or NDI output for OBS. |
| **Keep company** | Several characters on the desktop, each with its own rig, script and behavior rules. |
| **Automate** | The same import, repair and export operations from the command line or an MCP client. |

![The Rigora editor with the bundled character Imeru waving](docs/assets/editor.png)

A character is one `.puppet` file: a zip of JSON and PNG with an
[open specification](rigora/puppet/FORMAT.md). It holds separate parts, each with its own
mesh, and the parameters that move them:

| Imeru's 36 parts | The same parts, posed |
| --- | --- |
| ![Hair, clothes, hands, eyes and the other parts of Imeru, each on its own tile](docs/assets/imeru-parts.png) | ![Six faces of Imeru: neutral, happy, surprised, looking aside, sad and winking](docs/assets/imeru-expressions.png) |

## Install

Rigora is an early release. The current version is **0.1.1** (November 2026).

### Windows, without Python

1. Download `Rigora-windows-x64.zip` and `SHA256SUMS.txt` from the
   [latest release](https://github.com/Jeffrey-Tool-Projects/Rigora/releases/latest).
2. Check the ZIP against the checksum and extract all of it.
3. Open `Rigora\Rigora.exe`. Keep the files next to it together.

The [Windows guide](https://jeffrey-tool-projects.github.io/Rigora/windows/)
covers checksums, the SmartScreen warning and updates.

> The 0.1.1 download is older than this page. It has none of the features under
> *Unreleased* in the [changelog](CHANGELOG.md), such as the rig doctor,
> compositions, input calibration and several desktop characters. Install from
> source to use them.

### From source

You need Git and Python 3.11 or newer. There is no PyPI package yet.

```powershell
git clone https://github.com/Jeffrey-Tool-Projects/Rigora.git
cd Rigora
python -m venv .venv
.venv\Scripts\python.exe -m pip install ".[gui]"
.venv\Scripts\python.exe -m rigora
```

On macOS and Linux, create the environment with `python3` and use
`.venv/bin/python` in the last two commands. Windows is the platform Rigora is
developed and checked on; see
[platform support](https://jeffrey-tool-projects.github.io/Rigora/platform-matrix/)
for what has been verified elsewhere.

`gui` is all the editor needs. Add extras for live features, for example
`".[gui,webcam,lipsync]"`:

| Extra | Adds |
| --- | --- |
| `webcam` | Face tracking (opencv-python, mediapipe) |
| `lipsync` | Microphone lip-sync (sounddevice) |
| `virtual-camera` | Virtual camera output (pyvirtualcam) |
| `ndi` | NDI output (ndi-python) |
| `hotkeys` | Global hotkeys for desktop characters (pynput) |

## Try it

1. Choose **File > Examples > Imeru**.
2. Click `wave` in the **Motions** dock. It plays at once.
3. Drag a slider in the **Parameters** dock to pose her yourself.
4. Press **Reset to rest** to return to the neutral pose.

The interface is available in English, Traditional Chinese, Simplified Chinese,
Japanese and Korean under **Rigora > Language**.

## Command line

```text
rigora puppet-from-png character.png --destination character.puppet
rigora puppet-validate character.puppet --json
rigora rig-doctor character.puppet
rigora export-animation character.puppet --motion wave --destination frames
```

`rigora --help` lists every command. Commands write only to their
`--destination`, never replace a file without `--overwrite`, and report failures
with stable exit statuses and JSON error codes. `rigora-mcp` serves the same
operations to MCP clients. Only `export-animation` needs a desktop with OpenGL.
Details are in the
[reference](https://jeffrey-tool-projects.github.io/Rigora/reference/).

## Documentation

| Read this | For |
| --- | --- |
| [Handbook](https://jeffrey-tool-projects.github.io/Rigora/) | Installation, everyday use, desktop characters, commands |
| Puppet guide: [English](puppet_guide.md), [繁體中文](puppet_guide.zh-TW.md), [简体中文](puppet_guide.zh-CN.md) | Streaming, animation, import and rigging, step by step |
| [Examples](examples/README.md) | Five checked examples with their sources and expected results |
| [Format specification](rigora/puppet/FORMAT.md) | Reading and writing `.puppet` files |
| [Architecture](architecture.md), [integration contract](docs/public-api.md) | Working on Rigora or embedding it |

## Development

```powershell
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe -m pytest tests/ -q
```

| Path | Contents |
| --- | --- |
| `rigora/puppet/` | The format, runtime, editor, import and output |
| `rigora/desktop_pet/` | Desktop characters |
| `rigora/cli.py`, `rigora/mcp_server.py` | The `rigora` and `rigora-mcp` commands |
| `examples/` | Artwork, model builders and sample scripts |
| `docs/` | The handbook and the JSON schemas |
| `tests/` | The test suite |

The [development guide](https://jeffrey-tool-projects.github.io/Rigora/development/)
explains the checks, performance measurements and builds.

## License and origin

Rigora is released under the [MIT License](LICENSE). Dependencies keep their own
licenses, listed in the [third-party notices](THIRD_PARTY_LICENSES.md). Cubism
SDK binaries are not included.

Rigora was split out of
[Imervue](https://github.com/Jeffrey-Tool-Projects/Imervue), which now installs it
for its Puppet and Desktop Pet tabs; the
[provenance record](migration/PROVENANCE.md) describes the split.
