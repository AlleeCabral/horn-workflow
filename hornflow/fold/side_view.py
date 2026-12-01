"""The path as a 2-D side view, for the bend editor (plan task 0.5).

The viewer draws this; the numbers come from the fold's own centreline and
sections, so the picture and the checks cannot disagree about the duct.  The view
plane is the one the path actually turns in: x-z when it swings in x, y-z when it
swings in y.  The in-plane half width of the duct is the section's height, which
is the dimension the bend sees.
"""

from __future__ import annotations

import numpy as np


def side_view(candidate) -> dict:
    """The outline, centreline, outside box, handle and labels, in metres."""
    points = np.asarray(candidate.centreline.points, dtype=float)
    if len(points) < 2:
        return {}
    spans = points.max(axis=0) - points.min(axis=0)
    axis = 0 if spans[0] >= spans[1] else 1
    centre = points[:, [axis, 2]]
    tangents = np.asarray(candidate.centreline.tangents, dtype=float)[:, [axis, 2]]
    lengths = np.linalg.norm(tangents, axis=1)
    tangents = tangents / np.where(lengths > 0.0, lengths, 1.0)[:, None]
    step = max(1, len(points) // 60)
    heights = [float(sec.height) for sec in candidate.sections]

    def half(i: int) -> float:
        return 0.5 * heights[min(max(i, 0), len(heights) - 1)]

    left, right = [], []
    for i in range(0, len(points), step):
        normal = np.array([-tangents[i][1], tangents[i][0]])
        left.append(centre[i] + normal * half(i))
        right.append(centre[i] - normal * half(i))
    if (len(points) - 1) % step:
        normal = np.array([-tangents[-1][1], tangents[-1][0]])
        left.append(centre[-1] + normal * half(len(points) - 1))
        right.append(centre[-1] - normal * half(len(points) - 1))
    outline = left + list(reversed(right))
    all_points = np.asarray(outline + [centre[0], centre[-1]])
    low, high = all_points.min(axis=0), all_points.max(axis=0)
    handle = None
    if candidate.bends:
        bend = candidate.bends[0]
        mid = min(max(int((bend.i0 + bend.i1) // 2), 0), len(points) - 1)
        handle = [round(float(v), 6) for v in centre[mid]]

    def pairs(array):
        return [[round(float(p[0]), 6), round(float(p[1]), 6)] for p in array]

    return {"plane": "xz" if axis == 0 else "yz",
            "centreline": pairs(centre[::step]) + [pairs(centre[-1:])[0]],
            "outline": pairs(outline),
            "box_m": [round(float(high[0] - low[0]), 6),
                      round(float(high[1] - low[1]), 6)],
            "box_origin": [round(float(low[0]), 6), round(float(low[1]), 6)],
            "handle": handle,
            "labels": [{"text": "driver", "at": pairs(centre[:1])[0]},
                       {"text": "mouth", "at": pairs(centre[-1:])[0]}],
            "units": "m"}
