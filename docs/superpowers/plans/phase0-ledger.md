# Phase 0 execution ledger (HornFlow)

Plan: `docs/superpowers/plans/2026-11-26-phase0-trustworthy-core.md`
Jira project: HORN at https://hornflow.atlassian.net

## Status

| Task | Issue | Branch | Base | PR | Jira | Verified |
|---|---|---|---|---|---|---|
| Setup: docs, roadmap, Phase 0 plan | HORN-39 | `docs/audit-and-roadmap` | f420496 | #2 merged | Done | theory 147/147, pytest 192 + 34 known errors (pre-Task 1) |
| Task 1 test fixtures (T1, T2) | HORN-15 | `fix/HORN-15-test-fixtures` | f420496 | #3 merged (989f1f0) | Done | 147/147, 231 passed, 6 skipped, 0 errors |
| Task 2 state lock (S1) | HORN-16 | `fix/HORN-16-state-lock` | 20398dd | #4 merged (7f8bd8f) | Done | 147/147, 235 passed, 6 skipped, 0 errors |
| Task 3 run id + unreadable state (S1, S2) | HORN-17 | `fix/HORN-17-run-id` | a8b0ced, rebased on 989f1f0 | #6 merged (0f273ac) | Done | 147/147, 244 passed, 6 skipped, 0 errors; CI green on main |
| Chore: ignore local env files | HORN-42 | `chore/HORN-42-gitignore` | 0f273ac | #7 merged (fdd2d97) | Done | status clean, `check-ignore` resolves all three, 0 tracked matches, 0 untracked; CI green |
| Task 4 request guard (S3) | HORN-18 | `fix/HORN-18-request-guard` | 0f273ac | #8 merged (32e8fad) | Done | 147/147, 264 passed, 6 skipped; red first (8 failed); live curl demo refuses forged Host; CI green |
| Review follow-up: `state_error` keeps the shell shape | HORN-43 | `fix/HORN-43-review-followup` | fdd2d97 | #9 merged (a7ec461) | Done | 147/147, 269 passed, 6 skipped; CI green on 3.10, 3.11, 3.12 |
| Review follow-up: malformed origin, default port (S3) | HORN-18 | `fix/HORN-18-origin-port` | fdd2d97 | #10 merged (e562f7c) | Done | 147/147, 269 passed, 6 skipped; CI green on 3.10, 3.11, 3.12 |
| Task 5 strict import transitions + attempt history (B2) | HORN-19 | `fix/HORN-19-import-transitions` | e562f7c | #11 merged (6a2c665) | Done | 147/147, 289 passed, 6 skipped; red first 2, then 3 review findings, then the batch-review items; CI green |
| Task 6 bounded tolerance + hard provenance (B1, B4, B5, D1) | HORN-20 | `fix/HORN-20-tolerance-provenance` | e562f7c | #12 merged (82f4f50) | Done | 147/147, 283 passed, 6 skipped; red first: 9 failed, then 5 batch-review findings; CI green; plus the #9 shape assertion |
| Task 7 per-stage saves, run status, typed failures, live progress (S5, S6) | HORN-21 | `fix/HORN-21-run-status` | 6a2c665 | #13 merged (f750ac1) | Done | 147/147, 298 passed, 6 skipped after the review fix; CI green |
| Task 8 reproducible runs, input snapshot, schema 1.2 (S7) | HORN-22 | `fix/HORN-22-reproducible-runs` | 6a2c665, rebased on f750ac1 | #14 merged (51d0e82) | Done | 147/147, 310 passed, 6 skipped after items 2 and 3; CI green |
| Batch 7+8 item 4: a failed attempt must not pin (B4, review of #12) | HORN-45 | `fix/HORN-45-bem-pin` | 51d0e82 | #15 merged (220918c) | Done | 147/147, 311 passed, 6 skipped; red first with the old line restored |
| Task 9 honest architecture scoring (P1, D4) | HORN-23 | `fix/HORN-23-honest-scoring` | 220918c | #16 merged (a35c943) | Done | 147/147, 313 passed, 6 skipped; red first 2 failed; CI green |
| Task 10 sensitivity that measures what it says (P3, P11) | HORN-24 | `fix/HORN-24-sensitivity` | 220918c | #17 merged (573d9e9) | Done | 147/147, 319 passed, 6 skipped; red first: collection error + 1 failed; CI green |
| Task 11 physics corrections (P4 to P7, S11) | HORN-25 | `fix/HORN-25-physics-corrections` | 220918c | #18 merged (dcc3bdd) | Done | 152/152, 331 passed, 6 skipped; review: 10 items red first, then green |
| Task 12 input validation and clean CLI errors (P12, U7) | HORN-26 | `fix/HORN-26-config-validation` | 220918c, rebased on dcc3bdd | #19 merged (40eda23) | Done | 152/152, 351 passed, 6 skipped after the rebase; review: 10 items red first, then green |
| Chore: `tools/check.sh` and the speed rules | HORN-46 | `chore/HORN-46-speed-rules` | dcc3bdd | #20 merged (ec5833e) | Done | `tools/check.sh`: 152/152, 331 passed, 6 skipped, `check: green` |
| Task 13 app base follows the run; first-run page (U1, U2) | HORN-27 | `fix/HORN-27-app-base-and-first-run` | 40eda23 | #21 merged (cf69c79) | Done | 152/152, 360 passed, 6 skipped; review: 2 items and the minor, red first, then green |
| Task 14 decision model, model-owned labels, outputs re-emitted (S8 to S10, S12, U4) | HORN-28 | `fix/HORN-28-decision-model` | ec5833e, rebased on cf69c79 | #22 merged (58494d9) | Done | `tools/check.sh`: 152/152, 372 passed, 6 skipped; review: items 3 to 5 and the minor, red first, then green |
| Task 15 excursion gate at the amplifier voltage, band and high-pass (P8, P9, D2) | HORN-48 | `feat/HORN-29-highpass-excursion-gate` | ec5833e, rebased on 58494d9 | #23 merged (af9f2f8) | Done | `tools/check.sh` after the verdict fixes: 152/152, 400 passed, 6 skipped; red first: 5 failed in `test_gates.py` + `DID NOT RAISE ConfigError` |
| Test hardening: logs.jsonl assertion | HORN-44 | not started | | | To Do | created 2026-11-27 under HORN-4, from ruling 20 |
| Owner decisions D1 to D8 | HORN-31 to HORN-38 | `docs/HORN-31-owner-decisions` | 04ab242 | #5 merged (466d6ef) | Done | 147/147, 192 passed, 6 skipped, 34 known errors (it merged before Task 1) |
| Task 16 phase close | HORN-30 | `docs/HORN-30-phase0-close` | 7857665 | this PR | In Review | docs only: ADR-0003 and ADR-0005 amended, migration notes at schema 1.2, the audit status column, this ledger |
| Acceptance blocker: the import tolerance over HTTP (B1) | HORN-62 | `fix/HORN-62-tolerance-or-six` | 7857665 | #25 | In Review | `tools/check.sh`: 152/152, 404 passed, 6 skipped, green; red first (0 became 200, null gave 6.0 instead of the manifest's 5.0) |
| Follow-up: concurrent imports answer 500 (pyplot) | HORN-63 | not started | | | To Do | Phase 1 batch C |
| Follow-up: the view mode ignores `run.status` | HORN-64 | not started | | | To Do | Phase 1, in the HORN-54 PR |
| Follow-up: the viewer keeps the old `scene.glb` (U4) | HORN-65 | not started | | | To Do | Phase 1, in the HORN-55 PR |
| Follow-up: absolute paths in generated files | HORN-66 | not started | | | To Do | Phase 1 batch C |
| Follow-up: `app.js` wording, dashes, chip class | HORN-67 | not started | | | To Do | Phase 1, in the HORN-54 PR |
| Follow-up: BEM provenance, Graph_Group and mic distance (B5) | HORN-68 | not started | | | To Do | Phase 3 |
| Follow-up: housekeeping (float noise, high-pass, decisive winner, docs) | HORN-69 | not started | | | To Do | Phase 1 batch C |
| Follow-up: tie wording in the report and the CLI | HORN-70 | not started | | | To Do | Phase 1, in the HORN-58 PR |

## 2026-11-30: the acceptance review

The owner reviewed the whole phase (`f420496..af9f2f8`, 406 tests passed with Chrome, pipeline
exit 0). The verdict was **not accepted**, on one blocker: `server.py:207-209` passed
`tolerance_db=body.get("tolerance_db") or 6.0`, so over HTTP a `0` became 6 dB and a `null` never
reached the run manifest (audit B1, on the one path HORN-20 did not cover). HORN-62 fixes it and
its tests failed first for exactly that reason.

Everything else held. Eight follow-ups carry the rest of the review: HORN-63 to HORN-70, filed with
their evidence and linked to the Phase 1 tasks that must include them in the same PR (HORN-54,
HORN-55, HORN-58) or batched with batch C (HORN-63, HORN-66, HORN-69). HORN-68 is Phase 3 work.

Ruling: the Phase 0 epic closes with the blocker merged and the follow-ups open in their own epics.
Deferring them is the owner's decision, recorded in each issue, not a silent gap; the audit's
"Status after Phase 0" column points at the same keys.


`main` is `ec5833e`; CI green on 3.10, 3.11 and 3.12 for every merge in this batch. The 34-error
baseline is gone (Task 1).

## Batch 11 to 14 (2026-11-30)

- **Merged:** #18 (HORN-25, `dcc3bdd`), #19 (HORN-26, `40eda23`), #20 (HORN-46 chore, `ec5833e`).
- **13+14 verdict:** the fresh reviewer asked for changes on #21 and #22; no conflicts between
  them. Every item was fixed with a test that failed first (rulings 67 to 73), then merged in
  order: #21 (HORN-27, `cf69c79`), #22 (HORN-28, `58494d9`). Both Jira issues are Done.
- **New Jira issues:** HORN-46 (chore, Done), HORN-47 (driver has no thermal rating, To Do, Phase 1 epic).
- **Next after the verdict:** Task 15 / HORN-29 is implemented and in review as #23.

## Task 15 (HORN-29), 2026-11-30

- Branch `feat/HORN-29-highpass-excursion-gate`, cut from `ec5833e`, rebased on `58494d9`.
- PR #23, **merged as `af9f2f8` (squash)**; Jira HORN-48, Done (see ruling 83 for the issue key).
- The gate runs at `simulation.amp_max_vrms` (24.0 V rms, JP150 documentation), reports the
  power into `driver.nominal_impedance` (4 ohm, 144 W, `Re` fallback), decides over the passband
  with the DSP high-pass and warns over the full range without it.
  `hornflow/physics/highpass.py` adds `highpass_response` and `recommend_highpass`; gates,
  analysis and recommendation are persisted in `state.validation`, and the report carries
  section 18.1 (rulings 74 to 79).
- Verification: `tools/check.sh` -> theory 152/152, pytest 373 passed, 6 skipped, `check: green`
  (re-run after the rebase; see the row in the Status table).
- **Verdict (fresh reviewer):** approve after two fixes, I1 and I2; the independent recompute
  matched the pipeline (passband 5.0008 mm at 60.4 Hz, full range 6.579 mm at 32.7 Hz). Fix commit
  `a2b0aa7` on the branch, every item red first, four minors done too (rulings 80 to 82).
  `tools/check.sh` after the fixes: theory 152/152, pytest 400 passed, 6 skipped, `check: green`.

## Next: Task 16 (phase close), 2026-11-30

Every Phase 0 task is merged. **In parallel, the Phase 1 plan landed docs-only: PR #24, merged as
`7857665`, Jira HORN-49 Done; its twelve tasks are HORN-50 to HORN-61 under HORN-5, and no Phase 1
code starts before the Phase 0 acceptance verdict (state in `.superpowers/sdd/phase1/ledger.md`).**

The next Cline task runs Task 16 of the plan in this order:

1. Step 1, `verification-before-completion`: `tools/check.sh`, then
   `.venv/bin/python3 run_pipeline.py params/horn_jbl_1200b.yaml --out /tmp/p0-runs`.
2. Hand the owner the whole-phase review prompt below, run it in a NEW Cline task, and handle the
   verdict with `receiving-code-review`.
3. Step 3: amend `docs/adr.md` (ADR-0003, ADR-0005) and `docs/migration-notes.md` (schema 1.2).
4. Step 4, `finishing-a-development-branch`: branch `docs/HORN-30-phase0-close` (Jira HORN-30,
   Task 16), PR from `.github/pull_request_template.md`, linking the audit.

### The whole-phase review prompt (paste into a NEW Cline task)

```
You are reviewing the whole of Phase 0 in AlleeCabral/horn-workflow (Tasks 1 to 15, one merged pull
request each) before Task 16 closes the phase. Use the requesting-code-review skill. Report blocking
issues with file:line, then one verdict: Phase 0 accepted, or not accepted.

Fetch first:
  git fetch origin
  git branch -f main origin/main

Phase 0 starts at f420496 (the audit, roadmap and plan commit that Task 1 branched from) and ends at
origin/main. Read the diff with
  git diff f420496...main --stat
  git diff f420496...main
and the files as they stand on main.

Reference material:
  Spec: docs/superpowers/specs/2026-11-26-hornflow-roadmap-design.md
  Plan: docs/superpowers/plans/2026-11-26-phase0-trustworthy-core.md (Tasks 1 to 16)
  Audit: docs/audit/2026-11-26-hornflow-audit.md
  Ledger: .superpowers/sdd/phase0/ledger.md. Rulings 1 to 83 are the deliberate deviations from the
  plan; read them before calling a deviation a defect. Task 15's Jira issue is HORN-48 (ruling 83).
  Merged PRs of the phase: #3, #4, #6 to #17, #18 to #23 (also #2 docs, #5 owner decisions).

1. Check off every audit finding with one line each: fixed (where) or deferred (reason).
     T1, T2
     S1 to S12
     B1 to B5
     P1 to P12
     U1, U2, U4
   HORN-44 (the logs.jsonl assertion that passes for the wrong reason) is an open deferral: say
   whether leaving it open is acceptable for Phase 0. The six skipped tests are the rendered-DOM
   checks that need Chrome: say whether that is acceptable.

2. Run the suite on main and report the two lines:
     .venv/bin/python3 tests/test_theory.py
     .venv/bin/python3 -m pytest tests -q
   Then run the pipeline as CI does:
     .venv/bin/python3 run_pipeline.py params/horn_jbl_1200b.yaml --out /tmp/p0-runs

3. Answer these questions:
   a. Does any later task make a property an earlier task established untrue: the locked writer,
      run_id on every mutating call, per-stage saves, strict import transitions, hard provenance,
      the request guard, the base_ambiguous rule, exports keyed by relative path?
   b. Is there still one implementation of each rule the conventions name: rms/peak and Xmax in
      hornflow/domain/excursion.py, state writes in hornflow/io/state_store.py, the high-pass in
      hornflow/physics/highpass.py, decisions in hornflow/domain/decisions.py? Does the browser
      still compute no completion, verdict or physics?
   c. Does a stored run still load: a 1.1 run migrates to schema 1.2, unknown top-level keys survive
      a load and a save, and a run written by an earlier task still validates in the view?
   d. Do the generated report and UI text obey the global constraints: no absolute paths outside the
      three ruled sites (ruling 43), no em dashes or en dashes, no completion or verdict computed
      in the browser?
   e. Is any number printed that the model did not store, or any verdict derived twice (excursion
      gate, decision outcome, architecture score, sensitivity cut-off)?
   f. Is the audit's own scope honest: does each finding's evidence in the report match what the
      code now does, and is every deferral named on a Jira issue?
```



## Archive: the 13+14 batch prompt (answered 2026-11-30)

_Historical: the verdict came back on 2026-11-30 and the batch is merged (see above and rulings
66 to 73). The prompt below is kept as the record of what the reviewer was asked._

Nothing is merged from this batch. Run this in a NEW Cline task and paste the verdict back.

```
You are reviewing the 13+14 batch in AlleeCabral/horn-workflow: two open pull requests against
Phase 0. Use the requesting-code-review skill. Report blocking issues only, then one verdict per PR:
Approved or Changes requested.

Fetch first:
  git fetch origin pull/21/head:pr21 pull/22/head:pr22
  git fetch origin main
  git branch -f main origin/main

Reference material:
  Plan: docs/superpowers/plans/2026-11-26-phase0-trustworthy-core.md (Tasks 13 and 14)
  Audit: docs/audit/2026-11-26-hornflow-audit.md (U1, U2 for Task 13; S8, S9, S10, S12, U4 for Task 14)
  Ledger: .superpowers/sdd/phase0/ledger.md (rulings 55 to 65 are the deviations of this batch)

Item A - PR #21, HORN-27, Task 13, branch fix/HORN-27-app-base-and-first-run (open, cut from 40eda23)
  git diff 40eda23...pr21
  Check:
  - BriefStore(project_root, base_definition=None) refuses to guess: one definition is used, more
    than one with no --base is base_definition=None, and freeze() raises ApiError base_ambiguous
    (409) naming every choice; a project with no definition still raises FileNotFoundError.
  - AppActions sets the base to run_input_path(run_dir, state) at startup (unless --base was given),
    on select_run, and on every adoption after a run starts or dies; a 1.1 run with no snapshot
    leaves the base alone instead of pointing it at a path that may be gone.
  - With no run, "/", "/index.html", "/viewer/viewer.html", "/viewer/ui/*" and "/viewer/vendor/*"
    come from the package through the SAME embedding function viz/export.py uses (render_shell),
    with first_run_view() in window.HORNFLOW_VIEW; anything else is a structured 404; no path
    escapes the package folder.
  - BriefStore.generated_path() names the definition the last freeze wrote.
  - The README still reads correctly with --base optional.

Item B - PR #22, HORN-28, Task 14 (model side), branch fix/HORN-28-decision-model (open, from ec5833e)
  git diff ec5833e...pr22
  Check:
  - decisions.py owns DECISION_KINDS, allowed_decisions, is_decided/last_decision and the label/tone;
    a decision entry is event "decision" with kind, and decision_superseded can never read as a
    decision.
  - view.outcome carries label, tone and allowed_decisions; nothing in the Python model derives a
    verdict twice; _mode reports decided even while the BEM state is open (that is what accepting
    unvalidated means) and closed_rejected only for BEM_REJECTED.
  - final_decision is complete only with a decision in force; the existing test that said otherwise
    was changed deliberately (ledger ruling).
  - Every decision is checked against allowed_decisions inside the locked update (409
    decision_not_allowed, already_validated kept, already_decided for a second decision).
  - A later accepted import that moves the BEM state appends decision_superseded, marks the decision
    it replaces in BOTH decision_log and validation.decisions, and the run stops reading decided.
  - decision, import_vips and import_into_run re-emit the viewer and rewrite section 19 of
    report.md from state.json only; the rest of the report is untouched; a run with no scene or no
    report does not fail because of the refresh.
  - app.js was NOT touched, and the PR says so; the UI item is open on HORN-28, not silently done.

Then answer three questions:
  1. Run tools/check.sh on each branch and report the two lines per branch (6 skips without Chrome).
  2. Can #21 and #22 merge in either order? Both touch hornflow/app/actions.py; name the conflicts
     and which side to keep for each.
  3. Does anything in #22 make a property Tasks 1 to 12 established untrue (the locked writer,
     run_id requirements, strict import transitions, per-stage saves, the base_ambiguous rule of
     #21, exports keyed by relative path)?
```


## Open items

_Historical; the current state is "Batch 11 to 14" below._

- **Next review: the 9+10 batch** (PR #16 HORN-23, PR #17 HORN-24). No merge before its verdict. The
  prompt is in "Next review" below and was handed to the owner on 2026-11-27.
- **In flight:** #16 (HORN-23, `fix/HORN-23-honest-scoring`) and #17 (HORN-24,
  `fix/HORN-24-sensitivity`), both cut from `220918c`, both Jira In Review, both green locally.
- **Merged since the last report:** #13 (f750ac1, after the 409 fix), #14 (51d0e82, rebased on #13 and
  after items 2 and 3), #15 (220918c, HORN-45 item 4). `main` is `220918c`.
- **Next after 9+10:** Task 11 / HORN-25 (audit P4, P5, P6, P7, S11).
- **Nothing is deferred.** The three AKABAK import items from the batch review (header read as local
  time, the accepted report written under the lock and archived per attempt, the CLI tolerance
  error) are already in `main`, so **no Phase 3 "AKABAK import polish" issue was created**. The only
  open follow-up is HORN-44 (test hardening) and the Task 14 UI item on HORN-28.

## Next review: the 9+10 batch (Tasks 9 and 10)

Two open PRs, #16 (Task 9) and #17 (Task 10), both cut from `220918c`. Run this in a NEW Cline task
and paste the verdict back. No merge before it. Deliberate deviations are rulings 51 to 53.

```
You are reviewing the 9+10 batch in AlleeCabral/horn-workflow: two open pull requests against
Phase 0. Use the requesting-code-review skill. Report blocking issues only, then one verdict per PR:
Approved or Changes requested.

Fetch first:
  git fetch origin pull/16/head:pr16 pull/17/head:pr17
  git fetch origin main
  git branch -f main origin/main

Reference material:
  Plan: docs/superpowers/plans/2026-11-26-phase0-trustworthy-core.md (Tasks 9 and 10)
  Audit: docs/audit/2026-11-26-hornflow-audit.md (P1 for Task 9; P3 and P11 for Task 10)
  Deliberate deviations are ledgered in .superpowers/sdd/phase0/ledger.md as rulings 51 to 53.

Item A - PR #16, HORN-23, Task 9, branch fix/HORN-23-honest-scoring (open, cut from 220918c)
  git diff 220918c...pr16
  Compare with Task 9 and finding P1, decision D4. Check:
  - PREFERENCE_BONUS is 1.0 score point (not 5), score() adds raw_score, and decisive_winner
    returns None when the top two feasible raw scores are within TIE_TOLERANCE_POINTS (0.5);
  - the critic rejects a winner that is not the decisive one, including a tie, with severity
    reject, and its detail names both candidates;
  - the report says "No acoustic winner" on a tie and never claims the folded horn won;
  - next_action still offers the owner's decision on a tie, and the finding stays visible;
  - ADR-0005 states the real scale and the tie rule;
  - no candidate's raw score changed beyond the bonus, and no stored number was reinterpreted.

Item B - PR #17, HORN-24, Task 10, branch fix/HORN-24-sensitivity (open, cut from 220918c)
  git diff 220918c...pr17
  Compare with Task 10 and findings P3 and P11. Check:
  - minus3db_cutoff uses the band mean, scans downward from the lowest in-band point, interpolates
    in log f, and returns None when the response never drops; no caller computes its own cutoff;
  - the five levers are relative factors of this project's own values, each case records
    geometry_changed and no_effect, and an 'auto' value is reported rather than silently skipped;
  - apply_overrides merges driver.* into a file reference instead of replacing it, and nothing is
    written back to the driver file;
  - the sweep effect summary survives a mixed auto/number axis;
  - the report's sensitivity table does not leak the new bookkeeping keys;
  - the legacy baseline is untouched.

Then answer three questions:
  1. Do the two PRs together still give a coherent report and view (report.md and app_view.json)?
     Run the suite on each branch (python3 tests/test_theory.py and python3 -m pytest tests -q;
     6 skips without Chrome are expected) and report the two lines per branch.
  2. Does Task 9's severity change hide any other critic finding from next_action?
  3. Can #16 and #17 merge in either order (check the files they touch), and does anything in
     Task 10 invalidate a stored run or the legacy baseline?
```

## Archive: the 7+8 batch prompt (delivered and answered 2026-11-27)

The verdict asked for changes on #13 and #14 and for item 4; all three are done (rulings 45 to 50).
The prompt is kept because the PR bodies and Jira comments point at it.

### Archive: the 7+8 batch prompt (Tasks 7 and 8 plus the #11/#12 fix commits)

The owner ruled that the #11/#12 fix commits get no separate re-review: they ride in this batch.
This is the ONE prompt to run in a NEW Cline task; paste the verdict back. Tasks 7 (#13) and 8 (#14)
must not be merged before it.

```
You are reviewing the 7+8 batch in AlleeCabral/horn-workflow: two open pull requests plus the two
fix commits from the 5+6 batch that never got a verdict of their own. Use the requesting-code-review
skill. Report blocking issues only, then one verdict per item: Approved or Changes requested.

Fetch first:
  git fetch origin pull/13/head:pr13 pull/14/head:pr14 pull/12/head:pr12 pull/11/head:pr11
  git fetch origin main
  git branch -f main origin/main

Reference material:
  Phase 0 plan: docs/superpowers/plans/2026-11-26-phase0-trustworthy-core.md (Tasks 7 and 8)
  Audit: docs/audit/2026-11-26-hornflow-audit.md (S5 and S6 for Task 7, S7 for Task 8)
  Deliberate deviations from the plan are ledgered in .superpowers/sdd/phase0/ledger.md as rulings
  34 to 44. Read them before calling a deviation a defect.

Item A - PR #13, HORN-21, Task 7, branch fix/HORN-21-run-status (open, cut from 6a2c665)
  git diff 6a2c665...pr13
  Compare with Task 7 and findings S5 and S6. Check:
  - state.json is saved before the first stage and after every stage, always through
    hornflow.io.state_store, and no write in the diff bypasses it;
  - run.status is one of running / completed / failed / interrupted, a value outside that set is
    refused, and a finished run that had a failed stage still says completed (ruling 35);
  - a stage exception is recorded on that stage as category EXCEPTION with repr(exc), the run status
    becomes failed, and the exception is still raised; Ctrl+C records interrupted and re-raises;
  - StageFailure is data: the keyword is recoverable (not recoverability), the stage is failed,
    downstream stages are blocked, and nothing invents a state;
  - /api/runs says how each run ended and cannot break on one unreadable state;
  - /api/progress describes the run in flight rather than the previously selected one, counts a
    deliberately skipped stage as done, and still describes the selected run when idle;
  - the concurrency and thread-safety properties Task 2 and Task 4 established still hold.

Item B - PR #14, HORN-22, Task 8, branch fix/HORN-22-reproducible-runs (open, cut from 6a2c665)
  git diff 6a2c665...pr14
  Compare with Task 8 and finding S7. Check:
  - runs/<id>/inputs/definition.yaml and the driver are byte for byte copies, and run.inputs records
    only relative paths plus both sha256 values, the limits and code_version;
  - run_input_path returns the snapshot and every reader (BEM import, sensitivity, the manifest
    input path) goes through it; a 1.1 run falls back to input_path and logs "not reproducible";
  - schema 1.2, the 1.1 to 1.2 migration, and unknown top-level keys surviving a load and a save;
  - the BEM manifest on disk has no absolute path, read_manifest(base) turns them back into absolute
    paths, and the provenance and staleness checks still work;
  - a driver next to a definition wins over an absolute reference, and that rule cannot make an
    ordinary params/ definition load a different driver by accident;
  - frozen briefs write one file per revision and nothing still writes <slug>.yaml;
  - the deduplicated import_into_run behaves exactly like the code it replaces.

Item C - the #11/#12 fix commits (folded in by owner ruling, no separate re-review)

Fix 1 - PR #12, HORN-20, the review response (commit pr12, parent pr12~1)
  git diff pr12~1 pr12
  The batch review found five things; verify each is really gone:
  - parse_folder and folder_mtimes key by path relative to the export folder, the checks use
    those keys, and a file the importer cannot parse now fails the import (every_file_parsed).
    Confirm a foreign copy at export/0old/<same basename> can no longer hide behind the genuine
    file, and that no check still looks anything up by base name.
  - vips_header_time interprets the header in the importing machine's local zone and converts to
    UTC. Check the code says so, and that the test really changes the zone (TZ + time.tzset).
  - pin_graph_group is called inside update_state, writes to the manifest path actually read, and
    only for BEM_VALIDATED or BEM_ACCEPTED_WITH_TOLERANCE. Confirm a REJECTED first import does
    not pin and that importing into a copy cannot write the session run's manifest.
  - BEM_ACCEPTED_WITH_TOLERANCE is in view.BEM_STATES and view.BEM_DECIDED, bem_status is
    accepted_with_tolerance, and app.js no longer decides the banner from `ok`.
  - an out-of-range --bem-tolerance-db prints one error line and exits 2.

Fix 2 - PR #11, HORN-19, the review response and the rebase onto #12
  git diff 82f4f50 pr11
  This is the whole of #11 as it landed on top of #12, including the conflict resolution; the
  batch review already covered the attempt/transition logic, so judge the deltas:
  - import_into_run takes tolerance_db: float | None = None and calls resolve_tolerance after
    read_manifest; the tests import ApiError, copy_exports, load_state_file and update_state from
    conftest and there is no second run_copy in the module.
  - no test asserts BEM_VALIDATED at 12 dB: the two that did now assert the stored first state.
  - a failed attempt names no state anywhere: attempt_passed and stored_state are returned, the
    CLI prints "attempt: failed" and the stored state, the report header prints
    "This attempt: failed", actions.import_vips carries both keys and app.js reads them.
  - the report is written inside the locked update, a failed attempt cannot replace the accepted
    report, and every accepted report is archived under deliverables/bem/attempts/ so an older
    attempt link stays valid.
  - the pin and the tolerance resolution survived the rebase and are not duplicated.

Then answer three questions:
  1. Is main at 6a2c665 coherent as a whole with these two branches on top? Run the suite on each
     branch (python3 tests/test_theory.py and python3 -m pytest tests -q; 6 skips without Chrome are
     expected) and report the two lines per branch.
  2. Which of #13 and #14 should merge first, and does the second need a rebase? Both are cut from
     6a2c665 and both touch hornflow/domain/state.py, hornflow/workflow/orchestrator.py,
     hornflow/app/actions.py and tests/test_app_api.py, so a rebase is expected: say which side you
     would keep for each conflict.
  3. Does anything in #13 or #14 make a property Task 1 to Task 6 established untrue (per-stage
     saves versus the locked writer, run_id requirements, the guard order, strict import
     transitions, hard provenance)?
```

## Rulings still in force

Numbering is historical so older notes and PR bodies still resolve. Superseded rulings 2, 3, 4, 8
and 11 are in the Archive, verbatim.

1. **One branch and PR per task, no worktree.** The plan's Global Constraints ask for one
   `fix/phase0-trustworthy-core` branch in a worktree. `.clinerules/10-hornflow-workflow.md`
   asks for one Jira issue, branch and PR per task. The repository rule wins.
   (Superseded rulings 2, 3, 4, 8 and 11 are kept verbatim in the Archive.)
5. **The plan's Task 2 tests were strengthened**: the concurrency test asserts the exact
   directory content (the plan's `x.json.tmp*` glob can never match a `mkstemp` name), and the
   state test copies the fixture run before mutating it, because a session fixture must not be
   edited by a function test.
6. **Push goes over SSH.** The `gh` OAuth token has no `workflow` scope, so GitHub rejects any
   push that touches `.github/workflows/`. `origin` now uses
   `git@github.com:AlleeCabral/horn-workflow.git`; `gh` still authenticates the API for PRs.
7. **Jira is the team-managed project `HORN`** at `https://hornflow.atlassian.net`. The key was
   renamed from `KAN` so branch names, commits and PR titles can carry `HORN-<n>`. Cost if wrong:
   none, the key is already in every commit message; moving it again would break that history.
9. **Task 3's rules.** `run_id` is a required keyword on every mutating entry point: a programmatic
   caller that omits it gets a `TypeError` at call time, while the HTTP layer answers
   `400 run_id_required`, and the `None` case is tested separately because "None means the current
   run" is exactly what S1 forbids. `view()` grew a second shape (`state_error`) rather than a
   `None` state that the view would render as a first run; the viewer prints the message in the
   strip and the panes stay empty until Task 14. `tolerance_db` keeps its `6.0` default until
   Task 6 owns the "manifest, then default" rule. Cost if wrong: a caller that omits `run_id` gets
   a `TypeError` instead of a silent write to the current run, which is the point.
10. **CI only runs for pull requests whose base is `main`** (`.github/workflows/checks.yml`).
    Stacked PRs #4 and #6 showed no checks; local runs were the evidence, and #6's run on
    `main` was the first CI to see it. From Task 4 on every PR targets `main` directly, so
    this stops mattering. Changing the trigger is still a separate chore issue.
12. **The guard's rules are narrower than "any loopback" and wider than "the bound host".**
    Task 4 accepts `127.0.0.1`, `localhost`, `::1` and the exact address passed to
    `create_server`/`--host`, always on the bound port (a browser omits `:80`, so a bare
    `Host` is accepted only when bound to port 80). A wildcard bind (`0.0.0.0`, `::`) is
    deliberately not among the trusted names: it prints a warning and serves loopback
    clients only, because no `Host` header can prove it belongs to a wildcard bind.
13. **Guard order is host, origin, `Content-Length`, media type.** Host and origin answer
    "who is asking", so they come before anything that inspects the body; of the two body
    fields, the length is checked first, because a body whose length cannot be parsed is
    unreadable whatever its media type. Consequence, recorded because it is visible: a
    `text/plain` POST with a foreign `Origin` answers `403 bad_origin`, not `415`.
14. **Task 4's tests extend the existing `server` fixture** in `tests/test_app_api.py` instead of
    adding a second way to start a server, which is the drift the conftest docstring argues
    against. `_raw()` uses `http.client` because urllib sets `Host` and `Content-Length` itself,
    and those are exactly the headers under test. Cost if wrong: two parallel server setups.
15. **`/api/health` stopped returning the project root** (audit S3). Nothing consumed it:
    the viewer never calls `/api/health`, and the only test that did now asserts the exact
    payload `{"ok": true}`. The README table was updated in the same commit.
16. **The review and merge policy changed by the owner on 2026-11-27.** One batched review per
    two tasks (5+6, 7+8, ...), and **no task PR is merged before its batch verdict**. The earlier
    single pass over #3, #4, #6 and #8 did happen and produced two follow-ups: #9 (HORN-43, the
    `state_error` view shape) and #10 (HORN-18 again, malformed `Origin` and the default port).
    The owner told this session to merge both without a separate re-review and to carry their
    diffs into the next batch, which is why #9 and #10 are Done with a green CI but no verdict of
    their own. Cost if wrong: two unreviewed app changes sit in `main`.
17. **Task 5's plan tests were pointed at a copy of `pipeline_run`, not at the session fixture.**
    Ruling 5 set the rule and `import_into_run` writes. A new `run_copy` fixture in
    `tests/test_bem_manual.py` copies the session run per test. Cost if wrong: none, it is
    strictly safer than the plan's `(pipeline_run, tmp_path)` signature.
18. **A failed attempt cannot move a decided verdict, so the stored state and the returned state
    are two different things.** `validation.bem_manual.state` is the last *accepted* state and a
    failure never touches it; the `state` returned by `import_into_run` is *this attempt's*
    answer, which is `MANUAL_SOLVE_PENDING` only where that step is still legal. This is what
    keeps `test_bem_import_rejects_a_bad_export_without_validating` (empty folder, `GUI_REQUIRED`
    to `MANUAL_SOLVE_PENDING`) green while a junk re-import of a validated run cannot erase
    `BEM_VALIDATED`. Each attempt also records `state_after`, the state the run actually holds.
    Cost if wrong: a caller that reads the returned `state` as "what state.json now says" is
    wrong for a failed attempt; the docstring says so and Task 14 owns the UI wording.
19. **The unknown-state refusal happens before any work.** `_path_to(current, current)` runs before
    the params load, before the export folder is read, and before `import_and_validate` writes
    `compare.md` / `curves_stage2.csv`. Cost if wrong: none; it is the strictest ordering.
20. **Finding recorded, not fixed (out of Task 5's scope):**
    `test_bem_import_resumes_and_validates_the_run` asserts `"bem_import" in logs.jsonl`, but
    nothing writes that string into `logs.jsonl` (`state.log` writes `decision_log` inside
    `state.json`). The assertion passes only because pytest's `tmp_path` basename,
    `test_bem_import_resumes_and_0`, appears in the absolute artifact paths recorded in that log.
    Proven by calling the test body directly with a `mkdtemp` path: it fails at that exact
    assertion. A test that passes for the wrong reason is audit material in its own right; it
    needs a dedicated test-hardening issue rather than a silent edit inside Task 5.
    Filed as **HORN-44** on 2026-11-27 (Task, under HORN-4, To Do), with the `mkdtemp` proof in
    the description.
21. **Task 6 is cut from fresh `main` as instructed, so it is stacked on Task 5 in meaning, not in
    git.** It adds `BEM_ACCEPTED_WITH_TOLERANCE` to `ManualSolveState`, `ALLOWED_TRANSITIONS` and
    `REIMPORT_FROM`. On this branch the old `_walk_to` walks to it; once #11 merges, `_path_to`
    does, and only then does a re-import from the new state get Task 5's strictness. Cost if
    wrong: for as long as #12 is unmerged alone, a re-import from the new state is coerced the
    old way, which is the behaviour #11 already fixes.
22. **Three existing tests changed behaviour instead of being muted.** `test_validate_soft_warns_
    without_a_manifest` became `test_validate_refuses_without_a_manifest`: B4 makes provenance
    hard, so the old tolerant assertion was describing the bug. `test_validate_rejects_a_stale_
    export` now also writes a stale header stamp, because the header outranks mtime and mtime
    alone no longer proves staleness. `test_view_model_survives_a_full_import_cycle` now builds a
    faithful export (header, `Graph_Caption`, `Graph_Group`); the old one never was faithful.
    `vips_text` grew `stamp`, `caption` and `group` for the same reason.
23. **`run_copy` lives in `tests/conftest.py` on this branch and inside `tests/test_bem_manual.py`
    on #11.** Two files need it now, and conftest is where the other run fixtures live. At merge
    keep the conftest fixture and drop the module copy; pytest tolerates both in the meantime.
    Cost if wrong: a duplicated fixture definition, no behavioural difference.
24. **The Graph_Group is recorded when validation passes, not when the comparison accepts.** The
    files have proven which AKABAK project they came from whatever the dB difference; pinning it
    only on a validated verdict would let a rejecting first import leave the run unbound.
    `_record_graph_group` writes through `manual.write_manifest` (atomic). Cost if wrong: a run
    binds to the group of a set that was later rejected, which is still this run's own export.
25. **The independent review of #9, #10 and #11 approved #9 and #10 and asked for changes on #11.**
    Three findings, each fixed with a test written first (commit 52bd609, suite green after):
    a failed attempt was overwriting the accepted `bem_manual_report.md`; `_export_hashes` keyed
    by base name while the validator walks recursively, so a nested export fingerprinted as `{}`;
    and the CLI plus the report header called the attempt's answer "the manual-solve state". The
    fixes: a failed attempt writes its own report and the entry names it, the hashes walk the
    folder recursively, and the stored state is printed apart from the attempt result. Cost if
    wrong: one extra report file per failed attempt.
26. **A failed attempt's report path is stored relative to the run directory**
    (`deliverables/bem/attempts/<utc>-failed-<n>.md`), because `.clinerules` forbids absolute paths
    in generated files. The `<n>` is the attempt index, computed inside `update_state` so two
    failures cannot share a report file. Cost if wrong: a longer `attempts` entry.
27. **Two review items were deferred instead of fixed here.** The UI work (view.py ignores
    `attempts`, `app.js:446` labels every failure "over tolerance") is Task 14 and is recorded on
    HORN-28 in a second comment. The #9 follow-up assertion (`normal - set(v) == set()`) went into
    #12, because `tests/test_app_api.py` lives on that branch in this batch.
28. **The 5+6 batch review asked for changes on both PRs.** Fixed in the order the owner gave: #12
    first, merged (`82f4f50`), then #11 rebased onto that `main`, fixed, merged (`6a2c665`). Every
    finding got a test that failed first. #12's five: exports keyed by relative path plus a hard
    `every_file_parsed`; the header read in local time; the pin moved inside `update_state`, only on
    an acceptance, to this run's manifest; `BEM_ACCEPTED_WITH_TOLERANCE` as a first-class view state
    with its own `bem_status`; one CLI error line for a bad tolerance. Cost if wrong: an unparseable
    stray file in an export folder now blocks the import, which is the intended strictness.
29. **#11's rebase kept `main`'s `run_copy` (conftest) and `main`'s `pin_graph_group`,** unioned the
    conftest import, dropped the module fixture, and took the #12 side of the `bem_import.py`
    conflict while re-applying the attempt logic on top. The two tests that assumed `BEM_VALIDATED`
    at 12 dB now assert the stored first state, whatever it is (`BEM_ACCEPTED_WITH_TOLERANCE`).
30. **A failed import names no state anywhere.** `import_into_run` returns `attempt_passed` and
    `stored_state`; the CLI prints `attempt: failed` and the stored state; the report header prints
    `This attempt: failed`; `actions.import_vips` carries both keys and `app.js` reads them, never a
    bare `state`. Every accepted report is archived under `deliverables/bem/attempts/` as well, so an
    older attempt link stays valid. Cost if wrong: one report file per attempt.
31. **`test_validate_records_unparsed_files` became `test_validate_refuses_a_file_it_cannot_parse`.**
    The new hard check means a file the importer cannot read blocks the import; the old test
    asserted the tolerance that #12's review removed.
32. **The #11/#12 fix commits get no separate re-review** (owner ruling, 2026-11-27): they are folded
    into the 7+8 batch, whose prompt is above. Consequence: `main` carries them with a green CI and
    with the batch review as their only verdict, exactly as #9 and #10 did. Cost if wrong: a fix
    defect survives until the 7+8 verdict.
33. **Nothing was deferred, so no Phase 3 "AKABAK import polish" issue was created.** The three
    items the batch review listed as deferred (header read as local time, the accepted report under
    the lock and archived per attempt, the CLI tolerance error) were all implemented and merged in
    this session. The ledger's earlier "deferred" lines are resolved, not postponed; only HORN-44
    and the Task 14 UI item on HORN-28 remain open.
34. **Task 7: the plan's zero-valid-fold test could not reach the failure it names.**
    `max_fold_count: 0` leaves the straight fold valid, because it has no bends, so
    `FOLD_GEOMETRY_VALIDATION` passed and the `TypeError` on `recoverability` was never entered.
    The test now monkeypatches `fold.generators` to return no candidates, which is the same case one
    step earlier and does enter it. Cost if wrong: none, the tested path is the intended one.
35. **Task 7: `run.status == "completed"` means the pipeline ran to its end, not that every stage
    passed.** A typed `StageFailure` is data (ADR-0003) and leaves `run.status` alone; only an
    exception or Ctrl+C moves it to `failed` or `interrupted`. Task 8's 1.1 to 1.2 migration sets
    `completed` for old runs, so the two agree. Cost if wrong: a run with a failed stage reads
    "completed", and the stage record is where the failure lives.
36. **Task 7: `progress()` finds the run in flight as the newest run folder while the runner has not
    returned.** A runner reports its id only at the end (`start_run` sets it from the summary), so
    the plan's "use `self._run['run_id']`" alone could only describe the previous run. Run ids sort
    by UTC timestamp and the folder exists from `ArtifactStore.__init__`, so the newest folder is
    this run. Once idle, `progress()` describes the selected run again, so selecting an older run
    is not overridden by a finished one. Cost if wrong: for the milliseconds between the folder
    appearing and its first save, the bar still shows the previous run.
37. **Task 7: `/api/runs` grew a `status` key.** The plan lists `runs()` but names no shape; an
    interrupted or failed run is only useful if the list says which it was, and `None` is returned
    when a state cannot be read, so one broken run cannot break the list. Cost if wrong: one extra
    key in a response that nothing consumes yet.
38. **Task 8: the driver snapshot keeps its own file name.** The plan named `inputs/driver.yaml`, but
    the definition is copied byte for byte and names its driver `jbl_1200b.yaml`; copying the driver
    under that same name inside `inputs/` is what lets `config.load(inputs/definition.yaml)` resolve
    with no rewriting and no second copy. `state.run.inputs["driver"]` records the path actually
    written (`inputs/jbl_1200b.yaml` for the shipped example). Cost if wrong: the path is not the
    literal `inputs/driver.yaml`; the state says where the file is.
39. **Task 8: a driver next to a definition wins over an absolute reference.** Brief-frozen
    definitions carry an absolute driver path (`brief._driver_block` resolves it), so without this
    rule a snapshot would load the driver from outside the run and the run would still not be
    reproducible. The rule lives in `config._resolve_driver` and only applies to absolute
    references. Cost if wrong: a definition naming a driver absolutely while a same-named file sits
    beside it now loads the sibling.
40. **Task 8: the plan's import test could not fail as written.** It wrote a broken
    `params/horn_jbl_1200b.yaml` into a copied project, but the copied state still pointed at the
    repository file, so the old code would have passed. The test now points `run.input_path` at an
    unparseable file, so the import must read the snapshot to succeed. At 12 dB the verdict is
    `BEM_ACCEPTED_WITH_TOLERANCE` (ruling 29), so the assertion names that state. Cost if wrong:
    none, the test now proves what it says.
41. **Task 8: `optimize/sensitivity.py` is unchanged; the caller passes the snapshot.**
    `run_sensitivity` takes a path by design (it is also usable on its own), so the fix belongs
    where the run is known. Cost if wrong: a future caller can still pass the original path.
42. **Task 8 fixes two defects found in `main` while changing those exact lines.** `import_into_run`
    carried its whole prologue and its `import_and_validate` call twice with a dead `return result`
    (a #11-on-#12 rebase artifact), and
    `test_excursion_convention.py::test_state_migration_is_recorded_not_silent` assumed the
    excursion migration was the last entry in `state.migrations`. Neither changes behaviour; both
    are visible to the 7+8 batch as part of #14. Cost if wrong: unrelated fixes ride in this PR.
43. **Task 8 leaves three known absolute-path sites alone.** The BEM recipe
    (`akabak_recipe.md`), the viewer's "send it back" command and `state.run.input_path` still name
    absolute paths: the first two are instructions a human runs on this machine, and `input_path`
    is the 1.1 fallback `run_input_path` still needs. Cost if wrong: `.clinerules`' no-absolute-paths
    rule is still broken in those three places, now with no reader depending on them.
44. **The plan cites finding F15, which does not appear in the audit.** `grep` finds no F15 in
    `docs/audit/2026-11-26-hornflow-audit.md`; S7 covers the item ("Run not reproducible"). Jira
    HORN-22 carries the same wrong ID because it was created from the plan. Cost if wrong: none.
45. **#13 review, item 1: a run the pipeline is still writing is refused with 409 run_in_progress.**
    The per-stage saves replace the whole state, so a decision or import accepted mid-run vanished on
    the next save. `_require_run` refuses when `state.run.status == "running"` or the run is the one
    this process started, and nothing is written. Cost if wrong: a decision during a run must wait.
46. **#13 review, minor: a failed run is adopted.** `work()`'s except branch now points the app at
    the newest run on disk, so `/api/progress` shows the failed run's own stages instead of the
    previous run's next to `state: failed`. Cost if wrong: none for a real crash (the newest run is
    the one that died); a fake runner that writes nothing keeps the selection.
47. **#14 review, item 2: the driver is snapshotted where its reference points.** A `drivers/x.yaml`
    reference is copied to `inputs/drivers/x.yaml` (the reference resolves there unchanged), an
    absolute reference keeps the basename, a reference containing `..` and a driver named
    `definition.yaml` are refused with a clear error, and stage 1 now loads the snapshot it just
    wrote instead of the original file. Cost if wrong: a definition with a driver named
    `definition.yaml` cannot run until the driver is renamed.
48. **#14 review, item 3: the sibling-driver rule applies only to a snapshot load.** `config.load`
    grew `snapshot=False`; `run_params` (new, in `state_store`) sets it when the run has an input
    snapshot, and `run_sensitivity` forwards it. An ordinary definition with an absolute driver
    reference now uses that file even when a stale same-named file sits beside it. Cost if wrong:
    the caller that loads a snapshot must go through `run_params` or pass `snapshot=True`.
49. **Item 4: the literal fix would not have fixed it.** The review said "pass `held if accepted else
    None`"; in this module `accepted` means the export passed the structural checks, so a
    comparison-REJECTED attempt still has `accepted=True` and would still pin. `pin_graph_group` now
    receives `target` when `target` is in `PINNING_STATES`, otherwise None, which covers both a
    failed validation and a rejected comparison. Cost if wrong: none; the tested property is
    "only an acceptance pins".
50. **Item 4's test had to be deterministic.** The first version made the export stale through the
    manifest stamp and passed locally on 3.12 but failed on CI 3.10, where the same check saw the
    export as fresh. It now imports a folder holding only one LE curve: a hard check fails
    (no on-axis pressure), the files still share a Graph_Group, so the old code pins and the new one
    does not. Cost if wrong: the test no longer exercises the staleness branch (Task 6 covers it).
51. **Task 9: a tie does not block the owner's decision.** The critic rejects a preference-decided or
    tied winner (severity reject, D4), but `next_action` skips `preference_not_decisive` when it
    offers the next step: a deterministic pipeline cannot be re-run into a different tie, and the
    report already says "No acoustic winner". Cost if wrong: the app offers "Mark decided" on a run
    whose recommendation the critic rejected for a tie; the finding stays visible in the view.
52. **Task 9: one existing test changed behaviour instead of being muted.**
    `test_view_model_survives_a_full_import_cycle` asserted "Mark decided" and now also asserts the
    tie finding is present and `reject`, so the new rule is pinned rather than tolerated.
53. **Task 10: the plan's sweep test moved to the fault line.** `sweep.write_report` summarises rows
    through the solver result (`result.design`), so two hand-built rows cannot reach it; the test
    calls `sweep._effect`, which is where the mixed `auto`/number `sorted` raised. `markdown._case`
    also hides the new bookkeeping keys (`factor`, `geometry_changed`, `no_effect`) from the report
    table. Cost if wrong: the report's behaviour with mixed axes is covered one level deeper.
54. **Ways of working changed by the owner on 2026-11-27, after this batch.** Red/green runs only the
    tests touched (`-k ...`); the full suite runs once, right before the push, and never again after
    a test-only amend. CI is no longer waited on: push, open the PR, continue with the next task,
    and read CI at batch time. Each batch boundary starts a fresh Cline task, with this ledger and
    `HANDOFF.md` as the only carried state. Cost if wrong: a red CI would be found later, at the
    batch review, instead of immediately.

55. **Batch 11 review, item a: the free-space Q meets the baffled curve exactly at ka = 1.**
    `Q = 1 + (Qb(1) - 1)(ka)^2` for ka < 1, with Qb(1) the baffled Q at ka = 1, so the DI has no
    step there (max step 0.0014 dB over a 20k-point grid; the old `1 + (ka)^2` sat 0.73 dB low).
    Cost if wrong: the free-space DI is still a screening approximation, now continuous.
56. **Batch 11 review, item b: an unanswered limit is null with status UNKNOWN.** `(x or 0)` with
    FIXED printed `depth_mm 0.0 FIXED` and `Xmax_mm 0.0 FIXED`, and the limit-impact table said
    "0 mm, ACTIVE". The report's input-audit cell renders None as "unknown" (`markdown._cell`),
    which the reviewer did not ask for, because "None" in a table is worse. Cost if wrong: one
    helper in markdown.py.
57. **Batch 12 review, item c: a dataclass rule is a definition error.** `config.load` wraps the
    ValueError `build()` raises into ConfigError, so `f_high < f_low`, `profile: expo` and
    `Xmax_convention: sideways` print one line and exit 2 instead of a traceback.
58. **Batch 12 review, items d and the minors.** `driver.ExpoLe` was in no numeric set (now
    NON_NEGATIVE), any numeric value of a known key is checked for finiteness, INTEGER_KEYS rejects
    a fraction, and `error_lines` is one line `error: <first> (+N more)`. The error-count test
    changed behaviour instead of being muted.
59. **Task 13: an explicit `--base` wins at startup, a run selection wins over it.** The plan says
    the base follows "selection or adoption"; `AppActions.__init__` keeps an explicit `--base`
    (pinned by a test), while `select_run` and `_adopt_run` move the base to the run's snapshot.
60. **Task 13: the first-run page is the run's own shell with no scene.** `_static` falls back to
    `_packaged` when there is no run; the HTML comes from `viz.export.render_shell`, so one
    embedding function serves both. Cost if wrong: the Viewer tab is empty until a run exists.
61. **Task 14: model side only.** `app.js` is untouched; `label`, `tone` and `allowed_decisions` are
    emitted and the UI half stays open on HORN-28 next to the ruling 27 item.
    `test_ui_never_reads_a_verdict_field` is not in #22 and stays red until that half lands.
62. **Task 14: one existing test changed behaviour instead of being muted.**
    `test_evidence_beats_the_lock_on_a_real_run` asserted `final_decision` complete without a
    decision; S8 says otherwise, so it now asserts not-complete and `stages_complete == 3`.
63. **Task 14: `already_decided` is a 409.** A second decision is refused until a later BEM import
    supersedes the first; `decision_not_allowed` covers a kind the current state forbids.
64. **Task 14: the report is patched, not re-rendered.** Only section 19 is rebuilt from
    `state.json` (`markdown.replace_uncertainties`), because the rest needs the pipeline's
    in-memory context, which is not stored. Cost if wrong: any other stale section stays stale
    until the next pipeline run.
65. **CI is still not waited on** (ruling 54). #18, #19 and #20 were merged after their checks were
    read green at the batch boundary; #21 and #22 wait for the 13+14 verdict before any merge.
66. **Batch 13+14 verdict (fresh reviewer, 2026-11-30): #21 and #22 both changes requested.** No
    conflicts between them; merge order #21 then #22. Every item below was fixed with a test that
    failed first.
67. **#21, item 1: a corrupt `state.json` never stops the app.** `_base_follows_run` called
    `_state_of`, whose `_StateUnreadable` escaped from `AppActions(...)` and from `select_run`
    (a 500). It now catches it and leaves the base alone; the view reports `state_error` as S2
    says. Cost if wrong: a corrupt run shows the error strip instead of stopping the process.
68. **#21, item 2: a run with no snapshot is not followed.** A 1.1 run only records `input_path`,
    which can point anywhere (`/etc/hostname` in the probe), and `run_input_path` falls back to it.
    The base moves only when `state.run.inputs.definition` exists. Cost if wrong: an old run keeps
    the current base instead of pointing the brief at a foreign file.
69. **#21, minor: one charset, and only the shell is a URL.** `_send` no longer appends a second
    `; charset=utf-8`, the packaged `index.html` template is never served, and only `/`,
    `/index.html` and `/viewer/viewer.html` render the shell; `/viewer/`, `/viewer/index.html` and
    `/ui/*` are structured 404s. Cost if wrong: one route that used to answer now 404s.
70. **#22, item 3: one decision reader for both entry shapes.** `decisions.last_decision` accepts
    a state (`decision_log`) or a validation block (`decisions`), treats `event: "decision"` and
    the pre-Task-14 `event: accept_unvalidated` alike (normalising `kind` from the event), and is
    the reader `markdown._decision_in_force` now delegates to. Cost if wrong: a run decided under
    `main` reads as undecided and accepts a second decision.
71. **#22, item 4: the accept flag belongs to the decision in force.** `view.unvalidated_accepted`
    is derived from `last_decision(state)` with kind `accept_unvalidated`, not from the
    `validation.accepted_unvalidated` flag that nothing cleared. `outcome.allowed_decisions` is
    empty once a decision stands, so the model, not the page, says there is nothing left to decide.
72. **#22, item 5: the page stops deriving verdicts.** `app.js` renders `outcome.label` and
    `outcome.tone` in the W7 banner and chip, builds the decision buttons by iterating
    `outcome.allowed_decisions` (the `accept_unvalidated` one carries the reason select), and its
    stage chip/word map `closed_rejected` to rejected/closed instead of running. The accept button
    used to read `outcome.verdict`, a field that does not exist, so it never appeared.
    `test_ui_never_reads_verdict_field` pins all of it.
73. **#22, minor: a closed stage counts as done, and the refresh is split and in the app layer.**
    `stages_complete` counts `closed_rejected` and it is no longer the stage opened by default;
    `app.emit.refresh_run` refreshes the viewer and the report in separate `try` blocks, and
    `workflow/bem_import` no longer imports the app: `AppActions.import_vips` and the CLI refresh
    the run after the import.
74. **Task 15 (HORN-29): the gate runs at the amplifier voltage, not at a wattage.** The owner's
    2026-11-30 correction: the JP150 is voltage limited (PBTL doubles current, not voltage), so
    `simulation.amp_max_vrms` = 24.0 V rms sets the gate and the power is a reported label
    (`24^2 / 4 ohm = 144 W`). `amp_power_w` stays as an optional label; no minimum-load warning,
    because PBTL into 4 ohm is within spec. Cost if wrong: the safety gate runs at the wrong level.
75. **Task 15: `driver.nominal_impedance` (4.0 ohm, data sheet) reports the power, with `Re` as
    the fallback.** The plan's `sqrt(300 * 8)` and `peak_mm <= 1.0` cannot hold for this driver
    (4 ohm, Xmax 11.35 mm one-way peak); the tests assert the 24 V drive, the reported power and
    `peak_mm <= Xmax one-way peak`. Cost if wrong: the reported power is 3 dB out, never the
    verdict.
76. **Task 15: the warning path is exercised with an Xmax override of 4.0 mm.** At 24 V into 4 ohm
    the full range peaks at 6.58 mm, inside Xmax, so the shipped run has no warning; at the
    owner's suggested 5.0 mm the passband peak is 5.0008 mm, a knife edge that also fails the
    passband gate. Cost if wrong: the warning path loses its test.
77. **Task 15: `gate_band` defaulting to "passband" changed one existing test's scope.**
    `test_hard_gate_uses_peak_not_rms` now pins `amp_max_vrms = None` and `gate_band = "full"`, so
    it still tests only the rms-vs-peak convention. Cost if wrong: that regression could hide
    behind a band change.
78. **Task 15: no `gate_voltage` field exists in the plan's config.** Without `amp_max_vrms` the
    gate uses `simulation.voltage`, the level the curves are plotted at, and the report says so.
    `recommend_highpass(params, drive_vrms=None, orders=(2, 4))` takes a voltage, not a wattage,
    and finds the corner by scanning upward: peak travel as a function of the corner is not
    monotone, so bisection returned an unsafe corner in the first implementation.
79. **Task 15: the baseline manifest was recaptured deliberately.** `tools/capture_baseline.py`
    moved the input checksums and the environment metadata; every acoustic metric is identical.
80. **The Task 15 verdict (fresh reviewer, 2026-11-30) asked for two fixes and four minors, each
    with a test that failed first; all are on the #23 branch.** I1: an infeasible corner is not a
    recommendation. `markdown._excursion_lines` now splits the stored recommendation into
    `feasible` and `infeasible` entries; the infeasible ones print "for order 2 and order 4: no
    corner up to 500.0 Hz keeps travel inside Xmax at 24.0 V rms; lower amp_max_vrms" and never the
    "recommended DSP high-pass" line. Pinned by
    `test_an_infeasible_recommendation_is_not_printed_as_a_recommendation` (Xmax 0.01 mm, the
    reviewer's probe).
81. **Task 15 verdict I2: the full-range warning reports its own measurement.** It used to copy the
    passband measurement and only flip `band`, so `state.validation.gates` showed band_hz
    [60, 200] and peak 5.0008 mm at 60.4 Hz for a check made over 20-500 Hz. `_full_range_warning`
    now sets `band_hz` to `grid_hz`, `peak_mm`/`peak_hz` to the full-range values (6.579 mm at
    32.7 Hz on the shipped run) and `highpass` to None. Pinned by
    `test_the_full_range_warning_measures_the_full_range`. Cost if wrong: a consumer that summed
    the two gates counted the passband peak twice.
82. **Task 15 verdict, the four minors.** (a) The early return when the band lies outside the grid
    skipped the full-range check and the recommendation; the analysis now picks the worst run with
    `_worst_run(params, runs, mask=None)` (`_band_verdicts` delegates to it) and carries on, with
    `peak_mm`/`peak_hz` None and the SPL budget skipped. (b) The "no high-pass cut is needed"
    sentence names the evaluated range ("the whole simulated range 20-500 Hz already meets Xmax").
    (c) `simulation.highpass.order` is capped at 8 with one clean ConfigError
    ("order must be 1 to 8"), the ADAU1452 being a cascade of biquads. (d) with `gate_band: full`
    the report calls the level mean a "full-range mean", never a "passband mean". The spec's Task 15
    bullet records (a) and (c).
83. **Task 15's Jira key is HORN-48, not HORN-29.** The Status table mapped Task 15 to HORN-29,
    which is the 2026-11-27 decision-round issue "Owner decisions D1, D2, D4" (parent HORN-4); the
    earlier session moved it To Do -> In Review on 2026-11-30 for that reason. The board carries
    HORN-23 to HORN-28 for Tasks 9 to 14 and HORN-30 for Task 16, so Task 15 had no issue of its
    own. HORN-48 was created from the plan task, moved to Done and commented with PR #23 /
    `af9f2f8`; HORN-29 is Done as a decision issue (D1, D2 and D4 are HORN-31, HORN-32 and HORN-34)
    with a comment recording the confusion, and the branch was deleted. Cost if wrong: the branch
    name and the six commit subjects still say HORN-29, which now names a decision issue, so the
    Jira-to-GitHub links on HORN-29 show the Task 15 commits; HORN-48's description and comments
    carry the real trail.

## Archive

Everything below is history. It is kept because PR bodies and Jira comments point at it, not
because it still constrains the work.

### Session notes (Tasks 1 to 4)

Session handoff for the next Cline task: `HANDOFF.md` at the repository root (local-only,
git-ignored beside `.superpowers/`). It carries the state, the Task 5 starting point and the
paste-ready prompt; this ledger stays the durable evidence.

Decisions round: D1 to D8 were answered by the owner on 2026-11-27. Each decision
issue (HORN-31 to HORN-38) is Done with the answer quoted in a comment. The spec
now has "Decided by the owner (2026-11-27)" and no "Open decisions" section. Two
follow-ups were created by the answers: HORN-40 "Plywood folded horn build output
(cut list, DXF)" (Phase 4 epic, label `later`, D5) and HORN-41 "Brief: depth budget
limits the outside size, not the path length (audit U6)" (Phase 1 epic, D6).
Comments pointing at the landing spots were added to HORN-20 (Task 6, D1),
HORN-23 (Task 9, D4), HORN-28 (Task 14, D1 state) and HORN-29 (Task 15, D2 scope).

PR #5 is docs only and was cut from `main`, so it inherited the T1 baseline and merged
red at 466d6ef, before #3. `main` was green again one merge later (run 45995308577), so
the red never lasted past the next merge. Nothing in the repository is red now.

After Task 3 the owner answered the open questions and this ledger's verdict was applied:
HORN-42 (the `.gitignore` chore, PR #7) and Task 4 / HORN-18 (PR #8) are both cut from the
green `main` at 0f273ac with no stacking, so every PR now targets `main` and shows checks.
Task 4's guard closes audit S3: forged `Host`, cross-site `Origin`, non-JSON bodies and a
non-integer `Content-Length` are refused before any route runs, and `/api/health` no longer
names a path.

Board state at the end of Task 4: HORN-4 to HORN-11 (epics), HORN-15 to HORN-17 Done,
HORN-31 to HORN-39 Done, HORN-40 and HORN-41 To Do, HORN-42 In Progress (PR #7), HORN-18 In
Progress (PR #8), HORN-19 to HORN-30 To Do. All of that closed on 2026-11-27.

### Superseded rulings (verbatim)

2. **Task 2 was stacked on Task 1** because its tests use the `pipeline_run` fixture introduced
   by Task 1. PR #4 targeted `fix/HORN-15-test-fixtures` and was merged there (7f8bd8f), then
   reached `main` with PR #3 (989f1f0).
3. **`.venv/` was left out of `.gitignore` at first, and that is now closed.** The plan's
   commit lists five files for Task 1, so the ignore rules went into `.git/info/exclude`
   instead, which kept `git status` clean without a repository change. The owner has since
   ruled that they belong in the repository file: HORN-42 / PR #7 does exactly that, and
   the matching local excludes were deleted so the new patterns are the ones in force.
4. **`conftest.update_state` is a lazy wrapper** until `hornflow.io.state_store.update_state`
   exists (Task 2). A hard import in Task 1 would have broken collection.
8. **The planned review round did not happen before the merge.** The handoff asked for a
   `requesting-code-review` pass on #3 and #4 in a new Cline task; the owner merged #3, #4, #5
   and #6 within about fifteen minutes instead, so no review verdict exists for any of them.
   Nothing here is unreviewed by accident: the PR bodies carry the evidence and the explicit
   deviations. Treat a post-merge review of #3, #4 and #6 as outstanding work, and keep the
   review prompts below for it.
11. **PR #5 carries HORN-31 as its key** but closes all eight decision issues, which are already
    Done by the owner's instruction. No issue is reopened for it, so it has no separate Jira
    state to move; the eight comments are the record.

### Verification commands and results

Run from the repository root with `.venv/bin/python3` (Python 3.12.3):

- `python3 tests/test_theory.py` -> `147/147 checks passed`
- `python3 -m pytest tests -q` -> Task 1: `231 passed, 6 skipped in 35.58s`; Task 2: `235 passed, 6 skipped in 48.22s`; Task 3: `244 passed, 6 skipped in 48.71s`; docs PR #5: `192 passed, 6 skipped, 34 errors in 43.29s` (the `main` baseline); Task 4: `264 passed, 6 skipped in 91.48s`; Task 5: `269 passed, 6 skipped in 94.48s`

- `gh pr checks 3` -> `test (3.10) pass`, `test (3.11) pass`, `test (3.12) pass`

Red evidence captured before implementing:

- Task 1: `2 failed, 3 errors in 1.82s` (fixture missing, `check()` has no `strict`).
- Task 2: `failures: 116 ['FileNotFoundError']` over 400 concurrent `atomic_write` calls, and
  `ImportError: cannot import name 'update_state'`.
- Task 3: `7 failed, 46 passed` (unexpected `run_id` keyword, missing `update_state`,
  corrupt state not reported).
- Task 4: `8 failed, 3 passed` (foreign Host accepted, cross-origin POST accepted,
  `text/plain` accepted, non-integer `Content-Length` reached `int()`, `/api/health`
  returned the project root, no startup warning).
- Task 5: `2 failed` (a failed re-import set `bem_manual.metrics` to `None`, and an unknown stored
  state was silently coerced instead of raising `ValueError`). A third failure during the green
  phase was mine, not the plan's: the BFS route reconstruction appended the start state, so
  `manual.advance` was called with `GUI_REQUIRED -> GUI_REQUIRED`; the route is now rebuilt by
  walking `came_from` back from the target and dropping the start.

### Review prompts (for a new Cline task)

Range convention, as the owner fixed it: for a merged PR use `git diff <merge>^1 <merge>`;
for an open one use `git fetch origin && git branch -f main origin/main` and then
`git diff main...<branch>`. One verified exception, so nobody trips on it: for #3 the
merge form returns **396** insertions, not 258, because #4 was stacked on Task 1 before
#3 merged and the merge brought both tasks in at once. Task 1 alone is its own commit
range, `f420496..20398dd`.

The single pass the owner asked for (covers everything merged so far plus the open Task 4
PR) is in "One review prompt for #3, #4, #6 and the Task 4 PR" below. For a task started
from here on:

```
You are reviewing pull request #<n> in AlleeCabral/horn-workflow
(<branch>, Jira HORN-<n>). Fetch first, then read the diff with
`git diff main...<branch>` plus the changed files. Compare it with Phase 0 Task <k> in
docs/superpowers/plans/2026-11-26-phase0-trustworthy-core.md and with finding <x> in
docs/audit/2026-11-26-hornflow-audit.md. Use the requesting-code-review skill. Report blocking
issues only, then a verdict: Approved or Changes requested.
```

```
You are reviewing four pull requests in AlleeCabral/horn-workflow against Phase 0 in
docs/superpowers/plans/2026-11-26-phase0-trustworthy-core.md and the audit in
docs/audit/2026-11-26-hornflow-audit.md. Use the requesting-code-review skill. Report
blocking issues only, then one verdict per PR: Approved or Changes requested.

Read the diff, then the changed files as they stand at the tip named below.

PR #3 - Task 1, HORN-15, merged at 989f1f0
  git diff f420496 20398dd            5 files, 258 insertions, 23 deletions
  (NOT `git diff 989f1f0^1 989f1f0`: #4 was stacked on this branch, so that range is
  Task 1 plus Task 2, 396 insertions. `f420496` is the main this branch was cut from.)
  Compare with findings T1 and T2. Check that the session fixture builds its own run in
  a temp folder, that nothing reads a repository runs/ directory, that the 3.10/3.11/3.12
  matrix passes on a clean checkout, and that no assertion depends on machine output.

PR #4 - Task 2, HORN-16, merged at 7f8bd8f
  git diff 7f8bd8f^1 7f8bd8f          3 files, 138 insertions, 10 deletions
  Compare with finding S1. Check that the lock spans the whole read-modify-write, that
  temp names cannot collide between writers, that a second writer cannot interleave, and
  that an existing state file is never truncated in place.

PR #6 - Task 3, HORN-17, merged at 0f273ac
  git diff 0f273ac^1 0f273ac          4 files, 223 insertions, 53 deletions
  Compare with findings S1 and S2. Check that run_id is required on every mutating entry
  point, that the refusal happens before any folder is read or state written, that the
  viewer sends it, and that unreadable state is visible without hiding the shell.

PR #8 - Task 4, HORN-18, open on fix/HORN-18-request-guard (tip dc0f7ae)
  git diff main...fix/HORN-18-request-guard      4 files, 272 insertions, 4 deletions
  Compare with finding S3. Check that the guard runs before every route, static files
  included; that an allowed host or origin cannot be forged by a rebinding page (no
  substring matching, port compared, IPv6 literals handled); that the viewer's own POST
  still passes; and that a refusal writes no state, serves no file and leaks no path.
  Also say whether dropping "root" from /api/health breaks anything, and whether the
  README now reads true.
```

### Skip list (the six skipped tests, 2026-11-27)

All six come from one cause: `_chrome()` in `tests/test_workflow_ui.py` looks for
`google-chrome` or `chromium` on `PATH` and returns nothing on this machine, so
`_skip_without_browser()` calls `pytest.skip("no headless browser available")`. They are
the rendered-DOM checks; the paint-and-DOM model checks above them run everywhere.

1. `test_rendered_dom_has_nine_accordions_with_exactly_one_open` (line 362)
2. `test_rendered_dom_opens_the_stage_the_model_named` (line 388)
3. `test_rendered_dom_shows_human_labels_and_never_the_internal_key_as_text` (line 401)
4. `test_rendered_dom_shows_required_or_optional_not_unknown_chips` (line 419)
5. `test_rendered_dom_disables_freeze_brief_and_says_why` (line 431)
6. `test_rendered_dom_marks_locked_stages_with_a_reason` (line 440)

Installing `chromium` (or `google-chrome`) puts all six back; they are not failing work.

### Resolved questions

1. ~~`.venv/` in `.gitignore`~~ Answered by the owner's verdict and done: HORN-42,
   branch `chore/HORN-42-gitignore`, PR #7 (green). `.venv/`, `.cline/` and
   `*:Zone.Identifier` are now ignored by the repository file, and the duplicates were
   removed from `.git/info/exclude` so the patterns are actually exercised. `HANDOFF.md`
   and `.superpowers/` stay local-only.
2. ~~Merge order~~ Answered by the owner's merges on 2026-11-27: #5, #4, #3, then #6. `main`
   ended green; no action left, except that #5 merged while `main` was still red.
3. ~~The `atlassian` MCP server points at `boreal-light`~~ Repointed to
   `https://hornflow.atlassian.net` in `~/.cline/data/settings/cline_mcp_settings.json`
   (only `JIRA_URL` changed; the token is account-level and the same one). Verified by
   reading HORN-15 with that exact URL and token: `200`, summary "Test fixtures that run
   on a clean checkout (audit T1, T2)", status Done. The server picks the new URL up when
   Cline restarts it; no MCP tools are exposed inside this task, so HORN access here was
   REST. `atlassian-remote` (the OAuth server) still needs one interactive login: the
   owner has to click authenticate and pick the `hornflow` site at the consent screen —
   that cannot be done headlessly.
4. ~~One branch per task vs the plan's single branch~~ Confirmed by the owner: one branch
   and PR per task, no stacking beyond one level. Ledger ruling 2 already recorded it;
   Tasks 5 onward start from fresh `main`.
5. ~~When the post-merge review runs~~ Superseded by ruling 16: the owner now wants **one batched
   review every two tasks** (5+6, 7+8, ...) and **no task PR merged before its batch verdict**.
   The one pass over #3, #4, #6 and #8 already ran and produced #9 and #10, so the prompt above is
   kept only as the record of that pass. For the 5+6 batch, review `git diff <merge-base> HEAD`
   for both branches together, with Task 5 and Task 6 of the plan as the requirement.
6. Still open, small: `.github/workflows/checks.yml` triggers only when the PR base is
   `main`, so a stacked PR shows no checks. From Task 5 on every PR targets `main`, so it
   no longer bites; a separate chore issue can widen the trigger if stacking ever returns.

