# Imeru's artwork

[`parts/`](parts/) holds the artwork of the bundled character, rendered from her 3D model:

| File | Holds |
| --- | --- |
| One PNG per part | The complete part on a transparent background, at one and a half times the canvas size |
| `parts.npz` | Each part's place on the canvas, the model's depth, its joints and its facial shape keys |

`cutout.py` writes the folder, so change the model in `../blender/` instead of these files.
[How she is built](../../README.md#how-she-is-built) explains the steps, and
[the base model](../model/README.md) names the source and license of what she starts from.
