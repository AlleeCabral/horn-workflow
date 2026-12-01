"""Desktop only (D12): the widths the app is designed, tested and shot at.

The owner ruled HornFlow a desk tool: 1280, 1440 and 1920 px. Phone widths are gone
from the screenshots, the READMEs and the shooting script, except the two images
ADR-0013 cites as the evidence for the Workflow tab decision.

Run standalone:   python3 tests/test_ui_docs.py
Run under pytest: python3 -m pytest tests/test_ui_docs.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "ui"


def test_the_script_shoots_the_three_desktop_widths():
    script = (ROOT / "tools" / "shoot_ui.sh").read_text(encoding="utf-8")
    assert 'WIDTHS="${WIDTHS:-1280 1440 1920}"' in script
    assert "375" not in script and "768" not in script


def test_only_the_two_adr_evidence_images_are_narrow():
    narrow = {p.name for p in SHOTS.glob("*-375px.png")}
    assert narrow == {"workflow-before-375px.png", "workflow-after-375px.png"}, narrow


def test_the_readmes_say_desktop_only():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "375" not in readme
    docs = (SHOTS / "README.md").read_text(encoding="utf-8")
    assert "desktop" in docs.lower()
    assert "1280" in docs and "1440" in docs and "1920" in docs
    # the two kept images are named as ADR evidence, never as accepted widths
    assert "evidence" in docs.lower()


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except AssertionError as exc:
                failures += 1
                print("FAIL", name, exc)
    sys.exit(1 if failures else 0)
