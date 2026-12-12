# Group 3 rulings, one round (owner, 2026-12-12)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. This
> round has four pull requests, opened together, one CI run each, landed after green.

**Goal:** Answer the eleven group 3 issues with the owner's rulings: build the five
buildable ones, close the rest with a reason, and leave `jira-map.md` naming every
issue's final state.

**Spec:** `docs/superpowers/specs/2026-11-26-hornflow-roadmap-design.md`, the open HORN
issues themselves (their text is the ticket), and the owner's rulings quoted below.

## The rulings, verbatim in effect

| Issue | Ruling | Where it lands |
|---|---|---|
| HORN-247 | Rebuild Bench and Diary to mockups 01 and 04 in full, with the live-app layout check (01, 04, 08) passing. | PR 1 |
| HORN-217 | Remove AKABAK completely: buttons, routes, imports and the AKABAK evidence wiring. 3-D evidence is the headless BEM only. ADR records stay as history. | PR 2 |
| HORN-140 | Close, superseded by ADR-0018. | Jira only |
| HORN-68 | If the reference exports are AKABAK's, close with HORN-217. Otherwise rescale with 20*log10(r_ref / r_run) and label the curve "rescaled from <r> m". | PR 2 closes it in Jira: the fixtures are `Akabak-*.vips`, and the manual import they belonged to is gone |
| HORN-47 | Store the thermal rating from JBL's official 1200B datasheet with its source (URL and page). If no official source is found, STOP that item and ask. | PR 3 |
| HORN-124 | Yes, the 3-frequency BEM probe runs in CI, but only on PRs that change BEM code (path filter). | PR 3 |
| HORN-153 | Not now. Leave open, one time-boxed batch after the test lap. | Jira only |
| HORN-167 | Not now, leave open until a prototype exists. | Jira only |
| HORN-169 | Becomes the test lap (the owner's build). Rename it, leave open. | Jira only |
| HORN-208 | The right number is the one that matches the mouth's real width x height; prove it with a test, fix the other, then close HORN-208 and HORN-10. | PR 4 |
| HORN-213 | No ported rear chamber; the comparison keeps the brief's sealed rear chamber. | Jira only |

## The four pull requests

Batching rule: every change of the round is made first, then each branch is pushed once
and CI waited for once; four open pull requests is the cap.

1. `fix/HORN-247-bench-diary-mockups`: `hornflow/app/views/bench.py`,
   `hornflow/app/views/diary.py`, `bench.js`, `diary.js`, `app.css`, the two mockup
   headings that carry the mockup's own run label, `tests/layout_support.py` (a live
   page, a root selector, an after script), and the new `tests/test_bench_diary_layout.py`.
2. `fix/HORN-217-akabak-out`: the workflow view, the actions, the orchestrator's 3-D
   stage, the report and advice text, the import module, their tests, README and
   docs/ui text; a test that no served text carries AKABAK or `.vips`.
3. `feat/HORN-47-thermal-rating` with HORN-124's probe: `config.py`,
   `config_schema.py`, `params/drivers/jbl_1200b.yaml`, `feasibility`, the report's
   driver line, a new `bem-probe.yml` with a path filter, and the two tests.
4. `fix/HORN-208-mouth-area`: `hornflow/optimize/sensitivity.py`, the Diary's
   sensitivity row, and a test that the stored mouth area is the mouth's real width x
   height for the base and both cases.

## Global constraints

- One branch, one pull request, one push; CI is the gate; no stacked pull requests.
- Every number on screen comes from the view model; the browser computes no physics.
- No new production dependency. Python 3.12 only. No file outside the repo.
- No em or en dash, and no spaced hyphen as a dash, in copy, docs, commits, pull
  requests.
- UI pull requests carry the shots and the live layout result, and the mockup wins
  unless a ruling says otherwise (the two headings are copied to run-independent words
  so the layout key does not embed a mockup run label).

## Review focus

1. A card in the wrong column, order or width passes every value test; the live layout
   tests are the only proof of the two screens.
2. One number, one place: the mouth area is the design's own width x height; the drive
   the level is at is `drive_conditions`'s; the 3-D state is the headless record's.
3. A fresh run with no headless solve says "not run yet"; it never says a check passed.
