"""The tutorial run: a numbered card that fills the brief and points at each control.

The tour's own steps up to the freeze run here in a real browser on the live
host, on a fresh project with no --base: the base picker, the fills, the Save
draft, the Freeze.  The pipeline steps after that (Start run, the Bench variant,
the 3-D example run) press the same buttons tests/test_workflow_ui.py drives,
so this file does not repeat a minute of pipeline runs for them.

The numbers the cards and the README quote are the numbers freezing the tour's
own answers writes; that test runs the pipeline headless, with no browser.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from dom_support import _page, skip_unless_available        # noqa: E402

UI = ROOT / "hornflow" / "viz" / "viewer" / "ui"


def test_the_tour_is_part_of_the_page():
    html = (ROOT / "hornflow" / "viz" / "viewer" / "index.html").read_text(encoding="utf-8")
    assert 'id="tour-start"' in html
    assert 'src="ui/tour.js"' in html
    css = (UI / "app.css").read_text(encoding="utf-8")
    assert ".tour-card {" in css and ".tour-target {" in css


def test_the_tutorial_fills_the_brief_and_points_at_each_control(tmp_path,
                                                                 live_server_factory):
    from hornflow.app.actions import AppActions

    skip_unless_available()
    shutil.copytree(ROOT / "params", tmp_path / "params")
    actions = AppActions(tmp_path)                 # no --base, no run: a fresh project
    server = live_server_factory(actions)
    page = _page()
    page.goto(server.base + "/?tab=bench", wait_until="domcontentloaded")
    page.wait_for_function("() => (window.HornflowView || {}).host === 'local'",
                           timeout=30000)
    page.click("#tour-start")
    page.wait_for_selector("[data-tour='card']", timeout=15000)
    assert page.inner_text("[data-tour='step']").lower().startswith("step 1 of ")
    assert page.inner_text("[data-tour='title']") == "A horn in one pass"

    def press_next(to_step):
        page.wait_for_function(
            "() => { const n = document.querySelector('[data-tour=\"next\"]');"
            " return n && !n.disabled && !n.hidden; }", timeout=30000)
        page.click("[data-tour='next']")
        page.wait_for_function(
            "(n) => document.querySelector('[data-tour=\"step\"]').textContent"
            ".indexOf('Step ' + n + ' of') === 0", arg=to_step, timeout=30000)
        page.wait_for_function(
            "() => { const n = document.querySelector('[data-tour=\"next\"]');"
            " return n && !n.disabled; }", timeout=30000)

    press_next(2)
    assert page.input_value("#f-deployment") == "club subwoofer in a corner"
    press_next(3)
    assert page.input_value("#f-model") == "18TBW100"
    press_next(4)
    assert page.input_value("#f-ts_fs_hz") == "35"
    assert page.input_value("#f-ts_sd_cm2") == "1210"
    press_next(5)
    assert page.input_value("#f-Xmax") == "12"
    press_next(6)
    assert page.input_value("#f-f_min_hz") == "35"
    press_next(7)
    assert page.input_value("#f-max_depth_mm") == "1600"
    # every step leaves its ring on one real control, and the card says where
    assert page.locator(".tour-target").count() == 1
    press_next(8)                  # Save draft ran
    assert "Draft saved" in page.inner_text("#app-note")
    # The page was opened on tab=bench: the tab the tour chose stays chosen when
    # the saved draft applies a view, because the step clicked the tab itself.
    assert page.get_attribute("#tab-workflow", "aria-selected") == "true"
    press_next(9)                  # the base was picked, then Freeze ran
    assert "Brief frozen" in page.inner_text("#app-note")

    page.click("[data-tour='close']")
    page.wait_for_function(
        "() => !document.querySelector('[data-tour=\"card\"]')", timeout=5000)
    assert page.locator(".tour-target").count() == 0
    assert actions.brief.base_definition.name == "horn_jbl_1200b.yaml"
    values = actions.brief.draft()["values"]
    assert values["model"] == "18TBW100" and values["ts_sd_cm2"] == 1210


def test_the_url_starts_the_tutorial(tmp_path, live_server_factory):
    from hornflow.app.actions import AppActions

    skip_unless_available()
    shutil.copytree(ROOT / "params", tmp_path / "params")
    server = live_server_factory(AppActions(tmp_path))
    page = _page()
    page.goto(server.base + "/?tab=workflow&tour=1", wait_until="domcontentloaded")
    page.wait_for_selector("[data-tour='card']", timeout=15000)
    assert page.inner_text("[data-tour='step']").lower().startswith("step 1 of ")


# --------------------------------------------------------------------------- #
#  the tour's numbers are the numbers the app writes (no browser)
# --------------------------------------------------------------------------- #
def _tour_source() -> str:
    return (UI / "tour.js").read_text(encoding="utf-8")


def _tour_answers() -> dict:
    """The ANSWERS object the tour types, read off the script the page loads."""
    text = _tour_source()
    block = text[text.index("var ANSWERS = {"):]
    block = block[:block.index("};")]
    return dict(re.findall(r"(\w+):\s*'([^']*)'", block))


def _tour_second_cutoff() -> float:
    found = re.search(r"var SECOND_CUTOFF_HZ = ([0-9.]+);", _tour_source())
    assert found, "the tour no longer names its second cut-off"
    return float(found.group(1))


def test_the_tour_numbers_are_the_numbers_the_freeze_and_run_write(tmp_path):
    """The cards and the README quote what freezing the tour's answers writes.

    The tour types the real B&C 18TBW100 sheet (Sd 1210 cm2) and a 1600 mm
    depth: the freeze writes throat 395 mm, cut-off 50.7 Hz, length 1600 mm and
    a 2.39 m2 mouth, the bench variant at the tour's own second cut-off reaches
    1.28 m2, and the compare rows are 74.8 kg against 63.2 kg and 1993 mm
    against 1636 mm.  The 395 mm throat ring is wider than the 256 mm print
    bed, so the printed-ring build is skipped with a warning - and the run
    still completes.
    """
    from hornflow import config
    from hornflow.app.brief import BriefStore
    from hornflow.app.views.build import design_values
    from hornflow.io.state_store import load_state_file, run_input_path
    from hornflow.workflow import Stage, run_pipeline

    shutil.copytree(ROOT / "params", tmp_path / "params")
    store = BriefStore(tmp_path,
                       base_definition=tmp_path / "params" / "horn_jbl_1200b.yaml")
    out = store.freeze(_tour_answers())
    assert out["ok"] is True, out
    definition = tmp_path / out["definition"]
    generated = yaml.safe_load(definition.read_text(encoding="utf-8"))
    throat = generated["horn"]["throat_diameter"]
    fc = generated["target"]["fc"]
    length = generated["horn"]["length"]
    mouth1 = generated["horn"]["mouth_area"] / 1e4          # cm2 -> m2
    assert throat == 395.0
    assert fc == pytest.approx(50.7, abs=0.1)
    assert length == pytest.approx(1600.0, abs=1.0)
    assert mouth1 == pytest.approx(2.39, abs=0.01)
    # the driver is the sheet the tour names, not the base definition's JBL
    params = config.load(definition)
    assert params.driver.fs == pytest.approx(35.0, rel=1e-6)
    assert params.driver.Qes == pytest.approx(0.41, rel=1e-6)
    assert params.driver.Qms == pytest.approx(8.0, rel=1e-6)
    assert params.driver.Vas == pytest.approx(0.175, rel=1e-6)

    limits = {**generated["brief"]["limits"], "wall_mm": 18.0}
    summary = run_pipeline(definition, out_root=tmp_path / "runs", limits=limits)
    run_dir = Path(summary["run_dir"])
    state = load_state_file(run_dir / "state.json")
    assert state.run["status"] == "completed"
    assert state.stages[Stage.MANUFACTURING_TRANSFORMATION.value]["status"] == "passed"
    assert state.stages[Stage.REPORT_AND_EXPORT.value]["status"] == "passed"
    warnings = state.extra["manufacturing_warnings"]
    assert len(warnings) == 1 and "does not fit this bed" in warnings[0]
    assert [v["method"] for v in state.manufacturing_variants] == ["additive", "plywood"]

    variant = store.write_variant(run_input_path(run_dir, state),
                                  {"target.fc": _tour_second_cutoff()},
                                  parent_run_id=run_dir.name)
    summary2 = run_pipeline(variant, out_root=tmp_path / "runs", limits=limits)
    state2 = load_state_file(Path(summary2["run_dir"]) / "state.json")
    assert state2.run["status"] == "completed"

    first, second = design_values(state.to_dict()), design_values(state2.to_dict())
    assert first["mouth_area_m2"] == pytest.approx(2.39, abs=0.01)
    assert second["mouth_area_m2"] == pytest.approx(1.28, abs=0.01)

    cards = _tour_source()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    quoted = [f"{throat:.0f} mm", f"{fc:.1f} Hz", f"{length:.0f} mm",
              f"{first['mouth_area_m2']:.2f} m", f"{second['mouth_area_m2']:.2f} m",
              f"{first['mass_kg']:.1f} kg", f"{second['mass_kg']:.1f} kg",
              f"{first['outside_mm']:.0f} mm", f"{second['outside_mm']:.0f} mm"]
    for text in quoted:
        assert text in cards, ("the tour cards do not quote", text)
        assert text in readme, ("the README does not quote", text)
    # the JBL's mouth and cut-off no longer stand in for the tour's speaker
    for stale in ("0.83 m", "Sd 850", "62 Hz"):
        assert stale not in cards, stale
