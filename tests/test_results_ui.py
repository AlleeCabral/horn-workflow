"""The Results tab's 3-D block: the model's words reach the page (task 3.8).

The browser smoke test reuses `tests/test_workflow_ui.py`'s `chrome --dump-dom`
harness: no browser-automation library is added for one assertion about text
that the view model already owns.

Run:  python3 -m pytest tests/test_results_ui.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_workflow_ui import _dom, _render, _skip_without_browser            # noqa: E402

from hornflow.app import view as V                                          # noqa: E402

FIXED_NOW = "2026-10-03T00:00:00+00:00"


def _view():
    """A run view whose ground block has both cases and a closed verdict."""
    state = {
        "validation": {
            "three_d": {
                "status": "passed", "badge": "3-D BEM, not validated",
                "cases": {
                    "free": {"n_elements": 2704, "max_edge_over_lambda": 0.19,
                             "radiation_condition": "free-standing, open mouth"},
                    "ground": {"n_elements": 5408, "max_edge_over_lambda": 0.19,
                               "radiation_condition": "ground, image mesh"},
                },
                "comparison": {
                    "band_hz": [60.0, 200.0], "n_frequencies": 24,
                    "mean_spl_diff_db": 1.4, "worst_spl_diff_db": 6.4,
                    "mean_z_diff_db": 1.2, "badge": "3-D BEM, not validated",
                    "offset": {"question": "-8.6 dB offset", "verdict": "not decided",
                               "reason": "3-D BEM not validated (HORN-142)",
                               "tolerance_db": 3.0, "mean_db": -1.9, "worst_db": 2.4},
                },
            },
        },
    }
    return V.build_view(state, now=FIXED_NOW)


def test_the_results_tab_prints_the_ground_comparison_and_its_badge(tmp_path):
    """The section the page shows: both cases, the difference, the verdict."""
    _skip_without_browser()
    dom = _dom(_render(tmp_path, _view()), tab="results")
    assert 'data-ground="comparison"' in dom
    assert "3-D BEM, not validated" in dom
    assert "Ground against free-standing (3-D BEM)" in dom
    assert "Ground reads +1.4 dB" in dom
    assert 'data-ground-case="ground"' in dom
    assert 'data-ground-case="free"' in dom
    assert 'data-ground="verdict"' in dom
    assert "Not decided: 3-D BEM not validated (HORN-142)." in dom


def test_a_run_without_the_comparison_draws_no_block(tmp_path):
    _skip_without_browser()
    dom = _dom(_render(tmp_path, V.first_run_view(now=FIXED_NOW)), tab="results")
    assert 'data-ground="comparison"' not in dom
