"""The Viewer tab: the dimension figures its overlay draws, and what it loads."""

from __future__ import annotations

from .common import _as_dict


# ---------------------------------------------------------------------------
#  annotations for the viewer's Dimensions overlay (M2, decision D1/D3)
# ---------------------------------------------------------------------------
def annotations_for(state, *, units: str = "m") -> dict:
    """Dimension figures for the viewer overlay. Default unit is metres."""
    import math
    from ..bend import chosen_fold

    s = _as_dict(state)
    ref = (s.get("reference_profiles") or [{}])[0] or {}
    chosen = chosen_fold(s)
    pack = chosen.get("packaging") or {}

    throat_a = ref.get("throat_area_m2")
    mouth_a = ref.get("mouth_area_m2")
    aspect = float(ref.get("aspect") or 1.6) or 1.6
    mouth_w = mouth_h = None
    if mouth_a:
        mouth_h = math.sqrt(mouth_a / aspect)          # h = sqrt(A/aspect)
        mouth_w = mouth_a / mouth_h                    # w = A/h  ->  w*h = A
    bbox = None
    if pack.get("bbox_w_m") is not None:
        bbox = [pack["bbox_w_m"], pack["bbox_h_m"], pack["bbox_d_m"]]

    bends = []
    for i, b in enumerate((chosen or {}).get("bends") or [], start=1):
        bends.append({
            "id": f"B{i}",
            "radius_m": b.get("radius_m"),
            "angle_deg": (b.get("angle_rad") or 0.0) * 180.0 / math.pi,
            "phase_skew_deg": b.get("phase_skew_deg"),
            "risk": b.get("risk"),
        })
    return {
        "units": units,
        "path_length_m": ref.get("length_m"),
        "throat_diameter_mm": (2.0 * math.sqrt(throat_a / math.pi) * 1e3)
                              if throat_a else None,
        "mouth_area_cm2": (mouth_a * 1e4) if mouth_a else None,
        "mouth_width_mm": (mouth_w * 1e3) if mouth_w else None,
        "mouth_height_mm": (mouth_h * 1e3) if mouth_h else None,
        "bbox_m": bbox,
        "aspect": aspect,
        "compression_ratio": ref.get("compression_ratio"),
        "bends": bends,
    }


def viewer_view(state, project_name: str, design_words: str) -> dict:
    """What the Viewer tab loads: its title, its page, the run's scene, its colours.

    The scene is per run: the page reloads it when the run changes, so the
    geometry on screen always belongs to the numbers beside it (HORN-65).

    ``colours`` is the legend mockup 11 asks for, built from the run's skeleton
    block: the six parts and the two frames, each with the span it covers, and
    the two toggles.  A run written before the skeleton block existed has none,
    and the page keeps its old panel.
    """
    block = (_as_dict(state).get("portable") or {}).get("skeleton") or {}
    return {
        "title": f"{project_name}, {design_words}",
        "html": "viewer/viewer.html",
        "scene": "viewer/scene.glb",
        "colours": skeleton_colours(block),
        "features": {"dimensions": True, "units": "m", "mm_toggle": True,
                     "compare": False, "reference_glb": None},
    }


def skeleton_colours(block: dict) -> dict | None:
    """The colour legend for the skeleton horn, or ``None`` without the block.

    Every row is the model's: the span comes from the section's own stations, the
    joint line from ``joints_mm`` and the mouth from the block's mouth.  The page
    prints the words and the swatch class; it computes no span and no colour.
    """
    from ...manufacturing import skeleton as _skeleton

    side = (block or {}).get("side") or {}
    sections = side.get("sections") or []
    if not sections:
        return None
    rows = []
    for section in sections:
        index = int(section.get("index") or 0)
        key = "throat" if index == 0 else f"sec-{index}"
        label = "Printed throat" if index == 0 else f"Section {index}"
        start = _metres(section.get("from_mm") or 0.0)
        end = _metres(section.get("to_mm") or 0.0)
        material = f", {_skeleton.PRINT_MATERIAL}" if index == 0 else ""
        rows.append({"key": key, "swatch": key, "label": label,
                     "detail": f"{start} to {end} m{material}"})
    joints = [float(joint) for joint in side.get("joints_mm") or []]
    mouth_mm = side.get("mouth_mm")
    if joints:
        spans = ", ".join(_metres(joint) for joint in joints)
        if mouth_mm:
            spans += f" and {_metres(mouth_mm)} m"
        rows.append({"key": "straps", "swatch": "straps", "label": "Joint straps",
                     "detail": "at " + spans})
    mouth = side.get("mouth") or {}
    if mouth.get("width_mm") and mouth.get("height_mm"):
        rows.append({"key": "mouth", "swatch": "mouth", "label": "Mouth",
                     "detail": f"{_metres(mouth['width_mm'])} x "
                               f"{_metres(mouth['height_mm'])} m"})
    return {
        "title": "Colours",
        "note": "each part keeps its colour in every view",
        "rows": rows,
        "toggles": [{"key": "colours", "label": "Show section colours", "on": True},
                    {"key": "straps", "label": "Show straps", "on": True}],
    }


def _metres(value) -> str:
    """A millimetre figure as metres to two places, the way the mockup reads it."""
    return f"{float(value) / 1e3:.2f}"
