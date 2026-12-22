# Imeru, the bundled character

![Imeru rendered by Rigora](imeru/preview.png)

Imeru is Rigora's example character. Open her with **File > Examples > Imeru** in
the editor, or **Load bundled Imeru** in the **Desktop Pet** tab.

| File | Canvas | Drawables | Parameters | Deformers | Physics chains | Motions | Expressions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [`imeru.puppet`](imeru.puppet) | 1024 × 1664 | 23 | 31 | 6 | 3 | 8 | 7 |

More pictures from the same rig: [a waving pose](imeru/preview-wave.png) and
[the `wave` motion](imeru/preview-wave.webp).

## What the rig does

- **Head and body:** turns, nods and rolls, with a smooth transition at the neck.
  Breathing moves the upper body and leaves the boots planted.
- **Face:** blinking, smiling eyes, gaze, brows, cheek tint and mouth shapes.
- **Arms:** two joints each, with open palms for waving.
- **Hair:** three physics chains.
- **Motions:** `idle_breath`, `idle_look`, `tap_head`, `shy`, `greet`, `wave`,
  `surprised` and `sleepy`.
- **Expressions:** `smile`, `happy`, `surprised`, `sad`, `angry`, `blush` and
  `sleepy`.
- **Clicks:** her head plays a `TapHead` motion, her body a `TapBody` motion.

She uses the standard parameter names, so webcam tracking, blinking, cursor
tracking and lip-sync work without setup. Her lines as a desktop character are in
[`../desktop_pet/imeru.petscript.json`](../desktop_pet/imeru.petscript.json).

## How she is built

The model is assembled from four transparent illustrations in
[`imeru/artwork/`](imeru/artwork/):

| Plate | Supplies |
| --- | --- |
| `master.png` | The face as drawn |
| `underlay.png` | The body, head and full hair, with blank skin under the moving facial features and the shoulders completed |
| `arms.png` | Complete sleeves and relaxed hands |
| `alternates.png` | Closed eyelids, an open mouth and open palms |

Three scripts turn them into a rig:

| Script | Does |
| --- | --- |
| `illustrated.py` | Selects the regions of each plate and registers the arm landmarks |
| `illustrated_mesh.py` | Builds meshes whose UVs point at the unchanged PNG pixels |
| `illustrated_rig.py` | Defines the deformation fields and arm bindings |

Body, head and hair share one continuous mesh, and each sleeve stays in one piece
across the elbow. A fixed bone and an elbow bone bend the sleeve before the
shoulder rotates it. The jacket and hair cover the sleeve roots, and the hands
swap beneath the cuffs, so no seam shows when she moves. The artwork is
1024 × 1536; the canvas adds 64 pixels above and below as room for motion.

Rebuild the archive from the repository root, then update the copy that ships in
the package. A test checks that the two are identical.

```powershell
python examples/puppet/imeru/build.py
Copy-Item examples/puppet/imeru.puppet rigora/resources/examples/puppet/imeru.puppet
```

The build needs only the files in this folder. An earlier version was rendered in
Blender; its source is still in `imeru/blender/` and is available through
`build_native()`, but the shipped model does not use it. The look follows the
[art direction notes](imeru/concepts/rigora-art-direction-v2.md).

## Make your own

In the editor, start from **File > Import PNG…** or **File > Import PSD…** and
follow [From artwork to a finished character](../../puppet_guide.md#from-artwork-to-a-finished-character).

In code, do what `imeru/` does: mesh each layer with
`rigora.puppet.auto_mesh.triangulate_alpha_grid`, add deformers, morphs, motions
and expressions to a `PuppetDocument`, and save it with
`rigora.puppet.document_io.save_puppet`. The
[format specification](../../rigora/puppet/FORMAT.md) describes every field.
