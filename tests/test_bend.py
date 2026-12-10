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
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, fold                                        # noqa: E402
from hornflow.app import view as V                                       # noqa: E402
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


def test_the_editor_round_trips_a_path_byte_for_byte():
    """Open the editor on a path, change nothing, send it back: the same path.

    The server hands the editor one row per bend - the leg before it, the signed
    angle, the radius and the plane - plus the tail leg.  Sending those back
    unchanged must rebuild the same spec, so a drag that was not made cannot
    silently rewrite the path.
    """
    length = _master_length()
    specs = [
        fold.PathSpec.straight(length),
        fold.PathSpec.j_fold(length, 0.4),
        fold.PathSpec.u_fold(length, 0.33),
        fold.PathSpec.serpentine(length, 0.2),
    ]
    _, master = build_master(config.load(EXAMPLE), "folded_horn")
    centreline = fold.PathSpec.u_fold(master.length, 0.33).to_centreline(master.length)
    candidate = fold.build_fold_candidate("u_fold", master, centreline,
                                          {"f_passband_max": 200.0})
    specs.append(fold.path_spec.spec_from_bends(candidate.bends, master.length))

    for spec in specs:
        bends, tail = fold.path_spec.editor_bends(spec)
        rebuilt = fold.path_spec.spec_from_editor(bends, tail, length)
        assert rebuilt.to_dict() == spec.to_dict(), (spec.to_dict(), rebuilt.to_dict())


def test_a_negative_arc_turns_the_other_way_without_a_cusp():
    """A -90 deg arc mirrors the turn; it does not walk backwards along the leg.

    The old sampler used the signed angle as the parameter, so the first chord of
    a negative arc went behind the path and the centreline had a cusp there.
    """
    spec = fold.PathSpec.serpentine(_master_length(), 0.2)
    points = spec.to_centreline(_master_length()).points
    tangents = np.diff(points, axis=0)
    dots = np.sum(tangents[:-1] * tangents[1:], axis=1)
    assert min(dots) > 0.0, min(dots)

    spec2 = fold.PathSpec([fold.Leg(0.2), fold.Arc(0.2, -90.0), fold.Leg(0.2)],
                          length_m=0.2 + fold.path_spec.arc_polyline_length(
                              fold.Arc(0.2, -90.0)) + 0.2)
    points2 = spec2.to_centreline().points
    tangents2 = np.diff(points2, axis=0)
    dots2 = np.sum(tangents2[:-1] * tangents2[1:], axis=1)
    assert min(dots2) > 0.0, min(dots2)


def test_the_s_preset_is_a_path_the_model_answers():
    """The S the editor offers is measured and answers with its checks.

    The two arcs turn opposite ways, and the model reports both.  On the JBL duct
    (1.0 m tall in the bend plane) an S at any radius that fits the 1.5 m path
    crosses its own inner wall, so the answer may be a failed check; what this
    pins is that the path is evaluated, not refused as malformed or a cusp.
    """
    _, master = build_master(config.load(EXAMPLE), "folded_horn")
    spec = fold.PathSpec.serpentine(master.length, 0.2)
    report = fold.check_path(spec, master, {"f_passband_max": 200.0})

    bends = report["bends"]
    assert len(bends) == 2
    assert [arc.angle_deg for arc in spec.arcs()] == [90.0, -90.0]
    points = spec.to_centreline(master.length).points
    first, last = points[1] - points[0], points[-1] - points[-2]
    cosine = float(np.dot(first / np.linalg.norm(first),
                          last / np.linalg.norm(last)))
    assert cosine > 0.99, cosine          # the second arc turns the path back
    assert report["checks"] and report["evidence"] == "ANALYTICAL_ESTIMATE"
    assert report["fits_length"] is True


def test_the_bend_panel_opens_on_the_design_path(tmp_path):
    """The editor opens on the design's own spec: straight until a fold is saved.

    The spec is the one the design candidate was built from, not a rebuild, so the
    rows and the picture are the same path (ADR-0019).
    """
    summary = run_pipeline(EXAMPLE, out_root=tmp_path / "runs")
    state = json.loads(Path(summary["run_dir"], "state.json").read_text())
    view = V.build_view(state, now="2026-12-01T00:00:00+00:00")
    design = next(c for c in state["fold_candidates"]
                  if c["fold_id"] == state["validation"]["design"]["fold_id"])

    assert design["family"] == "straight", design
    assert design["metadata"]["path_spec"]
    assert view["bend"]["path_spec"] == design["metadata"]["path_spec"]
    assert view["bend"]["presets"]
    # A straight design has no bend rows; the presets are how a fold is tried.
    assert view["bend"]["bends"] == [], view["bend"]["bends"]


def test_the_run_3d_check_button_is_the_models_and_names_its_price(tmp_path):
    """The Viewer's button: enabled on a live run, and it says how long it takes.

    The words, the price and the reason are the model's (`view.bend.run_3d`), so
    the page cannot invent a time or offer a button that cannot run.
    """
    summary = run_pipeline(EXAMPLE, out_root=tmp_path / "runs")
    state = json.loads(Path(summary["run_dir"], "state.json").read_text())
    live = V.build_view(state, now="2026-12-01T00:00:00+00:00", host="local")
    button = live["bend"]["run_3d"]
    assert button["label"] == "Run the 3-D check"
    assert button["enabled"] is True and button["reason"] == ""
    assert "minutes" in button["expected"] and "48 solves" in button["expected"]
    assert "295.4 s" in button["why"]
    static = V.build_view(state, now="2026-12-01T00:00:00+00:00", host="static")
    assert static["bend"]["run_3d"]["enabled"] is False
    assert "static copy" in static["bend"]["run_3d"]["reason"]


def test_an_impossible_path_is_a_failed_check_not_a_400(project):
    """A well-formed path that cannot fit is 200 with a failed check (plan 0.3).

    400 stays for malformed input: a path with an unknown key is a broken
    request, not a bend that does not fit.
    """
    a = _actions(project)
    too_long = {"parts": [{"leg_m": 4.0}, {"radius_m": 0.33, "angle_deg": 180.0},
                          {"leg_m": 0.0}]}
    out = a.bend_preview(run_id=a.run_dir.name, path_spec=too_long)
    report = out["report"]
    assert report["fits_length"] is False and report["ok"] is False
    assert report["reasons"] and "does not fit" in report["reasons"][0]
    assert out["glb_base64"] == ""
    assert out["bends"], "the editor still needs its rows to mark the check"


def test_the_preview_writes_each_bend_label_from_the_editor_row(project):
    """One number per bend: the drawing's label is the value its slider holds.

    The U fold is asked for 180 deg, and the bend the model measures covers a little
    less of the arc than that, so a label taken from the measurement prints 175 deg
    beside a slider reading 180 (and the built radius beside the editor's own).  The
    label is written from the editor's row, which is the same row the slider prints.
    """
    a = _actions(project)
    out = a.bend_preview(run_id=a.run_dir.name, path_spec=_spec())

    row = out["bends"][0]
    label = out["side_view"]["bends"][0]["label"]
    assert row["angle_deg"] == 180.0, "the editor's own row is the U fold asked for"
    assert "%.0f deg" % row["angle_deg"] in label, (label, row)
    assert "%.2f m" % row["radius_m"] in label, (label, row)


def test_the_drawing_names_its_box_apart_from_the_outside_size(project):
    """The picture is the bend plane; the outside size is the finished box.

    The drawing's height is the duct's extent in the plane it turns in, and the
    outside size's height is the third axis, which this view does not show, so the
    two numbers cannot agree.  Each is named for what it measures, so a reader sees
    why they differ (HORN-188).
    """
    a = _actions(project)
    size = a.bend_preview(run_id=a.run_dir.name,
                          path_spec=_spec())["side_view"]["size"]

    assert size["drawing"][1] != size["outside"][1]
    assert "in this view" in size["drawing_text"]
    assert "outside the walls" in size["outside_text"]
    assert size["drawing_text"] in size["caption"]
    assert size["outside_text"] in size["caption"]
    # the two labels the page places are written here, with the same numbers
    labels = size["labels"]
    assert labels["width"] == "%.2f m wide in this view" % size["drawing"][0]
    assert labels["height"] == "%.2f m tall in this view" % size["drawing"][1]


def test_the_panels_row_says_panels_and_not_a_bare_count(project):
    """"6 panels, about 55 kg": the row names what the count counts (HORN-188)."""
    a = _actions(project)
    report = a.bend_preview(run_id=a.run_dir.name, path_spec=_spec())["report"]
    text = {check["key"]: check["text"] for check in report["checks"]}["panels"]
    assert re.fullmatch(r"\d+ panels?, about \d+ kg", text), text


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

    record = state["validation"]["fold_selection"]["saved_path"]
    assert record["present"] is True and record["used"] is True, record
    view = V.build_view(state, now="2026-12-01T00:00:00+00:00")
    assert view["bend"]["saved_note"]["used"] is True
    assert view["bend"]["saved_note"]["text"] == "Your saved bend was built."
    # ADR-0019: the run built the owner's path, so it is the design the app shows.
    # This definition is hand-written, so there is no save moment to print.
    design = state["validation"]["design"]
    assert design["kind"] == "fold", design
    assert design["fold_id"] == chosen["fold_id"]
    assert view["design"]["label"] == "Design: your saved path", view["design"]


def test_a_saved_bend_that_fails_a_check_says_so_and_names_the_fold(tmp_path):
    """Design call 1: the run says which check refused the saved path.

    A U at 0.05 m crosses its own inner wall on this duct, so the run must not
    build it; it says so, names the check, and names the fold it used instead.
    """
    length = _master_length()
    spec = fold.PathSpec.u_fold(length, 0.05).to_dict()
    params_dir = _params_copy(tmp_path)
    raw = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    raw["fold"] = {"path_spec": spec}
    definition = params_dir / "saved_path_bad.yaml"
    definition.write_text(yaml.safe_dump(raw), encoding="utf-8")

    summary = run_pipeline(definition, out_root=tmp_path / "runs")
    state = json.loads(Path(summary["run_dir"], "state.json").read_text())

    record = state["validation"]["fold_selection"]["saved_path"]
    assert record["present"] is True
    assert record["used"] is False
    assert record["check"] == "the wall check", record
    assert record["reason"]
    assert state["validation"]["fold_selection"]["chosen"]["family"] != "path"

    view = V.build_view(state, now="2026-12-01T00:00:00+00:00")
    note = view["bend"]["saved_note"]
    assert note["used"] is False
    assert note["text"] == ("Your saved bend failed the wall check. "
                            "The design stays straight.")
    # A saved path that failed a check is not the design: the app shows straight.
    assert state["validation"]["design"]["kind"] == "straight"
    assert view["design"]["label"] == "Design: straight", view["design"]
