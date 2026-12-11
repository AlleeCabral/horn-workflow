"""The joint page against mockup 07b, and the seal it prints (HORN-223).

Run:  python3 -m pytest tests/test_joint_layout.py -q
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import layout_support as L                                                # noqa: E402
from dom_support import dom as _dom, render as _render, shared_page        # noqa: E402

from hornflow import config                                               # noqa: E402
from hornflow.app import view as V                                        # noqa: E402
from hornflow.architecture.front_loaded import build_master                # noqa: E402
from hornflow.manufacturing import skeleton                               # noqa: E402
from hornflow.manufacturing.portable import report                        # noqa: E402

PARAMS = ROOT / "params" / "horn_jbl_1200b.yaml"
FIXTURE = ROOT / "tests" / "fixtures" / "app_view" / "jbl_state_trimmed.json"
MOCKUP = "07b-joint-frames.html"
WIDTHS = (1280, 1440, 1920)
_CACHE: dict = {}


def build_view() -> dict:
    if "view" not in _CACHE:
        params = config.load(PARAMS)
        _design, master = build_master(params, "folded_horn")
        state = json.loads(FIXTURE.read_text(encoding="utf-8"))
        state["portable"] = report.portable_block(params, master)
        state["portable"]["skeleton"] = skeleton.block(params)
        _CACHE["view"] = V.build_view(state)
    return _CACHE["view"]


@pytest.mark.parametrize("width", WIDTHS)
def test_joint_matches_07b(width):
    """The drawing, the seal table and the aside are where the mockup puts them."""
    mock = L.mockup_outline(MOCKUP, width)
    app = L.outline(L.page_url(shared_page(), "joint"), width, view=build_view(),
                    settle_ms=900)

    L.assert_layout_matches(mock, app, width)


def test_the_seal_rows_are_the_cut_lists_joints():
    """One row per joint, at the cut list's own positions, in order from the throat."""
    from hornflow import theory

    detail = build_view()["joint_detail"]
    dom = _dom(_render(build_view()), tab="joint", width=1440)

    positions = [float(value) for value in
                 re.findall(r'data-seal-x="([\d.]+)"', dom)]
    params = config.load(PARAMS)
    design = theory.solve_design(params.horn, params.target, c=params.simulation.c,
                                 rho=params.simulation.rho)
    joints = skeleton.joint_positions(design)
    assert positions == pytest.approx(joints, abs=1e-3)
    assert [row["x_m"] for row in detail["seal_rows"]] == pytest.approx(joints, abs=1e-3)


def test_every_seal_row_carries_its_evidence_label():
    detail = build_view()["joint_detail"]
    assert detail["seal_rows"]
    assert {row["evidence"] for row in detail["seal_rows"]} == {"ANALYTICAL_ESTIMATE"}

    dom = _dom(_render(build_view()), tab="joint", width=1440)
    rows = re.findall(r'<tr data-seal-row="(F\d+)".*?</tr>', dom, re.S)
    assert len(rows) == len(detail["seal_rows"])
    assert dom.count(">ANALYTICAL_ESTIMATE<") >= len(rows)


def test_the_drawing_labels_are_15_px_and_inside_their_card():
    """A label that leaves the drawing or shrinks is a label nobody can read."""
    dom = _dom(_render(build_view()), tab="joint", width=1440)

    labels = re.findall(r'<text x="([\d.]+)" y="([\d.]+)" class="joint-label([^"]*)"'
                        r'[^>]*font-size="(\d+)"[^>]*data-joint-label="([^"]+)"', dom)
    assert len(labels) >= 8, labels
    for x, y, classes, size, text in labels:
        assert size == "15", text
        if "note" in classes:
            continue
        assert 0.0 <= float(x) <= 960.0 and 0.0 <= float(y) <= 560.0, (text, x, y)


def test_a_run_with_no_skeleton_block_says_so_in_one_sentence():
    view = json.loads(json.dumps(build_view(), default=str))
    view["tables"].pop("skeleton", None)
    view["joint_detail"] = {}

    dom = _dom(_render(view), tab="joint", width=1440)

    assert 'data-no-joint="sentence"' in dom
    assert "no joint to draw" in dom
    assert 'data-joint="drawing"' not in dom
