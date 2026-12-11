"""The Build tab against mockup 05c, and the numbers it prints (HORN-242).

The layout test is the one a text only reader needs: it says whether a card is in the
mockup's column, order and width.  The value tests hold the numbers on those cards to
the run: frames to the cut list's joints, sections to the block's masses and modes,
one latch pull, and a legible Throat label.

Run:  python3 -m pytest tests/test_build_layout.py -q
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
MOCKUP = "05c-build-skeleton.html"
WIDTHS = (1280, 1440, 1920)
_CACHE: dict = {}


def build_view() -> dict:
    """The Build view of a fresh JBL run: the skeleton block and the mouth decision."""
    if "view" not in _CACHE:
        params = config.load(PARAMS)
        _design, master = build_master(params, "folded_horn")
        state = json.loads(FIXTURE.read_text(encoding="utf-8"))
        state["portable"] = report.portable_block(params, master)
        state["portable"]["skeleton"] = skeleton.block(params)
        _CACHE["view"] = V.build_view(state)
    return _CACHE["view"]


def block() -> dict:
    return build_view()["tables"]["skeleton"]


@pytest.mark.parametrize("width", WIDTHS)
def test_build_matches_05c(width):
    """Every card the mockup draws is in the app, in its column, order and width."""
    mock = L.mockup_outline(MOCKUP, width)
    app = L.outline(L.page_url(shared_page(), "build"), width, view=build_view(),
                    settle_ms=900)

    L.assert_layout_matches(mock, app, width)


def test_the_frame_labels_are_the_cut_lists_joints():
    """F1 to Fn are the joints the cut list builds the frames at, in metres."""
    from hornflow import theory

    dom = _dom(_render(build_view()), tab="build", width=1440)
    frames = re.findall(r'data-frame="(F\d+)"[^>]*data-frame-m="([\d.]+)"', dom)
    assert frames, "the side view draws no frame bars"

    params = config.load(PARAMS)
    design = theory.solve_design(params.horn, params.target, c=params.simulation.c,
                                 rho=params.simulation.rho)
    joints = skeleton.joint_positions(design)
    assert [float(value) for _, value in frames] == pytest.approx(joints, abs=1e-3)
    assert [label for label, _ in frames] == [f"F{i}" for i in range(1, len(joints) + 1)]


def test_the_sections_rows_are_the_blocks_own_masses_and_modes():
    """The table repeats the block, so a reader can check one against the other."""
    data = block()
    dom = _dom(_render(build_view()), tab="build", width=1440)

    masses = dict(re.findall(r'data-section-mass="(\d+)">([\d.]+) kg', dom))
    modes = dict(re.findall(r'data-section-mode="(\d+)">([^<]+)<', dom))
    assert masses and modes
    for row in data["section_rows"]:
        index = str(row["index"])
        assert float(masses[index]) == pytest.approx(row["mass_kg"], abs=0.05), index
        wanted = (f"{row['lowest_mode_hz']:.0f} Hz" if row["lowest_mode_hz"] is not None
                  else ("printed" if row["index"] == 0 else "n/a"))
        assert modes[index].strip() == wanted, (index, modes[index], wanted)


def test_the_test_corner_names_one_latch_pull_and_its_stl_files():
    """One number for the latch, and the files the run wrote for the corner."""
    view = build_view()
    corner = view["tables"]["test_corner"]
    dom = _dom(_render(view), tab="build", width=1440)

    card = dom[dom.index('data-test-corner="card'):]
    card = card[:card.index("</section>")]
    pulls = {value for value in re.findall(r"([\d.]+) N\b", card)}
    assert pulls == {corner["latch_text"].split()[0]}, sorted(pulls)
    for row in view["downloads"]["test_corner"]["files"]:
        assert row["name"] in card, row["name"]


def test_the_throat_label_is_legible_on_the_throat_fill():
    """HORN-238: at least 4.5 to 1 against the fill the label sits on."""
    tokens, alpha = _theme()

    fill = _over(tokens["sec-throat"], tokens["panel"], alpha)
    ratio = _contrast(tokens["text"], fill)

    assert ratio >= 4.5, f"{ratio:.2f} to 1 on {fill}"


def test_a_run_with_no_skeleton_block_says_so_in_one_sentence():
    view = json.loads(json.dumps(build_view(), default=str))
    view["tables"].pop("skeleton", None)

    dom = _dom(_render(view), tab="build", width=1440)

    assert 'data-no-skeleton="sentence"' in dom
    assert "no skeleton horn block" in dom
    assert 'data-sections="card"' not in dom


def _theme() -> tuple:
    """The colour tokens `app.css` defines, and the throat fill's own opacity."""
    css = (ROOT / "hornflow" / "viz" / "viewer" / "ui" / "app.css").read_text(
        encoding="utf-8")
    tokens = {name: value.upper() for name, value in
              re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})", css)}
    fill = re.search(r"\.build-sec path\s*\{[^}]*fill-opacity:\s*([\d.]+)", css)
    return tokens, float(fill.group(1)) if fill else 1.0


def _rgb(hex_colour: str) -> tuple:
    text = hex_colour.lstrip("#")
    return tuple(int(text[index:index + 2], 16) for index in (0, 2, 4))


def _over(top: str, bottom: str, alpha: float) -> str:
    """`top` at `alpha` over `bottom`, as the screen draws it."""
    upper, lower = _rgb(top), _rgb(bottom)
    mixed = [round(alpha * upper[index] + (1.0 - alpha) * lower[index]) for index in range(3)]
    return "#" + "".join(f"{value:02X}" for value in mixed)


def _luminance(hex_colour: str) -> float:
    def channel(value: int) -> float:
        part = value / 255.0
        return part / 12.92 if part <= 0.03928 else ((part + 0.055) / 1.055) ** 2.4

    red, green, blue = (channel(value) for value in _rgb(hex_colour))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(first: str, second: str) -> float:
    one, two = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (one + 0.05) / (two + 0.05)
