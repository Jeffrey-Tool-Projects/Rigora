# Rigora architecture

Rigora owns the character runtime, the editor and the desktop characters. Imervue and
FrontEngine use them. Dependencies point one way: no Rigora runtime module imports
Imervue.

## Layers

| Layer | Packages | Needs Qt |
| --- | --- | --- |
| Services | `rigora.system`, `rigora.i18n`, `rigora.psd` | No, except `rigora.system.qt_timers` |
| Model and runtime | The document, archive, schema, runtime, physics, import and arbitration modules of `rigora.puppet` | No |
| Operations | `rigora.commands`, `rigora.command_ops`, `rigora.command_registry`, `rigora.command_jobs` | Only while `export-animation` renders |
| Interface | The canvas, workspace, dock and dialog modules of `rigora.puppet`; `rigora.desktop_pet`, `rigora.gui`, `rigora.rendering`, `rigora.dependencies` | Yes |
| Entry points | `rigora.app`, `rigora.cli`, `rigora.mcp_server`, `rigora.host_api` | Loaded when needed |

Importing the model, archives, schemas or commands must not start Qt or OpenGL. The
interface depends on the layers above it in the table, never the other way round.

## Packages

| Package | Responsibility |
| --- | --- |
| `rigora.puppet` | The `.puppet` model, archives and schemas; animation, rigging and physics; PSD and Cubism import, art updates and relinking; the editor; live input and output |
| `rigora.desktop_pet` | Character windows, layouts, scripts and behavior rules, screen recovery, frame pacing, global hotkeys, LLM dialogue, and the interfaces for host integrations |
| `rigora.rendering` | OpenGL object lifetime for each context, and shared shadow geometry |
| `rigora.psd` | Reading PSD layers, groups, masks, clipping and blend keys |
| `rigora.system` | Settings, paths, atomic writes, timers, job state, local-origin checks, and the local LLM transport |
| `rigora.gui` | Shared widgets, icons, tooltips, file filters and background jobs |
| `rigora.i18n` | The five interface languages and their checks |
| `rigora.dependencies` | Finding and installing optional packages, with cancel and timeouts |
| `rigora.resources` | Examples, pet scripts and schemas that ship with the package |

## Entry points

| Start | Runs |
| --- | --- |
| `python -m rigora`, `rigora-editor`, `rigora editor` | `rigora.app`: the window in `rigora.editor_window`, language and shutdown |
| `rigora <command>` | `rigora.cli` |
| `rigora mcp`, `rigora-mcp` | `rigora.mcp_server`, on standard input and output |
| `import rigora.host_api` | The versioned interface (1.0) for embedding applications |

The command line, MCP and `host_api.run_command` share one set of operations.
`command_registry` holds each command's description and input schema and fills in its
defaults, `command_ops` does the work and defines the error codes and exit statuses,
and `command_jobs` runs long commands as child processes.

## How a frame is made

1. **Input.** Drivers (webcam, microphone, blinking, idle, mouse, motions and the VTS
   API) call `input_arbitration.submit_values`. One source owns each parameter at a
   time, by priority.
2. **Evaluation.** The runtime turns parameter values into deformed meshes and
   visibility. Expressions and physics are applied on top.
3. **Drawing.** The canvas draws the result with OpenGL, into the window or into an
   off-screen frame that holds only the character.
4. **Output.** `output_pump` passes frames to the virtual camera or NDI on a worker
   thread. Its queue is short; when a receiver is slow, old frames are dropped and the
   editor does not wait.

`input_calibration` turns raw tracking into calibrated values, and `device_supervisor`
decides when to retry a device. `live_service` holds the start, stop and pacing rules
that the virtual camera, NDI and the VTS API share. Arbitration, calibration,
supervision and the output queue do not depend on Qt.

## Editing and saving

- `document_session.DocumentSession` owns the edited document, its undo history and its
  save point. Undo stores only the parts an edit changed. Playback values stay on the
  canvas and are never saved.
- `rigora.app` sets up `rigora.system.settings` before it creates a workspace and
  writes the settings out after shutdown.
- `RIGORA_DATA_DIR` selects the data directory and `RIGORA_SETTINGS_PATH` the settings
  file. Models, recovery copies and packages the application installs go there.
  Nothing is written into the installed package.
- `rigora.system.app_paths.examples_dir()` finds the installed examples.

## Cross-project contracts

The [integration contract](docs/public-api.md) defines the supported interfaces, the
closing sequence and the revision tokens.

- **Imervue** shows the Puppet and Desktop Pet tabs and keeps its command-line and MCP
  commands. Its `Imervue.system.rigora_integration` sets up settings, language and the
  job registry, and shows an installation notice when Rigora is missing.
- **FrontEngine** uses the model, runtime, canvas and `rigora.desktop_pet.pet_script`.
  Its saved scene and pet identifiers must keep loading.
- **Settings** are not shared. A host may import its old preferences once through
  `import_legacy_settings`.
- **Jobs** are matched by structure: `rigora.gui.background_jobs.set_job_registry`
  accepts the host's own registry, and neither side imports the other's classes.
- **The file format** keeps its identifiers. The MIME type is
  `application/vnd.imervue.puppet+zip`, and the schema URLs still point to Imervue's
  `docs/schemas/`. Neither follows the application's name.

## Verification

Rigora's tests are here; each consumer keeps its own integration tests. A source-tree
import proves nothing about packaging, so wheel checks run outside any checkout and
without Imervue installed. Offscreen test runs skip everything that draws, so rendering
and shutdown are verified and reported separately. Performance is measured with
`scripts/benchmark.py`, and only reports from the same machine and settings can be
compared. The commands are in the [development guide](docs/development.md).
