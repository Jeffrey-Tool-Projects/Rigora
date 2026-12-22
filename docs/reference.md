---
title: Commands and files
description: Commands, MCP tools, exit statuses, optional packages, the .puppet format and settings.
permalink: /reference/
---

## Commands

Installing Rigora adds the `rigora` command to its Python environment. Add `--help`
to any command for its options.

**Open and serve**

| Command | What it does |
| --- | --- |
| `rigora editor [PATH]` | Opens the editor, optionally with a character. `rigora-editor` and `python -m rigora` do the same. |
| `rigora mcp` | Serves the operations below over MCP. `rigora-mcp` does the same. |

**Look, without changing anything**

| Command | What it does |
| --- | --- |
| `rigora puppet-inspect PATH` | Lists drawables, parameters, motions, expressions, parts and physics |
| `rigora puppet-validate PATH` | Checks the archive, its schemas and the rig |
| `rigora puppet-schema [--name NAME]` | Prints a JSON Schema: `puppet` (default), `motion`, `expression` or `physics` |
| `rigora psd-preview SOURCE` | Lists a PSD's layers and what an import cannot carry over |
| `rigora cubism-preview PATH [--against RIG]` | Previews a Cubism `.model3.json` without the SDK; `--against` compares it with a rig you would merge it into |

**Create and change**

Each of these writes the file you name with `--destination`.

| Command | What it does | Options |
| --- | --- | --- |
| `rigora puppet-from-png SOURCE` | Makes a rig from a PNG | `--cell-size` (4–1024, default 64) |
| `rigora puppet-from-psd SOURCE` | Imports a layered PSD and reports the differences | `--no-auto-rig` |
| `rigora rig-doctor PATH` | Finds rig problems. Without `--destination` it only reports | `--fixes '["safe"]'`, or a list of finding ids |
| `rigora update-art PATH --psd PSD` | Updates the artwork from a re-exported PSD. Without `--destination` it only plans | `--actions` and `--mapping`, as JSON objects |
| `rigora motion-compress PATH --motion NAME` | Removes keys a motion does not need | `--tolerance`, 0–25 % of each parameter's range (default 1) |
| `rigora bake-composition PATH --composition NAME` | Turns a composition into a motion | `--fps` (default 30) |

**Render**

```text
rigora export-animation PATH --motion NAME --destination OUT
rigora export-animation PATH --composition NAME --destination OUT --format mp4 --no-transparent
```

| Option | Meaning |
| --- | --- |
| `--format` | `png_sequence` (default), `gif`, `mp4` or `webm` |
| `--width`, `--height` | Size in pixels, 16–8192 (default 1024). Video sizes must be even. |
| `--fps` | Frame rate, 1–240 (default 30) |
| `--start`, `--end` | Part of the animation, in seconds |
| `--no-transparent` | Uses an opaque background, which MP4 and WebM need |
| `--physics-warmup` | Seconds of physics to run before the first frame (default 1) |
| `--progress` | Prints `progress N/TOTAL` on standard error |
| `--cancel-file PATH` | Stops the export when this file appears |

Rendering needs a desktop with OpenGL, and video also needs ffmpeg, which the `gui`
extra installs. No other command starts Qt or OpenGL.

## Output and exit statuses

- Results are JSON on standard output. Messages go to standard error.
- An existing file is kept unless you add `--overwrite`.
- Files are written in one step, so a failed or cancelled command leaves the
  previous file as it was.
- Overwriting a PNG sequence replaces its `frame_NNNNN.png` files and nothing else in
  the folder.
- With `--json`, a failure is printed as
  `{"error": {"code": "…", "message": "…"}}`.

| Exit status | Meaning | Error code |
| --- | --- | --- |
| 0 | Success | – |
| 1 | The operation failed | `failed`, `invalid_input`, `not_found` |
| 2 | Wrong command line | – |
| 3 | The destination exists | `output_exists` |
| 4 | OpenGL or a video encoder is missing | `capability_missing` |
| 130 | Cancelled | `cancelled` |

## MCP tools
{: #mcp-tools }

Set up your MCP client to start `rigora-mcp` from the environment Rigora is installed
in. The server talks over standard input and output and opens no network port.

Every command above except `editor` and `mcp` is a tool, with underscores in its
name: `puppet_inspect`, `rig_doctor`, `export_animation` and so on. Inputs have the
names of the command's long options, plus `path` or `source`, and are checked against
a schema the server publishes. A failed call returns `isError` and puts one of the
error codes above in `structuredContent.error.code`.

Long work can run as a job:

| Tool | Inputs | What it does |
| --- | --- | --- |
| `job_start` | `command`, and optionally `arguments` and `request_id` | Starts a command in its own process and returns a `job_id` at once |
| `job_status` | `job_id` | Reports the state and frame progress |
| `job_result` | `job_id` | Returns the result or the error |
| `job_cancel` | `job_id` | Stops the job and removes partial output |

Starting again with the same `request_id` returns the existing job instead of running
the command twice. When the client closes the connection, running exports are
cancelled and other jobs get ten seconds to finish.

## Optional features
{: #optional-features }

| Extra | Installs | Needed for |
| --- | --- | --- |
| `gui` | PySide6, PyOpenGL, imageio, imageio-ffmpeg | The editor and rendering |
| `webcam` | opencv-python, mediapipe | Webcam tracking |
| `lipsync` | sounddevice | Microphone lip-sync; music rhythm on the desktop |
| `virtual-camera` | pyvirtualcam | Virtual camera output, with a virtual camera driver |
| `ndi` | ndi-python, which includes the NDI library | NDI output |
| `hotkeys` | pynput | Global hotkeys for desktop characters |
| `dev` | Everything for tests, checks and builds | Working on Rigora |

Combine them in one install, such as `".[gui,webcam,lipsync]"`. The base install needs
Python 3.11 or newer and brings NumPy, Pillow and PySide6. Exact versions are in
[`pyproject.toml`](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/pyproject.toml).

## The `.puppet` file

A `.puppet` file is a zip archive of JSON and PNG: the manifest, textures, motions,
expressions and physics. The
[format specification](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/rigora/puppet/FORMAT.md)
describes every field and how versions stay compatible.

- Schemas: [manifest]({{ '/schemas/puppet.schema.json' | relative_url }}),
  [motion]({{ '/schemas/motion.schema.json' | relative_url }}),
  [expression]({{ '/schemas/expression.schema.json' | relative_url }}) and
  [physics]({{ '/schemas/physics.schema.json' | relative_url }})
- A [reader in plain Python]({{ '/examples/read_puppet.py' | relative_url }}) that uses
  only the standard library

## Settings and data
{: #settings }

Rigora keeps `settings.json`, downloaded models, recovery copies and packages it
installed itself in one data directory:

| System | Data directory |
| --- | --- |
| Windows | `%LOCALAPPDATA%\Rigora` |
| macOS | `~/Library/Application Support/Rigora` |
| Linux | `$XDG_DATA_HOME/Rigora`, or `~/.local/share/Rigora` |

| Variable | Changes |
| --- | --- |
| `RIGORA_DATA_DIR` | The data directory |
| `RIGORA_SETTINGS_PATH` | Only the settings file |
| `CUBISM_CORE_DLL` | Where to find the Cubism Core library you installed |

Nothing is written into the installed package. In Python,
`rigora.system.app_paths.examples_dir()` returns the bundled examples.
