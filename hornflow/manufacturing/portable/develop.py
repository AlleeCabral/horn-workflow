"""Unroll one wall strip into a flat pattern (D14).

The wall is straight across its width, so the development is exact: the profile
curve flattens to its arc length, and each generator stays perpendicular to it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .build_section import Strip


@dataclass
class FlatPattern:
    """A developed wall: a closed outline in mm, its area and its tightest bend."""

    outline_mm: list
    area_m2: float
    r_min_m: float


def _min_radius(edge: np.ndarray) -> float:
    """The smallest radius of curvature of one developed edge, or ``inf``."""
    if len(edge) < 3:
        return math.inf
    x, y = edge[:, 0], edge[:, 1]
    dx, dy = np.gradient(x), np.gradient(y)
    ddx, ddy = np.gradient(dx), np.gradient(dy)
    denom = (dx * dx + dy * dy) ** 1.5
    curvature = np.divide(np.abs(dx * ddy - dy * ddx), denom,
                          out=np.zeros_like(denom), where=denom > 1e-18)
    inner = curvature[1:-1]
    if inner.size == 0 or float(np.max(inner)) <= 0.0:
        return math.inf
    return float(1.0 / float(np.max(inner)))


def develop(strip: Strip) -> FlatPattern:
    """Unroll ``strip`` along its profile arc length; coordinates in mm."""
    z = np.asarray(strip.z_m, dtype=float)
    profile = np.asarray(strip.profile_m, dtype=float)
    slope = np.gradient(profile, z) if len(z) > 1 else np.zeros_like(profile)
    metric = np.sqrt(1.0 + slope ** 2)
    s = np.concatenate([[0.0],
                        np.cumsum(0.5 * (metric[1:] + metric[:-1]) * np.diff(z))])
    across0 = np.asarray(strip.across0_m, dtype=float)
    across1 = np.asarray(strip.across1_m, dtype=float)
    width = across1 - across0
    area = float(np.sum(0.5 * (width[1:] + width[:-1]) * np.diff(s)))
    edge0 = np.column_stack([s, across0])
    edge1 = np.column_stack([s, across1])
    outline = np.vstack([edge1, edge0[::-1]]) * 1e3
    return FlatPattern(outline_mm=[(float(x), float(y)) for x, y in outline],
                       area_m2=area,
                       r_min_m=min(_min_radius(edge0), _min_radius(edge1)))
