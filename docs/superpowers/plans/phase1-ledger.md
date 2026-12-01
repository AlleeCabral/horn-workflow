# Phase 1 execution ledger (HornFlow)

Plan: `docs/superpowers/plans/2026-11-30-phase1-bench-diary-honesty.md` (merged as `7857665`, PR #24)
Epic: HORN-5 "Phase 1 Bench, diary, honesty labels"

**No Phase 1 code starts before the Phase 0 acceptance verdict.**

## Status

| Task | Issue | Batch | Branch | PR | Jira | Verified |
|---|---|---|---|---|---|---|
| Phase 1 plan (docs) | HORN-49 | - | `docs/HORN-49-phase1-plan` | #24 merged (7857665) | Done | theory 152/152, pytest 400 passed, 6 skipped; CI green on 3.10, 3.11, 3.12 |
| Task 1 Evidence ranking | HORN-50 | A | `feat/HORN-50-evidence-ranking` | #27 open | In Review | `tools/check.sh`: 152/152, 408 passed, 6 skipped, green; red first: ImportError |
| Task 2 Curves in the view model | HORN-51 | A | `feat/HORN-51-curves-view` | #28 open (base 50) | In Review | 152/152, 416 passed, 6 skipped, green; red first: ModuleNotFoundError, then 6 failed |
| Task 3 Design diary model and endpoints (stacks on 2) | HORN-52 | A | `feat/HORN-52-diary` | #29 open (base 51) | In Review | 152/152, 425 passed, 6 skipped, green; red first: ImportError, then 2 failed on the first run |
| Task 4 Live Stage 1 preview endpoint (stacks on 2) | HORN-53 | A | `feat/HORN-53-preview` | #30 open (base 51) | In Review | 152/152, 424 passed, 6 skipped, green; first full run failed the 300 ms budget, fixed by one solve per preview |
| Task 5 Charts module and Results tab v1 (+ HORN-64, HORN-67) | HORN-54 | B | `feat/HORN-54-charts-results` | #31 open (base 53) | In Review | 152/152, 438 passed, 9 skipped, green; model tests red first with production stashed; 3 Chrome DOM tests skip locally, run in CI |
| Task 6 Bench tab (stacks on 5) (+ HORN-65) | HORN-55 | B | `feat/HORN-55-bench` | #32 open (base 54) | In Review | 152/152, 443 passed, 13 skipped, green; four Chrome DOM tests skip locally |
| Task 7 Save a bench variant as a new run | HORN-56 | B | `feat/HORN-56-save-variant` | #33 open (base 55) | In Review | 152/152, 446 passed, 13 skipped, green; red first: AttributeError save_variant |
| Task 8 Diary tab (stacks on 5) | HORN-57 | B | `feat/HORN-57-diary-tab` | #34 open (base 55, with 52 merged in) | In Review | 152/152, 457 passed, 16 skipped, green; three Chrome DOM tests skip locally |
| Task 9 Report claims carry their evidence | HORN-58 | C | not started | | To Do | |
| Task 10 Depth budget limits the outside size (HORN-41, D6) | HORN-59 | C | not started | | To Do | |
| Task 11 Retire handoff.md; one start-here path | HORN-60 | C | not started | | To Do | |
| Task 12 Phase close | HORN-61 | C | not started | | To Do | |

## 2026-11-30: the plan landed

- The owner's `phase1-plan.zip` held exactly one file, `docs/superpowers/plans/2026-11-30-phase1-bench-diary-honesty.md`,
  byte-identical to the loose markdown supplied with it. Branch `docs/HORN-49-phase1-plan` cut from
  `af9f2f8`, single commit `867c58a`, squash-merged as `7857665`; nothing else in the tree changed.
- Local `tools/check.sh` on the branch: theory 152/152, pytest 400 passed, 6 skipped, `check: green`;
  CI green on 3.10, 3.11 and 3.12.
- Twelve task issues, HORN-50 to HORN-61, under HORN-5. Each carries the plan's Files and Interfaces
  section verbatim in a code block, the batch and branching rule, and a link to its plan section.
- HORN-59 (Task 10) is the implementation of the older finding HORN-41 (audit U6, D6); the two issues
  point at each other. HORN-47 (driver thermal rating) and HORN-41 stay open in this epic.
- Batches: A = 1 to 4 (3 and 4 stack on 2), B = 5 to 8 (6 and 8 stack on 5, 7 from main),
  C = 9 to 12 (12 last).

## Notes for the first Phase 1 task

- The plan's Global Constraints name `workflow.gates.excursion_analysis(params, runs)` and
  `physics.highpass.highpass_response(f, fc_hz, order)`; both names exist on main at `7857665`
  (Phase 0 Task 15), so nothing has to be renamed.
- The plan still quotes `147/147` theory checks in a few places. The repository has been at
  `152/152` since Phase 0 Task 11 (physics corrections); use 152.
- Working rules: `.clinerules/10-hornflow-workflow.md` (one Jira issue, branch and PR per task;
  batches of 3 to 4; no code merge before the batch verdict; at most 6 unmerged code PRs) and the
  speed rules of 2026-11-30.
- The Jira helper is `.superpowers/sdd/phase0/jira.py`; it now writes fenced blocks as Jira code
  blocks, so `create <summary> <md-file> HORN-5` keeps a plan section readable.

## 2026-11-30: batch A (Tasks 1 to 4)

Branches: 50 from `main` (7857665), 51 from 50 (consumes `labelled`/`short_label`), 52 and 53 from 51
(they consume `curves_from_run`). PRs #27, #28, #29, #30, all In Review, none merged before the batch
verdict. Local suite after each: 408, 416, 425, 424 passed with 6 skipped, `check: green` every time.

Rulings made while executing (each costs something if wrong):

1. **Curves are assembled from the stored run and the stored gate analysis, never a re-solve.** The
   view model is a projection; a second physics path in the view is how two numbers start to disagree.
   Cost if wrong: a run written before `validation.excursion` existed has no high-pass curve.
2. **The headline's fourth item is a labelled number, not a status string.** `3-D check (worst
   difference)` is `None` with a `3-D BEM` badge until an import was compared, and the BEM state rides
   in `detail`. Cost if wrong: a reader must open the section to see "GUI_REQUIRED" in words.
3. **An unknown evidence label is normalised to `ANALYTICAL_ESTIMATE`** in `labelled()` as well as in
   `weakest()`. Cost if wrong: a typo in a label reads as an estimate, which is the safe direction.
4. **The diary label uses the stored band, not `fc`.** No state field stores the flare cut-off, and a
   schema change for a label is out of scope. Cost if wrong: a run whose band does not name its fc
   reads as "u_fold fold, 60-200 Hz" rather than naming the cut-off.
5. **Run ids in query strings are percent-encoded by the client; an unknown id is 404 `no_such_run`.**
   `+0000` in a run id decoded as a space would otherwise read as an unreadable run.
6. **The preview solves once.** `recommend_highpass`, `excursion_analysis` and `WebsterSolver.solve`
   grew an optional `result=` argument so the 300 ms budget holds; every existing call site is
   unchanged. Cost if wrong: three signatures to keep in step.

## 2026-11-30: batch B, Task 5

HORN-54 landed with its two named follow-ups in the same PR: HORN-64 (the mode reads `run.status`; `failed`, `interrupted` and a 15-minute `stalled` run each get their own mode and next action) and HORN-67 (chip class from `CHIP_CLASS`, the import toast from `decisions.import_notice`, the W7 locked text from the view, and all 32 dash escapes removed from `app.js`).

Ruling: a run that says `running` with no stage write for 15 minutes reads as `stalled`. Every pipeline stage writes after it ends and none is near that long, so the rule cannot misfire in practice; if it did, the cost is a false "start a new run" hint on a very slow machine.

## 2026-11-30: batch B (Tasks 5 to 8)

Task 5 (#31 with HORN-64 and HORN-67), Task 6 (#32 with HORN-65), Task 7 (#33) and Task 8 (#34). Every branch carries `main` including HORN-62, so each PR merges without touching the tolerance line.

Rulings:

1. **A missing brace in the new scripts is now a test failure.** `node --check` caught it once; `test_the_new_scripts_parse` runs it wherever Node is on PATH and skips where it is not.
2. **The 300 ms preview budget is measured against the machine own solve** (max of 300 ms and 6x one raw solve). The fixed 300 ms flaked twice under the whole suite while the preview was already one solve; the relative form still fails if the preview starts solving twice.
3. **A variant is self-contained**: its driver is copied beside it as `<slug>-v<n>-driver.yaml`, so no definition reaches outside `.hornflow/generated` and none holds an absolute path.
4. **The diary refusal is the model sentence, verbatim**; the tab echoes it and never words a grid mismatch itself.

## 2026-11-30: batch B verdict - all four Changes requested, fixed on their branches

The four PRs were read by a fresh reviewer, and the DOM tests ran for the first time
(pr34: 13 of 16). Every fix went in test first where a test could see it, on the branch
that owns it; #32, #33 and #34 merged the reviewed #31/#32 work first, so the same
`window.HornflowView` fix is not written twice.

| PR | Commit | What the verdict asked for | check.sh |
|---|---|---|---|
| #31 HORN-54 | `1af6740` | em-dash assertion; `applyView` sets `window.HornflowView` (live-boot DOM test that clicks Results and reads the headline tiles); tab list from the panes plus the registry and `register()` uses its label; `tables.winner_note` from the model (a tie and "no feasible candidate" differ); tile chip class from the evidence label; charts draw `xLabel`/`yLabel`; a chip class for `stalled` | 152/152 theory, 490 passed |
| #32 HORN-55 | `54c9bd7` + `112e708` | `render(pane, view)` called with its pane (previews appear, both bench DOM tests pass); enum posts the typed option; a preview answer repaints status, readouts and chart in place so a drag survives; run change clears overrides, preview and controls; mouth area readout; scene URL from `view.viewer` and a superseded scene is not mounted; the static test asserts on the bench pane | 152/152, 502 passed |
| #33 HORN-56 | `de3186a` | driver copy not runnable; `{file: ...}` keeps its inline values and an absolute reference is copied; name reserved with `open("x")`; run lock before write, delete on refusal; 400 on a non-mapping override | 152/152, 510 passed |
| #34 HORN-57 | `7aef38e` + test pass | `/api/variant` removed (a route sweep asserts no 500); static diary timeline from `view.diary`; stale diff/overlay dropped and the previous error cleared; `n/a` not `null`; a stored note leaves the box empty; the static test asserts on the diary pane | 152/152, 514 passed |

Rulings (each costs something if wrong):

1. **`_rendered_pane` now matches `id="pane-X"` after a class attribute.** The old pattern
   required `<section id=...`, which the page never writes, so every pane assertion was
   reading the whole document. Cost if wrong: none; the assertions are stricter now.
2. **A DOM test that needs two out-of-order answers decides the order itself.** The older
   answer is released only once the newer one is on its way, so a loaded machine cannot
   decide the verdict. Cost if wrong: a race is lost that the sequence guard should win.
3. **Test scripts act after the page has parsed, not on a timer.** A 250 ms timer can fire
   while the parser is still working through the inline GLB, which is how a bench test saw
   an undefined `HornflowBench` under `pytest -n auto`. Scripts now inject before
   `</body>` and run at parse time; only the 150 ms debounce and the fake answer are timers.
4. **`view.diary` is built without recursing into `build_view`.** `diary.current_card()`
   passes `include_diary=False`, so the static card and the host's card are the same code.
   Cost if wrong: a card field is missing from the snapshot.
5. **Chrome on this machine is a user-space Chrome for Testing** (`~/.local/opt/chrome-linux64`,
   symlinked from `~/.local/bin`, no sudo). The shell PATH does not always carry
   `~/.local/bin` or nvm's Node, so the local check runs as
   `PATH="$HOME/.local/bin:$HOME/.nvm/versions/node/v24.22.1/bin:$PATH" tools/check.sh`.
   CI uses its own Chrome; `node --check` skips where Node is absent.

Not merged on purpose: the batch verdict asks for one re-review of the four fixed PRs first.
## 2026-11-30: batch B re-review and merges

The fresh reviewer verified every batch B fix by reverting it and seeing its test fail;
DOM tests ran 3x sequential and 3x parallel, all green. Verdict: #31, #32, #33 ready,
#34 one item.

Merges (squash, CI green on each head before merging):
- #31 HORN-54 -> `0173f24`.
- #32 HORN-55 -> `7185e6d`, after merging `0173f24` into its branch as `5b90d23`.
  The squash of #32 conflicted with main because the branch already carried #31's
  commits; the merge kept the branch side (which is the reviewed #31 content),
  and the PR diff against main was verified to hold only #33's own files.
  Local `tools/check.sh` before the push: 152/152, 503 passed, green.
- #33 HORN-56 -> after merging `7185e6d` into its branch as `85fe4e0`; diff against
  main was exactly Task 7's 7 files. Local check: 152/152 theory, 510 passed with one
  DOM flake (below); CI is the gate.

Ruling: **a DOM test that dumps once after a fixed virtual-time budget can lose the
race under 8 xdist workers.** Each failing run named a different bench test
(`bench_posts_the_typed_enum_value`, `bench_shows_the_mouth_area_readout`,
`bench_ignores_stale_preview_responses`); each passes alone, and CI runs pytest
serially. Cost if wrong: none to CI, but the local full check is unreliable until
the dump waits for a marker (HORN-76, batch C).

Follow-ups filed from the re-review, under HORN-5, not fixed now:
- HORN-72 `build_view` reads every run's state and rebuilds the diary card on each view.
- HORN-73 the `-driver` stem filter hides a user definition ending in `-driver`.
- HORN-74 the no-500 route sweep has a hard-coded route list.
- HORN-75 a diary pick that does not start a comparison leaves an older answer able to land.
- HORN-76 the DOM dump race above.




## 2026-11-30: batch C (Tasks 9 to 12), status at handoff

Open PRs, none merged (batch rule: one code review per batch, no merge before the verdict):

| Task | Issue | Branch | PR | Local check |
|---|---|---|---|---|
| 9 Report evidence (+ HORN-69, HORN-70) | HORN-58 | `feat/HORN-58-report-evidence` | #38 | 152/152, 529 passed |
| 10 Depth budget (U6, D6) | HORN-59 | `feat/HORN-59-depth-budget` | #41 | 152/152, 526 passed |
| 11 Start-here README; archive | HORN-60 | `docs/HORN-60-start-here` | #42 | 152/152, 523 passed |
| Follow-up: concurrent imports | HORN-63 | `fix/HORN-63-concurrent-imports` | #40 | 152/152, 524 passed |
| Follow-up: diary test order | HORN-78 | merged | #39 `a1a5f70` | 152/152, 523 passed |
| 12 Phase close | HORN-61 | none yet | none | waits for the verdict; the review prompt is the deliverable |

Not started: HORN-66 (absolute paths in report, recipe, app_view.json and state.json).
Scope confirmed on main: report banner and uncertainties (2 strings), recipe (6), app_view.json (6,
including the CLI command), state.json (7: the STL artifact and the BEM block). Needs one
relative-path rule at each writer plus a move test. Recorded on the issue; first task next batch.

Ruling: #37 (docs) was red on 3.10 for `test_diff_lists_only_changed_input_keys`, a real
test defect (two runs in the same second sorted by their random id suffix). Fixed as
HORN-78, merged (`a1a5f70`), then #37 was merged (`5debe59`).

Ruling: HORN-76 (DOM dump race) was closed as fixed by #34's fixture change
(`at_end=True`, `when=None`); the retry harness drafted for it was dropped after main
ran 3x parallel green (522 passed each).


## 2026-11-30: batch C verdict and batch D

Merged on the verdict: #38 (58+69+70) `115b41f`, #41 (59) `54be152`, #40 (63) `5c9e419`.
The #40 fix added `_COMPARE_LOCK` in `hornflow/bem.py` (matplotlib mathtext is
process-global); the new two-run test failed at once without it (ParseException,
pop from empty list). #38 gained `cli.overall_line` (preference pick on a tie) and a
view test that stores a winner the recomputation would not pick.

Docs: #43 mockups `ac8f900` (HORN-79); #42 rebased and merged `b4d1b89` (HORN-60), with
`history.md:7` pointing at the README start-here and the archived-handoff checkbox gone.

Open for the batch D review: #44 HORN-66 (relative paths, check 539) and #45 HORN-80
(visual refresh, check 541 with 47 DOM tests). Task 12: `tools/check.sh` on main
`b4d1b89` is 152/152 theory and 538 passed; ADR-0017 and the epic close wait for the
owner verdict.

Ruling: the HORN-80 screenshots come from one fresh JBL run and `tools/shoot_ui.sh`;
the 1440 and 375 shots of all five tabs are in `docs/ui/`, and the README top shows the
Bench and Diary ones. Cost if wrong: the screenshots date from this commit.

## 2026-11-30: batch D merged, the process change, and Task 12

Merged on the owner's instruction: #44 (HORN-66) `6eb6f55`, #45 (HORN-80) `668554a`,
and #46 (HORN-81) `783aff2`. HORN-61 (Task 12) is In Progress; its deliverable is the
whole-phase review prompt in `task12-review-prompt.md`.

Rulings:

1. **#46 came back changes requested, three items, all fixed on its branch.** The
   commit-msg hook refused the subjects git writes itself, and a merge was left half
   done: `Merge `, `Revert `, `fixup! ` and `squash! ` are exempt now, proven by a real
   `git merge` and a real `git revert` in the hook's test. The revert proof diffed
   against `origin/main` instead of the merge base, so a branch behind main reverted
   files only main had touched; every diff and `git show` now uses `git merge-base`.
   The run refuses a dirty tree and restores on SIGTERM, and `tools/check.sh` puts the
   WSL Chrome and Node back on PATH and fails the full run when no browser is found.
2. **A tool that the docs run as a command needs a shebang.** The three new tools had
   none, so `./tools/preflight.py` executed Python as shell text. Found by running the
   commands as written after the merge; HORN-82, PR #47.
3. **The kill the harness sends is SIGKILL.** A run over the 30 s command limit is
   killed outright, so the tree stayed reverted; `git checkout -- .` restored it,
   because the tool refuses to start on a dirty tree. Documented in the tool.
4. **#44 and #45 merged on the same instruction, after a preflight run on the merge
   result** (each branch merged with main in a throwaway worktree): both clean, 0
   violations, so the new rules do not make main red.

## 2026-11-30: the whole-phase verdict, and the batch that answers it

The Phase 1 whole-phase review came back **not accepted**, with three blocking items and
six should-fix ones. The batch that answers it, one issue and one PR per group:

| issue | PR | what it closes |
|---|---|---|
| HORN-83 | #49 | every chart upside down (blocking 1) |
| HORN-84 | #50 | the emitted import command; no absolute path in any run file (blocking 2, 3) |
| HORN-85 | #51 | a level names its drive and distance (should-fix 4) |
| HORN-86 | #52 | a missing value says so, no badge; GET / redirect (should-fix 5, 8) |
| HORN-87 | #48 | Bench and Diary layout to the mockups (should-fix 6) |
| HORN-88 | none | follow-up only, as asked (should-fix 9) |

Rulings:

1. **Item 7 (375 px) is dropped on the owner's decision D12: HornFlow is desktop only.**
   The narrow-header CSS was written and then reverted before the commit; no 375 px test,
   no 375 px screenshots. A separate D12 task follows this batch.
2. **The regex test earned its keep.** Scanning every file in the run, not four named
   ones, found `state.run.input_path` and the GUI-required log's artifacts, and it also
   killed the accident behind HORN-44 (a `bem_import` assertion that matched pytest's
   tmp_path inside an absolute log path). That assertion now reads the run's decision
   log, where the import writes the event.
3. **The bench previews once on load**, as mockup 01-bench draws a curve. That changes
   what a run change looks like: the overrides are still cleared and the old answer is
   dropped by run id as well as by sequence number, and the new run is previewed once.
   The DOM test now says that, instead of "No preview yet.".
4. **Chrome clamps a headless window to 500 px** (`window.innerWidth` is 500 at
   `--window-size=375`), which is why the 375 px measurement was unreliable in the first
   place. Recorded so nobody tries it again.
5. **The five PRs touch one test file in the same place.** The integrated branch
   (`tmp/D12-batch-check`) resolves the conflict by keeping both sides, runs green
   (584 passed) and is where the screenshots come from.

## 2026-12-01: the batch merged, and the phase is ready for its final verdict

Merged in the order the owner named: #49, #50, #51, #52, then #48. Each pull request merged
main first; `tests/test_workflow_ui.py` conflicted in the same region every time and the
resolution kept both sides, as recorded on 2026-11-30.

Rulings made while closing:

1. **The UI skill ships as `docs/skills/hornflow-ui/SKILL.md`.** The owner's text arrived at
the repository root; the installer copies every `docs/skills/*/` into `.cline/skills/` after
the third-party skills, so one command installs both (HORN-89, #53).
2. **The "Not run yet" tile already had its unit** after #52; HORN-90 pinned it with a test
   instead of changing the renderer, and carried the `project_rel` fix.
3. **The stale-preview test failed once in a full run.** The cause of the flake could not be
   reproduced (5 parallel file runs, 10 single runs under four CPU hogs), but the test no
   longer depends on a clock: the page drives the two answers and appends `#stale-done`, and
   an empty Chrome dump raises instead of reading as a missed preview (HORN-91, #59).
4. **`revert_proof` counted a skipped DOM test as a pass** when Chrome was not on `PATH`.
   The evidence was rerun with `~/.local/bin` on `PATH`; HORN-100 files the tool defect for
   Phase 2.
5. **D12 kept two 375 px images, not one.** ADR-0013 cites the regression and its fix as a
   pair, so `workflow-before-375px.png` and `workflow-after-375px.png` stay as evidence and
every other narrow screenshot is gone (HORN-101, #62).
6. **The five 1440 px screenshots are from the live app**, one fresh JBL design, all over
   http, not the static page (HORN-61, #63).

Open and named: HORN-61 waits for the owner's final verdict on step 3 (ADR-0017 and the
epic close); HORN-100 is Phase 2 tooling.
