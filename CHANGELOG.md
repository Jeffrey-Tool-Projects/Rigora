# Changelog

Versions follow the rules in [docs/releasing.md](docs/releasing.md). Entries
under *Unreleased* are in the working tree and not part of any published
release.

## Unreleased

### Added

- **Import and art updates:** PSD and Cubism import previews that list every
  layer and every feature the import cannot keep; nested PSD groups, blend
  modes and clipping; updating art from a re-exported PSD while keeping the
  rig; relinking missing textures and sounds.
- **Rigging tools:** vertex selection, box select, locks, weight view and
  weight smoothing, normalising and mirroring; a searchable deformer tree with
  reparenting, ordering, locks and cycle warnings; grouped, filterable
  parameters with range editing and key previews; a physics chain editor with
  presets; the rig doctor with previewed fixes; part templates for blinking,
  mouth shapes, head turns and sway.
- **Animation:** multi-key editing (box select, copy and paste, move, scale,
  snap, tangents) with the sound's waveform; recorded takes with conflict
  choices and provenance; compositions with layers, clips, fades and weights,
  baked into motions on request; sound kept in sync while seeking and looping;
  lip-sync options; an offline export queue for PNG sequences, GIF, MP4 and
  WebM with transparency, sound, physics warm-up, cancel and retry.
- **Live performance:** camera and microphone selection, calibration profiles
  (sensitivity, dead zone, smoothing, neutral pose, return to rest); one owner
  per parameter across live inputs with an Input sources view; automatic
  recovery from unplugged devices, denied access, model download failures,
  device switches and sleep; a Live status panel with real source names,
  frame rates and dropped frames; outputs that never block the editor on a
  slow receiver; VTS API token expiry and revocation, plug-in name checks,
  rate limits and atomic, range-checked injection.
- **Desktop Pet switches:** music rhythm, the idle minigame, a sound for each
  click, pick-up, drop and notification, and local LLM dialogue with its server
  and model can be set in the Desktop Pet tab. They used to need an edit of
  `settings.json`.
- **Desktop companions:** several characters with layouts; recovery after
  monitor, scaling or sleep changes; behavior rules (events, conditions,
  actions, cooldowns, priorities, loop limits, safe stop) with checks and a
  preview in the script editor; local LLM dialogue with connection status,
  cancel, opt-in history and replies limited to the character's own motions
  and expressions; 15 fps when idle, no repaint while hidden, shared rig
  textures and per-character resource figures.
- **Automation:** new CLI commands and MCP tools (`psd-preview`,
  `puppet-from-psd`, `cubism-preview`, `rig-doctor`, `update-art`,
  `motion-compress`, `bake-composition`, `export-animation`), stable exit
  codes and JSON errors, overwrite protection, and MCP jobs with progress,
  cancel and idempotent request ids; the versioned host interface
  `rigora.host_api` 1.0 with an example adapter.
- **Format:** optional `compositions` in `puppet.json` and `take` in motions,
  readable by older versions (they ignore both).
- **Documentation and examples:** a walkthrough from artwork to a finished
  character, a desktop companions guide, VTS API support notes, a release
  guide, and five checked examples with sources and expected results. The
  README files, the handbook and the three puppet guides are rewritten with
  screenshots, the menu names of each language and a note on what the 0.1.1
  download does not have. NDI output no longer needs a compiler or the NDI
  SDK, because `ndi-python` now includes the library.

- **Introduction film and pictures:** a 37-second film in English, Traditional Chinese
  and Simplified Chinese, and pictures of Imeru's parts and faces, in the README files,
  the handbook and the puppet guides. `scripts/make_intro.py` makes them again from the
  program itself.

### Changed

- **Imeru has new artwork.** The bundled character is now modelled in 3D in Blender, on
  a CC0 base, and rendered as 36 separate parts. Head turns, blinking, smiling and
  speaking follow the 3D model, her eyes and mouth move as real openings instead of
  swapped pictures, and the archive is 1.7 MB instead of 7.7 MB. Parameters, motions,
  expressions and hit areas keep their names; the ids of her drawables changed, so a rig
  you saved from the old version keeps its old artwork. The old illustration plates and
  their build scripts are removed, and the basic rigging example uses the new character.
- Undo history stores only the parts of the rig an edit changed instead of a full
  copy per step, so editing a large rig no longer waits for it.
- Rig evaluation is faster with identical results: bone weights are converted
  once instead of every frame, each deformer's form is worked out once per
  frame, and warps that cover their whole drawable skip the masking step.
- Faster rendering and composition (batched deformation, fewer GL error
  checks per frame); images stored without recompression in `.puppet` files.
- Invalid or oversized numbers in `.puppet` files are rejected with a clear
  error.
- `THIRD_PARTY_LICENSES.md` now lists Rigora's actual dependencies;
  `pyvirtualcam` is correctly listed as GPL-2.0.

### Fixed

- A program that created a parameter through the VTS API reset the pose, the
  expressions, the zoom and who controlled each input, so a live character
  jumped back to rest. Only the new parameter is added now.
- Microphone lip-sync failed on every audio block delivered as
  frames × channels, and with smoothing on (the default) the mouth stayed at
  the first value it received.
- With Windows display scaling above 100%, the editor and the desktop pets drew
  the character too large and partly outside the window.
- After the computer slept, the microphone was not restarted. A camera or
  microphone switched on after a sleep was restarted once for no reason, and
  changing any input setting restarted the running camera.
- The face stayed frozen mid-expression when the camera was switched off or
  unplugged; it now eases back to neutral.
- The webcam preview showed the processing speed instead of the frame rate.
- MCP jobs never finished on Windows, one undecodable or oversized message
  ended the MCP server, and jobs kept running after it closed. Batches are now
  answered and notifications never are.
- Overwriting a PNG sequence deleted everything in the chosen folder;
  `puppet-from-png` replaced existing files without `--overwrite`.
- GIF exports played with no delay between frames, WebM export and recording
  always failed, and a sound shorter than the motion cut the video short.
- An unexpected error could mark an export as done although nothing was written;
  **Retry** did not run the job again; takes whose length has more than three
  decimals could not be exported; file names with a dot failed.
- Offline physics ran fast or slow at frame rates that do not divide 120.
- Pressing **Play** while a motion was fading out stopped it again, a motion's
  sound kept playing after switching motions, and a sound shorter than its
  looping motion played only once.
- Two motions or expressions with the same name lost one of them on saving, and a
  name with a backslash or a number that is not finite made a file that would
  not open again. Imported motions now get their own name.
- Damaged `.puppet` files, recovery copies and Cubism JSON are reported instead
  of raising an error; one damaged recovery copy no longer hides the others, and
  one broken motion no longer stops a Cubism conversion.
- `puppet-validate` accepts only values above zero where the format says so and
  reports wrongly typed fields instead of crashing.
- Updating artwork failed when a layer had been split or merged, kept drawing the
  old mesh after a rebuild, and lost the clipping, order and group settings of
  added layers.
- PSD import clipped a layer to the wrong one when its base had no pixels, and
  showed the layers of a hidden group whose name is blank.
- Motion timeline:
  - Dragging a key or a bezier handle let go after the first few pixels. A key
    now also stops at its neighbours, selected keys move together, and the
    graph shows the curve the way it plays instead of straight lines.
  - Edits made after **Undo**, or after an edit that was refused, went to a
    copy of the motion that is no longer in the file.
  - **Move…** pushed several selected keys onto each other at the end of the
    motion, and snapped their times when only the value changed.
- The motion list keeps its playhead moving, and **Loop** can be undone.
  **Record motion**, the expression buttons and **Preview key forms** now show
  the real state after an undo, a click on the rig or a reset.
- Dragging a row in the **Bones** dock never changed the deformer's parent.
- Mirrored parts kept their unmirrored morphs, and `arm_L` became `arm_r`.
- The blink template closed the eyes of a rig without eye parameters, and the
  head-turn template tilted fully at 1° on a ±30° parameter.
- A baked composition ended on a key at rest instead of its last pose.
- The compositions and physics windows rounded values nobody had edited, replaced
  missing motions and parameters with the first in the list, and dropped edits when
  another physics chain was selected. A damaged preset file is no longer overwritten.
- Lip-sync from a sound file slowly drifted away from the sound at sample rates that
  are not a multiple of 30, such as 16 kHz.
- Turning on the VTS API failed to show its address. Undo, Save, recovery and
  idle-motion texts were not translated.
- Installing optional packages:
  - **Cancel** did not end the pip step of the portable Python or its download,
    and a step that hung silently was never timed out. Closing the window at the
    wrong moment could still start the installation.
  - The Windows build could pick a Python of another version, whose packages it
    then failed to load; it now uses only one that matches.
  - A folder that could not be created left the window waiting forever.
- The saved interface scale changed sizes but not the text, and the language
  menu and the desktop pet tab were not translated.
- Dialogue with a language model on this computer no longer goes through the
  system's proxy.
- Desktop pets:
  - A drag ended as a click, so *Land* motions and the drop sound never played;
    a shaky click no longer moves the pet.
  - Global hotkeys stayed off after a restart, and one key such as Page Up or
    Delete turned all of them off. Keys that cannot be used are now refused.
  - Clicking the desktop hid the pet, and with display scaling a full-screen
    program did not.
  - A pet hanging over the edge of its monitor jumped to the primary one;
    dragging and resizing now remember the place for later screen changes.
  - A hidden pet, or one never shown, went on animating.
  - Settings changed elsewhere were lost at the next toggle, copied settings
    did not reach a running character, and a removed hotkey or sound came back.
  - Script rules: `start` was skipped for the script restored at launch, one
    idle rule could keep a longer one from ever running, music counted as
    activity, and states and actions around a `wait` changed at the wrong time.
  - Rigs, scripts and layouts that could not be loaded or saved are reported,
    and restoring a layout also moves the main character.
  - The idle minigame and music rhythm no longer fight the other inputs.
  - A damaged settings file or an unexpected answer from the language model
    server no longer breaks the pet or leaves *checking* on screen.
- A failed start left the microphone, the NDI runtime or a VTS API server
  object open.
- Several unit-test stand-ins and native-only tests that had drifted from the
  current behaviour.

## 0.1.1 — 2026-11-12

- The Windows portable build is compiled with Nuitka.

## 0.1.0 — 2026-11-12

- First standalone Rigora package, extracted from Imervue: runtime, editor,
  desktop pet, CLI and MCP server.
- Windows portable executable built and published from version tags, with a
  usage guide; Rigora handbook for GitHub Pages.
