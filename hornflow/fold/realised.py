"""The area law, measured from the walls a fold actually generates.

A fold writes the target area into its sections, so comparing those sections with
the law restates the number that produced them and always passes: a bend whose
walls were squeezed to 60 percent reported an rms of 0.0 (audit P2, plan Review
Focus item 1).  This module measures the cross-section from the wall polygons
instead, so the comparison has something to disagree with.

Nothing here computes physics: it reads the corner points a generator already
built and returns their area, station by station.
"""

from __future__ import annotations

import numpy as np


# A worst station more than this far from the law is a geometry failure: the law
# is what the 1-D model assumes, so a fold that does not keep it is not the horn
# that was designed (HORN-92).
AREA_LAW_TOLERANCE = 0.05


def area_law_check(master, s, realised) -> dict:
    """The area law against what the walls measure, and any GEOMETRY failure.

    The comparison, its wording and its failure record live here so ``evaluate``
    only assembles the candidate (plan task 0.6).
    """
    report = master.area_law.error_vs(s, realised)
    max_rel = max(report.max_expansion, report.max_contraction)
    failure = None
    warning = None
    if max_rel > AREA_LAW_TOLERANCE:
        target = master.area_law.evaluate(s)
        worst = int(np.argmax(np.abs((realised - target) / target)))
        failure = {"category": "GEOMETRY",
                   "worst_rel": float(max_rel),
                   "station_m": float(s[worst]),
                   "realised_area_m2": float(realised[worst]),
                   "law_area_m2": float(target[worst])}
        warning = (f"area_law_rms {report.rms:.3f}: at "
                   f"s={s[worst]:.3f} m the realised area "
                   f"{realised[worst]:.4f} m2 is "
                   f"{max_rel * 100.0:.1f} percent off the law "
                   f"{target[worst]:.4f} m2")
    return {"report": report, "max_rel": float(max_rel), "failure": failure,
            "warning": warning}


def polygon_area(points) -> float:
    """The area of one planar polygon, from its corners (Newell's method).

    Newell's normal is what makes this work for a quad that is not axis aligned:
    the fold's sections are rotated by the path's frames, so a naive
    `width * height` would be the number the fold started with, not the one its
    walls describe.
    """
    p = np.asarray(points, dtype=float)
    total = np.zeros(3)
    for i in range(len(p)):
        total += np.cross(p[i], p[(i + 1) % len(p)])
    return 0.5 * float(np.linalg.norm(total))


def realised_area(centreline, walls) -> np.ndarray:
    """The cross-section area at every station, measured from the walls.

    ``walls`` is the ``(n_stations, n_corners, 3)`` array of corner points a
    generator makes (`fold.packaging.duct_corners`).  A wall set that does not
    match the centreline, or a polygon with fewer than three corners, is refused
    rather than read as zero: a zero would look like a pinched duct and a
    straightened one the same.
    """
    array = np.asarray(walls, dtype=float)
    if array.ndim != 3 or array.shape[-1] != 3:
        raise ValueError("walls must be an (n, corners, 3) array of points")
    stations = len(centreline.points)
    if len(array) != stations:
        raise ValueError(f"{len(array)} wall sections for {stations} stations")
    if array.shape[1] < 3:
        raise ValueError("a wall polygon needs at least three corners")
    return np.array([polygon_area(section) for section in array], dtype=float)
