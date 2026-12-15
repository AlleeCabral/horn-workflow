"""The Bench and the Diary at the run's own drive, and what changed (HORN-224).

Run:  python3 -m pytest tests/test_bench_diary_drive.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import layout_support as L                                                # noqa: E402
from dom_support import dom as _dom, render as _render, shared_page        # noqa: E402

from hornflow.app import view as V                                        # noqa: E402
from hornflow.app.views import bench as bench_view                        # noqa: E402
from hornflow.app.views import build as build_view                        # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "app_view" / "jbl_state_trimmed.json"
WIDTHS = (1280, 1440, 1920)
MOCKUPS = {"bench": "01-bench.html", "diary": "04-diary.html"}


def _state(drive_v: float | None = 24.0, distance: float | None = 1.0) -> dict:
    state = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if drive_v is None:
        state["validation"] = {}
    else:
        state["validation"] = {"excursion": {
            "drive_vrms": drive_v, "observation_distance_m": distance}}
    return state


def test_the_bench_names_the_voltage_the_joint_check_reads():
    view = bench_view.bench_view(_state(24.0), None, False)

    assert view["drive"]["v_rms"] == 24.0
    assert view["drive"]["text"] == "24.0 V rms"
    assert view["drive"]["conditions"] == "at 24.0 V rms, 1 m"


def test_an_older_run_shows_its_own_voltage():
    """The drive is the run's, never this run's: 2.83 V stays 2.83 V."""
    view = bench_view.bench_view(_state(2.83, 1.0), None, False)

    assert view["drive"]["text"] == "2.8 V rms"
    assert "24" not in view["drive"]["conditions"]


def test_a_run_with_no_stored_drive_says_so_instead_of_guessing():
    state = _state(None)
    state["simulation_runs"] = []

    view = bench_view.bench_view(state, None, False)

    assert view["drive"]["v_rms"] is None
    assert view["drive"]["conditions"] == "at this run's voltage"


def test_no_earlier_run_is_one_sentence():
    view = bench_view.bench_view(_state(), None, False)

    assert view["what_changed"]["rows"] == []
    assert view["what_changed"]["note"] == "No earlier run of this brief to compare yet."


def test_what_changed_are_the_diarys_own_rows():
    """One builder, one table: the Bench asks the Diary's comparison builder."""
    now = _state(24.0)
    before = _state(24.0)
    before["final_recommendations"] = {"best_overall": {"spl_mean_db": 101.0,
                                                        "spl_variation_db": 4.0}}
    now["final_recommendations"] = {"best_overall": {"spl_mean_db": 103.5,
                                                      "spl_variation_db": 3.0}}

    changed = bench_view.what_changed(now, None, previous=(before, "the run before"))

    assert changed["rows"] == build_view.comparison(before, now)
    assert changed["rows"], "no metric survived the comparison"
    for row in changed["rows"]:
        assert {"a", "b", "delta"} <= set(row)
    assert changed["note"] == "Against the previous run of this brief, the run before."


def _view(tab: str, state: dict, diary_drive=None) -> dict:
    view = V.build_view(state, host="local")
    view["bench"] = bench_view.bench_view(state, None, False)
    if diary_drive is not None:
        view["diary"] = {"timeline": [], "current": None, "drive": diary_drive}
    return view


def test_the_bench_prints_its_drive_and_the_changed_sentence():
    state = _state()
    dom = _dom(_render(_view("bench", state)), tab="bench", width=1440)

    assert 'data-drive="level"' in dom
    pane = dom.split('id="pane-bench"')[1].split('id="pane-')[0]
    assert "The saved reference is at 24.0 V rms, 1 m." in pane
    assert 'data-what-changed="note"' in pane
    assert "No earlier run of this brief to compare yet." in pane
    # no AKABAK wording on the Bench (the Workflow tab's manual BEM import is
    # HORN-217's own ticket)
    assert "AKABAK" not in pane


def test_the_diary_prints_the_drive_beside_its_level_curve():
    state = _state(24.0)
    drive = bench_view.bench_view(state, None, False)["drive"]
    dom = _dom(_render(_view("diary", state, diary_drive=drive)), tab="diary",
               width=1440)

    pane = dom.split('id="pane-diary"')[1].split('id="pane-')[0]
    assert 'data-drive="level"' in pane
    assert "at 24.0 V rms, 1 m" in pane
    assert "AKABAK" not in pane

# The 01, 04 and 08 layout checks are NOT here: the Bench draws its charts from the
# live preview endpoint and the Diary's two-run page from the host, so a file:// page
# renders neither and a mockup comparison against it would compare two different
# screens.  `tools/shoot_ui.sh` takes the 1440 x 900 shots of both tabs on a fresh
# run for the owner's visual review, and the pull request carries them (HORN-224).



def test_the_live_diary_timeline_lists_the_open_run(live_server_factory, project):
    """HORN-249: the live page asks the host for its runs, so the open one is first."""
    from conftest import _actions
    from dom_support import dump as _dump, skip_unless_available

    skip_unless_available()
    actions = _actions(project)
    srv = live_server_factory(actions)

    dom = _dump(srv.base + "/?tab=diary", width=1440, height=900,
                wait_for="!!document.querySelector('#pane-diary [data-run]')")

    assert 'data-run="%s"' % actions.run_dir.name in dom
