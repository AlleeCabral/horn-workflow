"""Heavy BEM solves on demand: one case, one frequency per GitHub job, one collect.

Called by ``.github/workflows/bem.yml`` and by the laptop through ``tools/task remote``.
A case is a list of frequencies.  The plan job prints that list as a matrix, one solve job
measures one point and uploads it, and the collect job refuses to fit or judge unless
every point exists and every point names the same commit.  Nothing here guesses a number
and nothing merges.

    python3 tools/events/bem_job.py plan <case>
    python3 tools/events/bem_job.py point <case> <frequency> [out_dir]
    python3 tools/events/bem_job.py collect <case> [out_dir]
    python3 tools/events/bem_job.py stage-point <definition> <frequency> [out_dir]
    python3 tools/events/bem_job.py stage-collect <definition> [out_dir]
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
for entry in (ROOT, Path(__file__).resolve().parent):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

# The cases live in ``bem_cases``, one module per oracle, and so do the helpers every
# case shares; this module keeps the command line, the plan, the point and the collect
# (HORN-194).  A case that has not moved across yet is still answered here.
from bem_cases import (CAP_DB, CAP_FREQUENCIES, CAP_PHASE_DEG,  # noqa: F401
                       CASE_FORMULATION, CLOSED_PIPE_K, CLOSED_PIPE_STATIONS,
                       DIAGNOSTIC_CASES, DIAGNOSTIC_FREQUENCIES, DIAGNOSTIC_SIDES,
                       JBL_EXAMPLE, MODEL_CHECK_DB, MONOPOLE_DB, MONOPOLE_FREQUENCIES,
                       MOUTH_BAND_HZ, MOUTH_CASE, MOUTH_POINTS, MOUTH_SIZES,
                       PIPE_EXPECTED_HZ, PIPE_LEVELS, PIPE_TOLERANCE, PISTON_DB,
                       PISTON_FREQUENCIES, PISTON_PHASE_DEG, RECORD_CASES, REGISTRY,
                       SPHERE_FREQUENCIES, SPHERE_PERCENT, STAGE_CASE, WALL_SPL_DB,
                       WALL_THICK_MM, Refused, _adapter, _linear_method,
                       _measured_sha, _pair)

CASES = ("pipe-20x32", "pipe-32x64", "pipe-closed", "model-check", "walls-120",
         "walls-160", "ground-3.8",
         # The 3-D answer as a signal, not a sweep: the group delay at the mic against
         # the 1-D model's, inside D1's level band as well (HORN-229).
         "signal-3.8",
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
         # The whole 3-D stage, one band point per job: each solve job measures both
         # placements at its own frequency and the collect job assembles the field,
         # the event and the badge of the day (the workflow's plan/solve/collect).
         STAGE_CASE)
LEGACY = ("pipe", "irregular", "convergence", "jbl-default")
COMMANDS = ("plan", "point", "collect", "stage", "stage-point", "stage-collect",
            *LEGACY)



def case_frequencies(case: str) -> list[float]:
    """One case's frequency list: the case's own module answers, or it does not exist.

    Every case lives in ``bem_cases`` now, so this is the registry and nothing else:
    a case that is listed but carries no frequencies (the 3-D stage) has an empty list,
    and an unknown name is refused where it is asked for (HORN-194).
    """
    entry = REGISTRY.get(case)
    if entry is None or entry.frequencies is None:
        raise ValueError(f"unknown case {case!r}; choose one of " + ", ".join(CASES))
    return [float(f) for f in entry.frequencies()]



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


POINT_TABLE = {name: entry.point for name, entry in REGISTRY.items()
               if entry.point is not None}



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
    entry = REGISTRY.get(case)
    record["formulation"] = ((entry.formulation if entry is not None else "")
                             or linear.get("formulation") or "single layer")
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


JUDGE = {}
JUDGE.update({name: entry.judge for name, entry in REGISTRY.items()
              if entry.judge is not None})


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
    if case == MOUTH_CASE:
        # The Build card draws one curve per mouth and reads the low limit and the
        # depth of the dips from it, so the levels travel beside the table.
        curves = _mouth_curves(points)
        (out / "mouths.json").write_text(json.dumps(
            {"github": _github(env), "measured_sha": summary["measured_sha"],
             "band_hz": list(MOUTH_BAND_HZ), **curves}, indent=2, default=str),
            encoding="utf-8")
    markdown = _summary_markdown(summary)
    (out / "summary.md").write_text(markdown, encoding="utf-8")
    _step_summary(summary, env)
    return 0, markdown


def _mouth_curves(points: list) -> dict:
    """The 3-D ground level per mouth at every point, in frequency order."""
    levels: dict = {}
    for point in points:
        for key, value in (point.get("spl") or {}).items():
            levels.setdefault(f"{float(key):.2f}", []).append(float(value))
    return {"f_hz": [float(p["frequency"]) for p in points], **levels}


def _github(env) -> dict:
    """The run that measured this, as the app records it in its own run."""
    run = str(env.get("GITHUB_RUN_ID") or "")
    repo = str(env.get("GITHUB_REPOSITORY") or "")
    server = str(env.get("GITHUB_SERVER_URL") or "https://github.com").rstrip("/")
    return {"run_id": int(run) if run.isdigit() else None,
            "commit": str(env.get("GITHUB_SHA") or "") or _measured_sha(),
            "url": f"{server}/{repo}/actions/runs/{run}" if run and repo else None}



# ---------------------------------------------------------------- one-command measurements

def _pipe() -> dict:
    """The uniform-pipe oracle at 20 x 32 and 32 x 64, against the finite-lip 53.96 Hz."""
    from hornflow import bem_validate as bv

    out = bv.pipe_oracle()
    return {"elements": [int(row["elements"]) for row in out["levels"]],
            "frequencies": [],
            "result": {"expected_hz": out["expected_hz"], "levels": out["levels"],
                       "pass": out["pass"]}}


def _chosen_design() -> dict:
    """The mesh the 3-D stage and the mouth case solve, built and checked.

    The pipe probe judges the solver; the body it is given is the other half.  Every
    mouth size the case uses is built from the run's chosen fold and has to be finite,
    closed and outward, so a NaN node or a face doubled onto its own mirror fails this
    probe instead of a main-branch solve (HORN-251).
    """
    import numpy as np

    from bem_cases.common import _jbl_body
    from bem_cases.mouth_ground import MOUTH_SIZES
    from hornflow import mesh as meshmod
    from hornflow.physics.solvers import bempp as adapter

    sizes = {}
    for area in MOUTH_SIZES:
        _params, body, _mic = _jbl_body(area)
        ground = meshmod.ground_image_mesh(body)
        nodes = np.asarray(ground.nodes, dtype=float)
        if not np.isfinite(nodes).all():
            raise ValueError(f"the {area:.2f} m2 mouth-ground mesh carries a NaN node")
        report = adapter.require_sound_mesh(ground)
        sizes[f"{area:.2f}"] = {
            "elements": len(ground.tris),
            "contact_faces": int(ground.meta.get("ground_contact_faces") or 0),
            "volume_m3": round(float(report["signed_volume_m3"]), 6)}
    return sizes


def _irregular() -> dict:
    """The 3-frequency probe (HORN-124): 100, 115 and 130 Hz, judged on c / 2L.

    The same run builds the chosen design's mouth-ground mesh, so the probe covers the
    body as well as the solver (HORN-251).
    """
    from hornflow import bem_probe

    rows = bem_probe.probe()
    design = _chosen_design()
    return {"elements": [values["elements"] for values in design.values()],
            "frequencies": [round(float(row["frequency"]), 2) for row in rows],
            "result": {"rows": rows, "verdict": bem_probe.verdict(rows),
                       "chosen_design": design}}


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


# The stage's grid is the mouth check's 32 points, one solve job each (HORN-253).
STAGE_POINTS_MAX = 32


def _stage_definition(definition) -> tuple[Path, str]:
    """The definition CI can build, and its repository-relative path."""
    path = (ROOT / str(definition)).resolve()
    try:
        relative = path.relative_to(ROOT).as_posix()
    except ValueError:
        raise Refused(f"{definition!r} is outside this repository, so CI cannot "
                      "build it") from None
    if not path.is_file():
        raise Refused(f"no definition at {relative}")
    return path, relative


def stage(definition, out_dir, *, points: int = STAGE_POINTS_MAX, env=None,
          runner=None) -> tuple[int, dict]:
    """The run's own 3-D stage for one design, and the artifact the app merges.

    The whole pipeline runs with ``limits.run_3d``: that is the one path that writes
    ``validation.three_d``, ``field`` and ``event``, because the stage needs the
    architecture and fold stages that choose the design.  Only those three blocks,
    with the design's own sha and this run's commit, go into ``three_d.json``, so the
    app merges a block and never another run's state.  The split stage's plan, solve
    and collect jobs use :func:`stage_point` and :func:`stage_collect` instead.
    """
    import tempfile

    from hornflow.domain.evidence import now_utc
    from hornflow.workflow import run_pipeline

    env = dict(os.environ if env is None else env)
    points = int(points)
    if not 1 <= points <= STAGE_POINTS_MAX:
        raise Refused(f"the 3-D check solves at most {STAGE_POINTS_MAX} band points; "
                      f"asked for {points}")
    path, relative = _stage_definition(definition)
    started = time.time()
    root = Path(tempfile.mkdtemp(prefix="bem-stage-", dir=str(ROOT)))
    grid = case_frequencies(STAGE_CASE)[:points]
    summary = (runner or run_pipeline)(str(path), out_root=str(root),
                                       limits={"run_3d": True,
                                               "three_d_frequencies": grid,
                                               "three_d_fingerprint_hz": max(grid)})
    state_path = Path(summary["run_dir"]) / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    validation = state.get("validation") or {}
    three_d = validation.get("three_d") or {}
    if str(three_d.get("status") or "") != "passed":
        raise Refused("the 3-D stage did not pass: "
                      + str(three_d.get("reason") or three_d.get("status") or "no record"))
    payload = {"kind": "stage", "case": STAGE_CASE, "definition": relative,
               "design_sha256": _file_sha256(path),
               "inputs": (state.get("run") or {}).get("inputs") or {},
               "points": int(three_d.get("band_points")
                             or len((three_d.get("comparison") or {}).get("frequencies")
                                    or []) or points),
               "github": _github(env), "finished_utc": now_utc(),
               "seconds": round(time.time() - started, 1),
               "three_d": three_d, "field": validation.get("field") or {},
               "event": validation.get("event") or {}}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "three_d.json").write_text(json.dumps(payload, indent=2, default=str),
                                      encoding="utf-8")
    return 0, payload


def _file_sha256(path: Path) -> str:
    import hashlib

    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
# A split stage's point file is one frequency of both placements: its own
# ``SimulationRun`` for the ground and one for free-standing, as ``to_dict`` wrote
# them.  Collect concatenates the rows back into the two band runs.
_RUN_ARRAYS = ("frequency_hz", "spl_db", "impedance_real_ohm", "impedance_imag_ohm",
               "excursion_rms_m", "phase_deg", "excursion_peak_m",
               "throat_velocity_m_s", "mouth_velocity_m_s", "group_delay_s",
               "input_power_w", "z_throat", "p_obs")
_COMPLEX_ARRAYS = ("z_throat", "p_obs")
_RUN_SCALARS = ("candidate_id", "architecture_id", "solver", "solver_version",
                "fidelity", "drive_voltage_v", "radiation_angle_sr", "fold_id",
                "manufacturing_variant_id", "grid", "boundary", "validity_flags",
                "metrics", "warnings", "created_utc", "mesh_sha256", "n_elements",
                "max_edge_over_lambda", "formulation", "radiation_condition",
                "observation_points", "c", "rho", "settings_hash")
_RUN_MATCH = ("candidate_id", "n_elements", "settings_hash", "solver",
              "solver_version", "fidelity", "formulation", "radiation_condition",
              "drive_voltage_v", "radiation_angle_sr", "boundary", "observation_points",
              "c", "rho")
# ``mesh_sha256`` is node-order sensitive: 32 separate jobs build the same body in
# either of two orders, so the collect cannot require it to match.  The candidate,
# the element count, the settings and the solver are the geometry's real identity;
# the record carries the first point's hash as evidence (HORN-254).


def _stage_design(definition):
    """The design the split jobs rebuild, from the definition alone.

    The stages before the solve are deterministic and fast (well under a second
    on the shipped example), so plan, solve and collect each build the same fold
    and body mesh instead of passing a mesh between jobs.
    """
    import tempfile

    from hornflow.workflow.orchestrator import Pipeline

    path, _relative = _stage_definition(definition)
    root = Path(tempfile.mkdtemp(prefix="bem-stage-", dir=str(ROOT)))
    pipeline = Pipeline(str(path), out_root=str(root),
                        limits={"three_d_fingerprint_hz":
                                max(case_frequencies(STAGE_CASE))})
    try:
        pipeline.prepare_design()
    except Exception as exc:                       # noqa: BLE001 - refused, not hidden
        raise Refused(f"the design did not pass its stages: {exc}") from None
    return pipeline


def _stage_solve(design, plan, frequency):
    return design.solve_three_d_point(plan, frequency)


def stage_point(definition, frequency, out_dir, *, design=None, solve=None,
                env=None) -> tuple[int, dict]:
    """One band point of the 3-D stage: both placements, on the design's mesh."""
    from hornflow.domain.evidence import now_utc

    path, relative = _stage_definition(definition)
    design = design if design is not None else _stage_design(definition)
    started_utc = now_utc()
    started = time.time()
    plan, _ = design.three_d_plan([float(frequency)])
    cases, skipped = (solve or _stage_solve)(design, plan, float(frequency))
    if not cases:
        reason = (skipped or {}).get("reason") or "the solver returned no run"
        raise Refused(f"the 3-D solver did not run at {float(frequency):g} Hz: {reason}")
    payload = {"case": STAGE_CASE, "frequency": round(float(frequency), 3),
               "definition": relative, "design_sha256": _file_sha256(path),
               "driver_sha256": design.state.run["inputs"].get("driver_sha256"),
               "geometry_sha256": design.state.validation["design"]["geometry_sha256"],
               "measured_sha": _measured_sha(), "started_utc": started_utc,
               "finished_utc": now_utc(),
               "seconds": round(time.time() - started, 1),
               "ground": cases["ground"].to_dict(),
               "free": cases["free"].to_dict()}
    out = Path(out_dir) / STAGE_CASE
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{float(frequency):.3f}.json").write_text(
        json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return 0, payload


def _run_array(payload: dict, key: str):
    """One run column back from the JSON pair list ``to_dict`` wrote."""
    import numpy as np

    value = payload.get(key)
    if value is None:
        return None
    if key in _COMPLEX_ARRAYS:
        array = np.asarray([complex(real, imag) for real, imag in value],
                           dtype=complex)
        shape = payload.get(key + "_shape")
        if shape:
            array = array.reshape(tuple(int(size) for size in shape))
        return array
    return np.asarray(value, dtype=float)


def _merged_run(parts: list[dict], name: str):
    """The one band run from its per-frequency ``SimulationRun.to_dict`` parts."""
    import numpy as np

    from hornflow.physics.solvers.base import SimulationRun

    if not parts:
        raise ValueError(f"no {name} points")
    fields = {}
    for key in _RUN_ARRAYS:
        values = [_run_array(part, key) for part in parts]
        if all(value is None for value in values):
            fields[key] = None
        elif any(value is None for value in values):
            raise ValueError(f"the {name} points disagree about {key}")
        else:
            fields[key] = np.concatenate(values, axis=0)
    first = parts[0]
    for key in _RUN_MATCH:
        if len({str(part.get(key)) for part in parts}) > 1:
            raise ValueError(f"the {name} points disagree about {key}")
    for key in _RUN_SCALARS:
        fields[key] = first.get(key)
    return SimulationRun(**fields)


def _parse_utc(text):
    import datetime as _dt

    return _dt.datetime.fromisoformat(str(text))


def _stage_started(out, points: list) -> str | None:
    """The moment the fan-out started: the plan's stamp, else the first point's."""
    starts = []
    for path in sorted(Path(out).rglob("plan.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if str(data.get("case") or "") == STAGE_CASE and data.get("started_utc"):
            starts.append(str(data["started_utc"]))
    if starts:
        return min(starts)          # the plan job starts before every solve job
    starts = [str(point["started_utc"]) for point in points
              if point.get("started_utc")]
    return min(starts) if starts else None




def stage_collect(definition, out_dir, *, design=None, env=None,
                  now=None) -> tuple[int, dict]:
    """The 32 point files into the artifact the host already downloads.

    It refuses a gap, a point from another definition or commit, and two points
    at one frequency; then it merges the two band runs and writes the record, the
    field and the event into ``three_d.json``.  The duration is the plan's start
    to this collect's end, so the button prints the real fan-out, not a promise.
    """
    from hornflow.domain.evidence import now_utc

    path, relative = _stage_definition(definition)
    design = design if design is not None else _stage_design(definition)
    env = dict(os.environ if env is None else env)
    out = Path(out_dir)
    expected = [round(float(f), 3) for f in case_frequencies(STAGE_CASE)]
    found = {}
    for target in sorted(out.rglob(f"{STAGE_CASE}/*.json")):
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Refused(f"{target.name} is not a readable point") from None
        if str(payload.get("case") or "") != STAGE_CASE:
            continue
        try:
            frequency = round(float(payload.get("frequency")), 3)
        except (TypeError, ValueError):
            raise Refused(f"{target.name} names no frequency") from None
        if frequency in found:
            raise Refused(f"{STAGE_CASE} has two points at {frequency:g} Hz")
        found[frequency] = payload
    missing = [frequency for frequency in expected if frequency not in found]
    if missing:
        raise Refused(f"{STAGE_CASE} is missing {len(missing)} of {len(expected)} "
                      "points: " + ", ".join(f"{f:g}" for f in missing[:6]))
    extra = sorted(set(found) - set(expected))
    if extra:
        raise Refused(f"{STAGE_CASE} has {len(extra)} points off its grid: "
                      + ", ".join(f"{f:g}" for f in extra[:6]))
    mine = _file_sha256(path)
    inputs = design.state.run["inputs"]
    geometry = design.state.validation["design"]["geometry_sha256"]
    for frequency in expected:
        payload = found[frequency]
        if str(payload.get("definition") or "") != relative:
            raise Refused(f"the {frequency:g} Hz point solved "
                          f"{payload.get('definition')!r}, not {relative!r}")
        if str(payload.get("design_sha256") or "") != mine:
            raise Refused(f"the {frequency:g} Hz point measured a different design")
        if (not inputs.get("driver_sha256") or not payload.get("driver_sha256") or
                payload["driver_sha256"] != inputs["driver_sha256"]):
            raise Refused(f"the {frequency:g} Hz point has a different or unknown driver")
        if not geometry or payload.get("geometry_sha256") != geometry:
            raise Refused(f"the {frequency:g} Hz point measured a different geometry")
    shas = {str(payload.get("measured_sha") or "") for payload in found.values()}
    if len(shas) != 1 or "" in shas:
        raise Refused("the points name different commits: "
                      + ", ".join(sorted(sha[:9] for sha in shas)))
    plan, _ = design.three_d_plan(expected)
    try:
        cases = {"ground": _merged_run([found[f]["ground"] for f in expected],
                                       "ground"),
                 "free": _merged_run([found[f]["free"] for f in expected], "free")}
    except (KeyError, TypeError, ValueError) as exc:
        raise Refused(f"the points cannot be merged: {exc}") from None
    record = design.three_d_record(cases, plan)
    validation = design.state.validation
    finished_utc = str(now or now_utc())
    started = _stage_started(out, list(found.values()))
    seconds = (round(max(0.0, (_parse_utc(finished_utc)
                               - _parse_utc(started)).total_seconds()), 1)
               if started else None)
    payload = {"kind": "stage", "case": STAGE_CASE, "definition": relative,
               "design_sha256": mine, "inputs": design.state.run.get("inputs") or {},
               "points": len(expected),
               "github": _github(env), "finished_utc": finished_utc,
               "seconds": seconds, "three_d": record,
               "field": validation.get("field") or {},
               "event": validation.get("event") or {}}
    out.mkdir(parents=True, exist_ok=True)
    (out / "three_d.json").write_text(json.dumps(payload, indent=2, default=str),
                                      encoding="utf-8")
    return 0, payload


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


def main(command: str, out, *, table=None, env=None, case: str | None = None,
         frequency: float | None = None, measure=None, adapter=None,
         diagnostic: bool = False, definition: str | None = None,
         points: int | None = None) -> int:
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
    if command == "stage":
        if not definition:
            print("bem_job: stage <definition> [out_dir] [--points N]", file=sys.stderr)
            return 2
        try:
            status, payload = stage(definition, out, env=env,
                                    points=int(points or STAGE_POINTS_MAX))
        except Refused as exc:
            print(f"bem_job: stage refused: {exc}", file=sys.stderr)
            return 2
        print(f"bem_job: stage {payload['definition']}, {payload['points']} points, "
              f"{payload['seconds']} s, run {payload['github'].get('run_id')}")
        return status
    if command == "stage-point":
        if not definition or frequency is None:
            print("bem_job: stage-point <definition> <frequency> [out_dir]",
                  file=sys.stderr)
            return 2
        try:
            status, payload = stage_point(definition, float(frequency), out, env=env)
        except Refused as exc:
            print(f"bem_job: stage-point refused: {exc}", file=sys.stderr)
            return 2
        print(f"bem_job: stage-point {payload['definition']}, "
              f"{payload['frequency']:g} Hz, {payload['seconds']} s")
        return status
    if command == "stage-collect":
        if not definition:
            print("bem_job: stage-collect <definition> [out_dir]", file=sys.stderr)
            return 2
        try:
            status, payload = stage_collect(definition, out, env=env)
        except Refused as exc:
            print(f"bem_job: stage-collect refused: {exc}", file=sys.stderr)
            return 2
        print(f"bem_job: stage-collect {payload['definition']}, "
              f"{payload['points']} points, {payload['seconds']} s, "
              f"run {payload['github'].get('run_id')}")
        return status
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
    points = None
    if "--points" in argv:
        at = argv.index("--points")
        try:
            points = int(argv[at + 1])
        except (IndexError, ValueError):
            print("bem_job: --points needs a whole number", file=sys.stderr)
            return 2
        del argv[at:at + 2]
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
    case = frequency = definition = None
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
    elif command == "stage":
        if not rest:
            print("bem_job: stage <definition> [out_dir] [--points N]", file=sys.stderr)
            return 2
        definition, rest = rest[0], rest[1:]
    elif command == "stage-point":
        if len(rest) < 2:
            print("bem_job: stage-point <definition> <frequency> [out_dir]",
                  file=sys.stderr)
            return 2
        definition, rest = rest[0], rest[1:]
        frequency = float(rest[0])
        rest = rest[1:]
    elif command == "stage-collect":
        if not rest:
            print("bem_job: stage-collect <definition> [out_dir]", file=sys.stderr)
            return 2
        definition, rest = rest[0], rest[1:]
    if rest:
        out = Path(rest[0])
    return main(command, out, case=case, frequency=frequency, env=os.environ,
                diagnostic=diagnostic, definition=definition, points=points)


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv[1:]))

