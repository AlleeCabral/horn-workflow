"""The live checks the bend editor asks for, and the fold choice of D3 (HORN-95).

`check_path` rebuilds the same candidate the pipeline builds, so the editor and
the run cannot disagree; `choose_fold` is decision D3 - the lowest worst-bend risk
among the folds that fit the size limits, compactness only breaking a tie.

Run standalone:   python3 tests/test_fold_live.py
Run under pytest: python3 -m pytest tests/test_fold_live.py -q
"""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, fold                                        # noqa: E402
from hornflow.architecture.front_loaded import build_master              # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
LIMITS = {"f_passband_max": 200.0, "wall_mm": 18.0, "min_bend_radius_m": 0.0}


def _master():
    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    return params, master


def test_a_pinched_path_is_refused_by_the_live_check():
    """A bend tighter than half the duct's height crosses its own inner wall.

    The editor must refuse it there, in words, rather than draw a horn that cannot
    be built (plan Review Focus item 1).
    """
    _, master = _master()
    spec = fold.PathSpec.u_fold(master.length, 0.05)

    report = fold.check_path(spec, master, LIMITS)

    assert report["ok"] is False
    assert report["self_intersection"] is True
    assert report["clearance_ok"] is False
    assert report["evidence"] == "ANALYTICAL_ESTIMATE"
    assert any("crosses itself" in reason for reason in report["reasons"])


def test_a_clean_path_reports_every_live_check():
    """A J fold whose radius clears the duct's height through the bend."""
    _, master = _master()
    report = fold.check_path(fold.PathSpec.j_fold(master.length, 0.34), master,
                            {**LIMITS, "max_outside_depth_mm": 2000.0})
    assert report["ok"] is True, report["reasons"]
    assert report["centreline_length_m"] == pytest.approx(master.length, abs=1e-9)
    assert len(report["bbox_m"]) == 3 and min(report["bbox_m"]) > 0.0
    assert report["panel_count"] > 0 and report["est_mass_kg"] > 0.0
    assert report["fits_depth"] is True and report["depth_limit_mm"] == 2000.0


def test_a_bend_tighter_than_half_the_duct_reports_the_closing():
    """The JBL U at 0.33 m: the duct is taller through the bend than the radius.

    The screen averaged the height over the bend, so the run's own U fold read as
    clear while its inner wall closed; the widest station is what the wall sees,
    and the reason says how much the duct closes by (HORN-188).
    """
    _, master = _master()
    report = fold.check_path(fold.PathSpec.u_fold(master.length, 0.33), master,
                            {**LIMITS, "max_outside_depth_mm": 2000.0})

    assert report["ok"] is False
    assert report["self_intersection"] is True
    assert report["clearance_ok"] is False
    assert any("closes by" in reason for reason in report["reasons"]), report["reasons"]
    assert any("inside bend 1" in reason for reason in report["reasons"]), report["reasons"]
    assert report["bends"] and set(report["bends"][0]) >= {
        "index", "angle_deg", "radius_m", "risk", "radius_ratio"}
    assert report["risk_bands"]["low_above"] == fold.live.RISK_GENTLE_RATIO


def test_the_u_fold_reports_the_angle_it_asks_for():
    """A 180 degree U sampled on 42 stations reads 180, not the 175 an off-by-one gave.

    The detected run's last segment sat outside the turn sum while the arc length
    already included it, so the drawn 180 degree arc carried a 175 degree label and a
    radius 3 mm too large: the editor and the run disagreed about the same bend
    (HORN-226).
    """
    _, master = _master()
    report = fold.check_path(fold.PathSpec.u_fold(master.length, 0.33), master,
                             {**LIMITS, "max_outside_depth_mm": 2000.0})

    bend = report["bends"][0]
    assert bend["angle_deg"] == pytest.approx(180.0, abs=0.5)
    assert bend["radius_m"] == pytest.approx(0.33, abs=0.002)


def test_the_jbl_u_fold_answers_within_250_ms():
    """A drag asks for this on every step, so it has to be fast.

    The median of five calls after one warm-up; 50 ms is the target the pull
    request reports, 250 ms is the assertion.
    """
    _, master = _master()
    spec = fold.PathSpec.u_fold(master.length, 0.33)
    fold.check_path(spec, master, LIMITS)
    times = []
    for _ in range(5):
        start = time.perf_counter()
        fold.check_path(spec, master, LIMITS)
        times.append((time.perf_counter() - start) * 1e3)
    median = statistics.median(times)
    print(f"live check median {median:.1f} ms")
    assert median < 250.0, f"median {median:.0f} ms"


def test_two_folds_with_equal_risk_are_reported_as_a_tie():
    _, master = _master()
    valid = [c for c in fold.JFold().generate(master, LIMITS) if c.valid]
    assert valid, "the JBL J fold has no valid candidate"
    first = fold.build_fold_candidate("j_fold", master, valid[0].centreline, LIMITS)
    second = fold.build_fold_candidate("j_fold", master, valid[0].centreline, LIMITS)
    assert first.fold_id == second.fold_id     # the same geometry, so a tie

    choice = fold.choose_fold([first, second], LIMITS)

    assert choice["tie"] is True
    assert "tie" in choice["reason"]


def test_selection_names_the_depth_budget_when_no_fold_fits():
    _, master = _master()
    valid = [c for c in fold.JFold().generate(master, LIMITS) if c.valid]
    assert valid, "the JBL J fold has no valid candidate"
    candidate = fold.build_fold_candidate("j_fold", master, valid[0].centreline, LIMITS)
    depth_mm = candidate.packaging["bbox_d_m"] * 1e3

    choice = fold.choose_fold([candidate],
                              {**LIMITS, "max_outside_depth_mm": depth_mm * 0.5})

    assert choice["chosen"] is None
    assert "depth budget" in choice["reason"]
    assert f"{depth_mm * 0.5:g} mm" in choice["reason"]
    assert choice["considered"][0]["fits_depth"] is False


def test_one_bend_risk_word_in_the_fold_choice_and_the_report():
    """A bend carries one risk word, and the choice and the report read that one.

    The two screens before this had two bands: the live check banded the radius
    against the duct's hydraulic radius, the bend itself banded the phase skew and
    the transverse mode.  A run could name one word and the report another, so
    the model now computes both bands into ``Bend.risk`` and lists why.
    """
    _, master = _master()
    candidates = []
    for generator in fold.generators():
        candidates.extend(generator.generate(master, LIMITS))
    choice = fold.choose_fold([c for c in candidates if c.valid], LIMITS)
    chosen = choice["chosen"]

    worst = max((b.risk for b in chosen.bends),
                key=lambda name: fold.live.RISK_ORDER[name], default="low")
    assert choice["worst_risk"] == worst
    for bend in chosen.bends:
        assert bend.risk in {"low", "medium", "high"}
        kinds = {reason["kind"] for reason in bend.risk_reasons}
        assert kinds == {"radius_ratio", "phase_skew", "transverse_mode"}
        bands = {reason["kind"]: reason["band"] for reason in bend.risk_reasons}
        assert max(bands.values(), key=lambda r: fold.live.RISK_ORDER[r]) == bend.risk

    from hornflow.reporting import markdown

    text = markdown._render_sections({"best_folded": chosen,
                                      "fold_candidates": [chosen],
                                      "master": master})
    table = text.split("## 10. Bend-analysis table", 1)[1].split("\n## ", 1)[0]
    for bend in chosen.bends:
        assert f"| {bend.risk} |" in table, table


def test_d3_pins_the_jbl_fold_choice():
    """D3's winner on the JBL run, with the reason it won.

    At 200 Hz every folded candidate is high risk (the horn is 1.6 m wide, so a
    90 deg turn already carries more than 90 deg of phase skew), so the risk word
    cannot separate them and compactness decides.  Since HORN-209 the U folds are
    refused (their inner wall closes at the widest station through the bend), so
    the J fold with the best packing is chosen.  The id is pinned so a silent
    change of rule fails here.  ``test_a_low_risk_fold_beats_a_better_packing_one``
    proves the risk word does decide when it can.
    """
    _, master = _master()
    candidates = []
    for generator in fold.generators():
        candidates.extend(generator.generate(master, LIMITS))
    valid = [c for c in candidates if c.valid]
    assert len(candidates) == 9, [c.fold_id for c in candidates]
    assert len(valid) == 4, [c.fold_id for c in valid]

    choice = fold.choose_fold(valid, LIMITS)

    chosen = choice["chosen"]
    reason = (f"{chosen.family} ({chosen.fold_id}) worst risk "
              f"{choice['worst_risk']}; considered: {choice['considered']}")
    assert chosen.fold_id == "j_fold-r0.34-90-b9dd", reason
    assert choice["fold_id"] == chosen.fold_id, reason
    assert chosen.family != "straight", reason
    assert choice["worst_risk"] == "high", reason
    # Every fold is high risk, so the compactness tie-break is what separates
    # them, and the reason says the risk was tied (task 0.7).
    assert choice["tie"] is True, reason
    assert "compactness broke the tie" in choice["reason"], reason
    assert choice["eta_pack"] == max(row["eta_pack"] for row in choice["considered"]
                                     if row["family"] != "straight"), reason
    assert choice["beaten"], reason


def test_a_risk_tie_is_the_same_risk_word_not_the_same_packing():
    """Two folds with the same worst risk tie on risk; packing then decides.

    The tie used to require two eta_pack values within a risk epsilon, so a risk
    tie whose packages differed was reported as no tie at all (plan task 0.7).
    """
    _, master = _master()
    valid = [c for c in fold.JFold().generate(master, LIMITS) if c.valid]
    assert len(valid) >= 2, "the JBL needs two valid J folds for this tie"
    candidates = valid[:2]
    risks = {fold.report_from_candidate(c, LIMITS)["worst_risk"] for c in candidates}
    packings = {round(c.packaging["eta_pack"], 6) for c in candidates}
    assert len(risks) == 1, risks            # both are high at 200 Hz
    assert len(packings) == 2, packings      # and they pack differently

    choice = fold.choose_fold(candidates, LIMITS)

    assert choice["tie"] is True, choice["reason"]
    assert "compactness broke the tie" in choice["reason"], choice["reason"]


def test_a_lower_risk_fold_beats_a_better_packing_one():
    """D3 ranks the bend's risk word before compactness.

    At 20 Hz the phase skew no longer saturates, so the radii separate: the J
    fold at 0.64 m is low risk and the more compact U fold is medium, and D3
    takes the low risk one.
    """
    _, master = _master()
    low_band = dict(LIMITS, f_passband_max=20.0)
    candidates = []
    for generator in fold.generators():
        candidates.extend(generator.generate(master, low_band))
    valid = [c for c in candidates if c.valid]
    most_compact = max((c for c in valid if c.bends),
                       key=lambda c: c.packaging["eta_pack"])

    choice = fold.choose_fold(valid, low_band)

    chosen = choice["chosen"]
    reason = (f"{chosen.family} ({chosen.fold_id}) worst risk "
              f"{choice['worst_risk']}; most compact: {most_compact.family} "
              f"({most_compact.fold_id}); considered: {choice['considered']}")
    assert choice["worst_risk"] == "low", reason
    assert chosen.fold_id != most_compact.fold_id, reason
    assert chosen.packaging["eta_pack"] < most_compact.packaging["eta_pack"], reason
