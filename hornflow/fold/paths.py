"""Centreline path builders: the one geometry path, by another name.

These functions are what callers used before :mod:`hornflow.fold.path_spec`
existed.  The geometry now lives there, in ``PathSpec`` and its presets, and these
names delegate to it so there is never a second way to build a path (HORN-94).
"""

from __future__ import annotations

import numpy as np

from .path_spec import PathSpec


def straight_path(length: float, n: int = 60) -> np.ndarray:
    """A straight path ``length`` long, sampled into ``n`` stations."""
    return PathSpec.straight(length).to_centreline(length, stations=n).points


def jfold_path(length: float, R: float, leg1_frac: float = 0.5,
               n: int = 120) -> np.ndarray:
    """90-degree J-fold."""
    return PathSpec.j_fold(length, R, leg1_frac=leg1_frac).to_centreline(length).points


def ufold_path(length: float, R: float, leg1_frac: float = 0.5,
               n: int = 120) -> np.ndarray:
    """180-degree U-fold."""
    return PathSpec.u_fold(length, R, leg1_frac=leg1_frac).to_centreline(length).points


def serpentine_path(length: float, R: float, n: int = 200) -> np.ndarray:
    """S-fold: two opposite 90 degree bends, the same path length as asked for."""
    return PathSpec.serpentine(length, R).to_centreline(length).points

