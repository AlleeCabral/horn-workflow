"""Heavy BEM solves on demand: one case, one frequency per GitHub job, one collect.

Called by ``.github/workflows/bem.yml`` and by the laptop through ``tools/task remote``.
A case is a list of frequencies.  The plan job prints that list as a matrix, one solve job
measures one point and uploads it, and the collect job refuses to fit or judge unless
every point exists and every point names the same commit.  Nothing here guesses a number
and nothing merges.

    python3 tools/events/bem_job.py plan <case>
    python3 tools/events/bem_job.py point <case> <frequency> [out_dir]
    python3 tools/events/bem_job.py collect <case> [out_dir]
    python3 tools/events/bem_job.py pipe|irregular|convergence|jbl-default [out_dir]
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STAGE_CASE = "jbl-stage"
CASES = ("pipe-20x32", "pipe-32x64", "pipe-closed", "model-check", "walls-120",
         "walls-160", "ground-3.8",
         # The exact oracles the badge stands on (ADR-0018, D1 as amended): every one is a
         # problem with a closed-form answer, so it is judged with no reference at all.
         "sphere", "monopole", "piston", "piston-cap",
         # The 3-D mouth check is a diagnostic, never a record: it asks the 3-D
         # solver what a smaller mouth costs, and every number it writes is labelled
         # "3-D BEM, diagnostic: no exact answer to check this case against" (HORN-180).
         "mouth-ground",
         # A diagnostic, never a gate: `mc-level2` repeats the model-check point at
         # 10 304 elements, so the mesh half of the 96.1 Hz question is read beside the
         # standard rows of run 46970203804 (HORN-152).
         "mc-level2",
         # The whole 3-D stage in one job, with no frequency matrix: the field map and the
         # event figures with the badge of the day (the workflow's `stage` job).
         STAGE_CASE)
LEGACY = ("pipe", "irregular", "convergence", "jbl-default")
COMMANDS = ("plan", "point", "collect", *LEGACY)

BAND_HZ = (60.0, 200.0)
REFERENCE_POINTS = 24
# The 3-D mouth check (HORN-180, extended by HORN-189): the brief's 1.60 m2 mouth,
# the 1.20 m2 middle and the 0.90 m2 option, 32 log-spaced frequencies from 50 to
# 200 Hz, on the ground.
MOUTH_CASE = "mouth-ground"
MOUTH_BAND_HZ = (50.0, 200.0)
MOUTH_POINTS = 32
MOUTH_SIZES = (1.60, 1.20, 0.90)
PIPE_SWEEP = (52.0, 56.0, 0.25)
PIPE_EXPECTED_HZ = 53.96        # the finite-lip prediction for the pipe's 80 mm wall
PIPE_TOLERANCE = 0.03
PIPE_LEVELS = {"pipe-20x32": (5, 32), "pipe-32x64": (8, 64)}
# meshbuild's k is a quarter of the ring: k=5 is the 20-segment ring of "20 x 32", the
# same pair the oracle sweeps, so a case measures the level its name states.
CLOSED_PIPE_K, CLOSED_PIPE_STATIONS = 5, 32
CLOSED_PIPE_SWEEP = (113.0, 117.0, 0.5)
CLOSED_PIPE_TOLERANCE = 0.005   # c / 2L has no end correction to argue about
SPHERE_FREQUENCIES = (60.0, 200.0)
SPHERE_PERCENT = 2.0            # real and imaginary parts, of the analytic magnitude
MONOPOLE_FREQUENCIES = (60.0, 120.0)
MONOPOLE_DB = 1.0
PISTON_FREQUENCIES = (84.0, 210.0, 420.0)   # ka 0.2, 0.5 and 1.0 on the 0.13 m throat
PISTON_DB, PISTON_PHASE_DEG = 2.0, 10.0
# The replacement oracle's four ka rows on the 0.3 m sphere: ka c / (2 pi a), stated
# as arithmetic so the plan job can name them before numpy exists.  The cap constants
# themselves live in hornflow.bem_validate; tests/test_bem_job.py checks these agree.
CAP_FREQUENCIES = (36.393, 90.984, 181.967, 363.934)
CAP_DB, CAP_PHASE_DEG = 2.0, 10.0
MODEL_CHECK_DB = 3.0
WALL_THICK_MM = {"walls-120": 120.0, "walls-160": 160.0}
WALL_SPL_DB = 0.5               # the ADR's modelling assumption, 80 against 120 mm
JBL_EXAMPLE = "params/horn_jbl_1200b.yaml"

# Diagnostics, never gates: `mc-level2` asks whether the 96.1 Hz failure is the mesh
# level or the single-layer formulation's interior eigenvalue (HORN-152), and
# `mouth-ground` asks what a smaller mouth costs on the ground (HORN-180).  They
# decide nothing and every number the mouth check writes says so.
DIAGNOSTIC_CASES = ("mc-level2", MOUTH_CASE)
# The cases whose numbers go into a record (ADR-0018's oracle table and its model-check
# table).  A record row must name a commit ``main`` contains, and this repository
# squash-merges: a run dispatched from a branch measures a sha the merge never puts on
# main, so the record cannot place it (main's test job refused exactly that, run
# 47069987934).  A record case is therefore measured from main, or labelled a diagnostic.
RECORD_CASES = ("sphere", "pipe-20x32", "pipe-32x64", "pipe-closed", "monopole",
                "piston", "piston-cap", "model-check")
DIAGNOSTIC_FREQUENCIES = {"mc-level2": (91.206, 96.107, 101.272)}
DIAGNOSTIC_SIDES = {"mc-level2": 8}   # 4 is the gate's 5 152 elements


class Refused(Exception):
    """A collect cannot fit or judge, and says why instead of writing a number."""


def _band() -> list[float]:
    """The 24 reference frequencies: 60 to 200 Hz, logarithmic, as the D1 work states them.

    Pure arithmetic on purpose: the plan job prints this list before any dependency is
    installed, and a matrix that needs numpy to be named would fail where it must not.
    """
    ratio = (BAND_HZ[1] / BAND_HZ[0]) ** (1.0 / (REFERENCE_POINTS - 1))
    return [round(BAND_HZ[0] * ratio ** index, 3) for index in range(REFERENCE_POINTS)]


def case_frequencies(case: str) -> list[float]:
    """One case's frequency list: the pipe sweeps, the 24 reference, or a diagnosis pair."""
    if case in PIPE_LEVELS:
        start, stop, step = PIPE_SWEEP
        count = int(round((stop - start) / step)) + 1
        return [round(start + step * index, 3) for index in range(count)]
    if case == "pipe-closed":
        start, stop, step = CLOSED_PIPE_SWEEP
        count = int(round((stop - start) / step)) + 1
        return [round(start + step * index, 3) for index in range(count)]
    if case == "sphere":
        return [float(f) for f in SPHERE_FREQUENCIES]
    if case == "monopole":
        return [float(f) for f in MONOPOLE_FREQUENCIES]
    if case == "piston":
        return [float(f) for f in PISTON_FREQUENCIES]
    if case == "piston-cap":
        return [float(f) for f in CAP_FREQUENCIES]
    if case == MOUTH_CASE:
        start, stop = MOUTH_BAND_HZ
        ratio = (stop / start) ** (1.0 / (MOUTH_POINTS - 1))
        return [round(start * ratio ** index, 3) for index in range(MOUTH_POINTS)]
    if case == STAGE_CASE:
        return []                   # one job, the whole stage, no matrix
    if case in DIAGNOSTIC_FREQUENCIES:
        return [float(f) for f in DIAGNOSTIC_FREQUENCIES[case]]
    if case in WALL_THICK_MM or case in ("model-check", "ground-3.8"):
        return _band()
    raise ValueError(f"unknown case {case!r}; choose one of " + ", ".join(CASES))



def plan(case: str) -> dict:
    """The plan job's output: the case's frequencies as a matrix of one-field entries."""
    frequencies = case_frequencies(case)
    return {"case": case, "frequencies": frequencies,
            "matrix": {"include": [{"frequency": f} for f in frequencies]}}


def mouth_ground_allowed(diagnostic: bool, *, state: str | None = None) -> bool:
    """The mouth check runs when the record is validated, or when it is labelled.

    ``state`` is injected by the tests; in a run it is ``physics.oracles.state()``,
    which asks git whether every oracle row is behind the checkout.  A diagnostic
    run is allowed either way, and the mouth case is itself in ``DIAGNOSTIC_CASES``,
    so its numbers always carry the label.
    """
    if diagnostic:
        return True
    if state is None:
        from hornflow.physics import oracles

        state = oracles.state()
    return state == "BEM_VALIDATED"


def _adapter():
    from hornflow.physics.solvers import bempp

    return bempp


def _linear_method(adapter) -> dict:
    """What the adapter's last solve chose: the DP0 unknowns and dense LU or GMRES."""
    last = getattr(adapter, "last_solve", None)
    record = dict(last() if last is not None else {})
    return {"unknowns": record.get("unknowns"), "method": record.get("method")}


def _pipe_point(case: str, frequency: float, adapter) -> dict:
    """One sweep point of the uniform-pipe oracle, at the case's mesh level."""
    from hornflow import bem_validate as bv

    k, stations = PIPE_LEVELS[case]
    mesh = bv.pipe_mesh(k=k, stations=stations)
    z = bv._pipe_solve(float(frequency), mesh=mesh)
    return {"z": complex(z), "p": None, "elements": len(mesh.tris)}


def _model_check_point(frequency: float, adapter, *, sides: int = 4) -> dict:
    """One frequency of the model check: 3-D |Z| against the 1-D value, free-standing.

    ``sides`` is the mesh level: 4 is the gate's 5 152 elements and 8 is the 10 304 the
    diagnostic repeats the three failing frequencies on.
    """
    from hornflow import bem_validate as bv

    elements, _seconds, z = bv._measure(float(frequency), sides, bv.WALLS_MM[0])
    z_1d = complex(bv._one_dimensional([float(frequency)])[0][0])
    return {"z": complex(z), "p": None, "elements": int(elements),
            "extra": {"z_1d_re": z_1d.real, "z_1d_im": z_1d.imag,
                      "db": 20.0 * math.log10(abs(z) / abs(z_1d))}}


def _wall_point(case: str, frequency: float, adapter) -> dict:
    """One frequency of the wall check: the 80 mm wall against the case's acoustic wall."""
    from hornflow import bem_validate as bv

    thick = WALL_THICK_MM[case]
    elements_thin, _s1, z_thin, p_thin = bv._measure_pair(float(frequency), 4, bv.WALLS_MM[0])
    elements_thick, _s2, z_thick, p_thick = bv._measure_pair(float(frequency), 4, thick)
    return {"z": complex(z_thick), "p": complex(p_thick), "elements": int(elements_thick),
            "extra": {"wall_mm": thick, "elements_thin": int(elements_thin),
                      "impedance_db": 20.0 * math.log10(abs(z_thick) / abs(z_thin)),
                      "spl_db": 20.0 * math.log10(abs(p_thick) / abs(p_thin)),
                      "z_thin_re": z_thin.real, "z_thin_im": z_thin.imag,
                      "p_thin_re": p_thin.real, "p_thin_im": p_thin.imag}}


def _jbl_params():
    """The shipped example's parameters, as every 3.8 number reads them."""
    from hornflow import config

    return config.load(ROOT / JBL_EXAMPLE)


def _jbl_body(mouth_area: float | None = None):
    """The shipped example's chosen fold, built the way the 3-D stage builds it.

    A ground case on any other body would not be comparable with the stage's numbers:
    the pose puts the mouth horizontal and the horn on its lowest point, and the same
    acoustic wall, mesh order and stride give the same surface.  ``mouth_area`` builds
    the same brief with one mouth-size change: same length, same throat, and the flare
    derived from the three (the 1-D mouth table's own recipe), so the 1.60 and 0.90 m2
    bodies differ only in the mouth.
    """
    import numpy as np
    from dataclasses import replace

    from hornflow.architecture.front_loaded import build_master
    from hornflow.domain import orientation
    from hornflow.fold import generators as fold_generators
    from hornflow.fold import live as fold_live
    from hornflow.manufacturing.meshbuild import exterior_body_mesh

    params = _jbl_params()
    if mouth_area is not None:
        params = replace(
            params,
            horn=replace(params.horn, mouth_area=float(mouth_area), mouth_radius=None),
            target=replace(params.target, fc=None))
    _params, master = build_master(params, "folded_horn")
    limits = {"f_passband_max": params.target.f_high, "c": params.simulation.c,
              "wall_mm": 18.0, "min_bend_radius_m": 0.0,
              "max_fold_count": 99, "area_rms_tol": 0.15}
    candidates = [cand for gen in fold_generators() for cand in gen.generate(master, limits)]
    valid = [cand for cand in candidates if cand.valid]
    chosen = fold_live.choose_fold(valid, limits)["chosen"]
    posed = orientation.playing_candidate(chosen, orientation.up_axis_for(params))
    body = exterior_body_mesh(posed, acoustic_wall_mm=80.0, k=4, stride=2)
    mouth = np.asarray(posed.centreline.points[-1], dtype=float)
    out = np.asarray(posed.centreline.tangents[-1], dtype=float)
    mic = (mouth + out * float(params.simulation.observation_distance))[None, :]
    return params, body, mic


def _ground_point(frequency: float, adapter) -> dict:
    """One frequency of 3.8: the same body with and without the ground image.

    The 1-D values of the same design travel with the point, so collect can load the
    driver network on all 24 frequencies at once instead of inventing a drive per job.
    """
    from hornflow import bem_validate as bv
    from hornflow import mesh as meshmod

    params, body, mic = _jbl_body()
    sim = params.simulation
    free = adapter.exterior_response(body, frequency=float(frequency), c=sim.c, rho=sim.rho,
                                     points=mic)
    ground = adapter.exterior_response(meshmod.ground_image_mesh(body),
                                       frequency=float(frequency), c=sim.c, rho=sim.rho,
                                       points=mic)
    z_1d, pq_1d = bv._one_dimensional([float(frequency)])
    z_free, p_free = complex(free[0]), complex(free[1][0])
    z_ground, p_ground = complex(ground[0]), complex(ground[1][0])
    return {"z": z_ground, "p": p_ground, "elements": len(body.tris),
            "extra": {"free_z_re": z_free.real, "free_z_im": z_free.imag,
                      "free_p_re": p_free.real, "free_p_im": p_free.imag,
                      "z_1d_re": complex(z_1d[0]).real,
                      "z_1d_im": complex(z_1d[0]).imag,
                      "pq_1d": float(pq_1d[0])}}


def _mouth_ground_point(frequency: float, adapter) -> dict:
    """One frequency of the 3-D mouth check: both mouths, on the ground, one solve each.

    The SPL is read at each design's own mic point (the mouth axis plus the brief's
    observation distance) through the same driver network the 1-D table uses, so a
    size's level moves only with what the 3-D solve changed.  The point carries its
    own SPL because the driver network is algebraic in the measured impedance at one
    frequency; collect only averages and subtracts.
    """
    from hornflow import bem_validate as bv
    from hornflow import mesh as meshmod

    level = {}
    elements = {}
    for area in MOUTH_SIZES:
        params, body, mic = _jbl_body(area)
        ground = meshmod.ground_image_mesh(body)
        z, p = adapter.exterior_response(ground, frequency=float(frequency),
                                         c=params.simulation.c, rho=params.simulation.rho,
                                         points=mic)
        spl = bv.finish_at([float(frequency)], [complex(z)], [complex(p[0])],
                           half_space=True)["spl_db"]
        level[area] = round(float(spl[0]), 3)
        elements[area] = len(body.tris)
    # One level per size, keyed by the area: the case measures as many mouths as
    # MOUTH_SIZES names, and collect averages whatever it finds (HORN-189).
    return {"z": None, "p": None, "elements": elements[MOUTH_SIZES[0]],
            "extra": {"spl": {f"{area:.2f}": level[area] for area in MOUTH_SIZES},
                      "elements_by_mouth": {f"{area:.2f}": elements[area]
                                            for area in MOUTH_SIZES}}}


def _closed_pipe_point(case: str, frequency: float, adapter) -> dict:
    """One sweep point of the closed-closed pipe: the interior solve, no end correction."""
    from hornflow import bem_validate as bv

    mesh = bv.pipe_cavity_mesh(k=CLOSED_PIPE_K, stations=CLOSED_PIPE_STATIONS)
    z = bv.closed_pipe_impedance(float(frequency), mesh=mesh)
    return {"z": complex(z), "p": None, "elements": len(mesh.tris)}


def _sphere_point(case: str, frequency: float, adapter) -> dict:
    """One frequency of the pulsating-sphere oracle: the analytic field, in percent."""
    from hornflow import bem_validate as bv

    out = bv.sphere_pressure(float(frequency))
    return {"z": None, "p": complex(out["measured"][0]), "elements": out["elements"],
            "extra": {"percent": round(float(out["percent"]), 3),
                      "analytic": abs(complex(out["analytic"][0]))}}


def _monopole_point(case: str, frequency: float, adapter) -> dict:
    """One frequency of the two-monopole image oracle: the dB against the analytic pair."""
    from hornflow import bem_validate as bv

    out = bv.monopole_image(float(frequency))
    return {"z": None, "p": complex(out["measured"]), "elements": out["elements"],
            "extra": {"db": round(float(out["db"]), 3),
                      "analytic": abs(complex(out["analytic"])),
                      "ground_plane_m": out["ground_plane_m"]}}


def _piston_point(case: str, frequency: float, adapter) -> dict:
    """One frequency of the baffled-piston oracle: |Z| and phase against Rayleigh."""
    from hornflow import bem_validate as bv

    got = bv.piston_impedance(float(frequency))
    want = bv.piston_impedance_analytic(float(frequency))
    phase = (math.degrees(math.atan2(got.imag, got.real))
             - math.degrees(math.atan2(want.imag, want.real)))
    return {"z": complex(got), "p": None, "elements": len(bv.piston_mesh().tris),
            "extra": {"db": round(20.0 * math.log10(abs(got) / abs(want)), 3),
                      "phase_deg": round(phase, 3), "analytic": abs(want)}}


def _cap_point(case: str, frequency: float, adapter) -> dict:
    """One ka of the cap oracle: |Z| and phase against the Legendre series."""
    from hornflow import bem_validate as bv

    got = bv.cap_impedance(float(frequency))
    want = bv.cap_impedance_series(float(frequency))
    phase = (math.degrees(math.atan2(got.imag, got.real))
             - math.degrees(math.atan2(want.imag, want.real)))
    ka = 2.0 * math.pi * float(frequency) * bv.CAP_RADIUS / bv.C_AIR
    return {"z": complex(got), "p": None, "elements": len(bv.cap_mesh().tris),
            "extra": {"ka": round(ka, 3),
                      "db": round(20.0 * math.log10(abs(got) / abs(want)), 3),
                      "phase_deg": round(phase, 3), "analytic": abs(want)}}


POINT_TABLE = {
    "pipe-20x32": _pipe_point,
    "pipe-32x64": _pipe_point,
    "pipe-closed": _closed_pipe_point,
    "model-check": lambda case, frequency, adapter: _model_check_point(frequency, adapter),
    "walls-120": _wall_point,
    "walls-160": _wall_point,
    "ground-3.8": lambda case, frequency, adapter: _ground_point(frequency, adapter),
    "sphere": _sphere_point,
    "monopole": _monopole_point,
    "piston": _piston_point,
    "piston-cap": _cap_point,
    "mc-level2": lambda case, frequency, adapter: _model_check_point(
        frequency, adapter, sides=8),
    "mouth-ground": lambda case, frequency, adapter: _mouth_ground_point(frequency, adapter),
}

# A case that states its own formulation, so the record cannot inherit a stale one from
# an earlier solve in the same process.
CASE_FORMULATION = {"mc-level2": "single layer"}


def _pair(real, imag):
    """A complex value as two JSON numbers, or None when the point has none."""
    if real is None or imag is None:
        return None, None
    return float(real), float(imag)


def point(case: str, frequency: float, *, measure=None, adapter=None,
          diagnostic: bool = False) -> dict:
    """One measured point: what the case's measure returned, plus its provenance."""
    if case not in POINT_TABLE:
        raise ValueError(f"unknown case {case!r}; choose one of " + ", ".join(CASES))
    adapter = adapter if adapter is not None else _adapter()
    measure = measure if measure is not None else POINT_TABLE[case]
    started = time.time()
    data = measure(case, float(frequency), adapter)
    z = data.get("z")
    p = data.get("p")
    record = {"case": case, "frequency": round(float(frequency), 3),
              "elements": int(data.get("elements") or 0),
              "seconds": round(time.time() - started, 1),
              "measured_sha": _measured_sha()}
    record["z_re"], record["z_im"] = _pair(None if z is None else z.real,
                                           None if z is None else z.imag)
    record["p_re"], record["p_im"] = _pair(None if p is None else p.real,
                                           None if p is None else p.imag)
    linear = _linear_method(adapter)
    record.update(linear)
    record.update(data.get("extra") or {})
    record["formulation"] = (CASE_FORMULATION.get(case) or linear.get("formulation")
                             or "single layer")
    record["diagnostic"] = bool(diagnostic) or case in DIAGNOSTIC_CASES
    return record




def _read_points(out_dir, case: str) -> dict:
    """Every point of one case under ``out_dir``, by frequency."""
    found: dict = {}
    for path in sorted(Path(out_dir).rglob(f"{case}/*.json")):
        if path.name == "summary.json":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise Refused(f"{path} is not JSON: {exc}") from exc
        if not isinstance(data, dict) or "frequency" not in data:
            raise Refused(f"{path} carries no frequency")
        found[round(float(data["frequency"]), 3)] = data
    return found


def _checked_points(out_dir, case: str) -> list[dict]:
    """The case's points in frequency order, or a refusal that names what is wrong."""
    expected = case_frequencies(case)
    found = _read_points(out_dir, case)
    missing = [frequency for frequency in expected if round(frequency, 3) not in found]
    if missing:
        raise Refused(f"{case} is missing {len(missing)} of {len(expected)} points: "
                      + ", ".join(f"{frequency:g}" for frequency in missing))
    commits: dict = {}
    for frequency in expected:
        sha = str(found[round(frequency, 3)].get("measured_sha") or "")
        if not sha:
            raise Refused(f"{case} at {frequency:g} Hz names no commit, so the number "
                          "cannot be placed")
        commits.setdefault(sha, []).append(frequency)
    if len(commits) > 1:
        named = "; ".join(f"{sha[:9]} ({len(values)} points)"
                          for sha, values in commits.items())
        raise Refused(f"{case} mixed commits: {named}")
    return [found[round(frequency, 3)] for frequency in expected]


def _fit_peak(frequencies, magnitudes) -> dict:
    """The parabola vertex through the best point and its two neighbours."""
    best = max(range(len(magnitudes)), key=lambda index: magnitudes[index])
    if best in (0, len(magnitudes) - 1):
        raise Refused(f"the |Z| maximum sits at {frequencies[best]:g} Hz, the sweep edge; "
                      "peak at the sweep edge, widen the window")
    x0, y0 = frequencies[best - 1], magnitudes[best - 1]
    x1, y1 = frequencies[best], magnitudes[best]
    x2, y2 = frequencies[best + 1], magnitudes[best + 1]
    curvature = y0 - 2.0 * y1 + y2
    peak = x1 if curvature >= 0.0 else x1 + (x1 - x0) * (y0 - y2) / (2.0 * curvature)
    return {"peak_hz": float(peak), "at_grid_hz": float(x1), "magnitude": float(y1)}


def _judge_pipe(case: str, points: list[dict]):
    frequencies = [p["frequency"] for p in points]
    magnitudes = [math.hypot(p["z_re"], p["z_im"]) for p in points]
    fit = _fit_peak(frequencies, magnitudes)
    error = 100.0 * (fit["peak_hz"] - PIPE_EXPECTED_HZ) / PIPE_EXPECTED_HZ
    inside = abs(fit["peak_hz"] - PIPE_EXPECTED_HZ) <= PIPE_TOLERANCE * PIPE_EXPECTED_HZ
    result = {"expected_hz": PIPE_EXPECTED_HZ, "tolerance": PIPE_TOLERANCE,
              "peak_hz": round(fit["peak_hz"], 2), "at_grid_hz": fit["at_grid_hz"],
              "magnitude": round(fit["magnitude"]), "error_pct": round(error, 2),
              "elements": points[0].get("elements"), "points": len(points)}
    rows = [(f"{p['frequency']:g}",
             f"{math.hypot(p['z_re'], p['z_im']):,.0f} Pa s/m3", p) for p in points]
    return ("pass" if inside else "fail"), result, rows


def _judge_closed_pipe(case: str, points: list[dict]):
    """The closed-closed pipe: the first |Z| peak must sit on c / 2L."""
    from hornflow import bem_validate as bv

    frequencies = [p["frequency"] for p in points]
    magnitudes = [math.hypot(p["z_re"], p["z_im"]) for p in points]
    fit = _fit_peak(frequencies, magnitudes)
    length = bv.pipe_length_from_mesh(
        bv.pipe_cavity_mesh(k=CLOSED_PIPE_K, stations=CLOSED_PIPE_STATIONS))
    expected = bv.C_AIR / (2.0 * length)
    error = 100.0 * (fit["peak_hz"] - expected) / expected
    inside = abs(fit["peak_hz"] - expected) <= CLOSED_PIPE_TOLERANCE * expected
    result = {"expected_hz": round(expected, 2), "tolerance": CLOSED_PIPE_TOLERANCE,
              "length_m": round(float(length), 4), "peak_hz": round(fit["peak_hz"], 2),
              "at_grid_hz": fit["at_grid_hz"], "magnitude": round(fit["magnitude"]),
              "error_pct": round(error, 2), "elements": points[0].get("elements"),
              "points": len(points)}
    rows = [(f"{p['frequency']:g}", f"{math.hypot(p['z_re'], p['z_im']):,.0f} Pa s/m3", p)
            for p in points]
    return ("pass" if inside else "fail"), result, rows


def _judge_sphere(case: str, points: list[dict]):
    """The pulsating sphere: measured against the analytic field, worst of two ranges."""
    pairs = [(p["frequency"], float(p["percent"])) for p in points]
    worst = max(pairs, key=lambda pair: pair[1])
    failing = [frequency for frequency, value in pairs if value > SPHERE_PERCENT]
    result = {"band_percent": SPHERE_PERCENT, "points": len(pairs),
              "worst_percent": round(worst[1], 2), "worst_frequency": worst[0],
              "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"{value:.2f} percent", point)
            for (frequency, value), point in zip(pairs, points)]
    return ("pass" if not failing else "fail"), result, rows


def _judge_monopole(case: str, points: list[dict]):
    """The two-monopole image: the ground pair against the analytic pair, in dB."""
    pairs = [(p["frequency"], float(p["db"])) for p in points]
    worst = max(pairs, key=lambda pair: abs(pair[1]))
    failing = [frequency for frequency, value in pairs if abs(value) > MONOPOLE_DB]
    result = {"band_db": MONOPOLE_DB, "points": len(pairs),
              "worst_db": round(abs(worst[1]), 2), "worst_frequency": worst[0],
              "worst_signed_db": round(worst[1], 2), "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"{value:+.2f} dB", point)
            for (frequency, value), point in zip(pairs, points)]
    return ("pass" if not failing else "fail"), result, rows


def _judge_piston(case: str, points: list[dict]):
    """The baffled piston: |Z| and phase against Rayleigh's R1 and X1, ka 0.2, 0.5 and 1.0."""
    pairs = [(p["frequency"], float(p["db"]), float(p["phase_deg"])) for p in points]
    worst = max(pairs, key=lambda row: (abs(row[1]), abs(row[2])))
    failing = [frequency for frequency, db, phase in pairs
               if abs(db) > PISTON_DB or abs(phase) > PISTON_PHASE_DEG]
    result = {"band_db": PISTON_DB, "band_phase_deg": PISTON_PHASE_DEG,
              "points": len(pairs), "worst_db": round(abs(worst[1]), 2),
              "worst_phase_deg": round(abs(worst[2]), 2), "worst_frequency": worst[0],
              "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"{db:+.2f} dB, {phase:+.1f} deg", point)
            for (frequency, db, phase), point in zip(pairs, points)]
    return ("pass" if not failing else "fail"), result, rows


def _judge_cap(case: str, points: list[dict]):
    """The spherical cap: |Z| and phase against the Legendre series at four ka."""
    pairs = [(p["frequency"], float(p["db"]), float(p["phase_deg"])) for p in points]
    worst = max(pairs, key=lambda row: (abs(row[1]), abs(row[2])))
    failing = [frequency for frequency, db, phase in pairs
               if abs(db) > CAP_DB or abs(phase) > CAP_PHASE_DEG]
    result = {"band_db": CAP_DB, "band_phase_deg": CAP_PHASE_DEG,
              "points": len(pairs), "worst_db": round(abs(worst[1]), 2),
              "worst_phase_deg": round(abs(worst[2]), 2), "worst_frequency": worst[0],
              "ka": sorted({float(p.get("ka")) for p in points if p.get("ka") is not None}),
              "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"{db:+.2f} dB, {phase:+.1f} deg", point)
            for (frequency, db, phase), point in zip(pairs, points)]
    return ("pass" if not failing else "fail"), result, rows


def _judge_model_check(case: str, points: list[dict]):
    pairs = [(p["frequency"], float(p["db"])) for p in points]
    worst = max(pairs, key=lambda pair: abs(pair[1]))
    failing = [frequency for frequency, value in pairs if abs(value) > MODEL_CHECK_DB]
    result = {"band_db": MODEL_CHECK_DB, "points": len(pairs),
              "worst_db": round(abs(worst[1]), 2), "worst_frequency": worst[0],
              "worst_signed_db": round(worst[1], 2), "failing_frequencies": failing}
    rows = [(f"{frequency:g}", f"{value:+.2f} dB", point)
            for (frequency, value), point in zip(pairs, points)]
    return ("pass" if not failing else "fail"), result, rows


def _judge_wall(case: str, points: list[dict]):
    impedance = [float(p["impedance_db"]) for p in points]
    spl = [float(p["spl_db"]) for p in points]
    result = {"wall_mm": WALL_THICK_MM[case], "band_db": WALL_SPL_DB, "points": len(points),
              "mean_impedance_db": round(sum(impedance) / len(impedance), 2),
              "worst_impedance_db": round(max(abs(v) for v in impedance), 2),
              "mean_spl_db": round(sum(spl) / len(spl), 2),
              "worst_spl_db": round(max(abs(v) for v in spl), 2)}
    rows = [(f"{p['frequency']:g}",
             f"{p['impedance_db']:+.2f} dB |Z|, {p['spl_db']:+.2f} dB SPL", p)
            for p in points]
    return ("pass" if result["worst_spl_db"] <= WALL_SPL_DB else "fail"), result, rows


def _judge_ground(case: str, points: list[dict]):
    """Ground against free, and the 3-D ground against the 1-D model, on one drive."""
    import numpy as np

    from hornflow import bem_validate as bv
    from hornflow.physics import oracles
    from hornflow.physics.solvers.webster import WebsterSolver

    frequencies = [p["frequency"] for p in points]

    def series(real: str, imag: str) -> list[complex]:
        return [complex(p[real], p[imag]) for p in points]

    # The configuration mounts the 1-D model on half space, so the coupling the stage
    # uses is the 2 pi one; the difference between ground and free is read on it.
    spl_ground = bv.finish_at(frequencies, series("z_re", "z_im"),
                              series("p_re", "p_im"), half_space=True)["spl_db"]
    spl_free = bv.finish_at(frequencies, series("free_z_re", "free_z_im"),
                            series("free_p_re", "free_p_im"),
                            half_space=True)["spl_db"]
    one_d = WebsterSolver(_jbl_params()).solve()
    spl_one_d = np.interp(frequencies, np.asarray(one_d.frequency_hz, dtype=float),
                          np.asarray(one_d.spl_db, dtype=float))
    difference = [float(g) - float(f) for g, f in zip(spl_ground, spl_free)]
    against = [float(g) - float(w) for g, w in zip(spl_ground, spl_one_d)]
    worst = max(range(len(against)), key=lambda index: abs(against[index]))
    above = max(range(len(against)), key=lambda index: against[index])
    result = {"points": len(points),
              "mean_spl_diff_db": round(sum(difference) / len(difference), 2),
              "worst_spl_diff_db": round(max(abs(v) for v in difference), 2),
              "offset_mean_db": round(sum(against) / len(against), 2),
              "offset_worst_db": round(abs(against[worst]), 2),
              "offset_worst_frequency": frequencies[worst],
              "furthest_above_frequency": frequencies[above],
              "furthest_above_db": round(against[above], 2),
              "one_d_baseline": "the configured 1-D model (half_space on), the stage's own",
              "badge": oracles.badge()}
    rows = [(f"{frequency:g}",
             f"ground {float(g):.2f} dB, free {float(f):.2f} dB, 1-D {float(w):.2f} dB", point)
            for frequency, g, f, w, point
            in zip(frequencies, spl_ground, spl_free, spl_one_d, points)]
    return "recorded", result, rows


def _judge_diagnostic(case: str, points: list[dict]):
    """A diagnostic: the numbers and the dB against 1-D, with no band and no verdict.

    The two cases exist to tell the mesh level and the formulation apart, so they must
    never read as a gate: the band is None, the verdict is "diagnostic", and the
    summary says so at the top level as well.
    """
    pairs = [(p["frequency"], float(p["db"])) for p in points]
    result = {"diagnostic": True, "band_db": None, "points": len(pairs),
              "formulations": sorted({str(p.get("formulation") or "single layer")
                                      for p in points}),
              "elements": sorted({int(p.get("elements") or 0) for p in points}),
              "db": [[frequency, round(value, 2)] for frequency, value in pairs]}
    rows = [(f"{frequency:g}", f"{value:+.2f} dB", point)
            for (frequency, value), point in zip(pairs, points)]
    return "diagnostic", result, rows


def _judge_mouth_ground(case: str, points: list[dict]):
    """The 3-D mouth check: mean and ripple per size, each against the biggest.

    No band and no verdict: the numbers are a diagnostic, and ``mouth_ground.table``
    puts the label on every one of them.  The sizes are whatever the case measured,
    so one run can answer the 1.60, 1.20 and 0.90 m2 question (HORN-189).
    """
    from hornflow.manufacturing.portable import mouth_ground

    readings = []
    for point in points:
        spl = {float(key): float(value)
               for key, value in (point.get("spl") or {}).items()}
        readings.append((float(point["frequency"]), spl))
    areas = sorted({area for _frequency, spl in readings for area in spl}, reverse=True)
    if not areas:
        raise Refused("mouth-ground points carry no mouth level")
    band = [row for row in readings
            if mouth_ground.BAND_HZ[0] <= row[0] <= mouth_ground.BAND_HZ[1]]
    if not band:
        raise Refused("mouth-ground has no point inside 60 to 200 Hz")
    numbers: dict = {}
    for area in areas:
        values = [spl[area] for _frequency, spl in band if area in spl]
        if len(values) != len(band):
            raise Refused(f"mouth {area:.2f} m2 has no reading at every band point")
        numbers[area] = (sum(values) / len(values), max(values) - min(values))
    table = mouth_ground.table(numbers)
    result = {"diagnostic": True, "points": len(readings), "band_points": len(band),
              **table}
    rows = [(f"{frequency:g}",
             ", ".join(f"{area:.2f}: {spl[area]:.2f} dB" for area in areas
                       if area in spl), point)
            for (frequency, spl), point in zip(readings, points)]
    return "diagnostic", result, rows


JUDGE = {"pipe-20x32": _judge_pipe, "pipe-32x64": _judge_pipe,
         "pipe-closed": _judge_closed_pipe,
         "model-check": _judge_model_check, "walls-120": _judge_wall,
         "walls-160": _judge_wall, "ground-3.8": _judge_ground,
         "sphere": _judge_sphere, "monopole": _judge_monopole, "piston": _judge_piston,
         "piston-cap": _judge_cap,
         "mc-level2": _judge_diagnostic, "mouth-ground": _judge_mouth_ground}


def _summary_markdown(summary: dict) -> str:
    lines = [f"## bem {summary['case']}",
             "",
             f"- run: {summary['run'] if summary['run'] is not None else '(laptop)'}",
             f"- measured on: `{summary['measured_sha']}`",
             f"- points: {summary['points']}",
             f"- unknowns: {', '.join(str(n) for n in summary['unknowns']) or 'n/a'}",
             f"- linear method: {', '.join(summary['methods']) or 'n/a'}",
             "- diagnostic: " + ("True (not a record)" if summary.get("diagnostic")
                                 else "False"),
             f"- verdict: **{summary['verdict']}**",
             "",
             "| frequency | value | unknowns | method | formulation | seconds |",
             "|---|---|---|---|---|---|"]
    label = (summary.get("result") or {}).get("label")
    if label:
        lines.insert(8, f"- label: {label}")
    for name, value, point in summary["rows"]:
        lines.append(f"| {name} | {value} | {point.get('unknowns') or 'n/a'} | "
                     f"{point.get('method') or 'n/a'} | "
                     f"{point.get('formulation') or 'n/a'} | {point.get('seconds')} |")
    lines += ["", "result: `" + json.dumps(summary["result"], default=str) + "`", ""]
    return "\n".join(lines)


def collect(case: str, out_dir, *, env=None, diagnostic: bool = False,
            state: str | None = None) -> tuple[int, str]:
    """Read every point of one case; write the summary, or refuse with the reason."""
    env = dict(os.environ if env is None else env)
    if case == MOUTH_CASE and not mouth_ground_allowed(diagnostic, state=state):
        return 2, ("collect: mouth-ground is a diagnostic, and the oracle record is not "
                   "BEM_VALIDATED; pass --diagnostic, and every number carries "
                   "\"3-D BEM, diagnostic: no exact answer to check this case against\".")
    try:
        points = _checked_points(out_dir, case)
        verdict, result, rows = JUDGE[case](case, points)
    except Refused as exc:
        return 2, f"collect: {exc}"
    run = str(env.get("GITHUB_RUN_ID") or "")
    summary = {"case": case, "run": int(run) if run.isdigit() else None,
               "diagnostic": (bool(diagnostic) or case in DIAGNOSTIC_CASES
                              or any(bool(p.get("diagnostic")) for p in points)),
               "measured_sha": points[0]["measured_sha"], "points": len(points),
               "frequencies": [p["frequency"] for p in points],
               "unknowns": sorted({int(p["unknowns"]) for p in points if p.get("unknowns")}),
               "methods": sorted({str(p["method"]) for p in points if p.get("method")}),
               "wall_s": round(sum(float(p.get("seconds") or 0.0) for p in points), 1),
               "verdict": verdict, "result": result, "rows": rows}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str),
                                      encoding="utf-8")
    markdown = _summary_markdown(summary)
    (out / "summary.md").write_text(markdown, encoding="utf-8")
    _step_summary(summary, env)
    return 0, markdown



# ---------------------------------------------------------------- one-command measurements

def _pipe() -> dict:
    """The uniform-pipe oracle at 20 x 32 and 32 x 64, against the finite-lip 53.96 Hz."""
    from hornflow import bem_validate as bv

    out = bv.pipe_oracle()
    return {"elements": [int(row["elements"]) for row in out["levels"]],
            "frequencies": [],
            "result": {"expected_hz": out["expected_hz"], "levels": out["levels"],
                       "pass": out["pass"]}}


def _irregular() -> dict:
    """The irregular-frequency probe (HORN-124): 1 Hz from 100 to 130 Hz."""
    try:
        from hornflow import bem_probe
    except ImportError as exc:
        raise RuntimeError("hornflow.bem_probe is on HORN-124's branch; merge it first") from exc
    rows = bem_probe.sweep(100.0, 130.0, 1.0)
    return {"elements": [],
            "frequencies": [round(float(row["frequency"]), 2) for row in rows],
            "result": {"rows": rows}}


def _convergence() -> dict:
    """Graded meshes at one frequency: elements, seconds and the ratio to the 1-D."""
    from hornflow import bem_validate as bv

    rows = bv.convergence(60.0, [4, 8, 16])
    return {"elements": [int(row["elements"]) for row in rows],
            "frequencies": [60.0],
            "result": {"rows": rows, "verdict": bv.verdict(rows)}}


def _jbl_default() -> dict:
    """The shipped example with the whole 3-D stage: the run the owner usually asks for."""
    import tempfile

    from hornflow.workflow import run_pipeline

    root = Path(tempfile.mkdtemp(prefix="bem-job-", dir=str(ROOT)))
    summary = run_pipeline(str(ROOT / JBL_EXAMPLE),
                           out_root=str(root), limits={"run_3d": True})
    state = json.loads((Path(summary["run_dir"]) / "state.json")
                       .read_text(encoding="utf-8"))
    three_d = (state.get("validation") or {}).get("three_d") or {}
    comparison = three_d.get("comparison") or {}
    return {"elements": [int(three_d.get("n_elements") or 0)],
            "frequencies": [round(float(f), 2)
                            for f in comparison.get("frequencies") or []],
            "result": {"status": three_d.get("status"),
                       "badge": three_d.get("badge"),
                       "state": three_d.get("state"),
                       "field": bool(((state.get("validation") or {}).get("field")
                                      or {}).get("available")),
                       "event": bool(((state.get("validation") or {}).get("event")
                                      or {}).get("available")),
                       "mean_spl_diff_db": comparison.get("mean_spl_diff_db"),
                       "worst_spl_diff_db": comparison.get("worst_spl_diff_db"),
                       "mean_z_diff_db": comparison.get("mean_z_diff_db"),
                       "worst_z_diff_db": comparison.get("worst_z_diff_db"),
                       "spl_diff_db": comparison.get("spl_diff_db"),
                       "band_hz": comparison.get("band_hz"),
                       "offset": comparison.get("offset")}}


TABLE = {"pipe": _pipe, "irregular": _irregular, "convergence": _convergence,
         "jbl-default": _jbl_default}


def _step_summary(summary: dict, env) -> None:
    """The job's markdown in GITHUB_STEP_SUMMARY, when the environment names one."""
    path = str(env.get("GITHUB_STEP_SUMMARY") or "")
    if not path:
        return
    if "rows" in summary:
        text = _summary_markdown(summary)
    else:
        text = "\n".join([
            "| field | value |", "| --- | --- |",
            f"| command | {summary['command']} |",
            f"| ref | {summary['ref']} |",
            f"| elements | {', '.join(str(e) for e in summary['elements']) or 'n/a'} |",
            f"| frequencies | {len(summary['frequencies'])} |",
            f"| wall_s | {summary['wall_s']} |",
            f"| result | {json.dumps(summary['result'], default=str)} |"])
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    except OSError:
        pass


def _measured_sha() -> str:
    """The commit this job checked out: the code its numbers belong to.

    ``GITHUB_SHA`` is the ref the workflow was dispatched from, which is ``main``
    even when the job then checks out a branch; only the checkout knows what it
    measured.  A number without this is a number nobody can place.
    """
    done = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                          capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""



def main(command: str, out, *, table=None, env=None, case: str | None = None,
         frequency: float | None = None, measure=None, adapter=None,
         diagnostic: bool = False) -> int:
    """Run one command. 0 done, 1 the measurement failed, 2 refused or bad usage."""
    env = dict(os.environ if env is None else env)
    if command not in COMMANDS:
        print(f"bem_job: unknown command {command!r}; choose one of "
              + ", ".join(COMMANDS), file=sys.stderr)
        return 2
    if command in ("plan", "point", "collect") and case not in CASES:
        print(f"bem_job: unknown case {case!r}; choose one of " + ", ".join(CASES),
              file=sys.stderr)
        return 2
    if command == "plan":
        print(json.dumps(plan(case)["matrix"]))
        return 0
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if command == "point":
        if frequency is None:
            print("bem_job: point needs a frequency", file=sys.stderr)
            return 2
        try:
            data = point(case, float(frequency), measure=measure, adapter=adapter,
                         diagnostic=diagnostic)
        except Exception as exc:                   # noqa: BLE001 - recorded, not hidden
            print(f"bem_job: point {case} {frequency:g} Hz failed: {exc}", file=sys.stderr)
            return 1
        target = out / case / f"{float(frequency):.3f}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        print(f"bem_job: point {case} {frequency:g} Hz, {data['seconds']} s, "
              f"{data.get('unknowns') or '?'} unknowns, {data.get('method') or '?'}")
        return 0
    if command == "collect":
        status, message = collect(case, out, env=env, diagnostic=diagnostic)
        print(message)
        return status
    table = TABLE if table is None else table
    started = time.time()
    status = 0
    try:
        data = table[command]()
    except Exception as exc:                       # noqa: BLE001 - recorded, not hidden
        data = {"elements": [], "frequencies": [], "result": {"error": str(exc)}}
        status = 1
        print(f"bem_job: {command} failed: {exc}", file=sys.stderr)
    summary = {"command": command,
               "ref": str(env.get("GITHUB_SHA") or env.get("GITHUB_REF_NAME") or ""),
               "measured_sha": _measured_sha(),
               "elements": list(data.get("elements") or []),
               "frequencies": list(data.get("frequencies") or []),
               "wall_s": round(time.time() - started, 1),
               "result": data.get("result")}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str),
                                      encoding="utf-8")
    _step_summary(summary, env)
    print(f"bem_job: {command} {summary['wall_s']} s, "
          f"{len(summary['frequencies'])} frequencies, measured on "
          f"{summary['measured_sha'][:9] or '(unknown commit)'}")
    return status


def _recent(gh) -> list[dict]:
    """The last few ``bem.yml`` runs, newest first."""
    code, out, _err = gh(["run", "list", "--workflow", "bem.yml", "--limit", "5",
                          "--json", "databaseId,status,conclusion"])
    if code != 0 or not (out or "").strip():
        return []
    try:
        rows = json.loads(out)
    except ValueError:
        return []
    return rows if isinstance(rows, list) else []


def remote(case: str, *, ref: str | None = None, diagnostic: bool = False, gh=None,
           env=None, out_dir: Path | None = None, sleep=time.sleep,
           state: str | None = None) -> int:
    """Dispatch one case from the ref under measure, watch it, download its summary."""
    env = dict(os.environ if env is None else env)
    if case not in CASES:
        print(f"remote: unknown case {case!r}; choose one of " + ", ".join(CASES),
              file=sys.stderr)
        return 2
    if case == MOUTH_CASE and not mouth_ground_allowed(diagnostic, state=state):
        print("remote: mouth-ground is a diagnostic and the oracle record is not "
              "BEM_VALIDATED.  Pass --diagnostic; the run and every number are then "
              "labelled \"3-D BEM, diagnostic: no exact answer to check this case against\".", file=sys.stderr)
        return 2
    if case in RECORD_CASES and (ref or "main") != "main" and not diagnostic:
        print(f"remote: {case} is a record case and {ref} is not main.  This repository "
              "squash-merges, so a run from a branch measures a commit the merge never "
              "puts on main and the record cannot place it (main's test job refused "
              "run 47069987934 for exactly that).  Dispatch from main, or pass "
              "--diagnostic: the run is then labelled a diagnostic and enters no record.",
              file=sys.stderr)
        return 2
    gh = gh or _gh_cli
    # One measurement at a time: two dispatches in flight cannot be told apart.
    busy = next((row for row in _recent(gh) if row.get("status") != "completed"), None)
    if busy:
        print(f"remote: run {busy.get('databaseId')} is still {busy.get('status')}; "
              "one measurement at a time", file=sys.stderr)
        return 1
    before = {row.get("databaseId") for row in _recent(gh)}
    # The run is dispatched FROM the ref under measure, so its head branch names the
    # code the numbers belong to; the input makes the jobs check that ref out too.
    args = ["workflow", "run", "bem.yml", "--ref", ref or "main", "-f", f"case={case}"]
    if ref:
        args += ["-f", f"ref={ref}"]
    if diagnostic:
        args += ["-f", "diagnostic=true"]
    code, _out, err = gh(args)
    if code != 0:
        print(f"remote: gh workflow run failed: {(err or '').strip()[:300]}",
              file=sys.stderr)
        return 1
    run_id = None
    for attempt in range(1, 61):
        run_id = next((row.get("databaseId") for row in _recent(gh)
                       if row.get("databaseId") not in before), None)
        if run_id is not None:
            break
        print(f"dispatch poll {attempt}: no new run yet")
        sleep(10)
    if run_id is None:
        print("remote: the dispatch created no run", file=sys.stderr)
        return 1
    print(f"remote: run {run_id} dispatched from {ref or 'main'}, watching it")
    code, _out, _err = gh(["run", "watch", str(run_id), "--exit-status",
                           "--interval", "30"])
    if code != 0:
        _code, out, err = gh(["run", "view", str(run_id), "--log-failed"])
        print(((out or "") + (err or ""))[-2000:], file=sys.stderr)
        print(f"remote: run {run_id} did not finish green", file=sys.stderr)
        return 1
    target = Path(out_dir or (ROOT / ".superpowers" / "remote")) / str(run_id)
    target.mkdir(parents=True, exist_ok=True)
    code, _out, err = gh(["run", "download", str(run_id), "-D", str(target)])
    if code != 0:
        print(f"remote: download failed: {(err or '').strip()[:300]}", file=sys.stderr)
        return 1
    markdown = next(iter(target.rglob("summary.md")), None)
    print(markdown.read_text(encoding="utf-8") if markdown else
          f"remote: the artifact has no summary.md; see {target}")
    return 0


def _gh_cli(args: list[str]):
    import subprocess

    done = subprocess.run(["gh", *args], capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


def _cli(argv: list[str]) -> int:
    """The workflow's entry point: plan <case>, point <case> <Hz> [out], and the rest."""
    diagnostic = "--diagnostic" in argv
    argv = [arg for arg in argv if arg != "--diagnostic"]
    if argv and argv[0] == "--remote":
        rest = argv[1:]
        if not rest:
            return 2
        want_ref = rest[rest.index("--ref") + 1] if "--ref" in rest[:-1] else None
        return remote(rest[0], ref=want_ref, diagnostic=diagnostic, env=os.environ)
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    command, rest = argv[0], argv[1:]
    out = ROOT / "bem-out"
    case = frequency = None
    if command == "point":
        if len(rest) < 2:
            print("bem_job: point <case> <frequency> [out_dir]", file=sys.stderr)
            return 2
        case, rest = rest[0], rest[1:]
        frequency = float(rest[0])
        rest = rest[1:]
    elif command in ("plan", "collect"):
        if not rest:
            print(f"bem_job: {command} <case> [out_dir]", file=sys.stderr)
            return 2
        case, rest = rest[0], rest[1:]
    if rest:
        out = Path(rest[0])
    return main(command, out, case=case, frequency=frequency, env=os.environ,
                diagnostic=diagnostic)


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv[1:]))

