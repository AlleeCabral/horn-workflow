"""The 3-D stage's cost: one body mesh, two solves, four blocks off them.

Should-fix 9 of the Phase 3 review: the field map and the sound at the event read
the 24-frequency band solves (observation points passed in) instead of eight extra
solves, the body mesh is built once, and the event's frequency is one of the band's
own rows.

Run:  python3 -m pytest tests/test_three_d_stage.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, fold                                      # noqa: E402
from hornflow.architecture.front_loaded import build_master            # noqa: E402
from hornflow.physics import field_map                                 # noqa: E402
from hornflow.physics.solvers import registry                          # noqa: E402
from hornflow.workflow.orchestrator import Pipeline                   # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
LIMITS = {"f_passband_max": 200.0, "wall_mm": 18.0, "min_bend_radius_m": 0.0}


def _candidate():
    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    return params, master, fold.StraightFold().generate(master, LIMITS)[0]


class _Run:
    """A solver run with every point at 100 dB, so the blocks only need shapes."""

    def __init__(self, frequencies, n_points):
        f = np.asarray(frequencies, dtype=float)
        self.frequency_hz = f
        self.p_obs = np.full((len(f), n_points), field_map.P_REF * 10.0 ** 5.0,
                             dtype=complex)
        self.z_throat = np.full(len(f), 1.0 + 0.0j)
        self.spl_db = np.full(len(f), 100.0)
        self.n_elements = 2848
        self.max_edge_over_lambda = 0.35
        self.mesh_sha256 = "0" * 64
        self.solver = "bempp-cl"
        self.solver_version = "0.4.2"
        self.fidelity = "BEM_SIMULATION"
        self.formulation = "exterior-open"
        self.radiation_condition = "ground, image mesh"

    def to_dict(self) -> dict:
        return {"solver": self.solver, "frequency_hz": [float(v) for v in self.frequency_hz]}


def test_the_stage_is_one_point_array_and_one_body_mesh(monkeypatch):
    from hornflow.manufacturing import meshbuild

    params, _master, candidate = _candidate()
    built = {"n": 0}
    real = meshbuild.exterior_body_mesh

    def counting(*args, **kwargs):
        built["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(meshbuild, "exterior_body_mesh", counting)
    plan = field_map.stage_points(params, candidate)
    assert built["n"] == 1
    field_n = plan["field"]["count"]
    event_n = plan["event"]["count"]
    assert len(plan["points"]) == field_n + event_n
    assert plan["event"]["offset"] == field_n
    # 7 x 11 mouth + two 37-point arcs; 13 x 17 map + 9 distances + 121 at 10 m
    assert field_n == 7 * 11 + 2 * 37
    assert event_n == 13 * 17 + 9 + field_map.WIDTH_COLUMNS
    assert plan["floor"] == pytest.approx(
        field_map.ground_height(candidate, body=plan["body"]))


def test_the_3d_stage_uses_the_design_shown_in_the_viewer(tmp_path, monkeypatch):
    pipeline = Pipeline(EXAMPLE, out_root=tmp_path).prepare_design()
    design = pipeline.state.validation["design"]
    assert pipeline.design_fold.fold_id == design["fold_id"]
    assert design["geometry_sha256"]
    assert pipeline.chosen_fold.fold_id != pipeline.design_fold.fold_id
    seen = []
    monkeypatch.setattr(field_map, "stage_points",
                        lambda params, candidate: seen.append(candidate) or {})

    pipeline.three_d_plan([100.0])

    assert seen == [pipeline.design_fold]


def test_an_inline_driver_is_fingerprinted_by_the_definition(tmp_path):
    """A definition that carries its driver inline still gets a driver hash.

    The split 3-D stage records `driver_sha256` per point and refuses an empty one,
    so an inline driver (params/horn_80_250Hz.yaml) had no usable 3-D check at all
    (HORN-256 review).  The inline driver is part of the definition, so the
    definition's own hash is what identifies it.
    """
    inline = ROOT / "params" / "horn_80_250Hz.yaml"
    pipeline = Pipeline(inline, out_root=tmp_path).prepare_design()
    inputs = pipeline.state.run["inputs"]
    assert inputs["driver"] is None
    assert inputs["driver_sha256"] == inputs["definition_sha256"]


def test_the_two_band_solves_carry_every_point(monkeypatch):
    params, master, candidate = _candidate()
    plan = field_map.stage_points(params, candidate)
    calls = []

    def fake(params, *, master=None, candidate=None, frequencies=None, ground=False,
             observation_points=None, body=None, **_kw):
        assert body is not None
        if frequencies is None:
            frequencies = field_map.band_frequencies(params, 24)
        calls.append({"ground": ground, "n_freq": len(frequencies),
                      "n_points": len(observation_points),
                      "frequencies": np.asarray(frequencies, dtype=float)})
        return _Run(frequencies, len(observation_points)), None

    monkeypatch.setattr(registry, "solve", fake)
    orch = object.__new__(Pipeline)
    orch.params = params
    orch.master = master
    orch.design_fold = candidate
    orch.state = SimpleNamespace(simulation_runs=[])
    orch.progress = (lambda message: None)
    cases, skipped, plan = orch._solve_three_d(registry, plan)
    assert skipped is None and set(cases) == {"ground", "free"}
    assert len(calls) == 2
    assert all(c["n_points"] == len(plan["points"]) for c in calls)
    assert all(c["n_freq"] == 24 for c in calls)
    assert [c["ground"] for c in calls] == [False, True]
    assert len(orch.state.simulation_runs) == 2
    # The per-point field lives in validation["field"]/["event"], not in state.json
    assert all("p_obs" not in rec for rec in orch.state.simulation_runs)


def test_the_field_and_the_event_read_the_same_runs_without_another_solve(monkeypatch):
    params, master, candidate = _candidate()
    plan = field_map.stage_points(params, candidate)
    band = field_map.band_frequencies(params, 24)

    def boom(*_a, **_k):
        raise AssertionError("the blocks must not start a solve of their own")

    monkeypatch.setattr(registry, "solve", boom)
    ground = _Run(band, len(plan["points"]))
    free = _Run(band, len(plan["points"]))
    field = field_map.field_block(params, candidate, ground, plan=plan,
                                  rows=field_map.polar_rows(band))
    event = field_map.event_block(params, candidate, ground, free, plan=plan)
    assert field["available"] is True and event["available"] is True
    assert len(field["frequencies_hz"]) == field_map.POLAR_FREQUENCIES
    assert field["frequency_hz"] == pytest.approx(field["frequencies_hz"][3], abs=0.01)
    assert round(event["frequency_hz"], 2) in [round(float(v), 2) for v in band]
    assert event["frequency_hz"] == pytest.approx(
        float(band[field_map.nearest_row(band, field_map.EVENT_FREQUENCY_HZ)]), abs=0.01)
    assert len(event["map"]["cells"]) == field_map.MAP_SHAPE[0]


def test_the_polar_rows_are_band_rows_spread_across_the_band():
    band = field_map.band_frequencies(config.load(EXAMPLE), 24)
    rows = field_map.polar_rows(band)
    assert len(rows) == 6
    assert rows[0] == 0 and rows[-1] == len(band) - 1
    assert rows == sorted(set(rows))
    assert field_map.polar_rows([100.0, 200.0]) == [0, 1]


def test_a_split_stage_fingerprints_the_mesh_at_the_band_max(monkeypatch):
    """One frequency per job still records the worst lambda ratio (HORN-254)."""
    params, master, candidate = _candidate()
    plan = field_map.stage_points(params, candidate)
    seen = []

    def fake(params, *, master=None, candidate=None, frequencies=None, ground=False,
             observation_points=None, body=None, **kw):
        if frequencies is None:
            frequencies = field_map.band_frequencies(params, 24)
        seen.append(kw.get("fingerprint_frequency"))
        return _Run(frequencies, len(observation_points)), None

    monkeypatch.setattr(registry, "solve", fake)
    orch = object.__new__(Pipeline)
    orch.params = params
    orch.master = master
    orch.design_fold = candidate
    orch.state = SimpleNamespace(simulation_runs=[])
    orch.progress = (lambda message: None)
    orch.limits = {"three_d_fingerprint_hz": 200.0}

    cases, skipped, _plan = orch._solve_three_d(registry, plan)

    assert skipped is None and set(cases) == {"ground", "free"}
    assert seen == [200.0, 200.0]


def test_the_3d_solve_passes_its_progress_callback_to_the_solver(monkeypatch):
    """HORN-258: the solver reports every solved frequency on the pipeline's own channel."""
    params, master, candidate = _candidate()
    plan = field_map.stage_points(params, candidate)
    seen = []
    notes = []

    def fake(params, *, master=None, candidate=None, frequencies=None, ground=False,
             observation_points=None, body=None, progress=None, **_kw):
        if frequencies is None:
            frequencies = field_map.band_frequencies(params, 24)
        seen.append(progress)
        if progress is not None:
            progress("solved one")
        return _Run(frequencies, len(observation_points)), None

    monkeypatch.setattr(registry, "solve", fake)
    orch = object.__new__(Pipeline)
    orch.params = params
    orch.master = master
    orch.design_fold = candidate
    orch.state = SimpleNamespace(simulation_runs=[])
    orch.progress = notes.append

    orch._solve_three_d(registry, plan)

    assert seen == [notes.append, notes.append]
    assert notes == ["solved one", "solved one"]


def test_the_solver_reports_each_solved_frequency(monkeypatch):
    """HORN-258: a band solve says how far it is, one line per solved frequency.

    The adapter's exterior solve is stubbed, so this is the reporting contract
    only: the callback the stage passes in gets one message per solved point.
    """
    if not registry.bempp_installed():
        pytest.skip("bempp-cl is not installed")
    from hornflow.physics.solvers import bempp as adapter

    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    candidate = fold.StraightFold().generate(master, {"wall_mm": 18.0})[0]

    def fake(solved, *, frequency, c, rho, points):
        return 1.0 + 0j, np.zeros(len(points), dtype=complex)

    monkeypatch.setattr(adapter, "exterior_response", fake)
    notes = []

    adapter.BemppSolver(params).solve(
        master=master, candidate=candidate, frequencies=[60.0, 80.0],
        progress=notes.append)

    assert notes == ["3-D free-standing case: 1 of 2 frequencies solved (60 Hz)",
                     "3-D free-standing case: 2 of 2 frequencies solved (80 Hz)"]
