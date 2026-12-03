# Phase UI: the app to the mockups

Plan committed from the owner's prompt on 2026-12-06. Epic HORN-181.

One task is one Jira issue, one branch and one pull request. The order below is the
order the work starts, not a batch: T8 starts right after T1 lands and finishes in
the background.

| Task | Issue | What it delivers |
|---|---|---|
| T1 | HORN-182 | Shell: one top bar, a real tablist of six tabs, the run picker, the card grid, the components in `app.css`, the Results tab removed and its regions moved |
| T2 | HORN-183 | Charts on uPlot (MIT, vendored under `ui/vendor/`, offline, pinned) |
| T3 | HORN-184 | Build tab to `05b-build-portable`: side view, cut sheets, the mouth table with the 3-D column, parts, checks, downloads |
| T4 | HORN-185 | Bench tab to `01-bench`: tune panel, four tiles, level chart with the saved run as a ghost, cone travel, what changed, the measurement dialog |
| T5 | HORN-186 | Diary tab to `04-diary`: timeline, current design, open question and next step, input diff, overlaid curves, decision note |
| T6 | HORN-187 | Sound tab to `03-sound-at-event`, with only what the view model has |
| T7 | HORN-188 | Viewer and Workflow restyled in the shell, plain words, the AKABAK next step removed |
| T8 | HORN-189 | Mouth-ground rerun at 1.60, 1.20 and 0.90 m2, recorded in ADR-0018 |

## Goal

The app looks and works like `docs/ui/mockups/`. Today it is the old shell with
features added on top. No physics changes.

Sources, in this order: `docs/ui/mockups/*.html` (the target; `05b-build-portable`
replaces `05` for Build, `06` and `07` stay future), `docs/skills/hornflow-ui/SKILL.md`
(every rule applies; section 9 is mandatory on every pull request), the view model in
`hornflow/app/view.py`.

## Standard patterns only

- Charts: uPlot replaces the drawing code in `charts.js`; log frequency axis, y grows
  upward, a legend, Xmax as a band. `charts.js` keeps only the adapter.
- Layout: one app shell (top bar, tablist, run picker at the top right, main area with a
  card grid, optional right panel). Components defined once in `app.css`: card, data
  table (numbers right-aligned, tabular figures), badge, segmented control, primary and
  secondary buttons, native `<dialog>`. No inline style attributes, tokens only.
- Words: every label is plain English from the view model. No internal names on screen
  (`GUI_REQUIRED`, `pending_external`, stage ids, "n/a dB").

## T1 shell (HORN-182)

Six tabs as a real tablist in the mockup order: Bench, Viewer, Workflow, Diary, Build,
Sound. The run picker defaults to the newest run. The Results tab goes and its content
moves: portable and mouth size to Build, architecture and sensitivity tables to Diary
(under the run), measurement import to Bench (T4 finishes it). Fix the clipped left
edge. Commit `docs/ui/mockups/05b-build-portable.html` and `.png` and add the README
row "Build: portable | 05b-build-portable | throat rings plus Ls or flat sheets, mouth
size, parts, checks, downloads | replaces 05 for Build".

Tests: tab order and roles; no horizontal scroll at 1280 on every tab; no inline style;
no internal names in the rendered text (the list is in the test; the Workflow tab's
plain words arrive in T7 and are listed there).

## T8 mouth-ground rerun (HORN-189)

From `main`, no code beyond the case config: 1.60, 1.20 and 0.90 m2, 32 log-spaced
points from 50 to 200 Hz, recorded in ADR-0018 beside run 47119832378. The Build mouth
table shows it. Start the run right after T1 lands and record it when it finishes.

## Each pull request

The `ui-shots` artifact and its mockup side by side at 1440, one line per region:
matches, differs (why), not built (which issue). Nothing lands until the owner or the
reviewer has seen that comparison.
