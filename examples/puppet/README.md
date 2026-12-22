# Imeru, the bundled character

![Imeru rendered by Rigora](imeru/preview.png)

Imeru is Rigora's example character. Open her with **File > Examples > Imeru** in
the editor, or **Load bundled Imeru** in the **Desktop Pet** tab.

| File | Canvas | Drawables | Parameters | Deformers | Physics chains | Motions | Expressions |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [`imeru.puppet`](imeru.puppet) | 1024 × 1664 | 40 | 31 | 4 | 3 | 8 | 7 |

More from the same rig: [a waving pose](imeru/preview-wave.png),
[the `wave` motion](imeru/preview-wave.webp) and the
[introduction film](https://jeffrey-tool-projects.github.io/Rigora/assets/intro.mp4).

![Six faces of Imeru: neutral, happy, surprised, looking aside, sad and winking](../../docs/assets/imeru-expressions.png)

## What the rig does

- **Head and body:** turns, nods and rolls, with a smooth transition at the neck.
  Breathing moves the upper body and leaves the boots planted.
- **Face:** blinking, smiling eyes, gaze, brows, cheek tint and mouth shapes.
- **Arms:** two joints each, with open palms for waving.
- **Hair and cloth:** three physics chains move the fringe, side locks, long hair,
  earrings and the ribbon on her sleeve.
- **Motions:** `idle_breath`, `idle_look`, `tap_head`, `shy`, `greet`, `wave`,
  `surprised` and `sleepy`.
- **Expressions:** `smile`, `happy`, `surprised`, `sad`, `angry`, `blush` and
  `sleepy`.
- **Clicks:** her head plays a `TapHead` motion, her body a `TapBody` motion.

She uses the standard parameter names, so webcam tracking, blinking, cursor
tracking and lip-sync work without setup. Her lines as a desktop character are in
[`../desktop_pet/imeru.petscript.json`](../desktop_pet/imeru.petscript.json).

## How she is built

Imeru is modelled in 3D in Blender, rendered as 36 separate pictures, and rigged in 2D.
The 2D rig is what Rigora plays; Blender is needed only to change the artwork.

```text
CC0 base character ─► Blender model ─► one picture per part ─► 2D meshes and movement
imeru/model/          imeru/blender/   imeru/artwork/parts/    imeru.puppet
```

![Hair, clothes, hands, eyes and the other parts of Imeru, each on its own tile](../../docs/assets/imeru-parts.png)

1. **Base.** Her body, face and hands start from a character that pixiv released
   under CC0. [`imeru/model/README.md`](imeru/model/README.md) names the source.
2. **Model.** `blender/figure.py` adds what makes her Imeru: the hair in locks, the
   jacket, shorts, belts, boots, ribbon and jewellery, all drawn with flat anime
   shading and ink outlines.
3. **Parts.** Every part is rendered alone and complete, so nothing is missing where
   another part covers it: the skin continues behind the fringe, the shoulders behind
   the jacket, the eyes behind the lids.
4. **Movement.** The same step exports the model's depth and its facial shape keys.
   A head turn moves each mesh point by what rotating it in 3D would, and blinking,
   smiling and speaking follow the shape keys. Swaying, breathing and the arm joints
   are written by hand.

| Script in `imeru/` | Does |
| --- | --- |
| `blender/figure.py` | Builds the model and renders the parts; `facial.py`, `tresses.py` and `costume.py` beside it hold the face, hair and clothes |
| `cutout.py` | Crops the renders, splits the sleeves at the elbow and writes `artwork/parts/` |
| `layered_rig.py` | Meshes the parts and writes every movement |
| `motions.py` | Holds the motions and expressions |
| `build.py` | Packs and checks the archive |

Rebuild the archive from the repository root, then update the copy that ships in
the package. A test checks that the two are identical.

```powershell
python examples/puppet/imeru/build.py
Copy-Item examples/puppet/imeru.puppet rigora/resources/examples/puppet/imeru.puppet
```

This uses the stored parts. To change the model itself, install
[Blender](https://www.blender.org/download/) (the parts were made with 4.5 LTS), edit the
scripts in `imeru/blender/` and add `--render`. If Blender is not found, put its full path
in the `BLENDER_EXE` environment variable.

An earlier Blender model stays in the folder for study. `build_native()` packs it; the
shipped model does not use its artwork.

## Make your own

In the editor, start from **File > Import PNG…** or **File > Import PSD…** and
follow [From artwork to a finished character](../../puppet_guide.md#from-artwork-to-a-finished-character).

In code, do what `imeru/` does: mesh each layer with
`rigora.puppet.auto_mesh.triangulate_alpha_grid`, add deformers, morphs, motions
and expressions to a `PuppetDocument`, and save it with
`rigora.puppet.document_io.save_puppet`. The
[format specification](../../rigora/puppet/FORMAT.md) describes every field.
