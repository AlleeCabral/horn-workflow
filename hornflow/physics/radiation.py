"""The radiation seam: what the driver sees at the throat, and what reaches a point.

Webster (the 1-D horn plus a piston in a baffle) is the default and the only
model Stage 1 needs.  A 3-D solver supplies the same two answers, so the driver
network, the rear chamber and the excursion convention stay one implementation
instead of growing a second one beside the BEM (audit B9).

A model answers, for a frequency vector ``f``:

    throat_impedance(f)                 complex [Pa*s/m^3], what the horn loads
    pressure_per_volume_velocity(f, points)
                                        complex [Pa / (m^3/s)] per observation point

``points`` is an ``(n, 3)`` array of positions in metres, or ``None`` for the
on-axis observation point the run already uses.
"""

from __future__ import annotations

import math
from typing import Protocol, runtime_checkable

import numpy as np

from .. import theory


@runtime_checkable
class RadiationModel(Protocol):
    """The two numbers a driver model needs from whatever solves the sound."""

    name: str

    def throat_impedance(self, f) -> np.ndarray:
        ...

    def pressure_per_volume_velocity(self, f, points=None) -> np.ndarray:
        ...


class WebsterRadiation:
    """Stage 1's model: the finite horn's throat impedance and a baffled piston."""

    name = "webster"

    def __init__(self, design, *, c: float = 343.0, rho: float = 1.205,
                 termination: str = "piston_infinite_baffle", segments: int = 200,
                 observation_distance: float = 1.0, opening: float = 2.0,
                 mouth=None) -> None:
        self.design = design
        self.c = float(c)
        self.rho = float(rho)
        self.termination = str(termination)
        self.segments = int(segments)
        self.observation_distance = float(observation_distance)
        # the solid angle in units of pi: 2 half space (a floor), 4 free space,
        # 1 quarter space, 0.5 eighth space (a corner)
        self.opening = float(opening)
        self.mouth = (np.array([0.0, 0.0, float(design.length)]) if mouth is None
                      else np.asarray(mouth, dtype=float))

    def throat_impedance(self, f) -> np.ndarray:
        return theory.finite_throat_impedance(self.design, f, self.termination,
                                              self.segments)

    def pressure_per_volume_velocity(self, f, points=None) -> np.ndarray:
        f = np.asarray(f, dtype=float)
        k = theory.k_of(f, self.c)
        w = 2.0 * math.pi * f
        opening = self.opening
        if points is None:
            r = self.observation_distance
            return (1j * w * self.rho * np.exp(-1j * k * r)) / (opening * math.pi * r)
        pts = np.asarray(points, dtype=float).reshape(-1, 3)
        r = np.linalg.norm(pts - self.mouth, axis=1)
        r = np.maximum(r, 1e-9)
        return ((1j * w[:, None] * self.rho * np.exp(-1j * k[:, None] * r[None, :]))
                / (opening * math.pi * r[None, :]))


def as_throat_impedance(value, f) -> np.ndarray:
    """A callable or an array -> the complex throat impedance at ``f``."""
    array = value(f) if callable(value) else value
    return np.broadcast_to(np.asarray(array, dtype=complex), np.shape(f)).copy()


def as_transfer(value, f) -> np.ndarray:
    """A callable or an array -> pressure per unit mouth volume velocity."""
    array = value(f) if callable(value) else value
    return np.broadcast_to(np.asarray(array, dtype=complex), np.shape(f)).copy()
