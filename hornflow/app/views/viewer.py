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
        "skeleton": viewer_skeleton(block),
        "features": {"dimensions": True, "units": "m", "mm_toggle": True,
                     "compare": False, "reference_glb": None},
    }


def viewer_skeleton(block: dict) -> dict | None:
    """The Viewer's own block: one row per section, its frames and its seams.

    Mockup 06b asks the Viewer to select a section and show that section's span, its
    openings, its walls, its frame, its mass, its lowest tile mode and its sag.  Every
    number is the skeleton block's; the selection starts on the last section, which is
    the mouth a reader looks at first (HORN-221).
    """
    side = (block or {}).get("side") or {}
    sections = side.get("sections") or []
    if not sections:
        return None
    rows = {int(row.get("index") or 0): row for row in block.get("section_rows") or []}
    joints = block.get("joints_m") or []
    # A section ends at its joint: a 40 mm lap under one strap, and the mouth's
    # strap that only holds the corners (HORN-245).
    joint_rows = (block.get("joint_b") or {}).get("rows") or []
    by_joint = {row.get("label"): row for row in joint_rows}
    # A section's own tiles, its lowest tile mode and its worst sag, read from the
    # parts the block already lists: the viewer asks the same parts Build does, so a
    # run written before a field existed still shows the section (HORN-221).
    sag_by_section, tiles_by_section, modes_by_section = {}, {}, {}
    for part in block.get("parts") or []:
        index = part.get("section")
        if part.get("kind") == "tile":
            tiles_by_section[index] = tiles_by_section.get(index, 0) + 1
            if part.get("first_mode_hz") is not None:
                modes_by_section.setdefault(index, []).append(float(part["first_mode_hz"]))
        if part.get("sag_mm") is None:
            continue
        sag_by_section[index] = max(sag_by_section.get(index, 0.0), float(part["sag_mm"]))
    mouth_m = float(block.get("mouth_m") or 0.0)
    lap_mm = (block.get("joint_b") or {}).get("lap_mm")
    out = []
    for section in sections:
        index = int(section.get("index") or 0)
        points = section.get("outline") or []
        if not points:
            continue
        first, last = points[0], points[len(points) // 2 - 1] if len(points) > 1 else points[0]
        row = rows.get(index) or {}
        out.append({
            "id": f"S{index}" if index else "throat",
            "label": "Printed throat" if index == 0 else f"Section {index}",
            "x0_m": round(float(section["from_mm"]) / 1e3, 3),
            "x1_m": round(float(section["to_mm"]) / 1e3, 3),
            "opening_in_mm": [round(2.0 * float(first[2]), 0),
                              round(2.0 * float(first[1]), 0)],
            "opening_out_mm": [round(2.0 * float(last[2]), 0),
                               round(2.0 * float(last[1]), 0)],
            "walls": ("printed PETG" if index == 0
                      else f"9 mm birch plywood, {tiles_by_section.get(index, 0)} tiles"),
            "joint": _section_joint(index, joints, mouth_m, lap_mm, by_joint),
            "mass_kg": row.get("mass_kg"),
            "lowest_mode_hz": (row.get("lowest_mode_hz") if row.get("lowest_mode_hz") is not None
                               else (round(min(modes_by_section[index]), 0)
                                     if index in modes_by_section else None)),
            "sag_mm": None if index not in sag_by_section
                      else round(sag_by_section[index], 1),
        })
    mouth = side.get("mouth") or {}
    mass = block.get("mass_kg") or {}
    counts = block.get("counts") or {}
    length_mm = float(side.get("length_mm") or 0.0)
    mouth_mm = [float(mouth.get("width_mm") or 0.0), float(mouth.get("height_mm") or 0.0)]
    return {
        "sections": out,
        "joints_m": [round(float(joint), 3) for joint in joints],
        "mouth_m": round(mouth_m, 3),
        "lap_mm": (block.get("joint_b") or {}).get("lap_mm"),
        "selected": out[-1]["id"] if out else None,
        # One set of numbers, the same block Build reads: the horn is this long, its
        # mouth is this size and it is these tiles (HORN-221).
        "summary": {
            "mass_kg": mass.get("total"),
            "length_m": round(length_mm / 1e3, 2),
            "mouth_m": [round(mouth_mm[0] / 1e3, 2), round(mouth_mm[1] / 1e3, 2)],
            "tiles": counts.get("tiles"),
            "straps": counts.get("straps"),
            "cauls": counts.get("cauls"),
            "outside_mm": [round(length_mm, 0), round(mouth_mm[0], 0), round(mouth_mm[1], 0)],
        },
    }


def _section_joint(index: int, joints: list, mouth_m: float, lap_mm: float,
                   by_joint: dict) -> dict | None:
    """The joint a section ends at: its label, its station, the lap and the strap.

    The throat ends at J1, S1 at J2 and so on, and the last section ends at the
    mouth, where one strap only holds the corners and there is no lap (HORN-245).
    """
    if index < len(joints):
        label, x_m = f"J{index + 1}", float(joints[index])
    elif by_joint.get("Mouth"):
        label, x_m = "Mouth", float(mouth_m)
    else:
        return None
    row = by_joint.get(label) or {}
    # The two sections the joint lies between, in the words the page prints: the
    # button says "Open joint J5 (S4 to S5)", not only the joint's own label
    # (HORN-248).
    from_label = "printed" if index == 0 else f"S{index}"
    to_label = f"S{index + 1}" if index < len(joints) else "mouth"
    return {"label": label, "x_m": round(x_m, 3), "pair": f"{from_label} to {to_label}",
            "lap_mm": lap_mm if row.get("seal") else None,
            "strap": row.get("straps", 1), "seal": bool(row.get("seal", True))}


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
