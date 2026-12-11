# After Phase 6: close it, then Phase 8 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan
> task-by-task (this harness has no subagents). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close Phase 6 (finish HORN-209, run its END), then build Phase 8: the printed horn
becomes a thing that can be made, and the sound it makes can be compared.

**Architecture:** Phase 6's last change is one rule inside the fold screen plus the test and
record re-baseline it forces. Phase 8 is five independent tasks over existing modules:
`manufacturing/` (labels, joints), the BEM case layer (`tools/events/bem_cases/`), and the
view builders (`hornflow/app/views/`) for the two comparison views.

**Tech Stack:** Python 3.12 only, numpy, pytest 9, the existing offline viewer.

**Spec:** `docs/superpowers/specs/2026-11-26-hornflow-roadmap-design.md` (D3 fold selection,
D14 portable horn) and `docs/superpowers/plans/2026-11-26-hornflow-roadmap.md` (Phase 8).

## Global Constraints

- One task = one Jira issue = one branch = one pull request, started and shipped with
  `tools/task`; 0.5 to 20 dB is the range a tolerance set for an import may take (D1), and
  D1's model check, 1-D against 3-D, is 3 dB; no new production dependency.
- Python 3.12 only; `.venv/bin/python3`. No em or en dashes, no spaced hyphen as a dash in
  text the app shows, no absolute paths outside `docs/` and `tests/`.
- The browser renders what the view model emits and computes no verdict, label or physics.
- `state.json` writes only through `hornflow/io/state_store.py`; rms/peak and Xmax only
  through `hornflow/domain/excursion.py`.
- Evidence labels never move: measured is MEASURED, 3-D is "3-D BEM, not validated" until
  ADR-0018 says otherwise.

## Review Focus

1. The fold screen's two ends stay one rule: a change that makes the run and the editor
   disagree about a pinch is the defect HORN-209 exists to close.
2. A re-baselined golden is a new truth, not a silenced assertion: each changed number in
   `test_fold_live`, `test_realised` and `test_fold_mfg` is explained by the J fold.
3. Batch 8.3's case drives a signal, not a sweep: a phase-only match with a wrong level
   fails the review.
4. Two designs compared: a signed difference and the better label, never two columns a
   reader has to subtract.
5. The printed labels: a part whose ring or section is missing is a part the builder
   cannot place.

## File Structure

- `hornflow/fold/bends.py` (done on the branch): `widest_height`, one rule for the pinch.
- `tests/test_fold_mfg.py`, `tests/test_fold_evaluate.py`, `tests/test_fold_live.py`,
  `tests/test_realised.py`: the eight re-baselined tests.
- `hornflow/manufacturing/printing.py`, `tiles.py`: the ring and section in every part name.
- `hornflow/manufacturing/joints.py`, `steps.py`: the corner rails, the latch, the test corner.
- `tools/events/bem_cases/`: a case that drives a real signal through the 3-D check.
- `hornflow/app/views/build.py`, `diary.py`: the comparison table and the side-by-side view.

## Task 1 Finish HORN-209 (Batch E), one PR

- Files: `hornflow/fold/bends.py` (on `fix/HORN-209-fold-validity-station`, commit `5a6cc10`),
  `hornflow/fold/live.py`, `hornflow/reporting/markdown.py`, the four fold test files.
- The rule: `bends.widest_height` is the pinch station, `evaluate.py`'s `inner_radius_m` screen
  reads it, the live check imports it. The JBL brief then picks `j_fold`, not `u_fold`.
- Steps:
  - [x] `test_fold_mfg.py::test_ufold_golden_and_selfintersection_flagged`: every U fold on the
        JBL master is invalid, each bend's `inner_radius_m == radius - widest/2`.
  - [x] `test_shell_mesh_edge_manifold`: build the shell from the J fold the run picks now.
  - [x] `test_fold_evaluate.py::test_a_clean_fold_reports_a_small_realised_rms`: the clean fold
        is the J fold.
  - [x] `test_fold_live.py`: the tie, depth-budget, D3 and risk-tie tests name the J fold and
        the new candidate list (9 candidates, 4 valid).
  - [x] `test_realised.py::test_jbl_chosen_fold_passes_the_area_law`: the chosen fold is J.
  - [x] Write the two runs' numbers into D3's record (`docs/superpowers/specs/...` "### D3"):
        `u_fold` before, `j_fold` after, and why (the pinch at the widest station).
  - [x] Verify: `pytest tests/test_fold_mfg.py tests/test_fold_evaluate.py tests/test_fold_live.py
        tests/test_realised.py -q` is green, then `tools/task ship`, then land.
  - [x] The eleven tests the J fold broke outside those four files (`test_body_mesh`, the
        `test_pipeline` depth budget, and `test_workflow_ui`'s drawing) follow the J fold; the
        driver label moves above its box, which was a real collision at 1280 and 1440.

## Task 2 Phase 6 END

- [x] `tools/task doctor` green; CI green on main with the run id.
      Done: doctor passes with 0 open; run 48700396513 on `ed20c92` is green with `test` and
      `proof`.
- [x] `.superpowers/sdd/phase6/final-review-prompt.md` (at most 60 lines): the PRs, the view
      split's byte-identical gate, the CLI commands, the docs pages, the shard numbers, D3's
      change, and the click-through. Done: 60 lines.
- [x] `HANDOFF.md` at most 30 lines; print the prompt; report in 10 lines. Done: 24 lines.
- [x] The queue's HORN-194 line is stale: its eight rows are in ADR-0018 and
      `tests/test_adr_bem_sources.py` enforces them. Mark it done when the queue is rewritten.
      Done: the line is ticked and says DONE (#184).

## Task 3 The STOP, then Phase 8 (recommended) or Phase 7

The owner's queue ends with "STOP: owner decides Phase 7 or Phase 8 next". Phase 7 (the
Pyodide page, epic HORN-11) is deferred by the owner's own note; Phase 8 (epic HORN-203)
closes the loop from a design to a horn that is built and heard. Recommendation: Phase 8.

### Batch 0 (small, filed)

- [ ] The bend-angle detection window HORN-226 (175.26 deg measured against 180 asked): one
      test with the U fold, no physics change beyond the window.
- [ ] Any review item the phase's thermo-nuclear pass files.

Every Task 8.x follows the same cycle: write the named test, run it red for the stated
reason, implement, run it green, then `tools/task ship` and land.

### Task 8.1 Rings and sections (HORN-227)

Done: PR #210, main `4f3cae3`. Every part's name leads with its section and its ring
(`S01 R1 throat ring`, `S10 R3 ne`), the files carry `S01-R1-throat-ring`, the printed
rings are sections 1 to 9 and the mouth is section 10. The Build tab's part table is one
row per part with Section and Ring columns.

- Files: `hornflow/manufacturing/printing.py`, `tiles.py`, `hornflow/app/views/build.py`.
- Every printed ring and cut piece carries its section and ring number in its name, and the
  Build tab's part table shows both columns. Test: every part in the JBL piece list matches
  `section` + `ring` and no two parts share a name.
- Commit: `HORN-227 feat(build): every part knows its section and its ring`.

### Task 8.2 Corner rails and latches, with a test corner (HORN-228)

Done: PR #211, main `a526ed8`. `joints.corner_rail` gives the printable 30 x 30 mm bar,
one latch every 200 mm and the load each latch takes; `joints.test_corner` gives the 150 mm
printable corner with the gap it closes, the squeeze the cord gets, the travel left and the
load to measure on the bench.

- Files: `hornflow/manufacturing/joints.py`, `steps.py`, `tests/test_joints.py`.
- A corner rail with a latch, a printable test corner, and the joint measured before the horn:
  the test corner's rail and latch dimensions, and the assembled corner's gap, are asserted.
- Commit: `HORN-228 feat(joints): a corner rail, a latch, and a test corner`.

### Task 8.3 True to the music (HORN-229)

- Files: `tools/events/bem_cases/`, `hornflow/app/curves.py`, `tests/test_bem_signal.py`.
- The 3-D check answers a real signal: the mouth's and the path's DSP delay are modelled, so
  the case's phase and group delay follow the 1-D model within the tolerance instead of a
  sweep's zero phase. Test: the case's group delay matches `webster`'s within 0.5 ms across
  the band, and the level is inside D1's model check, 3 dB either way, with a separate
  failure and its own words when every point is identical to the 1-D answer. Corrected by
  HORN-232: the 0.5 to 20 dB range limits a tolerance a person sets for an import, so it is
  not a pass band for this case.
- Commit: `HORN-229 feat(bem): the 3-D check answers a signal, not a sweep`.

### Task 8.4 Design comparison table (HORN-230)

- Files: `hornflow/app/views/build.py` (`_tables`), `hornflow/app/diary.py`, tests.
- Two designs, one row per metric, a signed difference and the better side named. Test: two
  fixture runs produce a table whose every row has both values, a signed delta and a
  `better` field.
- Commit: `HORN-230 feat(build): two designs side by side, the difference named`.

### Task 8.5 Two horns side by side (HORN-231)

- Files: `hornflow/app/views/diary.py`, `build.py`, the Diary overlay, tests.
- A different fold and a different mouth, compared as built: the two runs' curves on one
  chart and the built differences (mass, panel count, mouth size) in the 8.4 table. Test: two
  runs with different folds and mouths produce both curves labelled and the built deltas.
- Commit: `HORN-231 feat(diary): two horns side by side, as built`.

## Phase 7, deferred (epic HORN-11)

The Pyodide standalone page and its offline test stay written down and unstarted until the
owner says so: one page, no host, the same view model, and a test that runs offline. Not
planned further here.
