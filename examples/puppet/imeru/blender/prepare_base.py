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


def _pose(heads: dict[str, np.ndarray], open_hand: bool) -> dict[str, np.ndarray]:
    """The transform of every arm and finger bone, in the frame facing the viewer."""
    out: dict[str, np.ndarray] = {}
    twist, curl = (OPEN_TWIST, OPEN_CURL) if open_hand else (RELAXED_TWIST, RELAXED_CURL)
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
                bend = curl * (0.35 if finger == "Thumb" else 1.0)
                turn = _rotation("y", sign * bend)
                if joint == 1 and open_hand:
                    turn = _rotation("z", -sign * math.radians(SPREAD[finger])) @ turn
                chain = chain @ _about(head(name), turn)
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


def _extract(obj: bpy.types.Object, out: dict[str, np.ndarray], poses: dict,
             owners: dict[str, str]) -> None:
    """Split *obj* by material and add every wanted part to *out*."""
    names = [_part_name(m.name) for m in obj.data.materials]
    groups = [g.name for g in obj.vertex_groups]
    for part in sorted({n for n in names if n}):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if names[f.material_index] != part],
                         context="FACES")
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.verts.ensure_lookup_table()
        world = np.array(obj.matrix_world)[:3, :3]
        turn = np.array([-1.0, -1.0, 1.0])

        def points(layer=None, bm=bm, world=world, turn=turn):
            raw = np.array([v[layer] if layer else v.co for v in bm.verts])
            return raw @ world.T * turn

        base = points()
        deform = bm.verts.layers.deform.verify()
        weights = {}
        for index, name in enumerate(groups):
            column = np.array([v[deform].get(index, 0.0) for v in bm.verts])
            if column.any():
                owner = owners.get(name, name)
                weights[owner] = weights.get(owner, 0.0) + column
        uv = bm.loops.layers.uv.active
        out[f"{part}/faces"] = np.array([[v.index for v in f.verts] for f in bm.faces], np.int32)
        out[f"{part}/uv"] = np.array([loop[uv].uv for f in bm.faces for loop in f.loops],
                                     np.float32)
        out[f"{part}/verts"] = _skin(base, weights, poses["relaxed"]).astype(np.float32)
        if part == "skin":
            out["skin/open_hand"] = _skin(base, weights, poses["open"]).astype(np.float32)
        if part in ("skin", "top", "shoes"):
            regions: dict[str, np.ndarray] = {}
            for bone, weight in weights.items():
                region = _region(bone)
                if region:
                    regions[region] = regions.get(region, 0.0) + weight
            for region, weight in regions.items():
                out[f"{part}/region/{region}"] = weight.astype(np.float16)
        if part == "hair":
            out["hair/lock"] = _islands(bm)
        for name, index in SHAPE_KEYS.items():
            layer = bm.verts.layers.shape.get(f"target_{index}")
            if layer is not None:
                delta = points(layer) - base
                if np.abs(delta).max() > 1e-5:
                    out[f"{part}/key/{name}"] = delta.astype(np.float32)
        bm.free()


def _islands(bm: bmesh.types.BMesh) -> np.ndarray:
    """A number per vertex: which connected piece (lock of hair) it belongs to."""
    label = np.full(len(bm.verts), -1, np.int16)
    count = 0
    for start in bm.verts:
        if label[start.index] >= 0:
            continue
        label[start.index], pending = count, [start]
        while pending:
            for edge in pending.pop().link_edges:
                for vert in edge.verts:
                    if label[vert.index] < 0:
                        label[vert.index] = count
                        pending.append(vert)
        count += 1
    return label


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
