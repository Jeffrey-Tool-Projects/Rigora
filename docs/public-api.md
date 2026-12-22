---
title: Integration contract
description: The interfaces other applications may rely on when they embed Rigora, and the rules for using them.
permalink: /public-api/
---

This page is for applications that embed Rigora, such as Imervue and FrontEngine. It
describes the `main` branch, which is ahead of the 0.1.1 release; the
[changelog](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/CHANGELOG.md)
lists the differences. There is no PyPI package, so install a source checkout or a
wheel you built from one.

## Start with `rigora.host_api`

New integrations should use `rigora.host_api`. It is versioned (now 1.0) and can be
imported without Qt.

```python
from rigora import host_api

host_api.require(1, 0)                      # raises HostApiError if incompatible
host_api.configure_settings(settings_path)  # before creating any workspace
host_api.set_language("English")

editor = host_api.create_puppet_workspace(parent)
...
if host_api.close_workspace(editor):        # False: the user pressed Cancel
    host_api.flush_settings()
```

| Function | Purpose |
| --- | --- |
| `require(major, minor=0)` | Fails unless this Rigora provides that version or a later one with the same major number |
| `capabilities()` | API version, package version, capabilities and commands |
| `configure_settings(path=None)`, `flush_settings()` | Rigora's own settings file |
| `set_language(name)`, `translate(key, fallback)` | Interface language |
| `attach_job_registry(registry)` | Shows Rigora's background work in the host. Call it before work starts. |
| `create_puppet_workspace(parent)`, `create_pet_workspace(parent)` | The editor and desktop-character tabs |
| `close_workspace(workspace)` | Asks about unsaved work, then shuts the workspace down |
| `load_puppet(path)`, `save_puppet(document, path)` | Reads and writes `.puppet` files |
| `run_command(name, **arguments)` | Runs an operation shared with the command line |

New functions raise the minor version. Removing or changing one raises the major
version, and the previous major version stays importable for one release. The
[example adapter](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/examples/extensions/example_adapter.py)
shows the whole pattern.

## Other supported interfaces

Existing consumers import these modules directly, and that keeps working. Names that
start with an underscore and the canvas's caches are private.

**Files and runtime, without Qt**

| Interface | Contract |
| --- | --- |
| `rigora.puppet.document` | The document dataclasses and format version |
| `rigora.puppet.document_io` | `load_puppet`, `save_puppet`, `new_blank`, `to_zip_bytes`, `from_zip_bytes`. A bad file raises `PuppetFormatError`; disk errors stay `OSError`. |
| `rigora.puppet.runtime` | Parameter defaults and evaluated drawables |
| `rigora.puppet.document_session.DocumentSession` | Undo history, save point, selection and revision tokens |
| `rigora.puppet.psd_import` | `plan_psd_import(path)` decodes once; its `preview` lists layers and differences and its `build()` makes the document. `preview_psd` and `puppet_from_psd` do one step each. Unreadable files raise `ValueError` or `OSError`. |
| `rigora.puppet.cubism_preview` | `preview_cubism_model(path, document=None, sdk_library=None)` reads only JSON and never loads the SDK. An unreadable manifest raises `CubismFormatError`. |
| `rigora.puppet.asset_update` | `plan_asset_update`, `apply_asset_update`, `find_missing_textures`, `locate_textures`, `preview_relink`, `relink_texture`. Applying checks the plan first and raises `ValueError` if it is blocked or out of date. |
| `rigora.puppet.input_arbitration` | `InputArbiter` and `submit_values(canvas, source, values)` |
| `rigora.puppet.input_calibration` | `InputProfile`, `Calibrator` and profile storage |
| `rigora.puppet.device_supervisor`, `rigora.puppet.output_pump` | Device recovery rules; a bounded frame queue with `OutputStats` |

**Editor and playback**

| Interface | Contract |
| --- | --- |
| `rigora.puppet.workspace.PuppetWorkspace` | Open, import and save; `canvas()`; `confirm_discard_changes()`; `shutdown()`; `last_import_preview`, `plan_art_update`, `apply_art_update`, `relink_textures` |
| `rigora.puppet.canvas.PuppetCanvas` | Shows a document, takes live parameters, expressions and poses. Binding a document directly skips the question about unsaved work. |
| `rigora.puppet.motion_player.MotionPlayer` | Bind, play, pause, seek, stop, shut down |
| `rigora.puppet.idle_driver.IdleDriver`, `rigora.puppet.input_engine.InputEngine` | Started and stopped by the host. They never turn on a camera or microphone themselves. |

**Commands**

| Interface | Contract |
| --- | --- |
| `rigora.commands` | `puppet_from_png`, `puppet_inspect`, `puppet_validate`, `puppet_schema`. Called directly, `puppet_from_png` replaces an existing file unless you pass `overwrite=False`; the command line and MCP keep it. |
| `rigora.command_ops` | The other shared operations. Failures raise `CommandError` with `code` and `exit_code`. |
| `rigora.command_jobs.JobManager` | Runs a command in a child process, with progress, cancel and a `request_id` that prevents running it twice |

**Desktop characters and services**

| Interface | Contract |
| --- | --- |
| `rigora.desktop_pet` | `PetWorkspace`, `PetWindow` and `PetTrayIcon`, loaded when first used |
| `rigora.desktop_pet.pet_script` | `load_script` and `PetScriptEngine` |
| `rigora.desktop_pet.pet_feature_base` | `IntegrationController`, the base of Imervue's integrations |
| `rigora.system.settings` | `configure`, `flush` and the one-time `import_legacy_settings` |
| `rigora.system.app_paths` | `app_dir`, `user_settings_path` and `examples_dir` |
| `rigora.gui.background_jobs` | `set_job_registry` |
| `rigora.i18n.language_wrapper` | `reset_language` |

## Rules for hosts

### Closing

1. Call `confirm_discard_changes()`. If it returns `False`, cancel the whole close,
   including your own cleanup.
2. Call `shutdown()` before deleting the widget. Calling it twice is safe.
3. Flush the settings.

`close_workspace` does the first two. A host that only calls `shutdown()` cannot offer
Save, Discard or Cancel, but unsaved work still goes into a recovery copy.

### Editing

- Wrap an edit that has several parts in `session.transaction(label)`, then load the
  same document into the canvas again. A transaction that fails is rolled back.
- During a drag, change the document as often as you like and call `checkpoint` once at
  the end.
- Open or replace documents through the workspace, which handles unsaved work and
  resets the history.
- **Reset to rest** is a playback action. It does not discard edits or a recorded take.
- Live parameter values and canvas caches are not edits.

Undo keeps up to 100 steps and 128 MiB. A larger edit can still be saved but not
undone.

### Work in the background

Read `session.revision` before you start. Before applying the result, call
`session.accepts(token)`. A replaced document, a committed edit, undo, redo or an
uncommitted change makes the token invalid, and the result must be dropped.

### Live input

Write through `submit_values` with a source name, never straight to the canvas. The
canvas lets one source control each parameter, in the order described in the
[user guide](user-guide.md#perform-live).

## Import reports

An import preview is data, not a dialog. Each difference has a `code`, a `subject`, an
English `detail` and a `severity`:

| Severity | Meaning |
| --- | --- |
| `error` | The import would fail |
| `warning` | The result will look or behave differently |
| `info` | Something is skipped on purpose, or only metadata changes |

`to_dict()` returns JSON-ready data. Match on `code`, which is stable, never on the
text.

Art updates match a drawable to a layer by the id a fresh import would give the layer.
Replacing pixels keeps vertices, weights, morphs and every reference; UVs only change
for whole-pixel crops. Rebuilding a mesh drops that drawable's weights and morphs and
lists them in `AssetUpdateResult.dropped`.

`PsdLayer`, `PsdGroup` and `PsdDocument` in `rigora.psd.model` have gained fields with
defaults, so existing constructor calls keep working.

## Installation and files

- The base install does not use Qt or OpenGL when imported, although it currently
  installs PySide6. Camera, microphone, output and hotkey packages are separate extras.
- The installed package may be read-only. Settings, models and recovery copies go to
  the data directory, which `RIGORA_DATA_DIR` changes; `RIGORA_SETTINGS_PATH` moves only
  the settings file.
- The MIME type `application/vnd.imervue.puppet+zip` and the original schema URLs are
  permanent, whatever the application is called. The schemas ship in
  `rigora/resources/schemas`, so checking a file needs no network.
- Find resources through the installed package, never through a neighboring checkout.

Recovery copies are written atomically, one for each document, in a folder locked by
the running process. Copies from a program that is still running are not offered.
Opening one gives an unsaved document and leaves the original and the copy untouched.

## Known consumers

| Consumer | Uses | Without Rigora installed |
| --- | --- | --- |
| Imervue, checked at `14a80a7ad136bdf6370a272450ebd60bdf1487c7` | The Puppet and Desktop Pet tabs, four commands, settings, language, jobs, `IntegrationController` | The tabs and commands explain how to install it |
| FrontEngine, checked at `9b0bc0364ebbde0ce8a491a923e21678e85fce3a` | The canvas, document loader, idle and input drivers, motion player and pet scripts, for playback only | The adapter raises a `ValueError` that explains how to install it |

Rigora's CI runs Imervue's integration tests at the pinned commit, so a moving branch
cannot break it; update the pin on purpose. FrontEngine is checked by hand, because its
repository is not available to this CI. The absence of that job is not a pass.
