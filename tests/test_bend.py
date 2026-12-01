"""The bend preview endpoint and the saved path (HORN-96).

The editor posts a path and gets the live checks plus a GLB; the endpoint writes
nothing and starts nothing. "Save as fold candidate" writes the path into a
variant through the brief store, and the next run treats it as one more fold
candidate under D3.

Run standalone:   python3 tests/test_bend.py
Run under pytest: python3 -m pytest tests/test_bend.py -q
"""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, fold                                        # noqa: E402
from hornflow.app.actions import ApiError                                # noqa: E402
from hornflow.architecture.front_loaded import build_master              # noqa: E402
from hornflow.io.state_store import update_state                         # noqa: E402
from hornflow.workflow.orchestrator import run_pipeline                  # noqa: E402

from conftest import _actions                                            # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"


def _hash_tree(root) -> str:
    digest = hashlib.sha256()
    for path in sorted(Path(root).rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def _master_length() -> float:
    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    return master.length


def _spec(radius: float = 0.33) -> dict:
    return fold.PathSpec.u_fold(_master_length(), radius).to_dict()



def test_bend_preview_returns_the_report_and_a_glb_and_writes_nothing(project):
    a = _actions(project)
    before = _hash_tree(a.run_dir)

    out = a.bend_preview(run_id=a.run_dir.name, path_spec=_spec())

    assert _hash_tree(a.run_dir) == before, "the preview wrote into the run"
    report = out["report"]
    assert report["evidence"] == "ANALYTICAL_ESTIMATE"
    assert report["bends"] and report["risk_bands"]["low_above"] > 0
    assert report["centreline_length_m"] > 0.0
    assert report["panel_count"] > 0 and report["est_mass_kg"] > 0.0
    assert base64.b64decode(out["glb_base64"])[:4] == b"glTF"
    assert out["path_spec"]["parts"] and out["elapsed_ms"] >= 0.0


def test_bend_preview_refuses_a_run_in_progress(project):
    a = _actions(project)
    update_state(a.run_dir / "state.json",
                 lambda st: st.run.__setitem__("status", "running"))
    try:
        with pytest.raises(ApiError) as exc:
            a.bend_preview(run_id=a.run_dir.name, path_spec=_spec())
        assert exc.value.code == "run_in_progress" and exc.value.status == 409
    finally:
        update_state(a.run_dir / "state.json",
                     lambda st: st.run.__setitem__("status", "completed"))


def test_bend_preview_rejects_an_unknown_key_in_the_path(project):
    a = _actions(project)
    bad = {"parts": [{"leg_m": 0.2, "bend_m": 0.1}]}
    with pytest.raises(ApiError) as exc:
        a.bend_preview(run_id=a.run_dir.name, path_spec=bad)
    assert exc.value.code == "bad_path" and exc.value.status == 400
    assert exc.value.extra.get("field") == "path_spec"


def test_bend_preview_refuses_a_path_that_cannot_fit_the_run(project):
    a = _actions(project)
    too_long = {"parts": [{"leg_m": 4.0}, {"radius_m": 0.33, "angle_deg": 180.0},
                          {"leg_m": 0.0}]}
    with pytest.raises(ApiError) as exc:
        a.bend_preview(run_id=a.run_dir.name, path_spec=too_long)
    assert exc.value.code == "bad_path" and "does not fit" in str(exc.value)


def _params_copy(tmp_path) -> Path:
    """A definition folder whose driver reference resolves (the JBL example's)."""
    params_dir = tmp_path / "params"
    shutil.copytree(ROOT / "params", params_dir)
    return params_dir


def test_a_definition_with_fold_path_spec_loads_and_an_unknown_key_is_refused(
        tmp_path):
    params_dir = _params_copy(tmp_path)
    raw = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    raw["fold"] = {"path_spec": _spec()}
    good = params_dir / "with_path.yaml"
    good.write_text(yaml.safe_dump(raw), encoding="utf-8")
    params = config.load(good)
    assert params.raw["fold"]["path_spec"]["parts"]

    raw["fold"] = {"path_spec": {"parts": [{"leg_m": 0.2, "bend_m": 0.1}]}}
    bad = params_dir / "bad_path.yaml"
    bad.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(config.ConfigError) as exc:
        config.load(bad)
    assert "fold.path_spec.parts[0]" in str(exc.value)

    raw["fold"] = {"path_spec": _spec(), "transport": 1}
    other = params_dir / "other.yaml"
    other.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(config.ConfigError) as exc:
        config.load(other)
    assert "fold" in str(exc.value)


def test_a_saved_path_spec_produces_a_run_whose_chosen_fold_has_that_path(tmp_path):
    """The saved path competes under D3 and wins when it is the lowest-risk fold.

    A J fold at radius 0.5 m is a gentler bend than any preset offers, so it wins
    on risk and on compactness; the run must carry it as a candidate with its own
    id, its live numbers and the path itself.
    """
    length = _master_length()
    spec = fold.PathSpec.j_fold(length, 0.5).to_dict()
    params_dir = _params_copy(tmp_path)
    raw = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    raw["fold"] = {"path_spec": spec}
    definition = params_dir / "saved_path.yaml"
    definition.write_text(yaml.safe_dump(raw), encoding="utf-8")

    summary = run_pipeline(definition, out_root=tmp_path / "runs")
    state = json.loads(Path(summary["run_dir"], "state.json").read_text())

    saved = [c for c in state["fold_candidates"]
             if (c.get("metadata") or {}).get("source") == "saved path"]
    assert len(saved) == 1, [c.get("family") for c in state["fold_candidates"]]
    assert saved[0]["metadata"]["path_spec"] == spec
    assert saved[0]["metadata"]["live"]["worst_risk"] in ("low", "medium", "high")
    assert saved[0]["area_report"]["rms"] <= 1e-3

    chosen = state["validation"]["fold_selection"]["chosen"]
    assert chosen["family"] == "path", chosen
    assert chosen["fold_id"] == state["final_recommendations"][
        "best_folded_horn"]["fold_id"]
