"""The playing pose: which way the horn faces when it stands on the floor.

The fold's own coordinates are the drawing's: the path starts at the throat
heading ``+z`` and turns in its own plane (the x-z plane for the J and U presets).
What the ground image, the field map and the polars need is the *playing* pose:

    mouth axis horizontal, fold plane vertical, the horn resting on its lowest
    point, and the floor parallel to the mouth axis under that point.

Only the U fold is drawn that way.  The J fold's mouth fires along ``-x``, so its
drawing puts the floor in front of the mouth; the straight fold's section height
is ``x``, so ``cross(axis, width)`` points down into the floor (Phase 3 review,
blocking 1).  Deriving the pose here, once, from the fold means the mesh, the
solver, the field map and the viewer all see the same orientation instead of each
assuming the U.

Decision D10 (playing orientation) is open.  The default below is the working
assumption, recorded in the spec and in ADR-0018; the brief may name the fold's
own up axis (``placement.up_axis``), which is the override.

The world stays x-up after the pose, because the side view, the plots and the
volume images all read ``x`` as up.
"""

from __future__ import annotations

import copy

import numpy as np

from .geometry import Centreline

UP_AXIS_NAMES = ("x", "y", "z")
GROUND_AXIS = 0                       # x is up in the playing pose


def fold_up_axis(value) -> int | None:
    """The fold's own up axis from a validated brief value, or ``None`` to derive it.

    ``None`` and the empty string mean "derive it from the fold", which is the
    default.  Anything else must be one of ``UP_AXIS_NAMES``: a validated brief
    field must never reach the geometry unchecked.
    """
    if value in (None, ""):
        return None
    text = str(value).strip().lower()
    if text not in UP_AXIS_NAMES:
        raise ValueError(f"placement.up_axis must be one of "
                         f"{' / '.join(UP_AXIS_NAMES)}, got {value!r}")
    return UP_AXIS_NAMES.index(text)


def _unit(vector) -> np.ndarray:
    v = np.asarray(vector, dtype=float)
    norm = float(np.linalg.norm(v))
    if norm < 1e-12:
        raise ValueError("a zero vector has no direction")
    return v / norm


def fold_plane_normal(candidate) -> np.ndarray:
    """The normal of the plane the centreline lies in (a straight run: its width).

    A fold drawn in 3-D still has one plane per point; the plane named here is
    the one through the throat, the mouth and the point furthest off that line,
    which is what "the fold plane" means for a J or a U.  A straight run has no
    plane of its own, so the section's width direction stands in for it: that is
    the direction the drawn horn is widest along, and turning it horizontal is
    what makes the plane vertical.
    """
    points = np.asarray(candidate.centreline.points, dtype=float)
    axis = _unit(candidate.centreline.tangents[-1])
    offsets = points - points[0]
    across = offsets - np.outer(offsets @ axis, axis)
    reach = np.linalg.norm(across, axis=1)
    if float(reach.max()) < 1e-6:                 # a straight run
        return _unit(candidate.centreline.binormals[-1])
    far = points[int(np.argmax(reach))]
    return _unit(np.cross(far - points[0], axis))


def _rotation(axis: np.ndarray, up: np.ndarray) -> np.ndarray:
    """The rotation that takes the fold's (up, mouth axis) onto (x, -z).

    The mouth fires along ``-z`` afterwards, the way every drawing and record in
    this repository has it, so a reader recognises the pose.
    """
    horizontal = axis - float(np.dot(axis, up)) * up
    if float(np.linalg.norm(horizontal)) < 1e-9:
        raise ValueError("the mouth axis has no horizontal part in the fold's own "
                         "frame: no rotation can make the fold plane vertical")
    horizontal = _unit(horizontal)
    third = np.cross(up, horizontal)
    source = np.array([up, horizontal, third])
    target = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]])
    return target.T @ source


def _mouth_height(candidate, axis: np.ndarray, up: np.ndarray) -> float:
    """How far the mouth centre stands above the throat under this ``up``."""
    rotation = _rotation(axis, up)
    points = np.asarray(candidate.centreline.points, dtype=float)
    return float((rotation @ (points[-1] - points[0]))[0])


def _fold_up(candidate, axis: np.ndarray, up_axis=None) -> np.ndarray:
    """The fold's own "up": perpendicular to the mouth axis, in the fold plane."""
    named = fold_up_axis(up_axis)
    if named is not None:
        candidate_up = np.eye(3)[named]
        evened = candidate_up - float(np.dot(candidate_up, axis)) * axis
        if float(np.linalg.norm(evened)) < 1e-9:
            raise ValueError(f"placement.up_axis {UP_AXIS_NAMES[named]!r} lies along "
                             "the mouth axis, so it cannot be the vertical one")
        return _unit(evened)
    up = _unit(np.cross(fold_plane_normal(candidate), axis))
    if abs(float(up[0])) > 1e-9:
        # both signs put the fold plane vertical; keep the one already standing
        # the right way up, so a U fold keeps its own coordinates
        return up if up[0] > 0.0 else -up
    # a J fold: its own up is horizontal in the drawing, so pick the sign that
    # ends with the mouth above the throat (a horn whose mouth is on the floor
    # is the same mirror image the review found)
    return up if _mouth_height(candidate, axis, up) >= _mouth_height(candidate, axis, -up) \
        else -up


def fold_up(candidate, up_axis=None) -> np.ndarray:
    """The fold's own vertical direction, in the candidate's own coordinates.

    Public because a reader that has to say "the plane is vertical" needs the
    direction, not only the rotation: after the pose this is +x (or -x for a
    mirror placement), and for a straight fold it is the section's height axis.
    """
    axis = _unit(candidate.centreline.tangents[-1])
    return _fold_up(candidate, axis, up_axis)


def playing_rotation(candidate, up_axis=None) -> np.ndarray:
    """The 3x3 rotation that takes the fold into its playing pose."""
    axis = _unit(candidate.centreline.tangents[-1])
    return _rotation(axis, _fold_up(candidate, axis, up_axis))


def playing_candidate(candidate, up_axis=None):
    """The fold rotated into its playing pose; sections and metadata unchanged.

    Posing is idempotent: an already posed fold comes back untouched, so every
    reader may pose what it was handed without knowing who posed it first.
    """
    rotation = playing_rotation(candidate, up_axis)
    points = np.asarray(candidate.centreline.points, dtype=float) @ rotation.T
    posed = copy.copy(candidate)
    posed.centreline = Centreline(points)
    return posed


def up_axis_for(params) -> int | None:
    """``placement.up_axis`` from the brief the definition carries, validated.

    One reader for the whole 3-D stage: the solver poses the mesh and the field
    map poses its points, and both have to agree, so both read the brief here
    rather than each inventing a default.
    """
    raw = getattr(params, "raw", None) or {}
    brief = raw.get("brief") if isinstance(raw, dict) else None
    if not isinstance(brief, dict):
        return None
    for block in (brief.get("values"), brief.get("limits"), brief):
        if not isinstance(block, dict):
            continue
        for key in ("placement.up_axis", "up_axis"):
            if key in block:
                return fold_up_axis(block[key])
    return None


def pose_record(candidate, up_axis=None) -> dict:
    """What the pose was, in words and numbers, for a run record or a report."""
    rotation = playing_rotation(candidate, up_axis)
    axis = _unit(candidate.centreline.tangents[-1]) @ rotation.T
    named = fold_up_axis(up_axis)
    return {
        "up_axis": UP_AXIS_NAMES[GROUND_AXIS],
        "mouth_axis": [round(float(v), 6) for v in axis],
        "mouth_axis_horizontal": abs(float(axis[GROUND_AXIS])) < 1e-6,
        "source": (f"brief placement.up_axis {UP_AXIS_NAMES[named]}"
                   if named is not None else "derived from the fold (D10 assumption)"),
    }
