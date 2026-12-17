# Task: local-machine checks for PR #247 (HORN-256) and the review fixes

PR: https://github.com/AlleeCabral/horn-workflow/pull/247 (draft, branch `fix/HORN-256-trust-comparison`, head `9160f0d`). Do not merge it.
Patch (review fixes, uncommitted, 11 files, +117/-21): `HORN-256-review-fixes.patch` in this folder.
Diagram of the pipeline and its unvalidated math: `pipeline.html` / `pipeline.png` in this folder.

## 0. Apply the patch
    git fetch origin pull/247/head:pr247 && git switch -c review/HORN-256-fixes pr247
    git apply --check HORN-256-review-fixes.patch && git apply HORN-256-review-fixes.patch
Commit with a subject starting `HORN-256`. (The sandbox denied committing, so nothing was committed or pushed.)

## 1. Resource limits
Run only the changed tests locally: `OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 pytest -n 2 tests/test_agent_guard.py tests/test_curves.py tests/test_measure_ui.py tests/test_three_d_stage.py tests/test_check3d.py tests/test_ui_docs.py`
Leave the full suite, revert proof and BEM to CI. `python tools/preflight.py` must report ok.

## 2. Checks that need a real machine
1. 8 tests fail in the sandbox, and also on the unmodified PR head: `test_bem_validate::test_the_uniform_pipe_peak_is_within_three_percent`, three in `test_oracles`, `test_solver_registry::test_registry_knows_bempp_and_how_to_install_it`, three `land` tests in `test_task_tool`. Likely no bempp / git worktree behaviour. Confirm they pass with bempp installed.
2. A BEM solve (bempp-cl): confirm the 3-D result's geometry fingerprint matches the displayed design. The PR's claim (32 points, 62 min, fingerprint `51d4f485…`) is unverified.
3. UI at 1280, 1440 and 1920 px, with keyboard only: Sound, Build, Diary, Bench, Viewer, Workflow. Import a REW file on Bench and re-shoot: the measured line must be dashed green and the label must say "MEASURED at <V>, rescaled to <V>".
4. Approve the `action_required` Actions runs (run on `6eec590`) in GitHub's UI; the API returned 403.
5. Full suite and revert proof on a capable machine (CI: test, proof, ui-shots, checks, bem-probe, jira).

## 3. Open findings (not fixed)
- 7 MEDIUM: manufacturing variants use the ranked fold, which can differ from the displayed design (`hornflow/app/views/common.py:42`, `build.js:~1065`). Warning is now prominent; disable the downloads when the fold differs.
- 9 LOW: Bench plots reference and variant at possibly different voltages; add a notice.
- 10 LOW: `_three_d` always returns "no 3-D result yet" (`hornflow/app/views/build.py:297`); remove empty rows.
- 12 MEDIUM (pre-existing): Build tab at 1280 px clips the right "Parts and checks" panel (`app.css`, `.build-layout`); fix and add a layout test.
- Missing tests: the missing-straight-candidate fallback in `orchestrator.py:~455`; the Build warning style (`app-note warn`, `role=alert`).
- Optional: an opt-in `HORN_LOW_RESOURCE=1` guard rule in `tools/events/agent_guard.py`.

## 4. Review findings (PR head 9160f0d)
| # | Sev | Where | Status |
|---|-----|-------|--------|
| 1 | HIGH | guard and hook safeguards removed (`agent_guard.py:18`, `.clinerules/hooks/PreToolUse:16`); `tools/task … && gh pr merge` bypass | fixed in patch |
| 2 | HIGH | UI skill lost colour table, no-badge rule, fail-without-the-change rule | fixed in patch |
| 3 | HIGH | measured overlay rescaled but labelled with chart conditions (`bench.js:439-451`) | fixed in patch |
| 4 | MED | `tone:'measured'` has no CSS token (`bench.js:451`) | fixed in patch |
| 5 | MED | geometry fingerprint hashed full-precision floats (`fold/base.py:83`) | fixed in patch |
| 6 | MED | missing straight candidate aborts the run (`orchestrator.py:457`) | fixed in patch |
| 7 | MED | variants use ranked fold | open (warning only) |
| 8 | LOW | `needs_3d` always true for a bent design | correct, left |
| 9, 10 | LOW | see section 3 | open |
| 11 | LOW | Sound wording | fixed in patch |
| 12 | MED | Build 1280 px clipping | open |

Not to be treated as a margin of error: agreement between the 1-D model and the 3-D solver. The 1-D/3-D offset stays undecided (ADR-0020); no 3-D result has been compared with a measurement.
