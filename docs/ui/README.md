# App review screenshots

Current screenshots of the app after the mockup refresh (HORN-80): `viewer-*`,
`workflow-*`, `results-*`, `bench-*` and `diary-*` at 1440 px, rendered by
`tools/shoot_ui.sh` from a live app on a fresh JBL 1200B run. HornFlow is a desktop
tool (decision D12): 1280, 1440 and 1920 px are the widths it is designed, tested and
shot at; phone and tablet widths are not designed, tested or screenshotted.

## Mockups

The seven HTML mockups (bench, viewer bending, sound at an event, diary,
telescoping build, 3D viewer, joint detail) and their PNG renders are in
[`mockups/`](mockups/); `mockups/01-bench.html` and `mockups/04-diary.html` are the
two the Phase 1 tabs follow, and `mockups/README.md` says what each one shows.

`workflow-before-*` is the pre-Phase-2 Workflow tab (commit `bdfb7a5`);
`workflow-after-*` is the accordion redesign.  Both are rendered from the same JBL
1200B example by the same headless browser, so the comparison is like-for-like.

The two 375 px images below are kept as evidence for ADR-0013, not as accepted
widths: they are the regression and the fix that decision rests on.

| file | width | what it shows |
|---|---|---|
| `workflow-before-375px.png` | 375 px, ADR-0013 evidence | the regression: eight bands stacked, W4 claiming "wave A complete" with blank values, `operating_orientationUNKNOWN` collisions, the strip clipped at the right edge |
| `workflow-before-1440px.png` | 1440 px | the same, wide: every group expanded at once |
| `workflow-after-375px.png` | 375 px, ADR-0013 evidence | summary + nine collapsed stages, the current one open, one column, nothing clipped |
| `workflow-after-1440px.png` | 1440 px | the same, wide: two-column field grid, "report only / complete" engineering stages collapsed |
| `workflow-live-1440px.png` | 1440 px | **M4**: the same page served by `python3 -m hornflow.app` and connected to a live host: a frozen brief (20/20 answers), 15/16 gates passed, `GUI_REQUIRED`, next action "Copy AKABAK checklist" with the exact command |

## Regenerating

```bash
tools/shoot_ui.sh /tmp/shots                        # one fresh run, Bench and Diary
TABS="viewer workflow results bench diary" tools/shoot_ui.sh /tmp/shots
WIDTHS="1440" tools/shoot_ui.sh /tmp/shots           # one width
```

The script runs one fresh design, starts `python3 -m hornflow.app` on it at a free port
and shoots over http, because a screenshot of the static page has no sliders and no live
tiles.  It uses `google-chrome --headless=new --screenshot` directly: there is no
browser-automation dependency.  The same browser tool backs the DOM smoke tests in
`tests/test_workflow_ui.py` (`--dump-dom`), so the assertions run against a real
rendered document, not against string templates.

## Acceptance widths

1280 / 1440 / 1920 px, desktop only (D12).  At each width the requirements are: no
overlapping text, no clipped labels or values, no horizontal page overflow, usable
buttons, understandable stage state, and a visible keyboard focus ring.  The first
three are structurally enforced (`#pane-workflow { overflow-x: hidden }`,
`min-width: 0` on flex children, `pre.cmd` wrapping), and the CSS is asserted in
`tests/test_workflow_ui.py`.

