"""Live fold checks: what the bend editor asks for, answered in Python (HORN-95).

The viewer draws a path and asks what it costs.  This module answers from the
geometry that path really makes: the box, the clearances, whether the walls cross
themselves, each bend's reflection risk, the panel count and the mass.  It answers
fast enough to follow a drag, and it is the same measurement the pipeline uses, so
the editor cannot show a number the run would not agree with.

Every number here is an ``ANALYTICAL_ESTIMATE``: a bend's risk is banded from its
radius against the duct's hydraulic radius, and it never claims a 3-D result.

Selection follows decision D3: among the folds that fit the size limits, the one
with the lowest worst-bend risk wins, compactness only breaks a tie, and a tie is
reported as a tie.
"""

from __future__ import annotations

import numpy as np

from .base import FoldCandidate
from .bends import RISK_GENTLE_RATIO, RISK_ORDER, RISK_TIGHT_RATIO, hydraulic_radius
from .evaluate import build_fold_candidate
from .side_view import outside_size_text

EVALUATED = "ANALYTICAL_ESTIMATE"

# Two folds with the same worst risk are a tie on risk; compactness then decides
# which one is built, and the reason says so (plan task 0.7).


def _bend_entries(candidate) -> list:
    out = []
    points = candidate.centreline.points
    for index, bend in enumerate(candidate.bends, start=1):
        radius = float(bend.radius_m)
        rh = hydraulic_radius(candidate.sections, bend.i0, bend.i1)
        mid = min(max(int((bend.i0 + bend.i1) // 2), 0), len(points) - 1)
        out.append({"index": index,
                    "angle_deg": float(np.degrees(bend.angle_rad)),
                    "radius_m": radius,
                    "radius_ratio": (radius / rh) if rh > 0.0 else None,
                    # where the editor puts the drag handle: a point the model
                    # measured, never one the browser worked out (HORN-97)
                    "point_m": [float(v) for v in points[mid]],
                    "risk": bend.risk,
                    "risk_reasons": list(bend.risk_reasons)})
    return out



def report_from_candidate(candidate: FoldCandidate, limits: dict | None = None) -> dict:
    """The live checks for one evaluated fold, in the shape the editor draws."""
    limits = dict(limits or {})
    packaging = candidate.packaging or {}
    box = [float(packaging.get(key, 0.0))
           for key in ("bbox_w_m", "bbox_h_m", "bbox_d_m")]
    bends = _bend_entries(candidate)
    worst = max((entry["risk"] for entry in bends),
                key=lambda name: RISK_ORDER.get(name, 2), default="low")
    # A bend whose radius is smaller than half the duct's in-plane height inside
    # it crosses its own inner wall.  The mean height kept this screen quiet, which
    # is how a U fold whose duct is 0.77 m tall through a 0.33 m bend was called
    # clear while the body pinches shut (HORN-188).
    pinched = []
    for index, bend in enumerate(candidate.bends, start=1):
        window = [float(sec.height)
                  for sec in candidate.sections[int(bend.i0):int(bend.i1) + 1]]
        widest = max(window) if window else 0.0
        margin = float(bend.radius_m) - 0.5 * widest
        if margin < 0.0:
            pinched.append((index, bend, widest, margin))
    self_intersection = bool(pinched) or any(float(bend.inner_radius_m) < 0.0
                                             for bend in candidate.bends)
    degenerate = any(float(sec.area) <= 0.0 for sec in candidate.sections)
    min_radius = float(limits.get("min_bend_radius_m", 0.0) or 0.0)
    min_radius_ok = all(float(bend.radius_m) >= min_radius - 1e-12
                        for bend in candidate.bends)
    depth_limit = limits.get("max_outside_depth_mm")
    fits_depth = (True if depth_limit is None
                  else box[2] * 1e3 <= float(depth_limit) + 1e-9)

    reasons = []
    if pinched:
        index, bend, widest, margin = pinched[0]
        reasons.append(
            f"the duct is {widest:.2f} m tall inside bend {index} against a "
            f"{float(bend.radius_m):.2f} m radius, so its inner wall closes by "
            f"{-margin * 1e3:.0f} mm")
    if any(float(bend.inner_radius_m) < 0.0 for bend in candidate.bends):
        worst_bend = min(candidate.bends, key=lambda b: float(b.inner_radius_m))
        reasons.append(f"the inner wall of the bend at s={worst_bend.s0:.2f} m "
                       f"crosses itself (inner radius "
                       f"{worst_bend.inner_radius_m:.3f} m)")
    if degenerate:
        reasons.append("a section has no area, so there is no duct to build")
    if not min_radius_ok:
        reasons.append("a bend radius is below the min_bend_radius_m limit "
                       f"{min_radius:g} m")
    if not fits_depth:
        reasons.append(f"the box is {box[2] * 1e3:.0f} mm deep against the "
                       f"max_outside_depth_mm budget {float(depth_limit):g} mm")
    if not candidate.valid and not reasons:
        reasons.extend(candidate.warnings[:2] or ["the fold is not valid"])

    panel_count = int(packaging.get("unique_panel_count", 0))
    mass_kg = float(packaging.get("mass_kg", 0.0))
    # Every verdict on screen comes from here: the browser prints these rows and
    # compares nothing itself (plan task 0.3, ADR-0013).
    checks = [
        {"key": "area_law", "label": "Area law along path",
         "text": f"within {float(candidate.area_law_max_rel) * 100.0:.0f} %",
         "verdict": ("ok" if float(candidate.area_law_max_rel) <= 0.05 else "bad")},
        {"key": "clearance", "label": "Wall clearance",
         "text": "ok" if not (self_intersection or degenerate) else "blocked",
         "verdict": "ok" if not (self_intersection or degenerate) else "bad"},
        {"key": "self_intersection", "label": "Self-intersection",
         "text": "yes" if self_intersection else "none",
         "verdict": "bad" if self_intersection else "ok"},
        {"key": "risk", "label": "Bend risk",
         "text": (f"{worst} ({RISK_TIGHT_RATIO:g} to {RISK_GENTLE_RATIO:g} is the "
                  "band)"),
         "verdict": "ok" if worst == "low" else "warn"},
        {"key": "outside_size", "label": "Outside size",
         # the same string the drawing's caption prints, from one formatter: the
         # tab cannot show two outside sizes (HORN-188)
         "text": (outside_size_text(box)
                  or f"{box[0]:.2f} x {box[1]:.2f} x {box[2]:.2f} m"),
         "verdict": "ok"},
        {"key": "panels", "label": "Plywood panels",
         # the row says what the count counts: "6 panels, about 55 kg" reads as a
         # sentence, "6 - about 55 kg" reads as an unlabelled dash (HORN-188)
         "text": (f"{panel_count} panel" + ("s" if panel_count != 1 else "")
                  + f", about {mass_kg:.0f} kg"), "verdict": "ok"},
    ]
    if depth_limit is not None:
        checks.append({"key": "depth_budget", "label": "Depth budget",
                       "text": (f"fits {float(depth_limit):.0f} mm" if fits_depth
                                else f"over {float(depth_limit):.0f} mm"),
                       "verdict": "ok" if fits_depth else "bad"})

    return {
        "ok": not reasons,
        "reasons": reasons,
        "fits_length": True,
        "checks": checks,
        "bbox_m": box,
        "clearance_ok": not (self_intersection or degenerate),
        "self_intersection": self_intersection,
        "bends": bends,
        "worst_risk": worst,
        "risk_bands": {"low_above": RISK_GENTLE_RATIO,
                       "medium_above": RISK_TIGHT_RATIO,
                       "over": "bend radius / duct hydraulic radius"},
        "min_radius_ok": min_radius_ok,
        "panel_count": panel_count,
        "est_mass_kg": mass_kg,
        "centreline_length_m": float(candidate.centreline.length),
        "area_law_rms": float(candidate.area_report.rms if candidate.area_report
                              else 0.0),
        "area_law_source": "measured from the body mesh",
        "area_law_max_rel": float(candidate.area_law_max_rel),
        "depth_limit_mm": (None if depth_limit is None else float(depth_limit)),
        "fits_depth": bool(fits_depth),
        "fold_id": candidate.fold_id,
        "family": candidate.family,
        "evidence": EVALUATED,
    }


def impossible_report(message: str) -> dict:
    """The report for a well-formed path that cannot be built.

    A path whose bends and legs need more than the run's length is the owner's
    mistake in the editor, not a broken request: the editor gets the check with a
    reason and keeps the last geometry it could draw (plan task 0.3).
    """
    return {
        "ok": False,
        "reasons": [message],
        "fits_length": False,
        "checks": [{"key": "fits_length", "label": "Fits the path length",
                    "text": message, "verdict": "bad"}],
        "bbox_m": [0.0, 0.0, 0.0],
        "clearance_ok": False,
        "self_intersection": False,
        "bends": [],
        "worst_risk": None,
        "risk_bands": {"low_above": RISK_GENTLE_RATIO,
                       "medium_above": RISK_TIGHT_RATIO,
                       "over": "bend radius / duct hydraulic radius"},
        "min_radius_ok": False,
        "panel_count": 0,
        "est_mass_kg": 0.0,
        "centreline_length_m": 0.0,
        "area_law_rms": 0.0,
        "area_law_max_rel": 0.0,
        "depth_limit_mm": None,
        "fits_depth": False,
        "fold_id": None,
        "family": None,
        "evidence": EVALUATED,
    }


def evaluate_path(spec, master, limits: dict | None = None, *, family: str = "path",
                  stations: int | None = None):
    """The one path-to-candidate function: the editor, the preview and the run.

    A ``PathSpec`` becomes a centreline and then a candidate here, so no caller
    can build the same path a different way (plan task 0.6).  ``stations`` is the
    straight path's sample count and is ignored when the path has an arc.
    """
    if stations is None:
        centreline = spec.to_centreline(master.length)
    else:
        centreline = spec.to_centreline(master.length, stations=stations)
    return build_fold_candidate(family, master, centreline, limits)


def check_path(spec, master, limits: dict | None = None) -> dict:
    """Evaluate a path from the bend editor: the live checks, nothing written.

    It builds the same candidate the pipeline builds, so the editor and the run
    cannot disagree about a bend; it persists nothing.
    """
    limits = dict(limits or {})
    return report_from_candidate(evaluate_path(spec, master, limits), limits)



def choose_saved(candidate, considered, limits: dict | None = None) -> dict:
    """Design call 1: a saved path is the chosen fold when it passes the checks.

    D3 ranks the generated presets; a path the owner built and saved is a choice,
    not a competitor, so it wins over them unless a hard check refuses it.  The
    caller only passes candidates that are valid and inside the depth budget.
    """
    report = report_from_candidate(candidate, limits)
    row = {"fold_id": report["fold_id"], "family": report["family"],
           "worst_risk": report["worst_risk"],
           "eta_pack": float((candidate.packaging or {}).get("eta_pack", 0.0)),
           "fits_depth": report["fits_depth"],
           "min_radius_ok": report["min_radius_ok"]}
    return {"chosen": candidate, "fold_id": row["fold_id"],
            "family": row["family"], "worst_risk": row["worst_risk"],
            "chosen_row": row, "eta_pack": row["eta_pack"], "tie": False,
            "reason": ("your saved bend was built: it passes the hard checks, so "
                       "it was not ranked against the presets"),
            "considered": list(considered),
            "beaten": [r["fold_id"] for r in considered
                       if r["fold_id"] != row["fold_id"]]}


def choose_fold(candidates, limits: dict | None = None) -> dict:
    """Decision D3: the lowest worst-bend risk among the folds that fit.

    Size limits are the depth budget (``max_outside_depth_mm``) and the bend
    limit (``min_bend_radius_m``); compactness (``eta_pack``) only breaks a tie,
    and a tie is reported as a tie rather than as a preference nobody voted for.
    """
    limits = dict(limits or {})
    reports = []
    for candidate in candidates:
        if not getattr(candidate, "valid", True):
            continue
        reports.append((candidate, report_from_candidate(candidate, limits)))

    eligible = [(c, r) for c, r in reports if r["fits_depth"] and r["min_radius_ok"]]
    # The straight reference is the fallback, not a competitor: it has no bends
    # because it is the unfolded horn, so under a merged risk model it would win
    # every D3 vote by having nothing to bend (plan task 0.1).  A folded
    # architecture chooses a fold whenever one fits the size limits, and falls
    # back to the reference only when none does.
    folded = [(c, r) for c, r in eligible if c.bends]
    if folded:
        eligible = folded
    considered = [{"fold_id": r["fold_id"], "family": r["family"],
                   "worst_risk": r["worst_risk"],
                   "eta_pack": float((c.packaging or {}).get("eta_pack", 0.0)),
                   "fits_depth": r["fits_depth"],
                   "min_radius_ok": r["min_radius_ok"]}
                  for c, r in reports]
    if not eligible:
        budget = limits.get("max_outside_depth_mm")
        deepest = max(((c.packaging or {}).get("bbox_d_m", 0.0) * 1e3
                       for c, _ in reports), default=0.0)
        if budget is not None and any(r["fits_depth"] is False for _, r in reports):
            reason = ("no fold fits the depth budget: the deepest box is "
                      f"{deepest:.0f} mm against max_outside_depth_mm "
                      f"{float(budget):g} mm")
        else:
            reason = ("no fold fits the size limits: every candidate breaks the "
                      "bend limit or has no valid geometry")
        return {"chosen": None, "fold_id": None, "worst_risk": None, "tie": False,
                "reason": reason, "considered": considered, "beaten": []}

    def rank(pair):
        candidate, report = pair
        eta = float((candidate.packaging or {}).get("eta_pack", 0.0))
        return (RISK_ORDER.get(report["worst_risk"], 2), -eta)

    eligible.sort(key=rank)
    chosen, report = eligible[0]
    tie = False
    if len(eligible) > 1:
        second, second_report = eligible[1]
        # A tie is the same risk word, compared as a risk score; eta_pack is a
        # different quantity and only decides which of the tied folds is built
        # (plan task 0.7).
        tie = bool(RISK_ORDER.get(report["worst_risk"], 2)
                   == RISK_ORDER.get(second_report["worst_risk"], 2))

    reason = (f"{report['family']} wins on the lowest worst-bend risk "
              f"({report['worst_risk']}, from bend radius / hydraulic radius) "
              "among the folds that fit")
    if tie:
        reason += ("; the top two share that risk, so compactness broke the tie")
    row = {"fold_id": report["fold_id"], "family": report["family"],
           "worst_risk": report["worst_risk"],
           "eta_pack": float((chosen.packaging or {}).get("eta_pack", 0.0)),
           "fits_depth": report["fits_depth"],
           "min_radius_ok": report["min_radius_ok"]}
    return {"chosen": chosen, "fold_id": report["fold_id"],
            "family": report["family"], "worst_risk": report["worst_risk"],
            "chosen_row": row,
            "eta_pack": float((chosen.packaging or {}).get("eta_pack", 0.0)),
            "tie": tie, "reason": reason, "considered": considered,
            "beaten": [row["fold_id"] for row in considered
                       if row["fold_id"] != report["fold_id"]]}
