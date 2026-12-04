"""The path as a 2-D side view, for the bend editor (plan task 0.5).

The viewer draws this; the numbers come from the fold's own centreline and
sections, so the picture and the checks cannot disagree about the duct.  The view
plane is the one the path actually turns in: x-z when it swings in x, y-z when it
swings in y.  The in-plane half width of the duct is the section's height, which
is the dimension the bend sees.

The picture is the duct the fold actually makes (HORN-188): the channel arrives as
one cell per station pair, so the page fills the union of them instead of tracing
a single offset polygon.  A single polygon folds back on itself wherever the
in-plane half height passes the bend radius, and draws a hook the body does not
have; the cells show what the body does, a pinch, and ``pinch`` says how much.
"""

from __future__ import annotations

import math

import numpy as np

# How far the driver sits behind the throat, and how much larger than the throat
# its face is drawn: a picture of a driver, not a dimension of one.
DRIVER_DEPTH_M = 0.12
DRIVER_FACE = 1.10


def _pairs(array) -> list:
    return [[round(float(p[0]), 6), round(float(p[1]), 6)] for p in array]


def _cumulative(centre: np.ndarray) -> np.ndarray:
    steps = (np.linalg.norm(np.diff(centre, axis=0), axis=1)
             if len(centre) > 1 else [])
    return np.concatenate([[0.0], np.cumsum(steps)])


def _slice_by_s(centre, s, first: float, last: float) -> list:
    """The stretch of centreline between two distances along it."""
    hits = [i for i, value in enumerate(s) if first - 1e-9 <= value <= last + 1e-9]
    if len(hits) < 2:
        nearest = sorted(range(len(s)), key=lambda i: min(abs(s[i] - first),
                                                          abs(s[i] - last)))[:2]
        hits = sorted(nearest)
    return _pairs(centre[hits])


def _drawing(centre, tangents, heights, bends_in, packaging, mouth_size) -> dict:
    """Everything the Viewer draws, from points already in the bend plane.

    ``centre`` and ``tangents`` are (n, 2), ``heights`` is the in-plane duct height
    at each station, and ``bends_in`` carries each bend's distance along the path
    (``s0``, ``s1``), its radius and its angle.  Nothing here reads the state: the
    same function draws a fresh fold and one stored before the drawing existed.
    """
    centre = np.asarray(centre, dtype=float)
    tangents = np.asarray(tangents, dtype=float)
    if len(centre) < 2 or len(tangents) < 2:
        return {}
    half = [0.5 * float(value) for value in heights]

    left, right = [], []
    for index in range(len(centre)):
        normal = np.array([-tangents[index][1], tangents[index][0]])
        left.append(centre[index] + normal * half[index])
        right.append(centre[index] - normal * half[index])

    # The driver sits behind the throat, drawn at the throat's own in-plane height.
    normal0 = np.array([-tangents[0][1], tangents[0][0]])
    face = DRIVER_FACE * half[0]
    behind = centre[0] - tangents[0] * DRIVER_DEPTH_M
    driver = {"box": _pairs([centre[0] + normal0 * face, behind + normal0 * face,
                             behind - normal0 * face, centre[0] - normal0 * face]),
              "label": "driver"}

    outline = left + list(reversed(right))
    all_points = np.asarray(outline + [centre[0], centre[-1]]
                            + [np.asarray(point) for point in driver["box"]])
    low, high = all_points.min(axis=0), all_points.max(axis=0)
    s = _cumulative(centre)

    # The channel: one cell per station pair.  Filled in one colour the page draws
    # their union, which has no hook; where the half height passes the bend radius
    # the cells overlap and the duct pinches, which is what the body does.
    cells = [_pairs([left[i], left[i + 1], right[i + 1], right[i]])
             for i in range(len(centre) - 1)]

    # The bends: the arc the body turns through, the handle's point and the label's
    # own numbers, so the page formats nothing but what it is given.  The station
    # range is what the bend really covers; the distances are the fallback for a
    # run that stored only those.
    bends = []
    for row in bends_in:
        first, last = row.get("s0"), row.get("s1")
        start_i = row.get("i0")
        end_i = row.get("i1")
        if start_i is not None and end_i is not None:
            start_i = min(max(int(start_i), 0), len(centre) - 1)
            end_i = min(max(int(end_i), start_i), len(centre) - 1)
            span = centre[start_i:end_i + 1]
            window = heights[start_i:end_i + 1]
        else:
            if first is None or last is None or float(last) <= float(first):
                continue
            span = np.asarray(_slice_by_s(centre, s, float(first), float(last)))
            window = [heights[i] for i, value in enumerate(s)
                      if float(first) - 1e-9 <= value <= float(last) + 1e-9]
        if len(span) < 2:
            continue
        arc = _pairs(span)
        window = window or heights
        margin = float(row["radius_m"]) - 0.5 * max(window)
        bends.append({"index": int(row["index"]),
                      "angle_deg": round(float(row["angle_deg"]), 1),
                      "radius_m": round(float(row["radius_m"]), 3),
                      "arc": arc,
                      "handle": arc[len(arc) // 2],
                      "label": ("Bend %d · %.0f deg · R %.2f m"
                                % (int(row["index"]), float(row["angle_deg"]),
                                   float(row["radius_m"]))),
                      # radius minus the widest in-plane half height inside the
                      # bend: negative means the walls cross and the duct pinches
                      "inner_margin_m": round(margin, 6)})

    pinch = None
    for row in bends:
        if row["inner_margin_m"] < 0.0 and (pinch is None or
                                            row["inner_margin_m"] < pinch["margin_m"]):
            pinch = {"bend": row["index"], "margin_m": row["inner_margin_m"],
                     "mm": round(-row["inner_margin_m"] * 1e3, 0)}

    # The outside size and the box the drawing measures, labelled apart: they are
    # not the same number (the wall thickness and the out-of-plane width are in one
    # and not the other), and the tab says which is which.
    packing = packaging or {}
    outside = [float(packing.get(key, 0.0))
               for key in ("bbox_w_m", "bbox_h_m", "bbox_d_m")]
    drawing_w, drawing_h = float(high[0] - low[0]), float(high[1] - low[1])
    size = {"drawing": [round(drawing_w, 3), round(drawing_h, 3)],
            "outside": [round(value, 3) for value in outside],
            "drawing_text": "%.2f x %.2f m in the drawing" % (drawing_w, drawing_h),
            "outside_text": ("%.2f x %.2f x %.2f m overall" % tuple(outside)
                             if all(outside) else ""),
            # One line, both numbers, each labelled: the outside size the checks
            # judge and the smaller box this drawing measures (HORN-188).
            "caption": (("%.2f x %.2f x %.2f m overall, %.2f x %.2f m in the drawing"
                         % (tuple(outside) + (drawing_w, drawing_h)))
                        if all(outside) else
                        "%.2f x %.2f m in the drawing" % (drawing_w, drawing_h))}

    # The mouth carries its own size, from the last section the fold built.
    mouth = {"at": _pairs(centre[-1:] + tangents[-1:] * 0.04)[0],
             "label": "mouth",
             "size_text": ("%.2f x %.2f m" % tuple(mouth_size)
                           if mouth_size else "")}

    hint = ("Scroll on the orange handle to change the bend radius. The sliders "
            "move the bend and its angle. Path length stays %.0f mm."
            % float(s[-1] * 1e3))

    return {"centreline": _pairs(centre),
            "outline": _pairs(outline),
            "channel": cells,
            "outer": _pairs(left),
            "bends": bends,
            "pinch": pinch,
            "size": size,
            "driver": driver,
            "mouth": mouth,
            "hint": hint,
            "box_m": [round(drawing_w, 6), round(drawing_h, 6)],
            "box_origin": [round(float(low[0]), 6), round(float(low[1]), 6)],
            "units": "m"}

def side_view(candidate) -> dict:
    """The side view of one fold, from its own centreline and sections."""
    points = np.asarray(candidate.centreline.points, dtype=float)
    if len(points) < 2:
        return {}
    spans = points.max(axis=0) - points.min(axis=0)
    axis = 0 if spans[0] >= spans[1] else 1
    centre = points[:, [axis, 2]]
    tangents = np.asarray(candidate.centreline.tangents, dtype=float)[:, [axis, 2]]
    lengths = np.linalg.norm(tangents, axis=1)
    tangents = tangents / np.where(lengths > 0.0, lengths, 1.0)[:, None]
    heights = [float(sec.height) for sec in candidate.sections] or [0.0]
    # One sample in 60 keeps the picture small; a sampled station carries its own
    # height, so the cells are the body's own sections.
    step = max(1, len(points) // 60)
    keep = list(range(0, len(points), step))
    if keep[-1] != len(points) - 1:
        keep.append(len(points) - 1)
    sampled_heights = [heights[min(index, len(heights) - 1)] for index in keep]
    bends = [{"index": number,
              "i0": int(bend.i0),
              "i1": int(bend.i1),
              "s0": float(bend.s0),
              "s1": float(bend.s1),
              "radius_m": float(bend.radius_m),
              "angle_deg": math.degrees(float(bend.angle_rad))}
             for number, bend in enumerate(candidate.bends, start=1)]
    section = candidate.sections[-1] if candidate.sections else None
    mouth_size = ((float(section.width), float(section.height))
                  if section is not None else None)
    drawing = _drawing(centre[keep], tangents[keep], sampled_heights, bends,
                       getattr(candidate, "packaging", None) or {}, mouth_size)
    if not drawing:
        return {}
    drawing["plane"] = "xz" if axis == 0 else "yz"
    return drawing


def with_drawing(stored: dict, bends=None, packaging=None, mouth_size=None) -> dict:
    """A stored side view, completed with what the new drawing needs (HORN-188).

    A run made before the drawing existed stored the outline, the centreline, the
    box and the handle.  The two walls the outline was built from give the cells
    and the heights, and each bend's own ``s0``/``s1`` slices its arc out of the
    stored centreline, so an older run draws the same picture without a new run.
    """
    stored = dict(stored or {})
    if not stored or "outline" not in stored or "centreline" not in stored:
        return stored
    if "channel" in stored:
        return stored
    centre = np.asarray(stored["centreline"], dtype=float)
    outline = np.asarray(stored["outline"], dtype=float)
    count = len(outline) // 2
    if count < 2 or len(centre) < count:
        return stored
    left, right = outline[:count], outline[count:][::-1]
    heights = [float(np.linalg.norm(a - b)) for a, b in zip(left, right)]
    # The normal from a finite difference is the one the outline was built with.
    tangents = []
    for index in range(count):
        step = centre[min(index + 1, len(centre) - 1)] - centre[index]
        norm = float(np.linalg.norm(step))
        tangents.append(step / norm if norm > 0.0 else np.array([0.0, 1.0]))
    rows = [{"index": number,
             "i0": bend.get("i0"),
             "i1": bend.get("i1"),
             "s0": float(bend.get("s0") or 0.0),
             "s1": float(bend.get("s1") or 0.0),
             "radius_m": float(bend.get("radius_m") or 0.0),
             "angle_deg": math.degrees(float(bend.get("angle_rad") or 0.0))}
            for number, bend in enumerate(bends or [], start=1)]
    drawing = _drawing(centre[:count], np.asarray(tangents), heights, rows,
                       packaging or {}, mouth_size)
    stored.update({key: value for key, value in drawing.items()
                   if value is not None})
    return stored
