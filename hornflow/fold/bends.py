"""Bend detection and bend-aware screening.

Geometric phase skew is a *screening* metric, not a substitute for field
simulation; it tells you which bends deserve a fold-aware / BEM check.
"""

from __future__ import annotations

import numpy as np

from .base import Bend

# A bend's radius over the duct's hydraulic radius: at or above the first ratio
# the bend is gentle, at or above the second it is tight.  Both numbers are
# reported beside the band, so a reader can check the call.
RISK_GENTLE_RATIO = 3.0
RISK_TIGHT_RATIO = 1.5
RISK_ORDER = {"low": 0, "medium": 1, "high": 2}


def hydraulic_radius(sections, i0: int, i1: int) -> float:
    """``area / wetted perimeter`` of the duct through a bend.

    Water analogy on purpose: it is a length scale for the duct, so a bend radius
    can be compared with it.  Both come from the sections the fold already made.
    """
    window = list(sections[int(i0):int(i1) + 1]) or list(sections)
    if not window:
        return 0.0
    areas = [float(sec.area) for sec in window]
    perimeters = [2.0 * (float(sec.width) + float(sec.height)) for sec in window]
    perimeter = float(np.mean(perimeters))
    if perimeter <= 0.0:
        return 0.0
    return float(np.mean(areas)) / perimeter


def widest_height(sections, i0: int, i1: int) -> float:
    """The tallest in-plane station through a bend: where the wall crosses first.

    The wall of a bend sees the duct at its widest, not at its mean: a fold whose
    mean height still leaves clearance can pinch shut at the wide end (HORN-188).
    The live check and the pipeline's validity screen both read this one number,
    so the editor and the run cannot disagree about a pinch (HORN-209).
    """
    window = [float(sec.height) for sec in sections[int(i0):int(i1) + 1]]
    if not window:
        return max((float(sec.height) for sec in sections), default=0.0)
    return max(window)


def bend_risk(radius_m: float, hydraulic_radius_m: float) -> str:
    """The radius-ratio band for one bend: gentle, tight, or in between."""
    if hydraulic_radius_m <= 0.0:
        return "high"
    ratio = float(radius_m) / float(hydraulic_radius_m)
    if ratio >= RISK_GENTLE_RATIO:
        return "low"
    if ratio >= RISK_TIGHT_RATIO:
        return "medium"
    return "high"


def _skew_risk(phase_skew_deg: float) -> str:
    if phase_skew_deg > 90.0:
        return "high"
    if phase_skew_deg > 30.0:
        return "medium"
    return "low"


def _transverse_risk(transverse_mode_hz: float, f_max: float) -> str:
    return "medium" if transverse_mode_hz < f_max else "low"


def _risk_reasons(ratio: float, radius_risk: str, phase_skew: float, skew_risk: str,
                  transverse: float, transverse_risk: str, f_max: float) -> list:
    """Why a bend got its word: each driver, its number and its own band.

    ``f_max`` rides with each reason because it is the frequency the band was
    judged at: the Viewer's plain sentence names it, and reading it back out of
    the reason's own prose would be parsing our wording (T16 follow-up).
    """
    return [
        {"kind": "radius_ratio", "value": ratio, "band": radius_risk, "f_max": f_max,
         "text": (f"bend radius / hydraulic radius {ratio:.2f} is {radius_risk} "
                  f"(low from {RISK_GENTLE_RATIO:g}, medium from "
                  f"{RISK_TIGHT_RATIO:g})")},
        {"kind": "phase_skew", "value": phase_skew, "band": skew_risk, "f_max": f_max,
         "text": (f"phase skew {phase_skew:.0f} deg at {f_max:g} Hz is {skew_risk} "
                  "(medium above 30 deg, high above 90 deg)")},
        {"kind": "transverse_mode", "value": transverse, "band": transverse_risk,
         "f_max": f_max,
         "text": (f"first transverse mode {transverse:.0f} Hz against the {f_max:g} Hz "
                  f"band top is {transverse_risk}")},
    ]


def analyze_bends(centreline, sections, f_passband_max: float, c: float = 343.0,
                  curvature_threshold: float = 0.05,
                  construction: str = "smooth") -> list:
    """Detect bends (arcs) on the centreline and screen each one.

    A "bend" is a run of samples whose discrete curvature exceeds
    ``curvature_threshold`` (1/m).
    """
    t = centreline.tangents
    s = centreline.s
    kappa = centreline.curvature()
    flags = kappa > curvature_threshold

    bends = []
    i = 0
    n = len(flags)
    while i < n:
        if not flags[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and flags[j + 1]:
            j += 1
        bends.append(_one_bend(i, j, t, s, sections, f_passband_max, c, construction))
        i = j + 1
    return bends


def _one_bend(i0, i1, t, s, sections, f_max, c, construction) -> Bend:
    # total turn.  The arc runs from station i0 to i1 + 1, so its turn is the sum over
    # the same segments: the last one belongs to the arc the length already counts, and
    # leaving it out measured a 180 degree U at 175 and a 90 degree J at 88 (HORN-226).
    angle = 0.0
    for k in range(i0, min(i1 + 1, len(t) - 1)):
        d = float(np.clip(np.dot(t[k], t[k + 1]), -1.0, 1.0))
        angle += float(np.arccos(d))
    arc_len = float(s[i1 + 1] - s[i0]) if i1 + 1 < len(s) else float(s[i1] - s[i0])
    radius = arc_len / angle if angle > 1e-9 else float("inf")
    heights = [float(sec.height) for sec in sections]
    width = float(np.mean(heights[i0:i1 + 2])) if i1 + 2 <= len(heights) else float(np.mean(heights))
    path_diff = width * angle
    phase_skew = 360.0 * f_max * path_diff / c
    transverse = c / (2.0 * width) if width > 0 else float("inf")
    severity = width / (2.0 * radius) if radius > 0 else float("inf")
    # The clearance reads the widest station through the bend, the same rule the
    # live check uses; the mean width still describes the whole bend (path
    # difference, phase skew, transverse mode, severity).  HORN-209.
    widest = widest_height(sections, i0, i1)

    rh = hydraulic_radius(sections, i0, i1)
    ratio = float(radius) / rh if rh > 0.0 else float("inf")
    radius_risk = bend_risk(radius, rh)
    skew_risk = _skew_risk(phase_skew)
    transverse_risk = _transverse_risk(transverse, f_max)
    # The strictest band wins, so a gentle radius never hides a phase skew.
    risk = max((radius_risk, skew_risk, transverse_risk), key=RISK_ORDER.get)

    return Bend(
        i0=i0, i1=i1, s0=float(s[i0]), s1=float(s[i1 + 1] if i1 + 1 < len(s) else s[i1]),
        angle_rad=float(angle), radius_m=float(radius),
        inner_radius_m=float(radius - widest / 2.0),
        outer_radius_m=float(radius + widest / 2.0),
        duct_width_m=float(width), severity=float(severity),
        path_diff_m=float(path_diff), phase_skew_deg=float(phase_skew),
        transverse_mode_hz=float(transverse), risk=risk,
        risk_reasons=_risk_reasons(ratio, radius_risk, phase_skew, skew_risk,
                                   transverse, transverse_risk, f_max),
        construction=construction,
    )


def required_radius(centreline, sections, margin: float = 1.05) -> float:
    """Smallest bend radius that keeps the inner wall from self-intersecting.

    R_min = margin * max(in-plane duct height) / 2 over the region that will be
    bent (here: the whole path, as a conservative screen).
    """
    h = max((sec.height for sec in sections), default=0.0)
    return margin * h / 2.0
