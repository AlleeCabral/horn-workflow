"""The layout check: a mockup against itself, and against two screens that drift.

Run:  python3 -m pytest tests/test_layout_support.py -q

The check itself is what these tests test.  A screen that matches its mockup passes,
the screen the owner retired fails and names the card that went missing, and a screen
whose right column slid into the left one fails on the column rule (HORN-240).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

import layout_support as L                                                # noqa: E402

MOCKUPS = ROOT / "docs" / "ui" / "mockups"
BUILD = "05c-build-skeleton.html"
WIDTH = 1440


def _without_its_right_column(html: str) -> str:
    """The mockup with its aside moved into the main column: same cards, wrong side."""
    start = html.index('<aside style="width:400px')
    end = html.index("</aside>", start) + len("</aside>")
    aside = html[start:end]
    moved = html[:start] + html[end:]
    main_end = moved.index("</main>")
    return moved[:main_end] + aside + moved[main_end:]


def test_the_build_mockup_matches_itself():
    """The check has to pass a screen that has not moved."""
    mock = L.mockup_outline(BUILD, WIDTH)

    assert L.reading_order(mock, WIDTH) == ["playing", "cut boards", "sections",
                                            "parts and checks", "checks"]
    L.assert_layout_matches(mock, mock, WIDTH)


def test_the_retired_skeleton_screen_fails_and_names_the_missing_card():
    """Round 3's Build screen is not the target: its cards are another set."""
    target = L.mockup_outline(BUILD, WIDTH)
    retired = L.mockup_outline("round3/09-build-skeleton.html", WIDTH)

    with pytest.raises(AssertionError) as raised:
        L.assert_layout_matches(target, retired, WIDTH)

    assert "parts and checks" in str(raised.value), str(raised.value)


def test_a_right_column_that_slides_left_fails_on_the_column_rule(tmp_path):
    """A card in the wrong column is the drift a value test cannot see."""
    target = L.mockup_outline(BUILD, WIDTH)
    html = (MOCKUPS / BUILD).read_text(encoding="utf-8")
    copy = tmp_path / "build-no-right-column.html"
    copy.write_text(_without_its_right_column(html), encoding="utf-8")

    moved = L.outline(L.page_url(copy), WIDTH)

    assert "parts and checks" in [box.key for box in moved]
    with pytest.raises(AssertionError) as raised:
        L.assert_layout_matches(target, moved, WIDTH)
    message = str(raised.value)
    assert "parts and checks" in message and "column" in message, message
