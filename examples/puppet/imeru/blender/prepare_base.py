"""Cut the CC0 base character down to the meshes Imeru is modelled on.

Run once, by hand, with the VRM file named in ``../model/README.md``::

    blender -b --factory-startup --python prepare_base.py -- HairSample_Female.vrm OUT.npz

The VRM (a glTF 2.0 file) holds a rigged T-pose character. This script merges its split
vertices, turns it to face the viewer, lowers the arms into a relaxed A-pose, curls the
fingers, and writes the skin, face, clothes and hair as plain arrays, so building Imeru
needs neither the 18 MB original nor a VRM importer. Two poses of the hands are kept: the
relaxed one and an open palm for waving.
"""
from __future__ import annotations

import math
import shutil
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np

ARM_DOWN = math.radians(63.0)
FOREARM_IN = math.radians(3.0)
#: Relaxed hand: turn about the arm, and the curl of every finger joint.
RELAXED_TWIST, RELAXED_CURL = math.radians(28.0), math.radians(17.0)
#: Open hand: the palm turned to the viewer, the fingers nearly straight and spread.
OPEN_TWIST, OPEN_CURL = math.radians(-88.0), math.radians(4.0)
SPREAD = {"Index": 7.0, "Middle": 1.0, "Ring": -6.0, "Little": -14.0, "Thumb": 0.0}
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")
#: The facial shape keys the 2D rig is driven by: exported name -> index in the VRM.
SHAPE_KEYS = {
    "blink_r": 14, "blink_l": 15, "joy_r": 18, "joy_l": 19, "wide": 21,
    "brow_down": 6, "brow_joy": 8, "brow_sad": 9, "brow_up": 10,
    "mouth_up": 26, "mouth_down": 27, "mouth_joy": 31, "mouth_sad": 32,
    "mouth_a": 37, "mouth_i": 38, "mouth_u": 39, "mouth_o": 41,
}
#: What each material of the file becomes here; materials left out are dropped.
PARTS = {
    "FaceMouth": "mouth", "EyeWhite": "eye_white", "FaceEyeline": "eyeline",
    "FaceEyelash": "eyelash", "FaceBrow": "brow", "EyeIris": "iris",
    "EyeHighlight": "highlight", "Face_00_SKIN": "face", "Body": "skin", "Tops": "top",
    "Shoes": "shoes", "HAIR": "hair",
}


def _rotation(axis: str, angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array({
        "x": [[1, 0, 0], [0, c, -s], [0, s, c]],
        "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
        "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]],
    }[axis])


def _about(point: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    out = np.eye(4)
    out[:3, :3] = matrix
    out[:3, 3] = point - matrix @ point
    return out


def _bone_heads(armature: bpy.types.Object) -> dict[str, np.ndarray]:
    turn = np.array([-1.0, -1.0, 1.0])
    return {b.name: np.array(armature.matrix_world @ b.head_local) * turn
            for b in armature.data.bones}


def _finger_turn(finger: str, joint: int, sign: float, open_hand: bool) -> np.ndarray:
    """The rotation of one finger joint; an open hand also spreads the fingers."""
    curl = OPEN_CURL if open_hand else RELAXED_CURL
    turn = _rotation("y", sign * curl * (0.35 if finger == "Thumb" else 1.0))
    if joint == 1 and open_hand:
        turn = _rotation("z", -sign * math.radians(SPREAD[finger])) @ turn
    return turn


def _pose(heads: dict[str, np.ndarray], open_hand: bool) -> dict[str, np.ndarray]:
    """The transform of every arm and finger bone, in the frame facing the viewer."""
    out: dict[str, np.ndarray] = {}
    twist = OPEN_TWIST if open_hand else RELAXED_TWIST
    for side, sign in (("L", 1.0), ("R", -1.0)):
        def head(name, side=side):
            return heads[f"J_Bip_{side}_{name}"]
        upper = _about(head("UpperArm"), _rotation("y", sign * ARM_DOWN))
        lower = upper @ _about(head("LowerArm"), _rotation("y", sign * FOREARM_IN))
        hand = lower @ _about(head("Hand"), _rotation("x", twist))
        out |= {f"J_Bip_{side}_UpperArm": upper, f"J_Bip_{side}_LowerArm": lower,
                f"J_Bip_{side}_Hand": hand}
        for finger in FINGERS:
            chain = hand
            for joint in (1, 2, 3):
                name = f"{finger}{joint}"
                chain = chain @ _about(head(name), _finger_turn(finger, joint, sign, open_hand))
                out[f"J_Bip_{side}_{name}"] = chain
    return out


def _main_bones(armature: bpy.types.Object) -> dict[str, str]:
    """Every bone's nearest body bone: helper bones (sleeves, cuffs) move with theirs."""
    out = {}
    for bone in armature.data.bones:
        owner = bone
        while owner.parent and not owner.name.startswith("J_Bip_"):
            owner = owner.parent
        out[bone.name] = owner.name
    return out


def _skin(points: np.ndarray, weights: dict[str, np.ndarray],
          pose: dict[str, np.ndarray]) -> np.ndarray:
    """Linear blend skinning; vertices of bones outside *pose* stay where they are."""
    homogeneous = np.c_[points, np.ones(len(points))]
    moved, share = np.zeros_like(points), np.zeros(len(points))
    for bone, matrix in pose.items():
        weight = weights.get(bone)
        if weight is not None:
            moved += weight[:, None] * (homogeneous @ matrix.T)[:, :3]
            share += weight
    return moved + (1.0 - share)[:, None] * points


#: Regions a vertex can belong to, and the bones that make each one up.
def _region(bone: str) -> str | None:
    name = bone.removeprefix("J_Bip_")
    side, _, part = name.partition("_")
    if side == "C":
        return {"Head": "head", "Neck": "neck"}.get(part, "torso")
    if side not in ("L", "R"):
        return None
    suffix = side.lower()
    for key, region in (("UpperArm", "upper_arm"), ("LowerArm", "forearm"), ("Hand", "hand"),
                        ("UpperLeg", "thigh"), ("LowerLeg", "shin"), ("Foot", "foot"),
                        ("ToeBase", "foot"), ("Shoulder", None)):
        if part.startswith(key):
            return f"{region}_{suffix}" if region else "torso"
    return f"hand_{suffix}" if part[:-1] in FINGERS else None


def _part_name(material: str) -> str | None:
    return next((name for key, name in PARTS.items() if key in material), None)


def _isolate(obj: bpy.types.Object, names: list[str | None], part: str) -> bmesh.types.BMesh:
    """A triangulated copy of the faces of *obj* whose material belongs to *part*."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if names[f.material_index] != part],
                     context="FACES")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.verts.ensure_lookup_table()
    return bm


def _bone_weights(bm: bmesh.types.BMesh, groups: list[str],
                  owners: dict[str, str]) -> dict[str, np.ndarray]:
    """The weight of every body bone on every vertex."""
    deform = bm.verts.layers.deform.verify()
    weights: dict[str, np.ndarray] = {}
    for index, name in enumerate(groups):
        column = np.array([v[deform].get(index, 0.0) for v in bm.verts])
        if column.any():
            owner = owners.get(name, name)
            weights[owner] = weights.get(owner, 0.0) + column
    return weights


def _region_weights(weights: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """The bone weights added up per body region."""
    regions: dict[str, np.ndarray] = {}
    for bone, weight in weights.items():
        region = _region(bone)
        if region:
            regions[region] = regions.get(region, 0.0) + weight
    return regions


def _shape_deltas(bm: bmesh.types.BMesh, points, base: np.ndarray) -> dict[str, np.ndarray]:
    """How far every wanted shape key moves each vertex; keys that move none are left out."""
    out = {}
    for name, index in SHAPE_KEYS.items():
        layer = bm.verts.layers.shape.get(f"target_{index}")
        delta = None if layer is None else points(layer) - base
        if delta is not None and np.abs(delta).max() > 1e-5:
            out[name] = delta.astype(np.float32)
    return out


def _part_arrays(bm: bmesh.types.BMesh, part: str, to_viewer: np.ndarray, poses: dict,
                 weights: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Everything the model needs of one part, by array name."""
    def points(layer=None):
        return np.array([v[layer] if layer else v.co for v in bm.verts]) @ to_viewer

    base = points()
    uv = bm.loops.layers.uv.active
    out = {"faces": np.array([[v.index for v in f.verts] for f in bm.faces], np.int32),
           "uv": np.array([loop[uv].uv for f in bm.faces for loop in f.loops], np.float32),
           "verts": _skin(base, weights, poses["relaxed"]).astype(np.float32)}
    if part == "skin":
        out["open_hand"] = _skin(base, weights, poses["open"]).astype(np.float32)
    if part in ("skin", "top", "shoes"):
        out |= {f"region/{region}": weight.astype(np.float16)
                for region, weight in _region_weights(weights).items()}
    if part == "hair":
        out["lock"] = _islands(bm)
    return out | {f"key/{name}": delta for name, delta in _shape_deltas(bm, points, base).items()}


def _extract(obj: bpy.types.Object, out: dict[str, np.ndarray], poses: dict,
             owners: dict[str, str]) -> None:
    """Split *obj* by material and add every wanted part to *out*."""
    names = [_part_name(m.name) for m in obj.data.materials]
    groups = [g.name for g in obj.vertex_groups]
    to_viewer = np.array(obj.matrix_world)[:3, :3].T * np.array([-1.0, -1.0, 1.0])
    for part in sorted({n for n in names if n}):
        bm = _isolate(obj, names, part)
        weights = _bone_weights(bm, groups, owners)
        arrays = _part_arrays(bm, part, to_viewer, poses, weights)
        out |= {f"{part}/{name}": array for name, array in arrays.items()}
        bm.free()


def _islands(bm: bmesh.types.BMesh) -> np.ndarray:
    """A number per vertex: which connected piece (lock of hair) it belongs to."""
    label = np.full(len(bm.verts), -1, np.int16)
    count = 0
    for start in bm.verts:
        if label[start.index] < 0:
            _label_piece(start, label, count)
            count += 1
    return label


def _label_piece(start: bmesh.types.BMVert, label: np.ndarray, number: int) -> None:
    """Give every vertex connected to *start* the *number*."""
    label[start.index], pending = number, [start]
    while pending:
        for edge in pending.pop().link_edges:
            other = next((vert for vert in edge.verts if label[vert.index] < 0), None)
            if other is not None:
                label[other.index] = number
                pending.append(other)


def main(argv: list[str]) -> None:
    """Read the VRM ``argv[0]`` and write the arrays to ``argv[1]``."""
    source, target = Path(argv[0]).resolve(), Path(argv[1]).resolve()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "base.glb"      # the importer goes by the file extension
        shutil.copyfile(source, copy)
        bpy.ops.import_scene.gltf(filepath=str(copy))
    armature = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    heads, owners = _bone_heads(armature), _main_bones(armature)
    poses = {"relaxed": _pose(heads, open_hand=False), "open": _pose(heads, open_hand=True)}
    out: dict[str, np.ndarray] = {}
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.vertex_groups:
            _extract(obj, out, poses, owners)
    for side in ("L", "R"):
        upper, lower = poses["relaxed"][f"J_Bip_{side}_UpperArm"], poses["relaxed"][
            f"J_Bip_{side}_LowerArm"]
        joints = {"shoulder": heads[f"J_Bip_{side}_UpperArm"],
                  "elbow": (upper @ [*heads[f"J_Bip_{side}_LowerArm"], 1.0])[:3],
                  "wrist": (lower @ [*heads[f"J_Bip_{side}_Hand"], 1.0])[:3]}
        for name, point in joints.items():
            out[f"joint/{name}_{side.lower()}"] = point.astype(np.float32)
    out["joint/neck"] = heads["J_Bip_C_Neck"].astype(np.float32)
    out["joint/head"] = heads["J_Bip_C_Head"].astype(np.float32)
    np.savez_compressed(target, **out)
    for name, array in sorted(out.items()):
        if name.endswith("/verts"):
            print("part", name, array.shape, array.min(0).round(3), array.max(0).round(3))


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:])
