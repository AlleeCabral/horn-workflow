"""Live Stage 1 preview for the bench (Phase 1 Task 4).

The bench moves sliders and asks for the curve now.  This module answers: it
loads the run's own snapshot with the posted overrides applied, simulates once,
and returns curves, a labelled headline and the derived sizes.  It persists
nothing and never starts a run - a slider is an input, not a decision (plan
Design call 2).

The browser never computes any of this; it sends values and draws the reply
(ADR-0013).
"""

from __future__ import annotations

import math
import time

import yaml

SLIDERS: dict[str, dict] = {
    "target.fc": {"kind": "number", "min": 25.0, "max": 200.0, "step": 1.0,
                  "unit": "Hz", "label": "Cut-off frequency"},
    "horn.length": {"kind": "number", "min": 300.0, "max": 4000.0, "step": 10.0,
                    "unit": "mm", "label": "Path length"},
    "horn.throat_diameter": {"kind": "number", "min": 50.0, "max": 600.0,
                             "step": 5.0, "unit": "mm", "label": "Throat"},
    "horn.profile": {"kind": "enum",
                     "options": ["exponential", "hyperbolic", "tractrix"],
                     "unit": "", "label": "Profile"},
    "simulation.amp_max_vrms": {"kind": "number", "min": 2.0, "max": 100.0,
                                "step": 0.5, "unit": "V",
                                "label": "Amplifier maximum"},
    "simulation.highpass.fc_hz": {"kind": "number", "min": 10.0, "max": 120.0,
                                  "step": 1.0, "unit": "Hz",
                                  "label": "DSP high-pass corner"},
    "simulation.highpass.order": {"kind": "enum", "options": [2, 4], "unit": "",
                                  "label": "High-pass order"},
}


def _complete_highpass(path, applied: dict, snapshot: bool) -> dict:
    """Fill the missing half of a high-pass override, so the loader accepts it.

    The shipped definitions have no ``simulation.highpass`` block, so overriding
    one high-pass slider must not make the strict loader refuse the definition
    ("simulation.highpass is missing order, type").  The missing value comes from
    the run's own configured corner when it has one, else from the recommendation
    at the gate voltage (batch A verdict, #30).
    """
    from .. import config

    if not any(key.startswith("simulation.highpass.") for key in applied):
        return applied
    out = dict(applied)
    out.setdefault("simulation.highpass.type", "butterworth")
    missing = [name for name in ("fc_hz", "order")
               if f"simulation.highpass.{name}" not in out]
    if not missing:
        return out
    fallback = {"fc_hz": 40.0, "order": 4}
    try:
        params = config.load(path, snapshot=snapshot)
        configured = params.simulation.highpass or {}
        recommended = {}
        if any(configured.get(name) is None for name in missing):
            from ..physics.highpass import recommend_highpass

            for rec in recommend_highpass(params):
                if rec.get("feasible"):
                    recommended = rec
                    break
        for name in missing:
            value = configured.get(name)
            if value is None:
                value = recommended.get(name)
            out[f"simulation.highpass.{name}"] = (value if value is not None
                                                  else fallback[name])
    except Exception:                      # noqa: BLE001 - defaults are enough
        for name in missing:
            out[f"simulation.highpass.{name}"] = fallback[name]
    return out


def check_overrides(overrides) -> dict:
    """The overrides as the slider table allows them, or ``bad_override``.

    A key that is not a slider and a value outside its range are both refused
    with the field named: the preview is not the place to discover that a typo
    silently did nothing.
    """
    from .actions import ApiError

    if overrides is None:
        overrides = {}
    if not isinstance(overrides, dict):
        # A list, a string or a number reaching dict() answers 500.
        raise ApiError("bad_override",
                       "overrides must be a mapping of slider name to value")
    out: dict = {}
    for key, value in overrides.items():
        spec = SLIDERS.get(str(key))
        if spec is None:
            raise ApiError("bad_override", f"{key!r} is not a bench slider",
                           field=key)
        if spec["kind"] == "enum":
            if value not in spec["options"]:
                raise ApiError("bad_override",
                               f"{key} must be one of {spec['options']}, got {value!r}",
                               field=key)
            out[key] = value
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ApiError("bad_override",
                           f"{key} must be a number, got {value!r}",
                           field=key) from None
        if not math.isfinite(number) or not (spec["min"] <= number <= spec["max"]):
            raise ApiError(
                "bad_override",
                f"{key} is outside the allowed {spec['min']:g} to "
                f"{spec['max']:g} {spec['unit']}".strip(), field=key)
        out[key] = number
    return out


def current_values(run_dir, state) -> dict:
    """The run's own values for each slider, in the sliders' units."""
    from ..io.state_store import run_params

    if run_dir is None or state is None or not hasattr(state, "run"):
        return {}
    try:
        params = run_params(run_dir, state)
    except (OSError, ValueError, yaml.YAMLError):
        # A broken snapshot is a bench without values, never a 500 on /api/view
        # (batch A verdict, #30).  yaml.YAMLError is not a ValueError.
        return {}
    sim, horn, target = params.simulation, params.horn, params.target
    hp = sim.highpass or {}
    return {
        "target.fc": None if target.fc is None else round(float(target.fc), 3),
        "horn.length": (None if horn.length is None
                        else round(float(horn.length) * 1e3, 3)),
        "horn.throat_diameter": round(float(horn.throat_diameter) * 1e3, 3),
        "horn.profile": horn.profile,
        "simulation.amp_max_vrms": (None if sim.amp_max_vrms is None
                                    else float(sim.amp_max_vrms)),
        "simulation.highpass.fc_hz": hp.get("fc_hz"),
        "simulation.highpass.order": hp.get("order"),
    }


HIGH_PASS_KEYS = ("simulation.highpass.fc_hz", "simulation.highpass.order")


def recommended_values(state) -> dict:
    """The high-pass the gate recommends when the run carries none (T16 follow-up).

    The shipped definitions have no ``simulation.highpass`` block, so the two
    high-pass sliders had no value to show.  The run's own excursion analysis
    already holds the recommendation (the lowest corner that keeps travel inside
    Xmax, at the gate voltage); the first feasible row is what the excursion curve
    is drawn with, so the sliders and the curve agree.  Marked as a recommendation
    by the caller: it is the model's proposal, not something the run was solved
    with.
    """
    # ``state`` arrives as a DesignState in the app and as a dict in a test.
    data = state.to_dict() if hasattr(state, "to_dict") else (state or {})
    analysis = ((data.get("validation") or {}).get("excursion") or {})
    for rec in analysis.get("highpass_recommendation") or []:
        if not rec.get("feasible") or rec.get("fc_hz") is None:
            continue
        return {"simulation.highpass.fc_hz": float(rec["fc_hz"]),
                "simulation.highpass.order": int(rec["order"])}
    return {}


def design_sizes(design) -> dict:
    """The sizes the model derives from the geometry it just solved.

    ``mouth_area_buildable`` is the model's answer to "can this be built at all",
    and it is decided on the mouth *radius* and the path length, not on the area:
    squaring a negative radius gives a positive area, so an area check would
    report a confident number for a horn that cannot exist.  The brief has no
    mouth-area limit (its volume and depth limits bound the box), so nothing
    stronger is claimed (HORN-103).
    """
    radius = float(getattr(design, "rm", 0.0) or 0.0)
    length = float(getattr(design, "length", 0.0) or 0.0)
    radius_ok = math.isfinite(radius) and radius > 0.0
    length_ok = math.isfinite(length) and length > 0.0
    area_m2 = math.pi * radius ** 2 if radius_ok else None
    note = None
    if not radius_ok:
        note = "unbuildable: these inputs give no positive mouth radius"
    elif not length_ok:
        note = "unbuildable: these inputs give no positive path length"
    return {
        "mouth_area_cm2": None if area_m2 is None else area_m2 * 1e4,
        "mouth_area_m2": area_m2,
        "mouth_area_buildable": bool(radius_ok and length_ok),
        "mouth_area_note": note,
        "length_mm": (length * 1e3) if length_ok else None,
        "outside_size_m": None,
    }


def preview(run_dir, state, overrides) -> dict:
    """Simulate the run's snapshot with ``overrides`` applied, once.

    Returns the curves at the gate voltage, the labelled headline, the derived
    sizes, the applied overrides and how long the answer took.  A ``ConfigError``
    from the strict loader becomes a ``bad_override`` with the loader's first
    line, so a slider that makes the definition invalid says why.
    """
    from .. import config, theory
    from ..physics.solvers.webster import WebsterSolver
    from ..workflow.gates import excursion_analysis
    from .actions import ApiError
    from .curves import curves_from_run, headline

    from ..io.state_store import run_input_path

    applied = check_overrides(overrides)
    path = run_input_path(run_dir, state)
    snapshot = bool((state.run or {}).get("inputs"))
    applied = _complete_highpass(path, applied, snapshot)
    start = time.perf_counter()
    try:
        params = config.load(path, applied or None, snapshot=snapshot)
    except config.ConfigError as exc:
        message = str(exc).splitlines()[0] if str(exc) else "the definition is invalid"
        field = next((key for key in applied if key.split(".")[-1] in message),
                     next(iter(applied), None))
        raise ApiError("bad_override", message, field=field) from None

    # One solve, reused by the run, the gate analysis and the recommendation:
    # the preview has a 300 ms budget and a second solve would spend it twice.
    from .. import response as _response
    result = _response.simulate(params)
    run = WebsterSolver(params).solve(candidate_id="preview", result=result)
    analysis = excursion_analysis(params, [run], result=result)
    curves = curves_from_run(run.to_dict(), params, analysis=analysis)
    head = headline({"validation": {"excursion": analysis}}, analysis)

    design = theory.solve_design(params.horn, params.target,
                                 c=params.simulation.c, rho=params.simulation.rho)
    derived = design_sizes(design)
    elapsed_ms = round((time.perf_counter() - start) * 1e3, 1)
    return {"curves": curves, "headline": head, "derived": derived,
            "evidence": run.fidelity, "elapsed_ms": elapsed_ms,
            "overrides": dict(applied)}
