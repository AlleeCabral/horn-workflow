"""One path description for every fold: straight legs and circular arcs.

The straight, J, U and serpentine folds are presets of this description, so there
is one geometry path: the pipeline, the brief and the bend editor all speak it
(HORN-94, plan Design call 1).

The centreline is sampled exactly as the generators sampled it before this module
existed: 40 stations per arc and one chord per leg, so a U fold has 42 stations.
A path with no arc at all is sampled into ``stations`` points along its length,
which is what the straight generator always did.  That is what keeps the JBL
baseline and the fold goldens unchanged.

Two rules the whole design hangs on:

* the arc length of the centreline is exactly ``total_length_m`` (ADR-0007): the
  last leg absorbs the difference between the requested length and the sampled
  polyline of everything before it;
* a bend that cannot fit in the requested length is refused, never shortened.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from ..domain.geometry import Centreline

ARC_STATIONS = 40          # stations per arc, the count the legacy builder used
STRAIGHT_STATIONS = 80     # points along a path with no arc


@dataclass(frozen=True)
class Leg:
    """A straight run of duct."""

    length_m: float

    def __post_init__(self) -> None:
        if not math.isfinite(float(self.length_m)) or float(self.length_m) < 0.0:
            raise ValueError(f"a leg needs a finite, non-negative length, "
                             f"got {self.length_m!r}")

    def to_dict(self) -> dict:
        return {"leg_m": round(float(self.length_m), 9)}


@dataclass(frozen=True)
class Arc:
    """A circular bend: radius, turn angle, and the plane it turns in.

    ``plane_deg`` rotates the bend plane about the initial heading.  0 is the
    x-z plane, which is where the J and U presets live.
    """

    radius_m: float
    angle_deg: float
    plane_deg: float = 0.0

    def __post_init__(self) -> None:
        radius = float(self.radius_m)
        if not math.isfinite(radius) or radius <= 0.0:
            raise ValueError(f"an arc needs a positive radius, got {self.radius_m!r}")
        for name in ("angle_deg", "plane_deg"):
            if not math.isfinite(float(getattr(self, name))):
                raise ValueError(f"an arc needs a finite {name}, "
                                 f"got {getattr(self, name)!r}")

    @property
    def length_m(self) -> float:
        """The ideal arc length; the sampled polyline is slightly shorter."""
        return abs(math.radians(float(self.angle_deg))) * float(self.radius_m)

    def to_dict(self) -> dict:
        return {"radius_m": round(float(self.radius_m), 9),
                "angle_deg": round(float(self.angle_deg), 9),
                "plane_deg": round(float(self.plane_deg), 9)}


def _normal(plane_deg: float) -> np.ndarray:
    """The unit normal of a bend plane whose 0 is the x-z plane."""
    phi = math.radians(float(plane_deg))
    return np.array([math.sin(phi), -math.cos(phi), 0.0])


def arc_points(p, direction, arc: Arc, n: int = ARC_STATIONS):
    """Sample ``arc`` from ``p`` along ``direction``; return points, end, end dir.

    The turn is taken about the plane's normal, so the lateral direction stays
    perpendicular to the heading however the path has already turned.  For
    ``plane_deg`` 0 and a heading of +z this reproduces the legacy 2-D builder
    station for station, which is what the U and J presets are proved against.
    """
    p = np.asarray(p, dtype=float)
    d = np.asarray(direction, dtype=float)
    d = d / np.linalg.norm(d)
    normal = _normal(arc.plane_deg)
    lateral = np.cross(normal, d)
    norm = float(np.linalg.norm(lateral))
    if norm < 1e-12:                      # heading along the plane's normal
        raise ValueError("a bend cannot turn about a heading that lies along its "
                         "plane's normal")
    lateral = lateral / norm
    theta = math.radians(float(arc.angle_deg))
    radius = float(arc.radius_m)
    # A negative angle turns the other way.  Sampling the signed angle directly
    # walks the first chord backwards along the path (the sine is negative while
    # the cosine bends), which is a cusp; flipping the lateral direction and
    # turning by the magnitude keeps the same arc without it (plan task 0.3).
    if theta < 0.0:
        lateral = -lateral
        theta = -theta
    ts = np.linspace(0.0, theta, max(2, int(n)))
    points = np.array([p + radius * (1.0 - math.cos(t)) * lateral
                       + radius * math.sin(t) * d for t in ts])
    end_direction = math.cos(theta) * d + math.sin(theta) * lateral
    return points, points[-1], end_direction


def arc_polyline_length(arc: Arc, n: int = ARC_STATIONS) -> float:
    """The realised length of a sampled arc: what the centreline actually walks."""
    points, _, _ = arc_points(np.zeros(3), np.array([0.0, 0.0, 1.0]), arc, n)
    return float(np.sum(np.linalg.norm(np.diff(points, axis=0), axis=1)))


@dataclass
class PathSpec:
    """A path as its parts, optionally with the total length it was drawn for."""

    parts: list = field(default_factory=list)
    length_m: float | None = None

    def __post_init__(self) -> None:
        parts = list(self.parts or [])
        for part in parts:
            if not isinstance(part, (Leg, Arc)):
                raise ValueError(f"a path part must be a Leg or an Arc, "
                                 f"got {type(part).__name__}")
        self.parts = parts

    # ------------------------------------------------------------ the parts
    def arcs(self) -> list:
        return [part for part in self.parts if isinstance(part, Arc)]

    def bends(self) -> int:
        return len(self.arcs())

    # ------------------------------------------------------------ the geometry
    def to_centreline(self, total_length_m: float | None = None,
                      *, stations: int = STRAIGHT_STATIONS) -> Centreline:
        """Build the centreline, exactly ``total_length_m`` long (ADR-0007).

        The arcs are sampled first, because their polyline is shorter than
        ``radius * angle``; the last leg then takes what is left, so the total is
        the requested length and not a rounding of it.
        """
        total = total_length_m if total_length_m is not None else self.length_m
        if total is None:
            raise ValueError("the total path length is needed to build a centreline")
        total = float(total)
        if not math.isfinite(total) or total <= 0.0:
            raise ValueError(f"the total path length must be positive, got {total!r}")

        if not self.arcs():
            z = np.linspace(0.0, total, max(2, int(stations)))
            return Centreline.from_points(
                np.column_stack([np.zeros_like(z), np.zeros_like(z), z]))

        parts = list(self.parts)
        if not parts or not isinstance(parts[-1], Leg):
            parts.append(Leg(0.0))
        used = 0.0
        for part in parts[:-1]:
            used += (part.length_m if isinstance(part, Leg)
                     else arc_polyline_length(part))
        last = total - used
        if last < -1e-12:
            raise ValueError(
                f"the path does not fit in {total:.4f} m: its bends and legs need "
                f"{used:.4f} m before the last leg")

        points = [np.zeros(3)]
        p = np.zeros(3)
        d = np.array([0.0, 0.0, 1.0])
        for index, part in enumerate(parts):
            if isinstance(part, Leg):
                length = last if index == len(parts) - 1 else float(part.length_m)
                if length > 1e-15:
                    p = p + d * length
                    points.append(p)
                continue
            arc_pts, p, d = arc_points(p, d, part)
            points.extend(arc_pts[1:])
        return Centreline.from_points(np.array(points))


    def bounding_box_m(self, total_length_m: float | None = None):
        """The ``(width, height, depth)`` the path's own centreline occupies."""
        points = self.to_centreline(total_length_m).points
        return tuple(float(np.ptp(points[:, i])) for i in range(3))

    # ------------------------------------------------------------ the protocol
    def to_dict(self) -> dict:
        out = {"parts": [part.to_dict() for part in self.parts]}
        if self.length_m is not None:
            out["length_m"] = round(float(self.length_m), 9)
        return out

    @classmethod
    def from_dict(cls, raw) -> "PathSpec":
        """A spec from the mapping the API and the brief carry, strictly."""
        if not isinstance(raw, dict):
            raise ValueError("a path spec must be a mapping")
        unknown = set(raw) - {"parts", "length_m"}
        if unknown:
            raise ValueError(f"unknown path key(s): {sorted(unknown)}")
        parts = raw.get("parts")
        if not isinstance(parts, list):
            raise ValueError("a path spec needs a list of parts")
        length = raw.get("length_m")
        return cls([_part_from_dict(part) for part in parts],
                   length_m=None if length is None else float(length))

    # --------------------------------------------------------------- presets
    @classmethod
    def straight(cls, total_length_m: float) -> "PathSpec":
        return cls([Leg(float(total_length_m))], length_m=float(total_length_m))

    @classmethod
    def j_fold(cls, total_length_m: float, radius_m: float,
               plane_deg: float = 0.0, leg1_frac: float = 0.5) -> "PathSpec":
        return cls._single_bend(total_length_m, radius_m, 90.0, plane_deg,
                                leg1_frac)

    @classmethod
    def u_fold(cls, total_length_m: float, radius_m: float,
               plane_deg: float = 0.0, leg1_frac: float = 0.5) -> "PathSpec":
        return cls._single_bend(total_length_m, radius_m, 180.0, plane_deg,
                                leg1_frac)

    @classmethod
    def serpentine(cls, total_length_m: float, radius_m: float,
                   plane_deg: float = 0.0) -> "PathSpec":
        """An S: two opposite 90 degree bends, the same path length as asked for."""
        total = float(total_length_m)
        both = 2.0 * arc_polyline_length(Arc(radius_m, 90.0, plane_deg))
        remainder = total - both
        if remainder < 0.0:
            raise ValueError(
                f"two 90 deg bends at radius {radius_m:g} m need {both:.4f} m and "
                f"the path is {total:.4f} m")
        third = remainder / 3.0
        return cls([Leg(third), Arc(radius_m, 90.0, plane_deg), Leg(third),
                    Arc(radius_m, -90.0, plane_deg), Leg(third)], length_m=total)

    @classmethod
    def _single_bend(cls, total_length_m: float, radius_m: float,
                     angle_deg: float, plane_deg: float,
                     leg1_frac: float) -> "PathSpec":
        total = float(total_length_m)
        arc = Arc(radius_m, angle_deg, plane_deg)
        walked = arc_polyline_length(arc)
        remainder = total - walked
        if remainder < 0.0:
            raise ValueError(
                f"a {angle_deg:g} deg bend at radius {radius_m:g} m needs "
                f"{walked:.4f} m and the path is {total:.4f} m")
        first = leg1_frac * remainder
        return cls([Leg(first), arc, Leg(remainder - first)], length_m=total)


def _part_from_dict(raw) -> Leg | Arc:
    if not isinstance(raw, dict):
        raise ValueError(f"a path part must be a mapping, got {type(raw).__name__}")
    keys = set(raw)
    if keys == {"leg_m"}:
        return Leg(float(raw["leg_m"]))
    if keys in ({"radius_m", "angle_deg"}, {"radius_m", "angle_deg", "plane_deg"}):
        return Arc(float(raw["radius_m"]), float(raw["angle_deg"]),
                   float(raw.get("plane_deg", 0.0)))
    raise ValueError("a path part is {'leg_m': ...} or "
                     "{'radius_m': ..., 'angle_deg': ..., 'plane_deg': ...}, "
                     f"got {sorted(keys)}")


def editor_bends(spec: "PathSpec") -> tuple[list, float]:
    """The path as the editor holds it: one row per bend, plus the tail leg.

    A row is ``leg_before_m`` (the straight run since the previous arc),
    ``angle_deg`` (signed, so a turn can mirror), ``radius_m`` and ``plane_deg``.
    Sending the rows back through :func:`spec_from_editor` returns the same path,
    which is what lets the editor open, do nothing and send an unchanged spec
    (plan task 0.3).
    """
    rows: list = []
    leg = 0.0
    for part in spec.parts:
        if isinstance(part, Leg):
            leg += float(part.length_m)
            continue
        rows.append({"leg_before_m": round(leg, 9),
                     "angle_deg": round(float(part.angle_deg), 9),
                     "radius_m": round(float(part.radius_m), 9),
                     "plane_deg": round(float(part.plane_deg), 9)})
        leg = 0.0
    return rows, round(leg, 9)


def spec_from_editor(bends, tail_m: float, total_length_m: float) -> "PathSpec":
    """The path the editor's rows describe; the missing tail is the last leg.

    The last leg absorbs what is left of ``total_length_m`` (ADR-0007), so a row
    set that stops short of the length is completed rather than refused here.
    """
    parts: list = []
    for row in bends or []:
        leg = float(row.get("leg_before_m", 0.0) or 0.0)
        if leg > 0.0:
            parts.append(Leg(leg))
        parts.append(Arc(float(row["radius_m"]), float(row["angle_deg"]),
                         float(row.get("plane_deg", 0.0) or 0.0)))
    tail = float(tail_m or 0.0)
    if tail > 0.0 or not parts:
        parts.append(Leg(tail))
    return PathSpec(parts, length_m=float(total_length_m))


def spec_from_bends(bends, total_length_m: float) -> PathSpec:
    """The path a centreline was built from, as a spec the editor can open.

    Legs are the runs between the bends; an arc keeps the radius and angle that
    were measured.  Rebuilding the path from them reproduces the centreline, so
    the editor opens on the fold the run actually chose.
    """
    parts: list = []
    cursor = 0.0
    for bend in bends or []:
        start = float(bend.s0)
        if start > cursor + 1e-9:
            parts.append(Leg(start - cursor))
        parts.append(Arc(float(bend.radius_m), math.degrees(float(bend.angle_rad))))
        cursor = float(bend.s1)
    total = float(total_length_m)
    if total > cursor + 1e-9:
        parts.append(Leg(total - cursor))
    return PathSpec(parts or [Leg(total)], length_m=total)


def bounds_ok(spec: PathSpec, limits: dict | None,
              total_length_m: float | None = None) -> list[str]:
    """Every way the path breaks the brief's limits, each naming both numbers.

    Two limits exist for a path and both existed before this module:
    ``min_bend_radius_m`` (the bend limit) and ``max_outside_depth_mm`` (decision
    D6, the outside depth of the finished horn).  No ``transport.*`` key is read.
    The depth here is the path's own box; the pipeline's check adds the wall and
    the duct, and stays the authority on the finished outside size.
    """
    limits = dict(limits or {})
    messages: list[str] = []
    min_radius = float(limits.get("min_bend_radius_m", 0.0) or 0.0)
    if min_radius:
        for arc in spec.arcs():
            if arc.radius_m < min_radius - 1e-12:
                messages.append(f"bend radius {arc.radius_m:g} m is below the "
                                f"min_bend_radius_m limit {min_radius:g} m")
    budget = limits.get("max_outside_depth_mm")
    if budget is not None:
        total = total_length_m if total_length_m is not None else spec.length_m
        if total is not None:
            depth_mm = spec.bounding_box_m(total)[2] * 1e3
            if depth_mm > float(budget) + 1e-9:
                messages.append(f"the path's box is {depth_mm:.0f} mm deep against "
                                f"the max_outside_depth_mm budget "
                                f"{float(budget):g} mm")
    return messages
