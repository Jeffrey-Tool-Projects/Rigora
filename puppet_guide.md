# Puppet guide

[繁體中文](puppet_guide.zh-TW.md) · [简体中文](puppet_guide.zh-CN.md)

How to take a character from artwork to a stream, a video file or your desktop, step by
step. To install Rigora first, see [Getting started](docs/getting-started.md).

A character is a `.puppet` file. It moves through its *parameters*, such as
`ParamAngleX` for turning the head. Sliders, motions, webcam tracking and desktop
scripts all drive the same parameters, so what you rig once works everywhere.

This guide describes the `main` branch. The 0.1.1 Windows download is older and does not
have everything here; the [changelog](CHANGELOG.md) lists what came later under
*Unreleased*. In Imervue, the same editor is on the **Puppet** tab.

## Contents

- [Quick start](#quick-start)
- [From artwork to a finished character](#from-artwork-to-a-finished-character)
- [Part 1 — Live streaming to OBS](#part-1--live-streaming-to-obs)
- [Part 2 — Making animations](#part-2--making-animations)
- [Part 3 — Desktop companions](#part-3--desktop-companions)
- [Importing rigs](#importing-rigs)
- [Advanced rig features](#advanced-rig-features)
- [Optional packages](#optional-packages)
- [Keyboard and mouse](#keyboard-and-mouse)
- [Troubleshooting](#troubleshooting)

---

## Quick start

[![Imeru waves, comes apart into her parts, turns her head with a slider and changes her expression](docs/assets/intro.webp)](https://jeffrey-tool-projects.github.io/Rigora/assets/intro.mp4)

The [introduction film](https://jeffrey-tool-projects.github.io/Rigora/assets/intro.mp4) shows the program in 37 seconds, without
sound. This is the editor:

![The Rigora editor with Imeru waving](docs/assets/editor.png)

1. Start Rigora with `rigora editor`, or run `Rigora.exe`.
2. On the **Rigora** tab, choose **File > Examples > Imeru**, or use **Examples** on the
   toolbar. Imeru is Rigora's mascot.
3. Click a motion in the **Motions** dock. She starts moving at once.
4. Drag a slider in the **Parameters** dock to pose her yourself.
5. Press **Reset to rest** on the toolbar to return to the neutral pose.

---

## From artwork to a finished character

Draw each thing that moves as its own part, complete even where another part covers it.
Imeru has 36:

![Hair, clothes, hands, eyes and the other parts of Imeru, each on its own tile](docs/assets/imeru-parts.png)

1. **Import.** **File > Import PSD…** lists every layer, and what the import cannot carry
   over, before anything changes ([From a PSD](#from-a-psd)). Cubism models use
   **File > Import Cubism…**.
2. **Check.** **Tools > Rig doctor…** finds broken meshes, bad weights, missing partners
   and missing standard rigging, and previews each fix
   ([Rig doctor](#rig-doctor-and-part-templates)).
3. **Add standard movement.** **Tools > Part templates…** adds blinking, mouth shapes, a
   head turn or a sway to the drawables you pick.
4. **Refine.** Adjust [meshes and weights](#editing-meshes-and-weights),
   [deformers and parameters](#organising-deformers-and-parameters), and
   [hair and cloth physics](#physics).
5. **Perform.** Set up your devices in **Live > Input devices and calibration…**, then
   [stream](#part-1--live-streaming-to-obs).
6. **Animate.** Record takes, edit keys, combine motions and
   [export](#part-2--making-animations).
7. **Put it on the desktop.** Open the character on the **Desktop Pet** tab
   ([Part 3](#part-3--desktop-companions)).
8. **Update the art.** When the drawing changes, **File > Update art from PSD…** replaces
   the pixels and keeps the rig ([Updating art](#updating-art-from-a-psd)).

Each change to the rig is one **Edit > Undo** step.

---

## Part 1 — Live streaming to OBS

### 1.1 Choose what moves the character

Turn inputs on in the **Live** menu, or under **Live** on the toolbar. You can combine
them.

| Input | Moves | Extra package |
| --- | --- | --- |
| **Drag-track head** | Head and eyes, after the mouse pointer | – |
| **Auto-blink** | Eyelids, about every 4.5 seconds | – |
| **Auto idle** | Breathing, and a gentle drift of head and body | – |
| **Idle motions** | A random motion from the `Idle` group every 8 seconds | – |
| **Mic lip-sync** | Mouth opening from loudness, mouth shape from vowel sound | `sounddevice` |
| **Webcam tracking** | Head, eyelids, gaze and mouth | `opencv-python`, `mediapipe` |

For face tracking, start with **Webcam tracking**, **Auto-blink** and **Mic lip-sync**.
Webcam tracking opens a preview with the detected face drawn over the camera picture, so
you can see whether it finds you.

The first time, it also downloads MediaPipe's face model (about 3.7 MB, from Google) into
`models` in the [data directory](docs/reference.md#settings).

### 1.2 Calibrate

**Live > Input devices and calibration…** chooses the camera and microphone and tunes how
they move the character. Settings are kept in named profiles, for example one for each
desk.

| Setting | What it does |
| --- | --- |
| **Sensitivity**, **Dead zone**, **Smoothing** | Shape every tracked parameter. Smoothing feels the same at any camera frame rate. |
| **Capture neutral pose (2 s)** | Sit relaxed with tracking on and press it. That pose becomes the rest position, so sitting at a slight angle no longer reads as looking away. |
| **Return to neutral after (s)**, **Return duration (s)** | When your face leaves the picture or the camera stops, the character waits, then eases back to rest. |
| **Microphone gain**, **Microphone noise gate**, **Lip-sync smoothing** | Tune lip-sync. The gate keeps room noise from moving the mouth. |

Opening this window lists devices without turning any of them on.

### 1.3 When two inputs want the same parameter

One input controls a parameter at a time, in this order:

1. The slider you are dragging
2. A plug-in connected through the VTS API
3. A playing motion
4. Webcam
5. Microphone
6. Auto-blink
7. Music rhythm (desktop characters)
8. Mouse
9. Idle

A higher input takes over at once. A lower one waits until the current one has been quiet
for a quarter of a second, or a full second after you drag a slider. So a playing motion
wins over the webcam, and tracked eyes switch off auto-blink. **Live > Input sources…**
shows who controls each parameter and which expressions are on top.

**Other trackers.** **Output > VTS API** lets trackers that speak the VTube Studio protocol
send values to Rigora at `ws://127.0.0.1:8001`, from this computer only. It supports the
requests a tracker needs, not the whole API. See
[what it supports](docs/vts-api-support.md).

### 1.4 Send the character to OBS

| Path | Transparency | You need |
| --- | --- | --- |
| [A. Virtual camera](#path-a--virtual-camera) | No; you key out magenta | OBS and `pyvirtualcam` |
| [B. NDI](#path-b--ndi) | Yes | `ndi-python` and an OBS plug-in |
| [C. Window capture](#path-c--window-capture) | No | Nothing |

Start with A. Use B if you want clean edges and soft transparency. With A and B only the
character is sent: no checkerboard, panels or toolbar. The longer side is at most 1080
pixels.

#### Path A — Virtual camera

Prepare once:

- **Windows:** install [OBS Studio](https://obsproject.com/), which brings the camera.
- **macOS:** install OBS, press **Start Virtual Camera**, allow the extension in System
  Settings if asked, then press **Stop Virtual Camera**.
- **Linux:** `sudo apt install v4l2loopback-dkms`, then
  `sudo modprobe v4l2loopback exclusive_caps=1 card_label="Rigora"`.

Then:

1. In Rigora, turn on **Output > Virtual camera**. The status bar shows the device name,
   usually *OBS Virtual Camera*.
2. In OBS, add a **Video Capture Device** source and pick that device. Leave OBS's own
   **Start Virtual Camera** off: there is only one such camera, and Rigora is using it.

The background is magenta because a virtual camera cannot carry transparency. Remove it in
OBS:

1. Right-click the source and choose **Filters**.
2. Under **Effect Filters**, add **Color Key**.
3. Set **Key Color Type** to *Custom Color* and the color to `#FF00FF`.
4. Start with **Similarity** 80 and **Smoothness** 30–50. If a magenta edge remains, raise
   the similarity to 200–300.

OBS keeps the filter for next time.

#### Path B — NDI

NDI sends the picture over your network with its transparency.

1. Turn on **Output > NDI output**. Rigora offers to install `ndi-python` when it is
   missing. That package includes the NDI library, so you do not need the NDI SDK. On
   Linux, also install `avahi-daemon`.
2. Add NDI to OBS with the [DistroAV](https://github.com/DistroAV/DistroAV) plug-in,
   formerly called obs-ndi, and follow its installation notes.
3. In OBS, add an **NDI Source** and pick the name Rigora shows in its status bar,
   *Imervue Puppet*. That name is kept so existing OBS scenes still work.

#### Path C — Window capture

Add a **Window Capture** source in OBS, pick the Rigora window and crop it to the canvas.
It captures the checkerboard too and follows the window's size, so it only suits a quick
demo.

### 1.5 Reset between takes

A motion that does not loop stops on its last frame, and live inputs leave parameters where
they last put them. **Reset to rest** puts everything back: it stops the motion, turns off
the live inputs, stops **Record motion** and keeps the take, removes expressions, and
returns poses, physics and parameters to their defaults.

### 1.6 Watch the connection

**Output > Live status…** shows, for each output and device, the source name, resolution,
actual and target frame rate, dropped frames, state and last error. When a receiver is too
slow, Rigora drops old frames instead of slowing down.

| Problem | What Rigora does |
| --- | --- |
| Camera or microphone unplugged, or taken by another program | Retries after 1, 2, 4, 8 and 15 seconds, then waits for **Retry devices** |
| Camera access denied | Does not retry. Allow access in the system settings, then press **Retry devices**. |
| Face model download failed | Does not retry. Check the network, then press **Retry devices**. |
| You choose another camera while tracking | Releases the old camera, then starts the new one |
| Computer slept | Restarts tracking once after waking |
| An output keeps failing | Turns it off and says why in the status bar |

---

## Part 2 — Making animations

### 2.1 Record a performance

1. Turn on the live inputs you want, or plan to move sliders yourself.
2. Turn on **Output > Record motion** and enter a name.
3. Perform.
4. Turn **Output > Record motion** off. The motion appears in the **Motions** dock.
5. Click it to play it, and save the character to keep it.

If the name is taken, choose **Replace it**, **Keep both** or **Discard new take**. Adding a
motion resets the character to rest and is one Undo step.

Rigora samples 30 times a second and leaves out parameters that did not change. It records
the parameters themselves, so expressions and physics are not baked in. The motion's
tooltip shows when it was recorded and with which inputs.

### 2.2 Edit a motion

Select the motion and choose **Edit > Edit motion…**.

![The timeline: a curve with yellow keys and purple handles](docs/assets/timeline.png)

1. Pick a parameter under **Track**. **Filter tracks…** shortens a long list.
2. Drag a yellow key to change its time and value. It stays between its neighbors.
3. Drag the purple handles to shape a `cubic-bezier` curve.

The curve is drawn the way it plays, and the canvas follows while you drag.

| To… | Use |
| --- | --- |
| Select several keys | Drag a box over empty space. Selected keys move together. |
| Reuse or shift keys | **Copy keys**, **Paste at…**, **Move…**, **Scale time…** |
| Align keys to frames | **Snap**: 1/30 s, 1/60 s or 0.1 s |
| Shape selected keys | **Tangent**: linear, smooth, flat or stepped, then **Apply to keys** |
| Change the feel of a whole track | **Ease**, then **Apply to Track** |
| Thin out a recording | **Simplify Keys**. It removes keys within **Tolerance** of the line between their neighbors, on every track. |

If the motion has a sound, its waveform is drawn behind the keys. The window cannot add a
single new key. Undo works on each edit after you close it.

### 2.3 Make a motion without performing

There is no keyframe editor for new motions. Instead:

- Turn on **Output > Record motion**, move the sliders, stop, and clean up the keys as
  above.
- For exact keys, write `motions/<name>.json` inside the `.puppet` file, which is a zip
  archive, and list the name in `puppet.json`. See the
  [format specification](rigora/puppet/FORMAT.md).

**Set key** beside a slider is a rigging tool, not a motion key. It stores the current shape
of every deformer at that slider's value.

### 2.4 Export

| Command | Result |
| --- | --- |
| **Output > Capture frame…** | One PNG with a transparent background, up to 4096 pixels on the longer side |
| **Output > Record…** | A GIF, WebM or MP4 of what the canvas shows, at 30 fps, until you turn it off |
| **Output > Export all motions…** | One MP4, GIF or WebM for each motion |
| **Output > Export animation…** | One motion or composition, rendered frame by frame at the size and frame rate you choose |

Use **Export animation…** for finished work, because a slow computer does not make it skip
frames. Choose a format:

| Format | Transparency | Sound |
| --- | --- | --- |
| PNG sequence | Full | No |
| GIF | Fully transparent pixels only | No |
| MP4, WebM | None; turn off **Transparent background** | Yes |

**Physics warm-up (s)** lets hair settle before the first frame. Exports wait in a queue
with progress, **Cancel export** and **Retry**, and a cancelled or failed one leaves no
partial file. An existing file is kept unless you choose otherwise. Overwriting a PNG
sequence replaces its `frame_NNNNN.png` files and nothing else in the folder.

**Record…** and **Export all motions…** fit the character into 1080 pixels on a white
background.

### 2.5 Add sound

**Live > Lip-sync from Audio File…** makes a new motion from a WAV file: the mouth follows
the voice, and the sound plays with it. You can set the key rate, how far the mouth leads
the sound (40 ms by default) and the silence level at which the mouth closes.

Sound follows the motion when you pause, seek or loop. To give another motion a sound, set
`sound_path` in its `motions/<name>.json`; the editor has no field for it. A Cubism import
fills it in.

The WAV file stays outside the `.puppet` file. **Tools > Validate** lists missing sounds, and
**File > Relink sounds…** finds them by name in a folder you choose.

### 2.6 Combine motions

A composition plays several motions on one timeline, such as a waving body and a smiling
face, without changing the motions. Open **Edit > Compositions…**:

1. Press **New** and set **Duration (s)**. F2 renames it.
2. Add layers. An *override* layer replaces what the layers before it set; an *additive*
   layer adds to it. Each layer has a weight and can be muted.
3. Select a layer and add clips: the motion, its start, offset and length, looping, fades
   and weight. A clip that fades in cross-fades with the one before it.
4. Press **Preview** to watch it. Problems are listed below the tables and must be fixed
   before you can save.
5. Press **OK**. Or choose **Save and bake into motion** to also get an ordinary motion that
   you can edit, or use in programs that do not know compositions.

---

## Part 3 — Desktop companions

![The Desktop Pet tab](docs/assets/pet.png)

1. On the **Desktop Pet** tab, press **Load bundled Imeru** or **Open Puppet…**.
2. Turn on **Show pet on desktop**.
3. Drag the character to move it, click it to get a reaction, and right-click it for
   motions, expressions and size.

The **Characters** page runs up to eight characters, each with its own script and settings,
and can let a local language model write fresh lines. **Live drivers** makes the character
breathe, blink, follow the mouse or sway to music, and **Sounds** gives it click sounds.
Scripts hold what a character says and how it reacts to clicks, dropped files, hotkeys and
timers; **Edit script…** checks the rules before they run. The
[desktop companions guide](docs/desktop-companions.md) covers all of it, and
[an example script](examples/README.md) is ready to load.

---

## Importing rigs

### From a PNG

**File > Import PNG…** covers the visible pixels with a mesh and adds the standard
parameters. A smaller cell size gives a denser mesh; the default is 64 pixels.

The result is one drawable without deformers, so the sliders do not move it yet. Add
deformers from the **Edit** menu. This suits experiments and flat art.

### From a PSD

**File > Import PSD…** makes one drawable from each visible layer and one part from each
layer group. It rigs layers it recognizes by name:

| Layer name | Rigging |
| --- | --- |
| An eye with side and state, such as `eye_l_open` or `EyeRClose` | Follows the blink parameters |
| `mouth_open`, `mouth_close`, `mouth_a` … `mouth_o` | Follows the mouth parameters |
| Contains `head` or `face` | Tilts by up to 15° with `ParamAngleZ` |
| Contains `hair`, `bang` or `fringe` | Swings with physics when the head turns |

Body, arms and clothes get no rigging. Add it with
[part templates](#rig-doctor-and-part-templates) or deformers.

First, a preview lists every layer and every difference, marked **Blocks import**,
**Changes result** or **Note**. Cancelling changes nothing.

| In the PSD | In Rigora |
| --- | --- |
| Groups, hidden groups, group opacity | Parts with the same nesting, visibility and opacity |
| Normal, Multiply, Linear Dodge | The same |
| Other blend modes | Normal |
| Clipping mask | Clips to the rectangle around the base layer, not its exact shape |
| Layer masks, vector masks, fill opacity, effects, adjustment layers | Not applied |
| Text, smart objects, fill layers | The pixels stored in the file |
| Hidden or empty layers | Skipped |
| Names with characters other than letters, digits, `_` and `-`, or repeated names | A cleaned, unique name |

### Updating art from a PSD

When the drawing changes, export the PSD again and choose **File > Update art from PSD…**.
Rigora matches layers to drawables by name and lets you choose for each:

| Action | Result |
| --- | --- |
| **Replace pixels, keep mesh** | New pixels under the same rig. A warning appears if the new art reaches past the mesh. |
| **Rebuild mesh** | A new mesh around the new art. That drawable's bone weights and morphs are dropped. |
| **Add drawable** | Adds a new layer in its place in the stack |
| **Keep**, **Hide** | For drawables that are no longer in the PSD |

Rigora warns when a layer was probably only renamed. The canvas size must match the
character's. Drawables that share a texture, or whose texture mapping is not a plain
rectangle, can only be rebuilt or left as they are. The whole update is one Undo step.

### Relinking textures

If a file opens with missing textures, **File > Relink textures…** lists them. **Search
folder…** finds images with the same name, and **Choose image…** picks one by hand. An image
of a different size is stretched over the mesh.

### From a Cubism `.moc3`

**File > Import Cubism…** opens a `.moc3` or its `.model3.json`. Converting needs the Cubism
SDK for Native, which you download from [Live2D](https://www.live2d.com/sdk/about/) under
its license. Point the environment variable `CUBISM_CORE_DLL` at its Core library, or
unpack the SDK into a folder named `sdk` in the folder you start Rigora from.

A preview lists the files found, the files missing and what will not carry over. It does not
load the SDK. **Import** stays off while something essential is missing.

The conversion moves each parameter through its range and records how the model deforms and
which parts appear, so the result is close to the original but not identical. Motions,
expressions, physics, hit areas and names come along. The saved `.puppet` file works without
the SDK. Check that the model's license allows what you want to do with it.

**Add Cubism data to an open character.** With a character open, pick a `.model3.json`, or a
single `.motion3.json`, `.exp3.json`, `.physics3.json`, `.pose3.json` or `.cdi3.json`.
Rigora adds what the character does not have yet. Picking a `.moc3` always starts a new
character.

---

## Advanced rig features

### Parameters

A parameter has a minimum, maximum and default. Its keys store deformer shapes at certain
values, and Rigora blends between them. Live inputs expect the standard Cubism names listed
in [`standard_params.py`](rigora/puppet/standard_params.py).

*Parameter blends* store shapes on a grid of two or more parameters, such as turning and
nodding the head together. They are read from `puppet.json`; the editor cannot change them.

### Deformers

| Deformer | What it does |
| --- | --- |
| **Rotation** | Turns the drawables it lists around an anchor |
| **Warp** | Bends what lies inside its rectangle with a grid, for cheeks, folds and hair |
| **Bone rotation** | Turns vertices according to their bone weights |
| **Vertex morph** | Moves single vertices, made by the Cubism conversion |

A parent only decides the order: it does **not** carry its children along. To move the head
with the body, list the head's drawables in the body's deformer too.

### Organising deformers and parameters

The **Bones** dock shows deformers as a tree. Search it, drag a row onto another to make it a
child, drop it between rows to place it beside them, or on empty space to detach it. **Up**
and **Down** change the order, **Lock** protects a deformer from being moved, and **Hide**
takes it off the list.

The **Parameters** dock groups sliders by body part. **Filter parameters…** narrows it, and
**Reset all** restores the defaults. The menu beside each slider has **Edit range…** and
**Preview key forms**. A range that would leave existing keys outside it is refused.

### Editing meshes and weights

Turn on **Mesh > Edit mesh**, then:

- Click a vertex, or drag a box on empty canvas. Hold **Shift** to add to the selection.
- Drag a selected vertex to move the selection.
- **Lock selected vertices** holds them still while you move others.
- **Show weights…** colors the mesh by one bone. **Smooth weights**, **Normalize weights**
  and **Mirror weights left → right** work on the selection.
- **Mirror selected vertices** and **Delete selected vertices…** change the mesh. Deleting
  first lists what it affects.

### Rig doctor and part templates

**Tools > Rig doctor…** groups what it finds:

- meshes with broken, empty or duplicate geometry
- bone weights that do not add up to 1
- left and right drawables without a partner
- standard rigging that is missing
- everything **Tools > Validate** reports

Tick the fixes you want, press **Preview changes**, then **Apply ticked fixes**. The same
checks run from a terminal with `rigora rig-doctor`.

**Tools > Part templates…** adds **Eye blink**, **Mouth shapes**, **Head turn** or **Sway** to
the drawables you choose. It shows what it will create and warns when that overlaps
existing rigging.

### Physics

A physics chain makes hair, cloth or ribbons lag and swing. An input parameter such as
`ParamAngleX` moves the top of the chain, and the tip's swing drives an output parameter
such as `ParamHairFront`, between −1 and 1. The output wins over sliders, motions and
expressions on that parameter.

**Tools > Physics chains…** edits the parameters, number of particles, length, spring, damping
and gravity, and stores presets. It warns about chains that cannot work and settings that
hit the limit. Chains also come from Cubism imports, hair layers in a PSD and part
templates.

### Expressions

An expression changes parameters on top of sliders and motions: it adds, multiplies or
overwrites. Turn expressions on in the **Expressions** dock. Several can be active, in the
order you turned them on. Imeru has seven, including `smile`, `surprised` and `sleepy`.

The same parameters also make faces without an expression, by slider or motion:

![Six faces of Imeru: neutral, happy, surprised, looking aside, sad and winking](docs/assets/imeru-expressions.png)

### Pose groups

A pose group shows one of several drawables, such as different hand props. Choose it in the
**Pose** dock; the first one is the default.

### Hit areas

A hit area is a named region you can click while **Edit mesh** is off. It plays a random
motion from a group, turns an expression on or off, or both. Clicking Imeru's head plays a
`TapHead` motion, and clicking her body a `TapBody` one.

The editor cannot create hit areas. Edit `hit_areas` in `puppet.json`, for example to give
areas from a Cubism import something to do.

---

## Optional packages

Importing, rigging, animating and exporting work without extra packages. Turning on one of
these in the editor offers to install what is missing, and **File > Install dependencies…**
installs the packages for the first four at once.

| Feature | Package | Extra |
| --- | --- | --- |
| Webcam tracking | `opencv-python`, `mediapipe` | `webcam` |
| Microphone lip-sync | `sounddevice` | `lipsync` |
| Virtual camera | `pyvirtualcam`, and [a camera](#path-a--virtual-camera) | `virtual-camera` |
| NDI output | `ndi-python` | `ndi` |
| Global hotkeys for desktop characters | `pynput` | `hotkeys` |
| Cubism conversion | [Cubism SDK for Native](#from-a-cubism-moc3), by hand | – |

To install by hand, name the extras in your Rigora checkout, using its own Python:

```powershell
.venv\Scripts\python.exe -m pip install ".[gui,webcam,lipsync]"
```

---

## Keyboard and mouse

| Keys | Action |
| --- | --- |
| **Ctrl+S** | Save |
| **Ctrl+Z**, **Ctrl+Shift+Z** | Undo, redo |
| **F2** | Rename a composition |

| Mouse on the canvas | Action |
| --- | --- |
| Wheel | Zoom at the pointer. **Tools > Fit to Window** resets it. |
| Middle-button drag | Pan |
| Left-click | Trigger a hit area; with **Edit mesh** on, select the vertex within 8 pixels |
| Left-drag | With **Edit mesh** on, move or box-select vertices |
| **Shift** + click or drag | With **Edit mesh** on, add to the selection |
| Right-click | Clear the highlighted bone |

---

## Troubleshooting

### Webcam tracking is on, but nothing moves

Look at the preview window. If it says *No face in frame*, move into the picture or add
light. If it stays black, another program is using the camera or the system blocks it: check
the camera page of the system's privacy settings.

### Webcam tracking keeps losing the camera

The camera was unplugged or taken by another program. Close the other program and press
**Retry devices** in **Output > Live status…**.

### A tracker's values have no effect

Something else controls the parameter; **Live > Input sources…** shows what. Error 454 means
another plug-in holds it, and error 6000 means the plug-in sends more than 120 requests a
second. See [VTS API](docs/vts-api-support.md).

### OBS shows a magenta background

That is expected with the virtual camera. Add the
[Color Key filter](#path-a--virtual-camera).

### The virtual camera does not start

Install OBS first. If OBS's own virtual camera is running, stop it, because both use the
same device.

### An export says a capability is missing

PNG sequences need a desktop with OpenGL. GIF also needs `imageio`, and MP4 and WebM need
`imageio-ffmpeg`. Both are in the `gui` extra.

### The character stays in the motion's last pose

A motion that does not loop holds its last frame. Press **Stop** to ease back, or **Reset to
rest** to reset everything.

### My pet script was not loaded

A script with a faulty rule is refused as a whole, and the previous script stays. Open **Edit
script…**, go to **Behaviors** and press **Check**. Each problem says where it is, for
example `rules[2].do[0]: unknown action 'shout'`.

### A converted Cubism character shows all its props at once

It was converted without the curves that hide them. Convert the `.moc3` again and save the
result.

---

The `.puppet` format is described in [`FORMAT.md`](rigora/puppet/FORMAT.md), and the way Imeru
is built in [the example's README](examples/puppet/README.md).
