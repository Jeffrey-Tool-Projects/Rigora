"""Resolve authored bone forms and apply weighted skeleton deformation."""
from __future__ import annotations

from typing import Any

import numpy as np

from rigora.puppet.deformers import apply_skeleton_lbs
from rigora.puppet.document import Deformer, Drawable


def _form_for(
    deformer: Deformer, overrides: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Return the deformer's form merged with any parameter override.

    The deformer's authored form is the neutral pose; parameter keys
    deliver partial deltas, so we layer the override on top of the
    neutral form rather than replacing it. That keeps the warp's
    ``rows`` / ``cols`` / ``bounds`` constants (which never appear in
    parameter overrides) intact while ``angle`` / ``grid`` are
    overwritten per-frame.
    """
    base = dict(deformer.form)
    delta = overrides.get(deformer.id)
    if delta:
        base.update(delta)
    return base


def _bone_weight_array(drawable: Drawable, bone_id: str, dtype: np.dtype) -> np.ndarray | None:
    """``drawable``'s weights for one bone as an array, converted once.

    The array is kept beside a copy of the list it came from and reused while
    the list still equals that copy. Comparing costs a small fraction of the
    conversion, and an edit made in place is noticed without any invalidation
    call. The ``_np_`` prefix keeps the cache out of undo snapshots and files.
    """
    weights = drawable.bone_weights.get(bone_id)
    if weights is None:
        return None
    cache = getattr(drawable, "_np_bone_weights", None)
    if cache is None:
        cache = drawable._np_bone_weights = {}   # noqa: SLF001 - private cache slot
    kept = cache.get(bone_id)
    if kept is not None and kept[1].dtype == dtype and kept[0] == weights:
        return kept[1]
    array = np.asarray(weights, dtype=dtype)
    cache[bone_id] = (list(weights), array)
    return array


def _compose_bone_lbs(
    rest: np.ndarray, drawable: Drawable, bone_forms: list[dict[str, Any]],
) -> np.ndarray:
    """Build the bones list + weights map from the drawable's
    bone_weights and the current forms of its bone_rotation deformers,
    then run one LBS pass. Returns the rest vertices unchanged when no
    bones drive this drawable, which keeps the cost negligible for
    non-skinned rigs."""
    if not bone_forms or not drawable.bone_weights:
        return rest
    bones: list[dict[str, Any]] = []
    weights_per_bone: dict[str, np.ndarray] = {}
    for form in bone_forms:
        bone_id = form.get("bone_id")
        if bone_id is None:
            continue
        weights = _bone_weight_array(drawable, bone_id, rest.dtype)
        if weights is None:
            continue
        bones.append({
            "bone_id": bone_id,
            "anchor": form.get("anchor", (0.0, 0.0)),
            "angle": float(form.get("angle", 0.0)),
        })
        weights_per_bone[bone_id] = weights
    if not bones:
        return rest
    return apply_skeleton_lbs(rest, bones, weights_per_bone)
