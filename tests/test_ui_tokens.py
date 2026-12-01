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


def test_the_pairs_the_page_uses_as_text_are_readable():
    """The three pairs HORN-88 found untested: muted on panel-2, the ink on the
    accent button, and ghost text on the ok-soft chip."""
    tokens = _tokens()
    for foreground, background in (("muted", "panel-2"), ("accent-ink", "accent"),
                                   ("ghost", "ok-soft")):
        ratio = _contrast(tokens[foreground], tokens[background])
        assert ratio >= 4.5, (foreground, background, round(ratio, 2))


def test_no_colour_literal_outside_the_token_block_includes_rgba():
    """HORN-88: `rgba(20,22,26,.82)` sat in a rule. Every colour is a token."""
    css = (VIEWER / "ui" / "app.css").read_text(encoding="utf-8")
    outside = css.split(":root {", 1)[1].split("}", 1)[1]
    assert not re.search(r"rgba?\(", outside)


def test_no_chart_rule_is_declared_twice():
    """HORN-88: two chart blocks, the second silently overriding the first."""
    css = (VIEWER / "ui" / "app.css").read_text(encoding="utf-8")
    outside = css.split(":root {", 1)[1].split("}", 1)[1]
    for selector in (".chart-axis", ".chart-tick", ".chart-label", ".chart-band",
                     ".chart-line.model", ".chart-line.highpass", ".chart-line.ghost",
                     ".chart-hline.xmax", ".chart-box"):
        found = re.findall(r"^" + re.escape(selector) + r"\s*\{", outside, re.M)
        assert len(found) == 1, (selector, len(found))


def test_the_selects_are_controls_and_read_the_tokens():
    """HORN-105: a select was a browser default.

    A white select with the system font next to the app's amber controls reads as
    a different application. It is a control: the surface, ink, border, radius,
    height and focus ring all come from the tokens, and no colour is a literal.
    """
    css = (VIEWER / "ui" / "app.css").read_text(encoding="utf-8")
    outside = css.split(":root {", 1)[1].split("}", 1)[1]
    rule = re.search(r"^select \{([^}]*)\}", outside, re.M)
    assert rule, "no select rule"
    body = rule.group(1)
    for token in ("var(--bg)", "var(--text)", "var(--border)",
                  "var(--radius-control)", "var(--btn-height)"):
        assert token in body, token
    focus = re.search(r"^select:focus-visible \{([^}]*)\}", outside, re.M)
    assert focus and "var(--focus)" in focus.group(1)


def test_the_fonts_are_vendored_with_their_licences():
    fonts = VIEWER / "ui" / "fonts"
    assert (fonts / "inter-latin.woff2").stat().st_size > 10_000
    assert (fonts / "space-grotesk-latin.woff2").stat().st_size > 10_000
    assert "SIL OPEN FONT LICENSE" in (fonts / "OFL-Inter.txt").read_text().upper()
    assert "SIL OPEN FONT LICENSE" in (
        fonts / "OFL-SpaceGrotesk.txt").read_text().upper()
