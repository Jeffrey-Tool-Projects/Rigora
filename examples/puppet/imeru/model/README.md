# The base model

These files are the starting point of Imeru's 3D model: a plain body, face, hands and
clothes to build on. They come from **HairSample_Female**, a sample model pixiv made with
VRoid Studio and released under
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Anyone may use, change and
redistribute it without asking or giving credit.

| File | Holds |
| --- | --- |
| `cc0_base.npz` | The meshes, joints, hair paths and facial shape keys as plain arrays |
| `face.png`, `eyeline.png`, `eyelash.png`, `brow.png` | The skin, eyelid line, lash and brow textures |

## Source

| | |
| --- | --- |
| Download | [VRoid Studio CC0 models on OpenGameArt](https://opengameart.org/content/vroid-studio-cc0-models) |
| File | `HairSample_Female.vrm`, 17,954,972 bytes |
| SHA-256 | `d9ef39f04e54b3684d31a8db47efe4c2537b80f1bc15dedce3ae3d1d2acebda2` |
| License | CC0 1.0, stated in the file's own metadata and in [pixiv's FAQ](https://vroid.pixiv.help/hc/en-us/articles/4402614652569-Do-VRoid-Studio-s-sample-models-come-with-conditions-of-use) |

Other VRoid sample models have their own terms. Only this file is used here.

## Make the files again

You need this only to change the pose or keep more of the original.

```powershell
blender -b --factory-startup --python examples/puppet/imeru/blender/prepare_base.py -- HairSample_Female.vrm examples/puppet/imeru/model/cc0_base.npz
```

The script lowers the arms, relaxes the hands and drops everything Imeru does not use.
Then rebuild her with `build.py --render`, as described in
[the character's README](../../README.md#how-she-is-built).
