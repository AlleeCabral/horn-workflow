"""The tutorial run: a numbered card that fills the brief and points at each control.

The tour's own steps up to the freeze run here in a real browser on the live
host, on a fresh project with no --base: the base picker, the fills, the Save
draft, the Freeze.  The pipeline steps after that (Start run, the Bench variant,
the 3-D example run) press the same buttons tests/test_workflow_ui.py drives,
so this file does not repeat a minute of pipeline runs for them.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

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
    assert page.input_value("#f-ts_fs_hz") == "30"
    assert page.input_value("#f-ts_sd_cm2") == "850"
    press_next(5)
    assert page.input_value("#f-Xmax") == "11"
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
    assert values["model"] == "18TBW100" and values["ts_sd_cm2"] == 850


def test_the_url_starts_the_tutorial(tmp_path, live_server_factory):
    from hornflow.app.actions import AppActions

    skip_unless_available()
    shutil.copytree(ROOT / "params", tmp_path / "params")
    server = live_server_factory(AppActions(tmp_path))
    page = _page()
    page.goto(server.base + "/?tab=workflow&tour=1", wait_until="domcontentloaded")
    page.wait_for_selector("[data-tour='card']", timeout=15000)
    assert page.inner_text("[data-tour='step']").lower().startswith("step 1 of ")
