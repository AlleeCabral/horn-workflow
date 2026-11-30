"""The mockup design tokens are the only colours in the UI (HORN-80).

docs/ui/mockups/01-bench.html and 04-diary.html define the palette; app.css
declares it once on :root, and every rule reads a token.  These are static
checks, so they run without a browser.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VIEWER = ROOT / "hornflow" / "viz" / "viewer"


def _tokens() -> dict:
    css = (VIEWER / "ui" / "app.css").read_text(encoding="utf-8")
    block = css.split(":root {", 1)[1].split("}", 1)[0]
    return dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6})", block))


def test_no_hex_colour_outside_the_token_block():
    css = (VIEWER / "ui" / "app.css").read_text(encoding="utf-8")
    outside = css.split(":root {", 1)[1].split("}", 1)[1]
    assert not re.search(r"#[0-9a-fA-F]{3,6}", outside)
    html = (VIEWER / "index.html").read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,6}", html)


def _luminance(colour: str) -> float:
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]

    def linear(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(c) for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_text_and_muted_read_at_least_4_5_to_1_on_bg_and_panel():
    tokens = _tokens()
    for foreground in ("text", "muted"):
        for background in ("bg", "panel"):
            ratio = _contrast(tokens[foreground], tokens[background])
            assert ratio >= 4.5, (foreground, background, round(ratio, 2))


def test_the_fonts_are_vendored_with_their_licences():
    fonts = VIEWER / "ui" / "fonts"
    assert (fonts / "inter-latin.woff2").stat().st_size > 10_000
    assert (fonts / "space-grotesk-latin.woff2").stat().st_size > 10_000
    assert "SIL OPEN FONT LICENSE" in (fonts / "OFL-Inter.txt").read_text().upper()
    assert "SIL OPEN FONT LICENSE" in (
        fonts / "OFL-SpaceGrotesk.txt").read_text().upper()
