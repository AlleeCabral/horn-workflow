"""Fold evaluation: area law, bends, packaging -> a FoldCandidate."""

from __future__ import annotations

import math

import numpy as np

from ..domain.ids import short_hash
from ..domain.geometry import AcousticMaster, Centreline
from .base import FoldCandidate, sections_along
from .bends import analyze_bends
from .packaging import duct_corners, package_report
from .realised import realised_area

# A worst station more than this far from the law is a geometry failure: the
# area law is what the 1-D model assumes, so a fold that does not keep it is not
# the horn that was designed (HORN-92).
AREA_LAW_TOLERANCE = 0.05


def _geometry(candidate) -> dict:
    """The geometry a fold was made of, and nothing else.

    Every bend carries its radius, its angle, the plane it turns in and where it
    sits; the wall and the sections carry the duct.  The limits that produced the
    candidate are deliberately absent, so two identical folds get one id however
    they were asked for (HORN-93, audit U5).
    """
    tangents = candidate.centreline.tangents
    bends = []
    for bend in candidate.bends:
        end = min(bend.i1 + 1, len(tangents) - 1)
        axis = np.cross(tangents[bend.i0], tangents[end])
        norm = float(np.linalg.norm(axis))
        plane = (axis / norm) if norm > 1e-12 else np.zeros(3)
        bends.append({
            "radius_m": round(float(bend.radius_m), 9),
            "angle_deg": round(math.degrees(float(bend.angle_rad)), 6),
            "plane": [round(float(v), 9) for v in plane],
            "s0_m": round(float(bend.s0), 9),
            "s1_m": round(float(bend.s1), 9),
        })
    return {
        "family": candidate.family,
        "wall_mm": round(float((candidate.packaging or {}).get("wall_mm", 0.0)), 6),
        "length_m": round(float(candidate.centreline.length), 9),
        "sections": [[round(float(sec.width), 9), round(float(sec.height), 9)]
                     for sec in candidate.sections],
        "bends": bends,
    }


def fold_id(candidate) -> str:
    """The geometry in the id: readable family, first bend, then a short hash.

    Four U folds at four bend radii shared one id, because the id hashed the
    family, the master and the length and nothing in that sees a bend radius
    (audit U5).  The readable head names the family, the first bend's radius and
    angle; the hash covers every bend's plane and position and the duct.
    """
    readable = candidate.family
    if candidate.bends:
        first = candidate.bends[0]
        readable += (f"-r{first.radius_m:.2f}"
                     f"-{math.degrees(first.angle_rad):.0f}")
    return f"{readable}-{short_hash(_geometry(candidate))}"


def build_fold_candidate(family: str, master: AcousticMaster, centreline: Centreline,
                         limits: dict | None = None, *,
                         contraction: tuple | None = None) -> FoldCandidate:
    """Evaluate a centreline against the master area law.

    ``contraction`` = (s_centre, factor, half_width) optionally scales the actual
    area down near a station, so the area-law error is exercised (used by tests
    and to model an accidental packaging squeeze).

    The area law is measured from the generated walls, not from the sections the
    fold wrote the law into: the second comparison restated its own input and
    passed a fold whose walls were squeezed (audit P2, HORN-92).
    """
    limits = dict(limits or {})
    f_max = float(limits.get("f_passband_max", 200.0))
    c = float(limits.get("c", 343.0))
    wall_mm = float(limits.get("wall_mm", 18.0))
    density = float(limits.get("material_density", 700.0))
    driver_mass = float(limits.get("driver_mass_kg", 8.0))

    s, S, sections = sections_along(centreline, master)

    if contraction is not None:
        sc, factor, hw = contraction
        m = np.abs(s - sc) <= hw
        S = np.where(m, S * factor, S)
        for sec, si in zip(sections, s):
            if abs(si - sc) <= hw:
                sec.area *= factor
                from ..domain.geometry import rect_dims
                sec.width, sec.height = rect_dims(sec.area, sec.aspect)

    realised = realised_area(centreline, duct_corners(centreline, sections))
    area_report = master.area_law.error_vs(s, realised)
    area_law_max_rel = max(area_report.max_expansion, area_report.max_contraction)
    area_law_failure = None
    area_law_warning = None
    if area_law_max_rel > AREA_LAW_TOLERANCE:
        target = master.area_law.evaluate(s)
        worst = int(np.argmax(np.abs((realised - target) / target)))
        area_law_failure = {"category": "GEOMETRY",
                            "worst_rel": float(area_law_max_rel),
                            "station_m": float(s[worst]),
                            "realised_area_m2": float(realised[worst]),
                            "law_area_m2": float(target[worst])}
        area_law_warning = (f"area_law_rms {area_report.rms:.3f}: at "
                            f"s={s[worst]:.3f} m the realised area "
                            f"{realised[worst]:.4f} m2 is "
                            f"{area_law_max_rel * 100.0:.1f} percent off the law "
                            f"{target[worst]:.4f} m2")
    bends = analyze_bends(centreline, sections, f_max, c,
                          construction=str(limits.get("construction", "smooth")))
    packaging = package_report(master, centreline, sections, bends, wall_mm=wall_mm,
                               material_density=density, driver_mass_kg=driver_mass)

    warnings = []
    valid = True
    min_radius = float(limits.get("min_bend_radius_m", 0.0) or 0.0)
    max_folds = int(limits.get("max_fold_count", 99))
    for b in bends:
        if b.inner_radius_m < 0.0:
            valid = False
            warnings.append(f"bend at s={b.s0:.3f} m self-intersects "
                            f"(inner radius {b.inner_radius_m:.3f} m < 0)")
        if min_radius and b.radius_m < min_radius - 1e-9:
            valid = False
            warnings.append(f"bend at s={b.s0:.3f} m radius {b.radius_m:.3f} m "
                            f"< limit {min_radius:.3f} m")
    if len(bends) > max_folds:
        valid = False
        warnings.append(f"fold count {len(bends)} exceeds limit {max_folds}")
    if area_law_warning is not None:
        valid = False
        warnings.append(area_law_warning)
    if area_report.rms > float(limits.get("area_rms_tol", 0.15)):
        valid = False
        warnings.append(f"area-law RMS error {area_report.rms:.3f} exceeds tolerance")

    candidate = FoldCandidate(
        fold_id="", architecture_id=master.architecture_id, family=family,
        master_id=master.candidate_id, centreline=centreline, s=s, S_actual=realised,
        sections=sections, area_report=area_report, bends=bends,
        packaging=packaging, valid=valid, warnings=warnings,
        area_law_max_rel=float(area_law_max_rel),
        metadata={"n_stations": int(len(s)),
                  "area_law_failure": area_law_failure},
    )
    # The id is the geometry, so it is read from the finished candidate: the
    # sections and the wall are part of the duct (HORN-93).
    candidate.fold_id = fold_id(candidate)
    return candidate
