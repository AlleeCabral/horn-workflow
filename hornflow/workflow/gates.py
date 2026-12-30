"""Hard rejection gates.

These are evaluated BEFORE scoring.  A high weighted score cannot rescue a
candidate that fails a hard gate.

The excursion gate answers decision D2 (audit P8, P9): the drive level is the
amplifier's maximum output voltage (the JP150's bass channel is PBTL into one
4 ohm driver, so it is voltage limited), the band is the passband with the DSP
high-pass applied, and the same voltage over the full range without the high-pass
is reported as a warning, never as a failure.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

import numpy as np

from ..domain.excursion import excursion_gate, rms_to_peak


@dataclass
class GateResult:
    name: str
    passed: bool
    detail: str = ""
    evidence: str = ""
    status: str = ""            # "passed" | "failed" | "warning" | "skipped"
    measurement: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.status:
            self.status = "passed" if self.passed else "failed"

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------- #
#  the excursion gate (decision D2)
# --------------------------------------------------------------------------- #
GATE_NAME = "excursion<=Xmax"
FULL_RANGE_GATE_NAME = "excursion<=Xmax full range (no high-pass)"


def gate_impedance(driver) -> tuple[float, str]:
    """The load the reported power is computed into, and which value was used.

    The gate runs at a voltage, so the power is only a label next to it:
    ``P = V^2 / Z``.  ``Z`` is the data-sheet nominal impedance; a driver file
    without one falls back to ``Re``, and the report says which one it used (D2).
    """
    if driver.nominal_impedance is not None:
        return float(driver.nominal_impedance), "nominal_impedance"
    return float(driver.Re), "Re"


def excursion_analysis(params, runs, *, result=None) -> dict:
    """Everything the excursion gate reports, computed once (decision D2).

    The solver runs at ``simulation.voltage``; the gate is evaluated at
    ``simulation.gate_voltage`` (the amplifier's maximum output voltage) by
    scaling the rms travel, because the model is linear in drive level.  A
    configured high-pass multiplies the travel by its magnitude.  The full-range
    comparison without the high-pass rides in the same dict, so state.json and
    the report never recompute either verdict.
    """
    from ..physics.highpass import highpass_response, recommend_highpass

    sim = params.simulation
    drv = params.driver
    v_gate = float(sim.gate_voltage)
    z_ohm, z_source = gate_impedance(drv)
    xmax_peak = drv.Xmax_one_way_peak
    hp = dict(sim.highpass) if sim.highpass else None
    analysis = {
        "drive_vrms": v_gate,
        "power_w": (v_gate ** 2 / z_ohm) if z_ohm > 0.0 else None,
        "z_nominal_ohm": z_ohm,
        "z_source": z_source,
        "band": sim.gate_band,
        "band_hz": [float(params.target.f_low), float(params.target.f_high)],
        "grid_hz": None,
        "highpass": hp,
        "sim_voltage": float(sim.voltage),
        # A level means nothing without the distance it was taken at, so the one
        # number every headline is read at travels with the analysis (whole-phase
        # review, item 4).
        "observation_distance_m": float(getattr(sim, "observation_distance", 1.0)
                                        or 1.0),
        "amp_max_vrms": None if sim.amp_max_vrms is None else float(sim.amp_max_vrms),
        "amp_power_w": None if sim.amp_power_w is None else float(sim.amp_power_w),
        "peak_mm": None, "peak_hz": None,
        "xmax_one_way_peak_mm": None if xmax_peak is None else xmax_peak * 1e3,
        "xmax_convention": drv.Xmax_convention,
        "ok": False,
        "full_range_peak_mm": None, "full_range_peak_hz": None,
        "full_range_exceeds_from_hz": None, "full_range_ok": None,
        "spl_mean_db": None, "spl_max_within_xmax_db": None,
        "spl_max_within_xmax_hz": None,
        "highpass_recommendation": [],
        "runs": len(runs),
    }
    if not runs:
        return analysis

    f = np.asarray(runs[0].frequency_hz, dtype=float)
    for run in runs:
        grid = np.asarray(run.frequency_hz, dtype=float)
        if grid.shape != f.shape or not np.allclose(grid, f, rtol=0.0, atol=1e-9):
            raise ValueError("the simulation runs do not share one frequency grid")
    if sim.gate_band == "full":
        analysis["band_hz"] = [float(f[0]), float(f[-1])]
    analysis["grid_hz"] = [float(f[0]), float(f[-1])]
    band_lo, band_hi = analysis["band_hz"]
    mask = (f >= band_lo) & (f <= band_hi)
    hp_resp = (highpass_response(f, hp["fc_hz"], int(hp["order"]))
               if hp is not None else None)

    if mask.any():
        (ok, peak_band, limit, _detail), run_w, scale_w = _band_verdicts(
            params, runs, mask, hp_resp)
        travel = np.abs(np.asarray(run_w.excursion_rms_m, dtype=float)) * scale_w
        travel_gate = travel * np.abs(hp_resp) if hp_resp is not None else travel
        i_peak = int(np.argmax(np.where(mask, travel_gate, -np.inf)))
        analysis.update({
            "ok": bool(ok),
            "peak_mm": peak_band * 1e3,
            "peak_hz": float(f[i_peak]),
        })
    else:
        # the band lies outside the simulated grid: the passband gate cannot be
        # evaluated and must not read as a pass, but the full-range check and the
        # DSP recommendation do not need the band
        _verdict, run_w, scale_w = _worst_run(params, runs)
        travel = np.abs(np.asarray(run_w.excursion_rms_m, dtype=float)) * scale_w
        limit = None
        analysis.update({"ok": False, "band_hz": [float(f[0]), float(f[-1])],
                         "peak_mm": None, "peak_hz": None})

    ok_full, peak_full, limit_full, _ = excursion_gate(
        run_w.excursion_rms_m, xmax_m=drv.Xmax,
        xmax_convention=drv.Xmax_convention, scale=scale_w)
    above = (rms_to_peak(travel) > limit_full) if xmax_peak is not None else None
    analysis.update({
        "full_range_ok": bool(ok_full),
        "full_range_peak_mm": peak_full * 1e3,
        "full_range_peak_hz": float(f[int(np.argmax(travel))]),
        "full_range_exceeds_from_hz": (float(f[int(np.argmax(above))])
                                       if above is not None and above.any() else None),
    })
    analysis.update(_spl_budget(run_w, scale_w, hp_resp, mask, limit, f)
                    if xmax_peak is not None and mask.any() else {})
    analysis["highpass_recommendation"] = (
        recommend_highpass(params, v_gate, result=result)
        if xmax_peak is not None else [])
    return analysis


def _worst_run(params, runs, mask=None, response=None):
    """The run with the worst peak travel, with its verdict and scale.

    ``mask=None`` compares the full range, which is what the warning needs when
    the configured band cannot be evaluated at all.
    """
    v_gate = float(params.simulation.gate_voltage)
    drv = params.driver
    worst = None
    for run in runs:
        scale = v_gate / float(run.drive_voltage_v)
        verdict = excursion_gate(run.excursion_rms_m, xmax_m=drv.Xmax,
                                 xmax_convention=drv.Xmax_convention,
                                 mask=mask, scale=scale, response=response)
        if worst is None or verdict[1] > worst[0][1]:
            worst = (verdict, run, scale)
    return worst


def _band_verdicts(params, runs, mask, hp_resp):
    """The worst band verdict across the runs, with the run and its scale."""
    return _worst_run(params, runs, mask=mask, response=hp_resp)


def _spl_budget(run, scale, hp_resp, mask, limit, f) -> dict:
    """On-axis SPL at the gate voltage, and its Xmax-limited maximum.

    The second number is the useful one at an event: how loud this power can be
    without the drive being cut at that frequency.  Target loudness is not a
    limit and is not used here.
    """
    spl = np.asarray(run.spl_db, dtype=float) + 20.0 * math.log10(scale)
    if hp_resp is not None:
        spl = spl + 20.0 * np.log10(np.maximum(np.abs(hp_resp), 1e-12))
    travel = np.abs(np.asarray(run.excursion_rms_m, dtype=float)) * scale
    peak_at_f = rms_to_peak(travel)
    allowed = np.where(peak_at_f > 0.0, limit / peak_at_f, np.inf)
    limited = spl + 20.0 * np.log10(np.minimum(1.0, allowed))
    band, band_limited = spl[mask], limited[mask]
    if not band.size:
        return {"spl_mean_db": None, "spl_max_within_xmax_db": None,
                "spl_max_within_xmax_hz": None}
    i = int(np.argmax(band_limited))
    return {"spl_mean_db": float(np.mean(band)),
            "spl_max_within_xmax_db": float(band_limited[i]),
            "spl_max_within_xmax_hz": float(f[mask][i])}


def _excursion_measurement(a: dict) -> dict:
    """The measurement block every consumer reads: voltage, power, band, peak."""
    return {key: a.get(key) for key in (
        "drive_vrms", "power_w", "band", "highpass", "peak_mm",
        "xmax_one_way_peak_mm", "peak_hz", "band_hz", "z_nominal_ohm", "z_source")}


def _excursion_gate(a: dict) -> GateResult:
    """The pass/fail gate: the passband at the amplifier voltage, with the DSP."""
    meas = _excursion_measurement(a)
    if a.get("xmax_one_way_peak_mm") is None:
        return GateResult(GATE_NAME, False, "Xmax unknown (safety-critical)",
                          "USER_INPUT", measurement=meas)
    if a.get("peak_hz") is None:
        return GateResult(GATE_NAME, False,
                          "the band lies outside the simulated range, so the gate "
                          "cannot be evaluated", "ONE_DIMENSIONAL_SIMULATION",
                          measurement=meas)
    hp = a.get("highpass")
    label = "full range" if a["band"] == "full" else "passband"
    band = f"{label} {a['band_hz'][0]:.0f}-{a['band_hz'][1]:.0f} Hz"
    filt = (f" with the DSP high-pass (order {int(hp['order'])} at "
            f"{float(hp['fc_hz']):.1f} Hz)" if hp else " without a high-pass")
    detail = (f"driven at {a['drive_vrms']:.1f} V rms over the {band}{filt}; "
              f"peak travel {a['peak_mm']:.3f} mm at {a['peak_hz']:.1f} Hz vs "
              f"Xmax {a['xmax_one_way_peak_mm']:.2f} mm one-way peak "
              f"(declared as {a['xmax_convention'].replace('_', '-')})")
    return GateResult(GATE_NAME, bool(a["ok"]), detail,
                      "ONE_DIMENSIONAL_SIMULATION", measurement=meas)


def _full_range_warning(a: dict) -> GateResult:
    """The same voltage over the full range without the high-pass: a warning.

    The measurement is the full-range one, not the passband's: the band is the
    simulated grid, the peak is the unfiltered full-range peak, and no high-pass
    is in line.  A reader that summed the two gates would otherwise count the
    passband peak twice.
    """
    meas = _excursion_measurement(a)
    meas["band"] = "full"
    meas["band_hz"] = a.get("grid_hz")
    meas["peak_mm"] = a.get("full_range_peak_mm")
    meas["peak_hz"] = a.get("full_range_peak_hz")
    meas["highpass"] = None
    if a.get("full_range_peak_mm") is None:
        return GateResult(FULL_RANGE_GATE_NAME, True,
                          "no simulated range to check", "ONE_DIMENSIONAL_SIMULATION",
                          status="skipped", measurement=meas)
    if a.get("xmax_one_way_peak_mm") is None:
        return GateResult(FULL_RANGE_GATE_NAME, True,
                          "Xmax unknown, so the full-range check cannot run",
                          "USER_INPUT", status="skipped", measurement=meas)
    v = a["drive_vrms"]
    if a.get("full_range_exceeds_from_hz") is not None:
        detail = (f"Xmax {a['xmax_one_way_peak_mm']:.2f} mm one-way peak exceeded "
                  f"from {a['full_range_exceeds_from_hz']:.1f} Hz at {v:.1f} V rms "
                  f"over the full range without the high-pass (worst "
                  f"{a['full_range_peak_mm']:.2f} mm at "
                  f"{a['full_range_peak_hz']:.1f} Hz): warning only, the passband "
                  "gate above decides")
        return GateResult(FULL_RANGE_GATE_NAME, True, detail,
                          "ONE_DIMENSIONAL_SIMULATION", status="warning",
                          measurement=meas)
    detail = (f"the full range stays inside Xmax "
              f"{a['xmax_one_way_peak_mm']:.2f} mm at {v:.1f} V rms without the "
              f"high-pass (worst {a['full_range_peak_mm']:.2f} mm at "
              f"{a['full_range_peak_hz']:.1f} Hz)")
    return GateResult(FULL_RANGE_GATE_NAME, True, detail,
                      "ONE_DIMENSIONAL_SIMULATION", measurement=meas)


def _skipped_variant_gate(name: str, detail: str) -> GateResult:
    """A gate with no manufacturing variant to read: skipped, with a warning.

    A manufacturing output that could not be built is a warning on the run
    (``Pipeline.stage_manufacturing``), not a hard rejection of the acoustics,
    so the gate passes with status ``warning`` and says what was skipped.
    """
    return GateResult(name, True, detail, "ANALYTICAL_ESTIMATE", status="warning")


def hard_gates(params, feasibility, runs, variants=None, limits=None,
               excursion=None, manufacturing_warnings=None) -> list:
    limits = dict(limits or {})
    out = []
    why = ("; ".join(str(w) for w in manufacturing_warnings or [])
           or "the manufacturing stage built no variant")

    # excursion vs Xmax at the amplifier voltage (decision D2); the analysis is
    # computed once by the pipeline, so state.json and the report agree
    analysis = dict(excursion) if excursion is not None else excursion_analysis(params, runs)
    out.append(_excursion_gate(analysis))
    out.append(_full_range_warning(analysis))


    # minimum safe impedance
    zmin = limits.get("min_safe_impedance_ohm")
    if zmin:
        zlo = min((float(np.min(np.hypot(r.impedance_real_ohm, r.impedance_imag_ohm)))
                   for r in runs), default=float("inf"))
        out.append(GateResult("Ze>=min_safe", zlo >= float(zmin),
                              f"min |Ze| {zlo:.2f} ohm vs limit {zmin}",
                              "ONE_DIMENSIONAL_SIMULATION"))

    # geometry feasibility
    rejected = list(getattr(feasibility, "rejected", []) or [])
    out.append(GateResult("geometry_feasible", not rejected,
                          "; ".join(rejected) if rejected else "no infeasibility",
                          "ANALYTICAL_ESTIMATE"))

    # size limit (optional)
    max_vol = limits.get("max_external_volume_m3")
    if max_vol:
        vols = [v.metrics.get("gross_volume_m3") for v in (variants or [])]
        vols = [v for v in vols if v is not None]
        if vols:
            ok = min(vols) <= float(max_vol)
            out.append(GateResult("size<=max", ok,
                                  f"min gross volume {min(vols):.3f} m^3 vs {max_vol}",
                                  "ANALYTICAL_ESTIMATE"))
        elif not variants:
            out.append(_skipped_variant_gate(
                "size<=max", "no manufacturing variant built, so the size gate "
                f"was skipped: {why}"))

    # manufacturing watertight (any valid variant must be watertight)
    if variants:
        ok = any(v.valid and v.metrics.get("watertight", True) for v in variants)
        out.append(GateResult("watertight_variant", ok,
                              "at least one watertight manufacturing variant",
                              "ANALYTICAL_ESTIMATE"))
    else:
        out.append(_skipped_variant_gate(
            "watertight_variant", "no manufacturing variant built, so the "
            f"watertight check was skipped: {why}"))
    return out


def all_passed(gates) -> bool:
    return all(g.passed for g in gates)
