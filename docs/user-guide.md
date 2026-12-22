---
title: User guide
description: Import art, rig it, animate it, go live and export. A short path through each job.
permalink: /user-guide/
---

This page shows where each job starts. The **puppet guide** explains every step in
detail, in [English](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/puppet_guide.md),
[繁體中文](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/puppet_guide.zh-TW.md) and
[简体中文](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/puppet_guide.zh-CN.md).

| I want to… | Start with |
| --- | --- |
| Turn a drawing into a character | [Import your art](#import-your-art) |
| Make it move properly | [Rig it](#rig-it) |
| Make an animation or video | [Animate and export](#animate-and-export) |
| Stream with it | [Perform live](#perform-live) |
| Have it on my desktop | [Desktop companions](desktop-companions.md) |

A character moves through its **parameters**, such as `ParamAngleX` for turning the
head. Sliders, motions, webcam tracking and desktop scripts all drive the same
parameters, so what you rig once works everywhere. These are one character with
different parameter values:

![Six faces of Imeru: neutral, happy, surprised, looking aside, sad and winking](assets/imeru-expressions.png)

## Import your art

| You have | Choose | You get |
| --- | --- | --- |
| One transparent PNG | **File > Import PNG…** | One textured mesh and the standard parameters, ready for you to rig |
| A layered PSD | **File > Import PSD…** | One drawable per layer, with eyes, mouth, head and hair rigged from the layer names |
| A Cubism model | **File > Import Cubism…** | A converted rig with its motions, expressions and physics |

The more separate parts the art has, the more can move. Imeru has 36, each drawn
complete even where another part covers it:

![Hair, clothes, hands, eyes and the other parts of Imeru, each on its own tile](assets/imeru-parts.png)

PSD and Cubism imports first show a preview of every layer or file and everything
the import cannot carry over. Nothing changes until you accept it. Cubism `.moc3`
files also need Live2D's SDK, which you download yourself. See
[Importing rigs](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/puppet_guide.md#importing-rigs).

When the drawing changes later, **File > Update art from PSD…** replaces the
pixels and keeps the rig. **File > Relink textures…** and **File > Relink sounds…**
repair missing files.

## Rig it

1. Run **Tools > Rig doctor…**. It lists broken meshes, weights and missing standard
   rigging, and previews each fix.
2. Add blinking, mouth shapes, a head turn or a sway with **Tools > Part templates…**.
3. Adjust vertices and bone weights from the **Mesh** menu.
4. Add hair and cloth movement with **Tools > Physics chains…**.
5. Run **Tools > Validate** before you share the file.

Each change is one **Edit > Undo** step. Details are in
[Advanced rig features](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/puppet_guide.md#advanced-rig-features).

## Animate and export

![The motion timeline: a curve with yellow keys and purple handles](assets/timeline.png)

1. Turn on **Output > Record motion** and perform, or move the sliders. Turn it off
   to keep the take.
2. Clean up the keys in **Edit > Edit motion…**.
3. Combine motions on a timeline in **Edit > Compositions…**.
4. Render with **Output > Export animation…**.

| Format | Transparency | Sound |
| --- | --- | --- |
| PNG sequence | Full | No |
| GIF | Fully transparent pixels only | No |
| MP4, WebM | None; needs an opaque background | Yes |

Exports run in a queue. A cancelled or failed export leaves no partial file. For a
quick clip of what is on the canvas, use **Output > Record…**.

## Perform live

Turn on inputs in the **Live** menu:

| Input | Moves | Needs |
| --- | --- | --- |
| **Drag-track head** | Head and eyes, after the mouse pointer | – |
| **Auto-blink** | Eyelids | – |
| **Auto idle**, **Idle motions** | Breathing, and a random idle motion now and then | – |
| **Mic lip-sync** | Mouth | `lipsync` extra |
| **Webcam tracking** | Head, eyes, gaze and mouth | `webcam` extra |

Choose devices and tune tracking in **Live > Input devices and calibration…**. When
two inputs want the same parameter, one of them controls it at a time;
**Live > Input sources…** shows which. Trackers that speak the VTube Studio protocol
can connect through **Output > VTS API** ([what it supports](vts-api-support.md)).

Send the character to OBS with **Output > Virtual camera** or **Output > NDI output**.
The virtual camera has no transparency, so the background is magenta for you to key
out; NDI keeps transparency. **Output > Live status…** shows frame rates, dropped
frames and device errors. Setup steps are in
[Live streaming to OBS](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/puppet_guide.md#part-1--live-streaming-to-obs).

## Save and recover your work

**Ctrl+S** saves, and **File > Save As…** writes a copy. Rigora also keeps recovery
copies of unsaved work: **File > Autosave interval…** sets how often, and
**File > Recover document…** opens one after a crash as an unsaved document, so your
original file stays as it was.
