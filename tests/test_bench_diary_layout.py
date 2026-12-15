"""The live Bench and Diary remain usable at the supported desktop widths.

A file:// page draws no preview and no timeline, so these comparisons run against the
real host on a fresh run: `python3 -m hornflow.app` serves the view, the preview and the
two-run pages the mockups draw.  The layout check is the one a text only reader needs;
the value tests hold the headings, the rows and the previous-run block to the run.

Run:  python3 -m pytest tests/test_bench_diary_layout.py -q
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import layout_support as L                                                # noqa: E402
from conftest import AppActions                                           # noqa: E402

from hornflow.app.views import bench as bench_view                        # noqa: E402
from hornflow.app.views import diary as diary_view                        # noqa: E402
from hornflow.workflow.orchestrator import run_pipeline                   # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "app_view" / "jbl_state_trimmed.json"
WIDTHS = (1280, 1440, 1920)


@pytest.fixture(scope="module")
def two_runs(tmp_path_factory):
    """Two completed runs of the same brief, the smaller mouth first (mockup 08).

    The order is the timeline's: the newest run is B.  The pipeline is run twice
    rather than the state copied, so the input snapshot each run needs is real.
    """
    root = tmp_path_factory.mktemp("bench-diary-live")
    shutil.copytree(ROOT / "params", root / "params")
    base = root / "params" / "horn_jbl_1200b.yaml"
    small = root / "params" / "horn_jbl_1200b_small.yaml"
    small.write_text(base.read_text(encoding="utf-8").replace(
        "mouth_area: 16000", "mouth_area: 9000"), encoding="utf-8")
    first = run_pipeline(str(small), out_root=str(root / "runs"))
    time.sleep(1.1)                        # the run id starts with its second
    second = run_pipeline(str(base), out_root=str(root / "runs"))
    return root, Path(first["run_dir"]), Path(second["run_dir"])


@pytest.fixture(scope="module")
def live(two_runs):
    """The app's own server on the newest run, one for the whole module."""
    root, _small, newest = two_runs
    import threading

    from hornflow.app.server import create_server

    actions = AppActions(root, base_definition=root / "params" / "horn_jbl_1200b.yaml",
                         run_dir=newest, author="tester")
    httpd = create_server(actions, port=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    host, port = httpd.server_address[:2]
    yield f"http://{host}:{port}"
    httpd.shutdown()
    httpd.server_close()



def _state(drive_v: float = 24.0, distance: float = 1.0, power_w: float = 144.0) -> dict:
    state = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state["validation"] = {"excursion": {
        "drive_vrms": drive_v, "observation_distance_m": distance,
        "power_w": power_w}}
    return state


# --------------------------------------------------------------- the view model

def test_the_bench_headings_do_not_attribute_saved_power_to_the_preview():
    view = bench_view.bench_view(_state(), None, False)

    assert view["level"]["title"] == "Level at 1 m"
    assert view["level"]["conditions"] == "at 24.0 V rms, 1 m"
    assert view["travel"]["title"] == "Cone travel"
    assert view["travel"]["power_w"] == 144.0


def test_a_run_without_power_says_so_and_prints_no_watts():
    state = _state()
    state["validation"]["excursion"].pop("power_w")

    view = bench_view.bench_view(state, None, False)

    assert view["travel"]["power_w"] is None
    assert "144" not in view["travel"]["title"]


def test_the_bench_what_changed_heading_names_the_run_it_compares_with():
    now = _state()
    before = _state()
    before["final_recommendations"] = {"best_overall": {"spl_mean_db": 101.0,
                                                        "spl_variation_db": 4.0}}
    now["final_recommendations"] = {"best_overall": {"spl_mean_db": 103.5,
                                                      "spl_variation_db": 3.0}}

    changed = bench_view.what_changed(now, None, previous=(before, "the run before"))

    assert changed["heading"] == "What changed: against the run before"
    assert changed["rows"]
    empty = bench_view.what_changed(_state(), None, previous=None)
    assert empty["heading"] == "What changed"


def test_the_diary_records_the_previous_run_its_input_diff_and_its_overlay(two_runs):
    _root, small, newest = two_runs

    block = diary_view._diary_block(newest, {"run_id": newest.name})

    assert block["previous"]["run_id"] == small.name
    assert [row["key"] for row in block["what_changed"]["rows"]] == ["horn.mouth_area"]
    assert block["what_changed"]["rows"][0]["a"] != block["what_changed"]["rows"][0]["b"]
    assert len(block["overlay"]["series"]) == 2
    assert block["overlay"].get("refused") is None


# ------------------------------------------------------------- the live layout

@pytest.mark.parametrize("width", WIDTHS)
def test_the_live_bench_fits_and_keeps_its_main_regions(live, width):
    app = L.outline(live + "/viewer/viewer.html?tab=bench", width, wait_for=(
        "!!document.querySelector('#pane-bench [data-bench=\"shell\"]')"),
        settle_ms=1500)

    boxes = {box.key: box for box in app}
    for key in ("tune", "level at", "cone travel", "what changed"):
        assert key in boxes
        assert boxes[key].x >= 0 and boxes[key].x + boxes[key].w <= width + 1
        assert boxes[key].w >= 150
    assert boxes["tune"].x < boxes["level at"].x
    assert boxes["level at"].y < boxes["cone travel"].y


@pytest.mark.parametrize("width", WIDTHS)
def test_the_live_diary_fits_and_keeps_its_main_regions(live, width):
    app = L.outline(live + "/viewer/viewer.html?tab=diary", width, wait_for=(
        "!!document.querySelector('#pane-diary [data-diary=\"shell\"]')"),
        settle_ms=1500)

    boxes = {box.key: box for box in app}
    for key in ("timeline", "what changed", "level, overlaid", "why this run was chosen"):
        assert key in boxes
        assert boxes[key].x >= 0 and boxes[key].x + boxes[key].w <= width + 1
        assert boxes[key].w >= 150
    assert boxes["timeline"].x < boxes["what changed"].x


@pytest.mark.parametrize("width", WIDTHS)
def test_the_live_comparison_fits(live, width):
    """Two selected runs show a visible comparison within the window."""
    pick = ("(function () {"
            "  var rows = document.querySelectorAll('#pane-diary [data-run]');"
            "  if (rows.length < 2) { return; }"
            "  rows[1].querySelector('[data-pick=\"a\"]').click();"
            "  rows[0].querySelector('[data-pick=\"b\"]').click();"
            "}())")
    app = L.outline(live + "/viewer/viewer.html?tab=diary", width, after=pick,
                    wait_for=("!!document.querySelector('#pane-diary "
                              "[data-compare=\"designs\"]')"),
                    settle_ms=1500)

    box = next(box for box in app if box.key == "designs side by side")
    assert box.x >= 0 and box.x + box.w <= width + 1
    assert box.w >= 600
