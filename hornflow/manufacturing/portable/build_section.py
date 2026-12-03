"""The buildable rectangle: the master's area and aspect, with sharp corners.

D14: from the split to the mouth the cross-section is a rectangle whose area is
the master's area law and whose aspect follows the same morph as
``mesh.section_outline``.  Every wall is then straight across its width, which is
what makes the development in :mod:`develop` exact.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

MORPH = 1.5                    # the exponent mesh.section_outline uses


def build_rect(master, z_m):
    """(width, height) [m] of the sharp rectangle at ``z_m`` [m].

    The area is the master's at that station (0.1 percent test) and the aspect is
    ``1 + (mouth_aspect - 1) * (z / length) ** 1.5``, the section_outline morph.
    """
    z = np.asarray(z_m, dtype=float)
    length = float(master.length)
    t = np.clip(z / length, 0.0, 1.0) if length > 0.0 else np.zeros_like(z)
    area = np.asarray(master.area_law.evaluate(z), dtype=float)
    aspect = 1.0 + (max(float(master.aspect), 1.0) - 1.0) * t ** MORPH
    width = np.sqrt(area * aspect)
    height = np.sqrt(area / aspect)
    if np.isscalar(z_m):
        return float(width), float(height)
    return width, height


@dataclass
class Strip:
    """One wall on the build rectangle: a profile curve and its two edges.

    ``profile_m`` is the signed distance of the wall's midline from the axis;
    ``across0_m`` and ``across1_m`` are the signed offsets of its two edges along
    the other axis (the generator of the developable surface).
    """

    side: str
    z_m: np.ndarray
    profile_m: np.ndarray
    across0_m: np.ndarray
    across1_m: np.ndarray

    def half(self, sign: int) -> "Strip":
        """One half of the wall cut on its mid-plane, seam at zero across."""
        edge = self.across1_m if sign > 0 else self.across0_m
        return Strip(self.side, self.z_m, self.profile_m,
                     np.zeros_like(edge), np.abs(edge))


SIDES = ("top", "bottom", "left", "right")


def wall_strip(master, z0_m: float, z1_m: float, side: str,
               n: int = 201) -> Strip:
    """The wall ``side`` between two stations, on the build rectangle."""
    if side not in SIDES:
        raise ValueError(f"wall side must be one of {SIDES}, got {side!r}")
    z = np.linspace(float(z0_m), float(z1_m), int(n))
    width, height = build_rect(master, z)
    if side in ("top", "bottom"):
        profile = height / 2.0 if side == "top" else -height / 2.0
        across0, across1 = -width / 2.0, width / 2.0
    else:
        profile = width / 2.0 if side == "right" else -width / 2.0
        across0, across1 = -height / 2.0, height / 2.0
    return Strip(side=side, z_m=z, profile_m=profile,
                 across0_m=across0, across1_m=across1)
