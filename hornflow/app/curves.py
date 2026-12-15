"""Curves and headline numbers for the Results tab (Phase 1 Task 2).

The view model assembles every array here and the browser only draws it, so the
page never computes a physics number (ADR-0013).

Two rules this module exists to keep:

* the curve is the run that was actually simulated, scaled from the simulation
  voltage to the gate voltage by a ratio - the model is linear in drive level,
  so no second solve is needed and none is done;
* every headline number carries its evidence label, and the label is as strong
  as the weakest input that produced it, never as strong as the claim.

The excursion conversions come from :mod:`hornflow.domain.excursion` and the
high-pass magnitude from :mod:`hornflow.physics.highpass`; nothing here
re-implements either.
"""

from __future__ import annotations

import math

import numpy as np

from ..domain.evidence import EvidenceLabel, labelled
from ..domain.excursion import rms_to_peak
from ..physics.highpass import highpass_response

ONE_D = EvidenceLabel.ONE_DIMENSIONAL_SIMULATION.value
ANALYTICAL = EvidenceLabel.ANALYTICAL_ESTIMATE.value
BEM = EvidenceLabel.BEM_SIMULATION.value


def _sig(value, digits: int = 4):
    """``value`` rounded to ``digits`` significant digits; non-finite is ``None``."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    if number == 0.0:
        return 0.0
    return float(f"{number:.{digits}g}")


def _sig_list(values, digits: int = 4) -> list:
    if values is None:
        return []
    return [_sig(value, digits) for value in values]


def group_delay_ms(frequencies_hz, pressure) -> list:
    """Group delay of a complex pressure series, in ms: -d(unwrapped phase)/d(omega).

    One implementation for the chart and for the 3-D case layer: a 3-D answer and the
    1-D baseline it is judged against cannot come from two different derivatives.
    """
    f = np.asarray([] if frequencies_hz is None else frequencies_hz, dtype=float)
    p = np.asarray([] if pressure is None else pressure, dtype=complex)
    if f.size < 2 or p.size != f.size:
        return []
    return [float(value) for value in
            -np.gradient(np.unwrap(np.angle(p)), 2.0 * np.pi * f) * 1e3]


def _highpass(analysis) -> dict | None:
    """The high-pass the excursion curve is drawn with: configured, else recommended.

    A configured corner wins because it is what the DSP actually does; a
    recommendation is the fallback the bench proposes, and only a feasible one
    (one that keeps travel inside Xmax) is used.
    """
    analysis = analysis or {}
    hp = analysis.get("highpass")
    if hp:
        return {"fc_hz": float(hp["fc_hz"]), "order": int(hp["order"])}
    for rec in analysis.get("highpass_recommendation") or []:
        if rec.get("feasible"):
            return {"fc_hz": float(rec["fc_hz"]), "order": int(rec["order"])}
    return None


def _xmax_mm(analysis, params):
    """One-way peak Xmax in mm, from the stored analysis, else from the params."""
    value = (analysis or {}).get("xmax_one_way_peak_mm")
    if value is not None:
        return float(value)
    driver = getattr(params, "driver", None) if params is not None else None
    limit = getattr(driver, "Xmax_one_way_peak", None) if driver is not None else None
    return None if limit is None else float(limit) * 1e3


def _band_hz(analysis, params):
    band = (analysis or {}).get("band_hz")
    if band:
        return [float(band[0]), float(band[1])]
    target = getattr(params, "target", None) if params is not None else None
    if target is not None:
        return [float(target.f_low), float(target.f_high)]
    return None



def curves_from_run(run: dict, params=None, *, analysis: dict | None = None) -> dict:
    """The curves of one stored simulation run, at the gate voltage.

    ``analysis`` is ``state.validation["excursion"]``: it says which voltage the
    gate is evaluated at, over which band, and with which high-pass.  Without it
    the curve stays at the run's own drive voltage, which is what a run with no
    gate analysis has.
    """
    run = dict(run or {})
    analysis = analysis or {}
    f = [float(value) for value in (run.get("frequency_hz") or [])]

    re_ohm = np.asarray(run.get("impedance_real_ohm") or [], dtype=float)
    im_ohm = np.asarray(run.get("impedance_imag_ohm") or [], dtype=float)
    impedance = (np.hypot(re_ohm, im_ohm) if re_ohm.size and im_ohm.size
                 else np.zeros(0))

    def positive(value):
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) and number > 0 else None

    v_sim = positive(run.get("drive_voltage_v"))
    requested = positive(analysis.get("drive_vrms"))
    v_gate = (requested or v_sim) if v_sim is not None else None
    scale = v_gate / v_sim if v_gate is not None else 1.0

    rms_m = np.asarray(run.get("excursion_rms_m") or [], dtype=float)
    # The rms to peak step is domain.excursion's, never an inline factor.
    travel_mm = (rms_to_peak(np.abs(rms_m) * scale) * 1e3 if rms_m.size
                 else np.zeros(0))
    # The stored level is the simulation level; the chart is at the gate
    # voltage, so it moves by 20 log10 of the same ratio (the model is linear in
    # drive level).  Impedance and phase do not move: they do not depend on it.
    spl_db = np.asarray(run.get("spl_db") or [], dtype=float)
    if spl_db.size and scale != 1.0:
        spl_db = spl_db + 20.0 * math.log10(scale)
    hp = _highpass(analysis)
    if hp is not None and f and travel_mm.size == len(f):
        response = np.abs(highpass_response(np.asarray(f, dtype=float),
                                            hp["fc_hz"], hp["order"]))
        travel_hp_mm = travel_mm * response
    else:
        travel_hp_mm = None

    group_delay_s = run.get("group_delay_s") or []

    return {
        "f_hz": _sig_list(f),
        "spl_db": _sig_list(spl_db),
        "impedance_ohm": _sig_list(impedance),
        "phase_deg": _sig_list(run.get("phase_deg")),
        "group_delay_ms": _sig_list([1e3 * float(value) for value in group_delay_s]),
        "excursion_peak_mm": _sig_list(travel_mm),
        "excursion_peak_hp_mm": (None if travel_hp_mm is None
                                 else _sig_list(travel_hp_mm)),
        "xmax_one_way_peak_mm": _xmax_mm(analysis, params),
        "band_hz": _band_hz(analysis, params),
        "drive_vrms": v_gate,
        "distance_m": positive(analysis.get("observation_distance_m")),
        "evidence": run.get("fidelity") or ONE_D,
    }


def _drive_label(analysis) -> str:
    """How a level was taken: the drive voltage and the distance, in words.

    The same run reports 123.1 dB in Results (at the gate voltage) and 104.5 dB in
    the Diary (at the simulation voltage); without this label the two numbers look
    like a contradiction (whole-phase review, item 4).
    """
    distance = analysis.get("observation_distance_m")
    volts = analysis.get("drive_vrms")
    drive = "at the simulation level" if volts is None else f"at {float(volts):.4g} V rms"
    return drive + (", distance not stored" if distance is None
                    else f", {float(distance):g} m")


def headline(state: dict, analysis: dict | None = None) -> list[dict]:
    """At most four labelled numbers: what the run says, and how strong it is.

    The mean level, the loudest the gate voltage allows inside Xmax, the
    recommended DSP high-pass, and the 3-D check.  The last one is the headless
    solve's own record (HORN-217); an unperformed check is an unknown, never a
    pass (decision D3, ADR-0015).
    """
    state = state or {}
    analysis = analysis or {}
    validation = state.get("validation") or {}

    items: list[dict] = []
    if analysis:
        drive = _drive_label(analysis)
        items.append({**labelled(analysis.get("spl_mean_db"), "dB", ONE_D),
                      "label": "mean level in the band", "detail": drive})
        items.append({**labelled(analysis.get("spl_max_within_xmax_db"),
                                 "dB", ONE_D),
                      "label": "loudest within Xmax at the gate voltage",
                      "detail": drive})
        hp = _highpass(analysis)
        configured = bool(analysis.get("highpass"))
        item = {**labelled(hp["fc_hz"] if hp else None, "Hz", ANALYTICAL),
                "label": ("configured DSP high-pass" if configured
                          else "recommended DSP high-pass")}
        if hp:
            item["detail"] = (f"Butterworth order {hp['order']}, configured"
                              if configured
                              else f"Butterworth order {hp['order']}, recommended")
        else:
            item["detail"] = "no corner is needed in the simulated band"
        items.append(item)
    from .views.common import three_d_check
    check = three_d_check(validation)
    if not check["ran"]:
        # A check that never ran is not evidence: no badge, and the page is told to
        # say so instead of printing "n/a" under a green 3-D BEM chip (item 5).
        items.append({"label": "3-D check", "value": None, "unit": "dB",
                      "text": "Not run yet", "evidence": None, "badge": None,
                      "detail": "3-D check: " + check["label"]})
    else:
        items.append({"label": "3-D check", "value": None, "unit": "",
                      "text": check["label"], "evidence": BEM,
                      "badge": check["badge"],
                      "detail": ("3-D check: " + (check["badge"] or check["label"]))})
    return items[:4]
