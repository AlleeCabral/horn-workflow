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
