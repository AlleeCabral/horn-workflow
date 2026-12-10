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


def viewer_view(project_name: str, design_words: str) -> dict:
    """What the Viewer tab loads: its title, its page and the run's scene.

    The scene is per run: the page reloads it when the run changes, so the
    geometry on screen always belongs to the numbers beside it (HORN-65).
    """
    return {
        "title": f"{project_name}, {design_words}",
        "html": "viewer/viewer.html",
        "scene": "viewer/scene.glb",
        "features": {"dimensions": True, "units": "m", "mm_toggle": True,
                     "compare": False, "reference_glb": None},
    }
