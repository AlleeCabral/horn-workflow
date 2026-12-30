"""Markdown report renderer (Stage 16) - the 20 required sections."""

from __future__ import annotations

from pathlib import Path

from ..architecture.registry import TIE_TOLERANCE_POINTS as _TIE_TOLERANCE_POINTS
from ..architecture.registry import decisive_winner as _decisive_winner
from ..domain.evidence import (EvidenceLabel, manufacturing_geometry_note,
                               short_label, three_d_matches_design, weakest)
from . import limit_impact

EV = "evidence"
_ESTIMATE = EvidenceLabel.ANALYTICAL_ESTIMATE.value
_SCREENING = EvidenceLabel.STRUCTURAL_SCREENING.value
_INPUT = EvidenceLabel.USER_INPUT.value

# The architecture screen has its own, older vocabulary; the report speaks the
# evidence language, so the two are mapped here rather than in every caller.
_FIDELITY_EVIDENCE = {
    "SCREENING_ONLY": _ESTIMATE,
    "ONE_DIMENSIONAL": EvidenceLabel.ONE_DIMENSIONAL_SIMULATION.value,
    "BEM": EvidenceLabel.BEM_SIMULATION.value,
}


def _labels_for(scores) -> list:
    out = []
    for s in scores or []:
        fidelity = s.get("fidelity")
        if fidelity:
            out.append(_FIDELITY_EVIDENCE.get(str(fidelity).strip(), fidelity))
    return out


def _badge(labels) -> str:
    """The badge for the weakest of ``labels``: one number, its honest source."""
    return short_label(weakest(*(labels or [_ESTIMATE])))


def _claim_evidence(labels) -> str:
    """How a summary may word the evidence behind its comparison.

    A closed-form source is an estimate and never a result; a 1-D run is a 1-D
    result, and says so (Phase 1 Task 9).
    """
    low = weakest(*(labels or [_ESTIMATE]))
    if low in (_INPUT, _ESTIMATE, _SCREENING):
        return "an estimate from closed-form inputs, not a simulated result"
    return f"on {short_label(low)} results only"


def _fsig(v, nd=3):
    if v is None:
        return "n/a"
    try:
        return f"{float(v):.{nd}f}"
    except (TypeError, ValueError):
        return str(v)


def _cell(v):
    """A table cell: a limit the user did not answer reads "unknown", not "None".

    A float is printed with six significant figures: a value computed from the
    definition otherwise shows binary noise (``1.0000000000000002``) beside a
    number the user typed (HORN-69).
    """
    if v is None:
        return "unknown"
    if isinstance(v, float):
        return f"{v:.6g}"
    return str(v)


def _excursion_lines(a: dict) -> list[str]:
    """Section 18.1: the gate at the amplifier voltage, the warning, the DSP.

    The gate is voltage limited (the JP150's PBTL channel doubles current, not
    voltage), so the report names the voltage first and the power beside it.  It
    also says whether that power used the nominal impedance or ``Re`` (D2).
    """
    if not a or a.get("drive_vrms") is None:
        return ["### 18.1 Excursion safety at the amplifier voltage", "",
                "* no excursion analysis was stored for this run.", ""]
    v = a["drive_vrms"]
    z = a.get("z_nominal_ohm") or 0.0
    power = a.get("power_w")
    source = ("the driver's nominal impedance" if a.get("z_source") == "nominal_impedance"
              else "Re, because the driver file has no nominal impedance")
    L = ["### 18.1 Excursion safety at the amplifier voltage", "",
         f"* gate drive: {v:.1f} V rms (about {power:.0f} W into {z:g} ohm, {source});"]
    if a.get("amp_max_vrms") is None:
        L.append("* set `simulation.amp_max_vrms` to the amplifier's maximum output "
                 "voltage: the gate otherwise runs at the simulation voltage, which "
                 "is not a safety limit;")
    if a.get("amp_power_w") is not None:
        L.append(f"* amplifier label: {a['amp_power_w']:.0f} W, reported only: the "
                 "PBTL channel doubles current, not voltage, so the voltage is "
                 "the limit;")
    band = (f"full range {a['band_hz'][0]:.0f}-{a['band_hz'][1]:.0f} Hz"
            if a["band"] == "full" else
            f"passband {a['band_hz'][0]:.0f}-{a['band_hz'][1]:.0f} Hz")
    hp = a.get("highpass")
    filt = (f"with the DSP high-pass (Butterworth order {int(hp['order'])} at "
            f"{float(hp['fc_hz']):.1f} Hz)" if hp else
            "without a high-pass (none is configured)")
    verdict = "passes" if a.get("ok") else "FAILS"
    if a.get("xmax_one_way_peak_mm") is None:
        L.append("* Xmax is unknown, so the gate cannot pass (safety-critical);")
    elif a.get("peak_hz") is None:
        L.append("* the band lies outside the simulated range, so the gate cannot "
                 "be evaluated;")
    else:
        L.append(f"* {band} {filt}: peak travel {a['peak_mm']:.2f} mm at "
                 f"{a['peak_hz']:.1f} Hz vs Xmax "
                 f"{a['xmax_one_way_peak_mm']:.2f} mm one-way peak: **{verdict}**;")
        if a.get("full_range_exceeds_from_hz") is not None:
            L.append(f"* the same voltage over the full range without the high-pass "
                     f"exceeds Xmax from {a['full_range_exceeds_from_hz']:.1f} Hz "
                     f"(worst {a['full_range_peak_mm']:.2f} mm at "
                     f"{a['full_range_peak_hz']:.1f} Hz): warning only, not a "
                     "failure;")
        else:
            L.append(f"* the same voltage over the full range without the high-pass "
                     f"stays inside Xmax (worst {a['full_range_peak_mm']:.2f} mm at "
                     f"{a['full_range_peak_hz']:.1f} Hz): no warning;")
    rec = a.get("highpass_recommendation") or []
    grid = a.get("grid_hz") or []
    feasible = [r for r in rec if r.get("feasible", True)]
    infeasible = [r for r in rec if not r.get("feasible", True)]
    if feasible:
        parts = [f"order {int(r['order'])} at {r['fc_hz']:.1f} Hz "
                 f"(peak {r['peak_mm']:.2f} mm)" for r in feasible]
        line = ("* recommended DSP high-pass (JP150 / ADAU1452 biquads): "
                + ", ".join(parts))
        if grid and all(abs(float(r["fc_hz"]) - grid[0]) < 0.05 for r in feasible):
            line += (f". The whole simulated range {grid[0]:.0f}-{grid[1]:.0f} Hz "
                     "already meets Xmax, so no high-pass cut is needed at this "
                     "voltage")
        L.append(line + ";")
    if infeasible:
        # a corner that does not keep the driver safe is not a recommendation
        top = (grid[1] if len(grid) > 1
               else max(float(r["fc_hz"]) for r in infeasible))
        orders = " and ".join(f"order {int(r['order'])}" for r in infeasible)
        L.append(f"* for {orders}: no corner up to {top:.1f} Hz keeps travel "
                 f"inside Xmax at {v:.1f} V rms; lower amp_max_vrms;")
    if not rec:
        L.append("* no DSP high-pass recommendation (Xmax is unknown, so there is "
                 "nothing to work against);")
    max_spl = a.get("spl_max_within_xmax_db")
    if max_spl is not None:
        mean_label = ("full-range mean" if a.get("band") == "full"
                      else "passband mean")
        L.append(f"* loudest on-axis level at this voltage with excursion at or "
                 f"below Xmax: {max_spl:.1f} dB at "
                 f"{a['spl_max_within_xmax_hz']:.1f} Hz ({mean_label} "
                 f"{a['spl_mean_db']:.1f} dB);")
    L += [""]
    return L


def render(ctx: dict) -> str:
    L = []
    p = ctx["params"]
    master = ctx.get("master")
    fz = ctx.get("feasibility")
    run_id = ctx.get("run_id", "?")
    best_folded = ctx.get("best_folded")
    best_overall = ctx.get("best_overall")
    scores = ctx.get("scores", [])
    L += [f"# HornFlow design report - {p.project}", "",
          f"run id: `{run_id}`  ",
          f"schema: `{ctx.get('schema_version')}`  ",
          f"input: `{ctx.get('input_rel') or Path(str(p.source_path)).name}`", ""]

    # 1 -------------------------------------------------------------------
    L += ["## 1. Executive decision", ""]
    feasible_scores = [s for s in (scores or []) if s.get("feasible")]
    # The claim compares the leaders, so its evidence is the weakest of those
    # two, not of every candidate that happened to be screened (Task 9).
    compared = feasible_scores[:2] or ([best_overall] if best_overall else [])
    labels = _labels_for(compared)
    badge = _badge(labels)
    claim = _claim_evidence(labels)
    if best_folded:
        L.append(f"* **Best folded horn:** `{best_folded.family}` "
                 f"(fold `{best_folded.fold_id}`), valid={best_folded.valid} "
                 f"[{badge}].")
    else:
        L.append(f"* **Best folded horn:** none produced [{badge}].")
    decisive = ctx.get("decisive_winner", _decisive_winner(scores))
    if best_overall:
        feasible = [s for s in scores if s.get("feasible")]
        if not feasible:
            L.append("* **Best overall architecture:** none - no feasible candidate "
                     f"passed the hard gates, so there is nothing to recommend "
                     f"[{badge}].")
        elif decisive is None:
            top = sorted(feasible, key=lambda s: -(s.get("raw_score") or 0.0))[:2]
            names = [s.get("display_name") for s in top] + ["", ""]
            L.append(f"* **Preference pick:** {best_overall.get('display_name')} "
                     f"(`{best_overall.get('architecture_id')}`, "
                     f"{best_overall.get('fidelity')}); no acoustic winner: "
                     f"{names[0]} and {names[1]} score within "
                     f"{_TIE_TOLERANCE_POINTS} points, so this pick is listed first "
                     f"by preference only [{badge}].")
            L.append(f"* Reasons: weighted score {_fsig(best_overall.get('score'))} "
                     f"(mean SPL {_fsig(best_overall.get('spl_mean_db'),1)} dB, "
                     f"variation {_fsig(best_overall.get('spl_variation_db'),1)} dB), "
                     f"{claim} [{badge}].")
        else:
            L.append(f"* **Best overall architecture:** {best_overall.get('display_name')} "
                     f"(`{best_overall.get('architecture_id')}`, "
                     f"{best_overall.get('fidelity')}) [{badge}], {claim}.")
            L.append(f"* Reasons: weighted score {_fsig(best_overall.get('score'))} "
                     f"(mean SPL {_fsig(best_overall.get('spl_mean_db'),1)} dB, "
                     f"variation {_fsig(best_overall.get('spl_variation_db'),1)} dB) "
                     f"[{badge}].")
            if best_overall.get("architecture_id") == "folded_horn" == decisive:
                L.append(f"* The folded horn is also the best overall design here "
                         f"[{badge}].")
            else:
                L.append("* The folded horn is **not** the best overall design for these "
                         f"constraints; both results are reported below [{badge}].")
    L += ["", "_Evidence: see the labels on every table (USER_INPUT, "
          "ANALYTICAL_ESTIMATE, ONE_DIMENSIONAL_SIMULATION, BEM_SIMULATION)._", ""]

    # 2 -------------------------------------------------------------------
    L += ["## 2. Input audit", "", "| item | value | unit | status |", "| --- | --- | --- | --- |"]
    for c in ctx.get("constraints", []):
        L.append(f"| {c.name} | {_cell(c.value)} | {c.unit} | {c.status} |")
    L += [""]

    # 3 -------------------------------------------------------------------
    L += ["## 3. Limit-impact table", "",
          limit_impact.to_markdown(ctx.get("limit_impacts", [])), ""]

    # 4 -------------------------------------------------------------------
    L += ["## 4. Feasibility diagnosis", "",
          f"Evidence: **{getattr(fz, 'evidence', 'ANALYTICAL_ESTIMATE')}**", ""]
    if fz:
        L += [f"* wavelengths: " + ", ".join(
            f"{k} {v*1e3:.0f} mm" for k, v in fz.wavelengths_m.items()),
              f"* quarter/half wave @f_low: {fz.quarter_wave_m*1e3:.0f} / "
              f"{fz.half_wave_m*1e3:.0f} mm",
              f"* mouth k*rm @f_low: {fz.krm_at_flow:.2f} "
              f"({'adequate' if fz.mouth_adequate else 'small'})",
              f"* displacement-limited SPL: {_fsig(fz.displacement_spl_db,1)} dB",
              f"* thermal-limited SPL: {_fsig(fz.thermal_spl_db,1)} dB",
              f"* throat compression Sd/St: {fz.throat_compression:.2f} "
              f"({fz.compression_note})",
              f"* **limiting factors:** {', '.join(fz.limiting_factors) or 'none'}"]
        L += feasibility_rating_lines(fz, getattr(ctx.get("params"), "driver", None))
        if fz.rejected:
            L.append("* **rejected combos:** " + "; ".join(fz.rejected))
    L += [""]

    # 5 -------------------------------------------------------------------
    L += ["## 5. Architecture comparison", "",
          "| architecture | fidelity | feasible | mean SPL (dB) | variation (dB) | "
          "score | implementation |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for s in scores:
        L.append(f"| {s['display_name']} | {s['fidelity']} | {s['feasible']} | "
                 f"{_fsig(s.get('spl_mean_db'),1)} | {_fsig(s.get('spl_variation_db'),1)} | "
                 f"{_fsig(s.get('score'))} | {s.get('implementation')} |")
    L += ["", "_SCREENING_ONLY architectures cannot defeat a simulated candidate "
          "without a warning (see the critic findings). " + "_", ""]
    L += [_render_sections(ctx)]
    return "\n".join(L)


def feasibility_rating_lines(fz, driver) -> list:
    """The report's two lines about the thermal rating and the limit that binds.

    A driver's rating comes from its official data sheet, and the source travels
    with it (HORN-47); a driver with no rating is an unknown thermal limit, never
    a silent pass.
    """
    rating = getattr(driver, "thermal_power", None)
    source = getattr(driver, "thermal_power_source", None)
    if rating:
        lines = [f"* thermal rating: {float(rating):g} W rms"
                 + (f" ({source});" if source else ";")]
    else:
        lines = ["* thermal rating: the driver declares none, so the thermally "
                 "limited output stays unknown;"]
    factors = getattr(fz, "limiting_factors", []) or []
    binds = ("displacement" if "displacement-limited" in factors
             else "thermal" if "thermally-limited" in factors
             else "not decided")
    lines.append(f"* limit that binds: **{binds}**;")
    return lines


def render_uncertainties(validation) -> str:
    """Section 19, rebuilt from the stored validation record alone.

    The rest of the report is the run's; after a BEM import or a recorded decision
    only this section can have changed, so the app refreshes it in place instead
    of leaving "pending" in a report that is now decided (audit S10, S12).
    """
    v = validation if isinstance(validation, dict) else {}
    three = v.get("three_d") or {}
    L = ["## 19. Uncertainties", ""]

    if (three.get("status") == "passed" or three.get("cases")) and not three_d_matches_design(v):
        L += ["* 3-D check: **design not verified**; this older result cannot be "
              "matched to the displayed design;"]
    elif three.get("status") == "passed" or three.get("cases"):
        L += [f"* 3-D check: **{three.get('badge') or three.get('state')}** from the "
              "headless BEM solve"
              + (f" ({three.get('solver')} {three.get('solver_version')});"
                 if three.get("solver") else ";"),
              f"* solved at {three.get('drive_v')} V rms, {three.get('distance_m')} m; "
              "the field map and the event figures beside it are its own;"]
    else:
        L += ["* 3-D check: **not run yet** (the headless solve is the only 3-D "
              "evidence; run it with `python3 run_pipeline.py --bem-3d` or from the "
              "app);"]
    decision = _decision_in_force(v)
    if decision:
        why = f" ({decision['reason']})" if decision.get("reason") else ""
        L.append(f"* decision recorded: **{decision.get('kind')}** by "
                 f"{decision.get('actor') or 'the owner'} at {decision.get('utc')}{why};")
    L += ["* SCREENING_ONLY box architectures use T/S analytical estimates, not "
          "simulations;",
          "* printed/plywood mass figures are geometric estimates, not weighed.",
          ""]
    return "\n".join(L)


def _decision_in_force(validation) -> dict | None:
    """The decision in force, read by the one reader the app also uses (S8)."""
    from ..workflow.decisions import last_decision

    return last_decision(validation)


def replace_uncertainties(report_text: str, validation) -> str:
    """Swap section 19 of an existing report for the one ``validation`` implies."""
    start = report_text.find("## 19. Uncertainties")
    if start < 0:
        return report_text
    body = render_uncertainties(validation)
    end = report_text.find("\n## ", start + 1)
    if end < 0:
        return report_text[:start] + body
    return report_text[:start] + body + "\n" + report_text[end + 1:]


def _render_sections(ctx: dict) -> str:
    L = []
    master = ctx.get("master")
    best_folded = ctx.get("best_folded")
    folds = ctx.get("fold_candidates", [])
    runs = ctx.get("runs", {})
    gates = ctx.get("gates", [])

    L += ["## 6. Best folded-horn result", ""]
    if best_folded:
        L += [f"* family: **{best_folded.family}**, fold id `{best_folded.fold_id}`",
              f"* centreline length: {best_folded.centreline.length:.3f} m",
              f"* bends: {len(best_folded.bends)}",
              f"* area-law RMS error vs master: {best_folded.area_report.rms:.4f}, "
              "measured from the body mesh",
              f"* packaging: bbox {best_folded.packaging['bbox_w_m']:.2f} x "
              f"{best_folded.packaging['bbox_h_m']:.2f} x "
              f"{best_folded.packaging['bbox_d_m']:.2f} m, "
              f"eta_pack {best_folded.packaging['eta_pack']:.3f}, "
              f"mass {best_folded.packaging['mass_kg']:.1f} kg",
              f"* active constraints: "
              f"{', '.join(g.name for g in gates if not g.passed) or 'none'}"]
    else:
        L.append("* no valid folded candidate was produced")
    L += [""]

    L += ["## 7. Best overall result", ""]
    for s in ctx.get("scores", [])[:3]:
        L.append(f"* {s['display_name']} ({s['architecture_id']}) - fidelity "
                 f"{s['fidelity']}, score {_fsig(s.get('score'))}, "
                 f"mean {_fsig(s.get('spl_mean_db'),1)} dB, variation "
                 f"{_fsig(s.get('spl_variation_db'),1)} dB")
    L += [""]

    L += ["## 8. Ideal unfolded profile (the reference)", ""]
    if master:
        sts = master.area_law.evaluate([0, master.length/4, master.length/2,
                                        3*master.length/4, master.length]) * 1e4
        L += [f"* profile: {master.profile}, throat {master.throat_area*1e4:.0f} cm^2, "
              f"mouth {master.mouth_area*1e4:.0f} cm^2, ratio {master.area_ratio:.1f}",
              f"* path L: {master.length:.3f} m, aspect {master.aspect}, "
              f"boundary {master.boundary}",
              "* areas at 0/25/50/75/100 % [cm^2]: " + ", ".join(f"{s:.0f}" for s in sts)]
    L += [""]

    L += ["## 9. Fold candidate comparison", "",
          "| family | R (m) | valid | L (m) | bends | area RMS | eta_pack | mass (kg) |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for f in folds:
        L.append(f"| {f.family} | {_fsig(f.metadata.get('requested_R_m','-'))} | "
                 f"{f.valid} | {f.centreline.length:.3f} | {len(f.bends)} | "
                 f"{f.area_report.rms:.4f} | {f.packaging['eta_pack']:.3f} | "
                 f"{f.packaging['mass_kg']:.1f} |")
    L += [""]

    L += ["## 10. Bend-analysis table", ""]
    if best_folded and best_folded.bends:
        L += ["| s0-s1 (m) | angle (deg) | R (m) | inner (m) | width (m) | severity | "
              "path diff (mm) | phase skew (deg) | transverse (Hz) | risk | construction |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for b in best_folded.bends:
            L.append(f"| {b.s0:.2f}-{b.s1:.2f} | {b.angle_rad*57.2958:.1f} | "
                     f"{b.radius_m:.3f} | {b.inner_radius_m:.3f} | {b.duct_width_m:.3f} | "
                     f"{b.severity:.3f} | {b.path_diff_m*1e3:.1f} | {b.phase_skew_deg:.1f} | "
                     f"{b.transverse_mode_hz:.0f} | {b.risk} | {b.construction} |")
        L.append("\n_Phase skew is a screening metric, not a substitute for field simulation._")
        L.append("_The inner radius is measured at the widest station through the bend, "
                 "the same rule the live check uses; the width column is the mean (HORN-209)._")
    else:
        L.append("* no bends (straight reference).")
    L += [""]

    L += ["## 11. Acoustic simulation comparison", ""]
    for cid, r in runs.items():
        m = r.metrics or {}
        L.append(f"* `{cid}` ({r.solver} {r.solver_version}, {r.fidelity}): "
                 f"mean {_fsig(m.get('spl_mean_db'),1)} dB, "
                 f"variation {_fsig(m.get('spl_variation_db'),1)} dB, "
                 f"Zmin {_fsig(m.get('ze_min_ohm'),2)} ohm, "
                 f"excursion {_fsig(m.get('excursion_rms_mm'),3)} mm rms / "
                 f"{_fsig(m.get('excursion_peak_mm'),3)} mm peak")
    L += _radiation_lines(ctx)
    L += [""]
    L += [_render_tail(ctx)]
    return "\n".join(L)


def _radiation_words(opening: float) -> str:
    """The Stage 1 radiation condition in words, from the solid angle / pi."""
    if opening >= 4.0:
        return "free space (no ground, 4 pi)."
    if opening == 2.0:
        return ("ground placement approximated as half space (piston in an "
                "infinite baffle, pressure doubled).")
    if opening == 1.0:
        return "quarter space (a floor and one wall, pressure four times free space)."
    if opening == 0.5:
        return ("eighth space (a floor and two walls, a corner, pressure eight "
                "times free space).")
    return f"solid angle {opening:g} pi."


def _radiation_lines(ctx: dict) -> list:
    """How the mouth radiates: the Stage 1 model text, then the 3.8 cases.

    Stage 1 keeps the half-space approximation (D7); the 3-D cases are the
    evidence about it, and they carry the badge the oracle record gives them.
    The solid angle a definition carries is printed as the space it names: free
    space, half space, quarter space or eighth space.
    """
    sim = getattr(ctx.get("params"), "simulation", None)
    opening = float(getattr(sim, "opening", 2.0) or 2.0)
    lines = [f"* Stage 1 radiation condition: {_radiation_words(opening)}"]
    validation = ctx.get("validation") or {}
    three_d = validation.get("three_d") or {}
    comparison = three_d.get("comparison") or {}
    if not comparison or not three_d_matches_design(validation):
        return lines
    band = comparison.get("band_hz") or [0.0, 0.0]
    lines.append(
        f"* 3-D ground by image against free-standing, one mesh for both: "
        f"{comparison['mean_spl_diff_db']:+.1f} dB mean at the mic over "
        f"{band[0]:.0f} to {band[1]:.0f} Hz, "
        f"{comparison['mean_z_diff_db']:+.1f} dB on the throat impedance. "
        f"{comparison['badge']}.")
    offset = comparison.get("offset") or {}
    reason = (offset.get("reason")
              or "the offset against the 1-D model is recorded with no tolerance set on it")
    lines.append(f"* The {offset.get('question', '-8.6 dB offset')} is not decided: "
                 f"{reason}.")
    return lines


def _render_tail(ctx: dict) -> str:
    L = []
    variants = ctx.get("variants", [])
    sens = ctx.get("sensitivity", [])
    critic = ctx.get("critic", [])
    gates = ctx.get("gates", [])
    viz_files = ctx.get("viz_files", {})
    best_folded = ctx.get("best_folded")

    L += ["## 12. Interactive 3D visualization", ""]
    if viz_files:
        L += [f"* open **`{viz_files['viewer'].name}`** in a browser (offline, no server) - "
              "orbit/pan/zoom, transparent + cutaway modes, centreline and area stations",
              f"* raw scene: `{viz_files['glb'].name}` (glTF 2.0 binary; also opens in any "
              "glTF viewer, Blender, Windows 3D Viewer)"]
    else:
        L.append("* not generated")
    L += ["* acoustic fields (VTU) are a documented deferred stub until 3-D data exists", ""]

    L += ["## 13. Constraint sensitivity", "",
          "Evidence: **ONE_DIMENSIONAL_SIMULATION**", "",
          "| limit | stricter | relaxed | d mean SPL | d variation | d cutoff | "
          "d excursion | d envelope | geometry moved (relaxed) | "
          "no effect (stricter, relaxed) |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for rec in sens:
        d = rec.get("delta_relaxed", {})
        L.append(f"| {rec['limit']} | {_case(rec['stricter'])} | {_case(rec['relaxed'])} | "
                 f"{_fsig(d.get('spl_mean_db_delta'),2)} | "
                 f"{_fsig(d.get('spl_variation_db_delta'),2)} | "
                 f"{_fsig(d.get('cutoff_minus3db_hz_delta'),1)} | "
                 f"{_fsig(d.get('excursion_peak_mm_delta'),4)} | "
                 f"{_fsig(d.get('envelope_m3_delta'),4)} | "
                 f"{_geometry_moved(rec['relaxed'])} | {_no_effect_text(rec)} |")
    notes = [f"`{r['limit']}`: {r['note']}" for r in sens if r.get("note")]
    if notes:
        L += ["", "* " + "; ".join(notes) + "."]
    L += ["", "_d = relaxed - base. Do not relax a limit unless the benefit is "
          "meaningful._", ""]

    geometry_note = manufacturing_geometry_note(ctx.get("validation"))
    L += ["## 14. 3D-print variant", ""]
    if geometry_note:
        L += [f"* {geometry_note}", ""]
    L += _variant_block(_by_method(variants, "additive"))
    L += ["## 15. Plywood variant", ""]
    L += _variant_block(_by_method(variants, "plywood"))

    L += ["## 16. Structural screening", "",
          "Evidence: **STRUCTURAL_SCREENING** (first-order screen, not FEA)", "",
          "* unsupported span (max mouth dimension) and brace spacing must be checked "
          "against panel thickness before build;",
          "* driver-mount and mouth-edge stiffness should be reinforced for a mouth "
          "this large;",
          "* centre of mass and stability: keep the driver low and central in the fold.",
          ""]

    L += ["## 17. Build risks", ""]
    risks = []
    if best_folded:
        risks.append(f"{len(best_folded.bends)} bend(s) require wall-collision and "
                     "air-tightness care" if best_folded.bends else "no bends")
    for v in variants:
        risks += [f"{v.method}: {w}" for w in v.warnings]
    for txt in (risks or ["none identified"]):
        L.append(f"* {txt}")
    L += [""]

    L += ["## 18. Validation status", "", "| gate | passed | detail | evidence |",
          "| --- | --- | --- | --- |"]
    for g in gates:
        L.append(f"| {g.name} | {g.passed} | {g.detail} | {g.evidence} |")
    L += [""]
    L += _excursion_lines(ctx.get("excursion") or {})

    L.append(render_uncertainties(ctx.get("validation")))

    L += ["## 20. Next measurements / experiments", "",
          "* run the headless 3-D check on the folded candidate (`--bem-3d`), and read "
          "its badge beside the numbers it produced;",
          "* measure the assembled horn's impedance and on-axis response;",
          "* confirm print wall/clearance settings reproduce the modelled acoustic surface.",
          ""]

    L += ["## Appendix A - independent critic", ""]
    for f in critic:
        mark = "PASS" if f.passed else f.severity.upper()
        L.append(f"* [{mark}] {f.check}: {f.detail}")
    L += [""]
    return "\n".join(L)


_CASE_META = ("metrics", "factor", "geometry_changed", "no_effect")


def _case(d: dict) -> str:
    vals = {k: v for k, v in d.items() if k not in _CASE_META}
    return ", ".join(f"{k.split('.')[-1]}={v}" for k, v in vals.items())


def _geometry_moved(case: dict) -> str:
    """The geometry the case actually moved, or 'none'."""
    moved = {k: v for k, v in (case.get("geometry_changed") or {}).items() if v}
    return ", ".join(f"{k}={v:g}" for k, v in moved.items()) or "none"


def _no_effect_text(rec: dict) -> str:
    """Whether each case moved no reported metric: 'stricter, relaxed'."""
    return ", ".join(str(rec[c].get("no_effect")).lower()
                     for c in ("stricter", "relaxed"))


def _by_method(variants, method):
    for v in variants:
        if v.method == method:
            return v
    return None


def _variant_block(v) -> list:
    if v is None:
        return ["* not generated", ""]
    L = [f"* variant `{v.variant_id}` - valid={v.valid}"]
    for k, val in v.metrics.items():
        L.append(f"* {k}: {val}")
    if v.panels:
        L.append(f"* panels/parts: {len(v.panels)}")
    for w in v.warnings:
        L.append(f"* WARNING: {w}")
    if v.deferred:
        L.append(f"* deferred formats: {', '.join(v.deferred)} (see .DEFERRED.txt notes)")
    L += [""]
    return L

