# Finish HornFlow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan
> task-by-task (this harness has no subagents). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close every open item on the skeleton horn in one unattended run: the code lands, every
screen is rebuilt to one mockup and proven by a layout test, and the UI pull requests wait open
for one visual review.

**Architecture:** Four code and docs tasks land on main as usual. Then a layout check compares
each screen with its mockup HTML in the browser, so a text only model can verify layout without
seeing a picture. Four UI tasks are built against it and left open for the owner's review.

**Tech Stack:** Python 3.10 to 3.12, numpy, scipy, PyYAML, matplotlib, pytest, Playwright
chromium (already used by `tests/dom_support.py`), the offline viewer `hornflow/viz/viewer/ui/`.

**Spec:** `docs/superpowers/specs/2026-11-26-hornflow-roadmap-design.md`,
`docs/superpowers/plans/2026-11-26-hornflow-roadmap.md` (Phase 8), and these screen targets,
one per screen (the owner's ruling of 2026-12-11):

| Screen | Target | Retired |
|---|---|---|
| Build | `docs/ui/mockups/05c-build-skeleton.html` | `round3/09-build-skeleton`, `round3/12-build-leftovers` (its four items move into Task 5) |
| Viewer | `06b-viewer-skeleton-3d.html` | `02`, `06` |
| Joint detail | `07b-joint-frames.html` | `07` |
| Bench | `01-bench.html` | none |
| Diary | `04-diary.html`, with `round3/08-diary-compare.html` for two runs | none |

Each task's Jira description is its spec too: read it first; where it differs from this plan,
the ticket wins and the difference goes in the final report. Mockup numbers are illustrative:
every number on screen comes from the run.

## Global Constraints

- Every change on `feat/`, `fix/` or `docs/` branches through a pull request; never commit to
  `main`. Wait for CI in the same turn.
- Production dependencies only `numpy>=1.24`, `scipy>=1.10`, `PyYAML>=5.4`, `matplotlib>=3.6`.
- rms/peak and Xmax only through `hornflow/domain/excursion.py`; `state.json` only through
  `hornflow/io/state_store.py`.
- The browser computes no verdict, label or physics: it renders the view model.
- Evidence labels never move: 3-D stays "3-D BEM, not validated"; estimates stay
  `ANALYTICAL_ESTIMATE`; no band or threshold is widened to make a test pass.
- No em or en dashes and no spaced hyphen as a dash in UI copy, reports, docs, commits, PRs.
- No tokens, no model names, no AI attribution. No files outside the repo changed without asking.
- Commands under 25 seconds; longer work detached:
  `setsid nohup sh -c '<cmd>; echo "EXIT $?"' > /tmp/hfl/<name>.log 2>&1 < /dev/null &`, read
  with `tail`. Locally run only the changed test files (at most 2 workers); read CI with
  `gh pr checks` and `gh run view`.
- UI tests check rendered values and layout, never function or class names.
- **UI pull requests (Tasks 5 to 8) are opened, made green, and NOT merged.** Each one's
  description carries the ticket's click checklist and a side by side shot (mockup left, app
  right, 1440 x 900, fresh JBL run). The owner merges after the visual review.

## Review Focus

1. Layout drift: a card in the wrong column, order or size passes value tests. Every UI task
   runs `assert_layout_matches` (Task 3) at 1280, 1440 and 1920.
2. One number, one place: joint positions only in `cutlist.skeleton_frames` (Task 1); one
   latch pull everywhere, from `joints.test_corner_block(...)["load_per_latch_n"]` (Task 5).
3. Two tabs, one design: the Viewer's mass, outside size and panel count equal Build's for the
   same run (today the Viewer says about 55 kg where Build says 34.7 kg) (Task 7).
4. A run with no skeleton block (old run, folded design): Build, Viewer and Joint detail show
   one plain sentence, never a blank canvas or a traceback (Tasks 5 to 7).
5. Drive level: Bench and Diary at 24 V rms agree with the joint check; an old run at another
   voltage says which voltage it used (Task 8). The failed `signal-3.8` stays a failure (Task 4).

---

### Task 0: Reconcile Jira (no PR)

- [ ] If a ticket this plan names (HORN-221, 223, 224, 229, 235, 238) cannot be read, STOP,
      report BLOCKED.
- [ ] List every open HORN issue. Map each to a task, to "deferred by the owner" (Phase 7,
      HORN-11 and children), or to "not in this plan". Write `.superpowers/sdd/finish/jira-map.md`.
      Issues "not in this plan" are not built; they go in the final report.
- [ ] Create one issue, "Build to mockup 05c", for Task 5; link HORN-238 to it.

### Task 1: The skeleton's joints in one place (lands)

**Files:** Modify `hornflow/manufacturing/skeleton.py:49-60`; Test `tests/test_skeleton.py`.

**Interfaces:** `skeleton.joint_positions(design) -> list[float]` becomes a call to
`cutlist.skeleton_frames(design)`; skeleton.py's `PRINTED_TO_M` and `SECTIONS` are removed and
taken from cutlist (`THROAT_END_M`, `PLYWOOD_SECTIONS`).

- [ ] Test `test_joint_positions_are_the_cut_lists`: on the JBL brief both return
      `[0.29, 0.532, 0.774, 1.015, 1.257, 1.499]` and are equal.
- [ ] Test `test_one_throat_constant`: a scan of `hornflow/manufacturing/*.py` finds `0.29`
      assigned only in `cutlist.py`.
- [ ] Red, implement, green. Ship this plan file with it as
      `docs/superpowers/plans/2026-12-11-finish-hornflow.md`. Land. Tick the queue follow-up.

### Task 2: Test corner STL files, backend (HORN-235, lands)

**Files:** Modify `hornflow/manufacturing/joints.py`, reuse `exporters.write_stl`, the run's
deliverables writer; Test `tests/test_joints.py`.

**Interfaces:** Produces `joints.test_corner_meshes(params) -> dict[str, mesh]`, one mesh per
printable part, keyed by the existing part names, and
`build_view(...)["downloads"]["test_corner"] = {"count": int, "files": [str]}` for Task 5.

- [ ] Test: a fresh JBL run writes one STL per printable test corner part; each passes
      `meshbuild.edge_manifold_report(...)["watertight"]`; the rail piece is 150 mm long
      (`TEST_CORNER_MM`) and 30 x 30 mm in section.
- [ ] Test: the view model's `downloads.test_corner.files` lists exactly those files.
- [ ] Red, implement, green, ship, land. The card text changes in Task 5, not here.

### Task 3: The layout check (lands)

**Files:** Create `tests/layout_support.py`; Test `tests/test_layout_support.py`.

**Interfaces:** Produces, for every UI task:
- `outline(url: str, width: int, height: int = 900) -> list[Box]`, `Box = (key, x, y, w, h)`:
  every visible `h2` and `h3`, its `key` the heading text lowercased up to the first digit or
  `:`, its box the nearest ancestor that is a card (an element with a border or background
  different from its parent), in pixels.
- `assert_layout_matches(mock: list[Box], app: list[Box], width: int, tol: float = 0.06)`:
  every mockup key exists in the app, in the same reading order (top to bottom, then left to
  right), the same column (box centre left or right of `0.70 * width`), and each box's x and
  w within `tol * width` of the mockup's. Extra app cards are allowed only below the last
  mockup card. The failure message names the key and the numbers.
- Opens mockups as `file://` URLs with the same chromium as `tests/dom_support.py`; skips the
  same way when chromium is missing.

- [ ] Test: `05c-build-skeleton.html` against itself passes at 1440.
- [ ] Test: 05c against `round3/09-build-skeleton.html` fails and names "parts and checks".
- [ ] Test: 05c against a copy with its right column removed fails on the column rule.
- [ ] Red, implement, green, ship, land.

### Task 4: Records (docs, lands)

**Files:** `docs/adr.md` (ADR-0018 table), `docs/ui/mockups/README.md`.

- [ ] ADR-0018 gains the `signal-3.8` row: run 48783941277 on d334239, FAIL, worst delay
      13.594 ms and level 10.63 dB at 77.951 Hz, 18 of 24 points fail, to study in HORN-153.
      `tests/test_adr_bem_sources.py` passes.
- [ ] README: the target table above replaces "Current targets"; 09 and 12 are marked retired
      with the date and the reason (one target per screen); round3 08, 10 and 11 are listed.
- [ ] Ship, land.

### Task 5: Build to mockup 05c, with HORN-238 (UI PR, open)

**Files:** `hornflow/app/views/build.py`, `hornflow/viz/viewer/ui/build.js`, `app.css`; Test
`tests/test_build_layout.py` plus the existing Build DOM tests, re-pointed.

**Interfaces:** Consumes `skeleton.block(params)`, `downloads.test_corner` (Task 2),
`assert_layout_matches` (Task 3).

05c's layout: left column, side view to scale (frames as tan bars labelled F1 to Fn, tile
seams dashed, the distance axis), then Cut boards (each board drawn with its pieces) beside
Sections (Part, Tiles, Mass, Lowest mode, and the section count stepper). Right column, Parts
and checks (masses, heaviest and longest piece, printer select), Checks, then the buttons Open
in 3-D, Joint detail, Download cut files, Throat prints. The section count is the model's
(five today); the stepper saves a new run with the new count the way "Use the selected size"
does. Below the left column, in this order: Test corner (with its STL files), Mouth size,
Joint B. HORN-238's four items: one latch pull value; the estimate badge an inline pill no
taller than its text line; the Throat label at 4.5 to 1 contrast or more; the card order just
given.

- [ ] `test_build_matches_05c`: `assert_layout_matches` on a fresh JBL run at 1280, 1440, 1920.
- [ ] Rendered value tests: the frame labels equal the joints in `cutlist.skeleton_frames`; the
      Sections rows equal `skeleton.block` masses and lowest modes; the latch pull is one value;
      the Throat label contrast is at least 4.5; a run with no skeleton block shows one sentence.
- [ ] Red, implement, green. Open the PR with the checklist and the side by side shot. CI green.
      Do not merge.

### Task 6: Joint detail to mockup 07b (HORN-223, UI PR, open, stacked on Task 5)

**Files:** Create `hornflow/viz/viewer/ui/joint.js`; modify `hornflow/app/views/build.py`;
branch from Task 5's branch, PR base is Task 5's branch.

**Interfaces:** Produces `build_view(...)["joint_detail"]`: drawing dimensions (two frame bars,
cord groove, insert, latch) and `seal_rows`, one per joint (position m, pressure, allowed gap,
cord length, latch count, evidence label), from `joints.rank_joints(params,
skeleton.joint_positions(design), ...)`. Build's Joint detail button opens it.

- [ ] `test_joint_matches_07b`: `assert_layout_matches` at 1280, 1440, 1920.
- [ ] Rendered tests: `seal_rows` positions equal `cutlist.skeleton_frames`; every row shows
      `ANALYTICAL_ESTIMATE`; the drawing labels are 15 px and inside their card.
- [ ] Red, implement, green, PR with checklist and shot, CI green. Do not merge.

### Task 7: Viewer skeleton 3-D to mockup 06b (HORN-221, UI PR, open)

**Files:** `hornflow/app/views/viewer.py`, the Viewer part of `hornflow/viz/viewer/ui/app.js`,
`app.css`; colours from `round3/11-viewer-colours.html`. Branch from main.

**Interfaces:** Produces `viewer_view(...)["skeleton"]`: `sections` (id, x0_m, x1_m, opening in
and out, walls, frame, mass_kg, lowest tile mode Hz, sag mm), `frames_m`, `tile_seams`,
`selected` (default the last section), and `summary` (mass, outside size, panel count) taken
from the same numbers Build shows. The bend editor stays reachable for folded designs only.

- [ ] `test_viewer_matches_06b`: `assert_layout_matches` at 1280, 1440, 1920.
- [ ] Rendered tests: one view button pressed; clicking a section shows its row's numbers; the
      Viewer's mass and outside size equal Build's for the same run; no blank canvas without a
      skeleton block.
- [ ] Red, implement, green, PR with checklist and shot, CI green. Do not merge.

### Task 8: Bench and Diary at 24 V rms (HORN-224, UI PR, open)

**Files:** `hornflow/app/views/bench.py`, `hornflow/app/views/diary.py`, `bench.js`,
`diary.js`. Branch from main.

**Interfaces:** `drive_v_rms` in both view models, from the source `joints.drive_scale` reads,
default 24.

- [ ] `test_bench_matches_01`, `test_diary_matches_04`, and with two runs picked
      `test_diary_compare_matches_08`: `assert_layout_matches` at 1280, 1440, 1920.
- [ ] Rendered tests: "24 V rms" beside the level curve on both tabs; an old run at another
      voltage shows its own; no AKABAK wording.
- [ ] Red, implement, green, PR with checklist and shot, CI green. Do not merge.

### Task 9: END and STOP

- [ ] `tools/task doctor` green; main CI green, run id recorded.
- [ ] `tools/shoot_ui.sh` on a fresh JBL run at 1280, 1440, 1920 for every tab, from each open UI
      branch; paths listed in the report.
- [ ] `.superpowers/sdd/finish/final-review-prompt.md` (at most 60 lines): landed PRs, the four
      open UI PRs with their shots and layout test results, the Jira map, what stays open on
      purpose (Phase 7, HORN-153, "not in this plan" issues).
- [ ] `HANDOFF.md` at most 30 lines. Report in at most 10 lines. STOP.

