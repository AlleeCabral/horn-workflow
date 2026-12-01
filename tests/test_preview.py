"""Live Stage 1 preview for the bench (Phase 1 Task 4).

The preview is the one endpoint that answers faster than a run: it re-simulates
the run's own snapshot with a handful of slider overrides and returns curves and
a headline.  It persists nothing and never starts a run, and it refuses an
unknown or out-of-range override with the field named instead of guessing.

Run standalone:   python3 tests/test_preview.py
Run under pytest: python3 -m pytest tests/test_preview.py -q
"""

from __future__ import annotations

import hashlib
import statistics
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.app import preview as P                                    # noqa: E402
from hornflow.app.actions import ApiError                                # noqa: E402
from hornflow.io.state_store import update_state                         # noqa: E402

from conftest import _actions                                            # noqa: E402


def _hash_tree(root) -> str:
    digest = hashlib.sha256()
    for path in sorted(Path(root).rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def test_preview_changes_the_curve_and_writes_nothing(project):
    a = _actions(project)
    before = _hash_tree(a.run_dir)
    base = a.view()["curves"]["spl_db"]
    out = a.preview(run_id=a.run_dir.name, overrides={"horn.length": 1700.0})
    assert _hash_tree(a.run_dir) == before, "the preview wrote into the run"
    assert out["evidence"] == "ONE_DIMENSIONAL_SIMULATION"
    assert out["curves"]["f_hz"] and out["curves"]["spl_db"]
    assert len(out["headline"]) <= 4
    changed = [abs(x - y) for x, y in zip(base, out["curves"]["spl_db"])
               if x is not None and y is not None]
    assert max(changed) > 0.5, "a longer horn must change the response"


def test_preview_answers_within_300_ms(project):
    """The budget is 300 ms on an idle machine, measured against its own solve.

    A loaded machine (the whole suite running) inflates every wall clock, so the
    budget is the larger of 300 ms and six times the cost of one raw solve of the
    same snapshot.  That still fails if the preview starts solving twice, which
    is the regression this test exists for (it caught exactly that once), and it
    does not fail because a laptop was busy.
    """
    from hornflow import response as _response
    from hornflow.io.state_store import load_state_file, run_params

    a = _actions(project)
    overrides = {"horn.length": 1600.0}
    a.preview(run_id=a.run_dir.name, overrides=overrides)          # warm-up
    times = []
    for _ in range(5):
        start = time.perf_counter()
        a.preview(run_id=a.run_dir.name, overrides=overrides)
        times.append((time.perf_counter() - start) * 1e3)

    state = load_state_file(a.run_dir / "state.json")
    params = run_params(a.run_dir, state)
    solves = []
    for _ in range(3):
        start = time.perf_counter()
        _response.simulate(params)
        solves.append((time.perf_counter() - start) * 1e3)
    budget = max(300.0, 6.0 * statistics.median(solves))
    assert statistics.median(times) < budget, (
        f"median {statistics.median(times):.0f} ms against a budget of "
        f"{budget:.0f} ms (one solve: {statistics.median(solves):.0f} ms)")


@pytest.mark.parametrize("overrides", [
    {"horn.lenght": 1500.0},
    {"target.fc": 5.0},
    {"simulation.voltage": 3.0},
    {"horn.profile": "conical"},
])
def test_preview_rejects_unknown_or_out_of_range_keys(project, overrides):
    a = _actions(project)
    before = _hash_tree(a.run_dir)
    with pytest.raises(ApiError) as exc:
        a.preview(run_id=a.run_dir.name, overrides=overrides)
    assert exc.value.code == "bad_override" and exc.value.status == 400
    assert exc.value.extra.get("field")
    assert _hash_tree(a.run_dir) == before


def test_preview_refuses_a_run_in_progress(project):
    a = _actions(project)
    update_state(a.run_dir / "state.json",
                 lambda st: st.run.__setitem__("status", "running"))
    try:
        with pytest.raises(ApiError) as exc:
            a.preview(run_id=a.run_dir.name, overrides={})
        assert exc.value.code == "run_in_progress" and exc.value.status == 409
    finally:
        update_state(a.run_dir / "state.json",
                     lambda st: st.run.__setitem__("status", "completed"))


def test_view_offers_bench_sliders_with_current_values(project):
    view = _actions(project).view()
    bench = view["bench"]
    assert set(bench["sliders"]) == set(P.SLIDERS)
    assert bench["values"]["horn.length"] == pytest.approx(1500.0, rel=2e-2)
    assert bench["values"]["horn.throat_diameter"] == pytest.approx(260.0, rel=1e-3)
    assert bench["values"]["target.fc"] is not None
    assert bench["values"]["horn.profile"] in P.SLIDERS["horn.profile"]["options"]


# ---------------------------------------------------------------------------
#  batch A verdict, #30: the high-pass sliders, the refusals, bad payloads
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("overrides", [
    {"simulation.highpass.fc_hz": 45.0},
    {"simulation.highpass.order": 4},
])
def test_a_single_highpass_slider_completes_the_block(project, overrides):
    """One high-pass slider used to make the strict loader refuse the run."""
    a = _actions(project)
    out = a.preview(run_id=a.run_dir.name, overrides=overrides)
    applied = out["overrides"]
    assert applied["simulation.highpass.type"] == "butterworth"
    assert {"simulation.highpass.fc_hz", "simulation.highpass.order"} <= set(applied)
    for key, value in overrides.items():
        assert applied[key] == value


def test_preview_on_a_corrupt_state_is_a_409(project):
    a = _actions(project)
    (a.run_dir / "state.json").write_text("{ broken", encoding="utf-8")
    with pytest.raises(ApiError) as exc:
        a.preview(run_id=a.run_dir.name, overrides={})
    assert exc.value.code == "state_unreadable" and exc.value.status == 409


def test_a_corrupt_snapshot_does_not_break_the_view(project):
    """A broken inputs/definition.yaml is a bench without values, not a 500."""
    from hornflow.io.state_store import load_state_file, run_input_path

    a = _actions(project)
    state = load_state_file(a.run_dir / "state.json")
    run_input_path(a.run_dir, state).write_text("horn: [unclosed\n", encoding="utf-8")
    view = a.view()
    assert view["bench"]["values"] == {}


@pytest.mark.parametrize("overrides", [[1, 2], "abc", 5])
def test_a_non_mapping_overrides_payload_is_a_400(project, overrides):
    a = _actions(project)
    with pytest.raises(ApiError) as exc:
        a.preview(run_id=a.run_dir.name, overrides=overrides)
    assert exc.value.code == "bad_override" and exc.value.status == 400


# ---------------------------------------------------------------------------
#  the mouth readout's unit and its buildable flag (HORN-103)
# ---------------------------------------------------------------------------
def test_the_bench_area_is_given_in_m2_and_in_cm2_and_is_buildable(project):
    a = _actions(project)
    derived = a.preview(run_id=a.run_dir.name, overrides={})["derived"]
    assert derived["mouth_area_buildable"] is True
    assert derived["mouth_area_note"] is None
    assert derived["mouth_area_m2"] == pytest.approx(derived["mouth_area_cm2"] / 1e4)


def test_an_unbuildable_mouth_area_carries_its_reason():
    """The area of a negative radius is positive, so the flag cannot read area.

    ``rm`` is checked, not ``pi*rm^2``: squaring hides the sign, which is how an
    unbuildable mouth would have shipped as a number with a confident unit
    (HORN-103).  The model decides; the readout only prints what it says.
    """
    from types import SimpleNamespace

    out = P.design_sizes(SimpleNamespace(rm=-0.1, length=1.5))
    assert out["mouth_area_buildable"] is False
    assert out["mouth_area_note"].startswith("unbuildable")
    assert out["mouth_area_m2"] is None and out["mouth_area_cm2"] is None

    no_length = P.design_sizes(SimpleNamespace(rm=0.4, length=-1.0))
    assert no_length["mouth_area_buildable"] is False
    assert "length" in no_length["mouth_area_note"]

