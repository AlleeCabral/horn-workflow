"""The 3-D solver registry and the richer result record.

Run:  python3 -m pytest tests/test_solver_registry.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config                                                 # noqa: E402
from hornflow.physics.solvers import registry                               # noqa: E402
from hornflow.physics.solvers.base import SimulationRun                     # noqa: E402
from hornflow.workflow.orchestrator import run_pipeline                    # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"


class _FakeSolver:
    name = "fake-bem"
    version = "0"
    fidelity = "BEM_SIMULATION"

    def __init__(self, params):
        self.params = params

    def solve(self, *, master, candidate, frequencies=None, **_kw):
        f = np.asarray(frequencies if frequencies is not None
                       else self.params.simulation.frequencies(), dtype=float)
        n = len(f)
        return SimulationRun(
            candidate_id=candidate.fold_id, architecture_id=master.architecture_id,
            solver=self.name, solver_version=self.version, fidelity=self.fidelity,
            frequency_hz=f, drive_voltage_v=1.0, spl_db=np.zeros(n),
            impedance_real_ohm=np.ones(n), impedance_imag_ohm=np.zeros(n),
            excursion_rms_m=np.zeros(n), phase_deg=np.zeros(n),
            z_throat=np.full(n, 2.0 + 3.0j), p_obs=np.ones(n, dtype=complex),
            formulation="test", radiation_condition="free",
            n_elements=10, mesh_sha256="0" * 64, c=343.0, rho=1.205)


def test_registry_knows_bempp_and_how_to_install_it():
    assert "bempp" in registry.registered()
    assert "bempp-cl" in registry.INSTALL_HINT
    assert registry.bempp_installed() is True


def test_choose_skips_with_the_install_hint_when_bempp_is_hidden(monkeypatch):
    monkeypatch.setattr(registry, "bempp_installed", lambda: False)
    solver, skipped = registry.choose(config.load(EXAMPLE))
    assert solver is None
    assert skipped["status"] == "skipped"
    assert skipped["reason"] == "solver unavailable"
    assert "bempp-cl" in skipped["install"]


def test_a_registered_solver_runs():
    params = config.load(EXAMPLE)
    registry.register("fake", lambda p: _FakeSolver(p))
    master = type("M", (), {"architecture_id": "a"})()
    candidate = type("C", (), {"fold_id": "f"})()
    run, skipped = registry.solve(params, master=master, candidate=candidate,
                                  frequencies=np.array([60.0, 100.0]), name="fake")
    assert skipped is None
    assert run.solver == "fake-bem"
    assert run.z_throat.shape == (2,)


def test_the_record_carries_complex_columns_as_json():
    run = _FakeSolver(config.load(EXAMPLE)).solve(
        master=type("M", (), {"architecture_id": "a"})(),
        candidate=type("C", (), {"fold_id": "f"})(), frequencies=[60.0])
    d = run.to_dict()
    text = json.dumps(d)                      # state.json must be able to hold it
    assert "[2.0, 3.0]" in text.replace(" ", " ")
    assert d["z_throat_shape"] == [1]
    assert d["formulation"] == "test"


def test_stage_10_runs_the_registered_solver(tmp_path, monkeypatch):
    registry.register("fake", lambda p: _FakeSolver(p))
    monkeypatch.setattr(registry, "DEFAULT", "fake")
    s = run_pipeline(EXAMPLE, out_root=tmp_path,
                     limits={"wall_mm": 18.0, "run_3d": True})
    state = json.loads((Path(s["run_dir"]) / "state.json").read_text())
    assert state["validation"]["three_d"]["status"] == "passed"
    assert state["validation"]["three_d"]["solver"] == "fake-bem"
    assert any(run["solver"] == "fake-bem" for run in state["simulation_runs"])


def test_stage_10_records_the_skip_when_bempp_is_hidden(tmp_path, monkeypatch):
    monkeypatch.setattr(registry, "bempp_installed", lambda: False)
    monkeypatch.setattr(registry, "DEFAULT", "bempp")
    s = run_pipeline(EXAMPLE, out_root=tmp_path,
                     limits={"wall_mm": 18.0, "run_3d": True})
    state = json.loads((Path(s["run_dir"]) / "state.json").read_text())
    record = state["validation"]["three_d"]
    assert record["status"] == "skipped"
    assert record["reason"] == "solver unavailable"
    assert "bempp-cl" in record["install"]
