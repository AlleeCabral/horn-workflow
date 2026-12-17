"""Import a measurement and show it against the model (Phase 5, Task 5).

Run:  python3 -m pytest tests/test_measure_ui.py -q
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from hornflow.app.actions import ApiError, AppActions                       # noqa: E402
from dom_support import (dom as _dom, render as _render,                    # noqa: E402
                         skip_unless_available as _skip_without_browser)

REW_TEXT = (ROOT / "tests" / "fixtures" / "measure" / "rew_spl.txt").read_text(
    encoding="utf-8")


def _actions(run_dir):
    project = run_dir.parent.parent
    if not (project / "params").is_dir():
        shutil.copytree(ROOT / "params", project / "params")
    return AppActions(project, run_root=run_dir.parent.name,
                      run_dir=run_dir, author="tester")


def _import(actions, run_dir):
    return actions.measurement_import(
        run_id=run_dir.name, text=REW_TEXT, source_name="rew_spl.txt",
        distance_m=2.0, drive_vrms=2.83, on_ground=True)


def test_import_panel_refuses_without_distance(run_copy):
    actions = _actions(run_copy)

    with pytest.raises(ApiError) as info:
        actions.measurement_import(run_id=run_copy.name, text=REW_TEXT,
                                   source_name="measurement.txt",
                                   distance_m=None, drive_vrms=2.83,
                                   on_ground=True)

    assert "distance" in info.value.message.lower()


def test_import_returns_and_stores_the_measurement(run_copy):
    actions = _actions(run_copy)

    out = _import(actions, run_copy)

    block = out["measurement"]
    assert block["label"] == "MEASURED"
    assert block["third_octave"]
    assert block["rules"] and block["warnings"]
    assert actions.view()["measurement"]["source_name"] == "rew_spl.txt"


def test_a_measurement_at_the_model_voltage_gets_no_drive_rule(run_copy):
    actions = _actions(run_copy)

    out = _import(actions, run_copy)

    assert out["measurement"]["model_vrms"] == pytest.approx(2.83)
    assert not any("drive" in rule for rule in out["measurement"]["rules"])


def test_overlay_is_labelled_measured(tmp_path, run_copy):
    _skip_without_browser()
    actions = _actions(run_copy)
    _import(actions, run_copy)

    dom = _dom(_render(actions.view()), tab="bench")

    assert 'data-measured="overlay"' in dom
    assert "MEASURED" in dom
    assert 'data-import="dialog"' in dom
    for field in ("measurement_file", "measurement_distance",
                  "measurement_drive", "measurement_ground"):
        assert f'name="{field}"' in dom


def test_the_bench_shows_the_comparison_table(tmp_path, run_copy):
    _skip_without_browser()
    actions = _actions(run_copy)
    _import(actions, run_copy)

    dom = _dom(_render(actions.view()), tab="bench")

    assert "Measured against modelled" in dom
    assert "Third octave (Hz)" in dom
    assert "rule:" in dom
    assert "warning:" in dom


def test_bench_offers_add_measurement_as_a_dialog(tmp_path, run_copy):
    """Mockup 01-bench: a secondary button opens the platform's dialog (T4)."""
    _skip_without_browser()
    actions = _actions(run_copy)

    dom = _dom(_render(actions.view()), tab="bench")

    assert "Add a measurement" in dom
    assert 'data-import="dialog"' in dom
    assert "<dialog" in dom
    for field in ("measurement_file", "measurement_distance",
                  "measurement_drive", "measurement_ground"):
        assert f'name="{field}"' in dom, field
    assert "btn-secondary" in dom


def test_the_measured_curve_is_labelled_on_the_level_chart(tmp_path, run_copy):
    _skip_without_browser()
    actions = _actions(run_copy)
    _import(actions, run_copy)

    dom = _dom(_render(actions.view()), tab="bench")

    assert 'data-measured="overlay"' in dom
    # The fixture was taken at 2 m, the chart is at the model's distance.
    assert "MEASURED at 2.83 V, 2.00 m, rescaled to" in dom
    assert "Measured against modelled" in dom


def test_the_measured_curve_differs_from_the_variant_in_colour_and_dash(tmp_path,
                                                                        run_copy):
    _skip_without_browser()
    actions = _actions(run_copy)
    _import(actions, run_copy)

    dom = _dom(_render(actions.view()), tab="bench")

    assert 'data-tone="ok" data-dash="1"' in dom


def test_measured_curve_is_not_drawn_on_a_different_frequency_grid(tmp_path, run_copy):
    _skip_without_browser()
    actions = _actions(run_copy)
    _import(actions, run_copy)
    view = actions.view()
    view["measurement"]["f_hz"][0] += 1

    dom = _dom(_render(view), tab="bench")

    assert 'data-measured="overlay"' not in dom
    assert "Measured against modelled" in dom
