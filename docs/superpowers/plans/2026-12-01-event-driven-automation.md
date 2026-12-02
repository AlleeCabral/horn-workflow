# Event-Driven Automation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (Cline, one prompt).
> Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the process steps that react to an event (PR opened, PR merged, UI changed,
heavy solve requested, agent about to run a command) out of the agent's memory and into small
event-triggered functions, so the agent writes code and the platform does the bookkeeping.

**Architecture:** GitHub Actions workflows are the event functions (the "Lambda"): each one is
a thin YAML trigger that calls one tested Python script in `tools/events/`. Cline hooks are
the local event functions for the agent itself: they call one tested guard script. No new
runtime dependency, no cloud account: GitHub's free runners for public repositories.

**Tech Stack:** GitHub Actions (`ubuntu-latest`), Python 3.12 stdlib + PyYAML (already a
dependency), `gh` CLI, Jira Cloud REST API v3, Cline hooks.

**Spec:** this plan's Decisions section (owner conversation of 2026-12-01), building on
`.superpowers/sdd/process-review.md` (HORN-81), `tools/task` (HORN-129 follow-up), decisions
D11 (desk tool, 127.0.0.1 only) and D13 (Python 3.12).

## Decisions

1. **Events, not polling.** Anything the agent used to wait for or remember is triggered by
   the event that makes it due.
2. **The agent keeps the merge.** `tools/task land` (run as the owner's `gh` login) arms
   auto-merge. A workflow does NOT merge: a merge made with `GITHUB_TOKEN` triggers no further
   workflows, so the `push: main` CI and the Jira "Done" event would silently not run.
3. **Bots never commit to `main`.** Workflows report through PR comments, job summaries,
   artifacts and one tracking issue; nothing is pushed to `main` by a workflow.
4. **Heavy compute is on demand** (`workflow_dispatch`) and returns artifacts; the laptop is
   not blocked for 10 to 30 minutes of BEM.
5. **Secrets live in GitHub repository secrets**, never in files: `JIRA_BASE_URL`,
   `JIRA_EMAIL`, `JIRA_API_TOKEN`. The owner adds them; the plan never reads them.

## Global Constraints

- Python 3.12 only (D13); stdlib + PyYAML; scripts under `tools/events/`, each with a `main()`
  that takes arguments and environment, so it is testable without GitHub.
- Every workflow declares the smallest `permissions:` it needs; default is `contents: read`.
- No absolute paths, no em or en dashes, no token or email printed in any log (mask with
  `::add-mask::` where a value comes from the environment).
- A workflow that cannot find its secrets exits 0 with a job-summary line "skipped: secret
  <name> not set" (a fork or a missing secret must never turn CI red).
- The existing required check `test` keeps its name; new required checks are added to
  `docs/github-ruleset.json` and applied by `tools/task doctor --fix`.

## Review Focus

1. A PR whose title has no HORN key or a key that does not exist in Jira: the Jira function
   comments once on the PR and changes nothing (test in Task 2).
2. The same event delivered twice (re-run, re-open): every function is idempotent; a second
   "Done" transition is a no-op (test in Task 2).
3. A PR from a fork, or secrets absent: functions skip with a summary line, CI stays green
   (test in Tasks 2 and 4).
4. A UI screenshot job while the app fails to start: the comment says so with the last 20
   log lines, never posts an empty gallery (test in Task 3).
5. A guarded command that is legitimate (`gh pr merge` inside `tools/task`): the Cline guard
   allows it when the caller is `tools/task` (test in Task 5).

---

### Task 1: Proof and preflight run in CI, not in the agent

**Files:**
- Modify: `.github/workflows/ci.yml` (new job `proof`)
- Modify: `docs/github-ruleset.json` (add required check `proof`)
- Test: `tests/test_workflows.py`

**Interfaces:**
- Produces: CI job `proof` on `pull_request`: checkout with `fetch-depth: 0`, install as in
  `test`, Chromium and bempp available, run `python3 tools/preflight.py` then
  `python3 tools/revert_proof.py --base origin/main`.
- `tools/task ship` and `land` stop running the revert proof locally (they read the `proof`
  check instead).

- [ ] **Step 1: Write the failing test** in `tests/test_workflows.py`:
  `test_ci_has_a_proof_job_on_pull_requests` loads `ci.yml` with `yaml.safe_load`, asserts
  `"proof" in wf["jobs"]`, `wf["jobs"]["proof"]` steps contain `revert_proof.py --base
  origin/main`, checkout has `fetch-depth: 0`; `test_ruleset_requires_test_and_proof` asserts
  the contexts in `docs/github-ruleset.json` are exactly `{"test", "proof"}`.
- [ ] **Step 2:** `python3 -m pytest tests/test_workflows.py -q`. Expected: FAIL.
- [ ] **Step 3:** Add the job and the ruleset context; remove the local proof call from
  `tools/task ship`/`land`.
- [ ] **Step 4:** Tests pass; push; the PR shows checks `test` and `proof`.
- [ ] **Step 5:** `tools/task doctor --fix` applies the ruleset; commit
  `HORN-<n> ci: the revert proof runs on every pull request`.

### Task 2: Jira follows GitHub events

**Files:**
- Create: `tools/events/jira_sync.py`, `.github/workflows/jira.yml`
- Test: `tests/test_jira_sync.py`

**Interfaces:**
- Produces: `jira_sync.main(event: dict, env: Mapping[str, str], http=urlopen) -> int`.
  Mapping: `create` of branch `*/HORN-<n>-*` -> In Progress; `pull_request.opened`/`reopened`
  -> In Review; `pull_request.closed` with `merged: true` -> Done; `closed` without merge ->
  back to In Progress. Key from the PR title prefix `HORN-<n>`, else from the head branch.
- Workflow `jira.yml`: `on: create`, `pull_request: [opened, reopened, closed]`;
  `permissions: {contents: read, pull-requests: write}` (for the one warning comment);
  env from the three secrets.
- `tools/task` stops calling `jira.py` for these four transitions (keeps it for issue
  creation and linking).

- [ ] **Step 1: Write the failing tests** with a fake `http` that records requests:
  `test_merged_pr_moves_its_issue_to_done` (one transition POST to
  `/rest/api/3/issue/HORN-130/transitions` with the "Done" id looked up from GET
  transitions); `test_second_delivery_is_a_no_op` (issue already Done: no POST);
  `test_title_without_key_comments_once` (returns 0, one comment, no Jira call);
  `test_missing_secret_skips_green` (returns 0, summary text contains
  `skipped: secret JIRA_API_TOKEN not set`); `test_token_never_printed` (captured stdout
  and stderr do not contain the fake token).
- [ ] **Step 2:** Run. Expected: FAIL (no module).
- [ ] **Step 3:** Implement with `urllib.request`, basic auth from env, transitions looked up
  by name (`In Progress`, `In Review`, `Done`), never by hard-coded id.
- [ ] **Step 4:** Tests pass. Owner adds the three secrets (Settings -> Secrets and
  variables -> Actions). Open a throwaway PR: its issue moves to In Review; close it:
  back to In Progress.
- [ ] **Step 5:** Commit `HORN-<n> ci: Jira follows branches and pull requests`.

### Task 3: Screenshots on every UI pull request

**Files:**
- Create: `tools/events/ui_shots.py`, `.github/workflows/ui-shots.yml`
- Test: `tests/test_ui_shots.py`

**Interfaces:**
- Produces: `ui_shots.main(out_dir: Path, port: int = 8765, widths=(1280, 1440)) -> int`:
  runs the pipeline on `params/horn_jbl_1200b.yaml` into a temp run root inside the
  checkout, starts `python3 -m hornflow.app` on 127.0.0.1, waits for `GET /` 302, shoots
  every tab with headless Chromium (`--dump-dom` is not enough; use
  `chromium --headless --screenshot --window-size=<w>,1000`), writes `index.md` listing the
  PNGs, stops the app.
- Workflow `ui-shots.yml`: `on: pull_request` with `paths: [hornflow/viz/**, hornflow/app/view.py,
  hornflow/app/bend.py, docs/ui/mockups/**]`; uploads `out_dir` as an artifact; posts or
  updates ONE PR comment (marker `<!-- ui-shots -->`) linking the artifact and listing the
  mockup each tab should match. `permissions: {contents: read, pull-requests: write}`.
- The UI skill's section 9 changes: the agent reads the artifact instead of shooting locally.

- [ ] **Step 1: Write the failing tests:** `test_app_failure_reports_log_tail` (start
  command stubbed to exit 1: return 1, `index.md` contains the last 20 lines and no image
  list); `test_index_lists_every_tab_and_width` (stub shooter: 5 tabs x 2 widths = 10 rows);
  `test_comment_is_updated_not_duplicated` (fake `gh` sees an existing marker comment:
  PATCH, not POST).
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement; the shooter is an injected function so tests never start a
  browser.
- [ ] **Step 4:** Tests pass; a PR touching `bench.js` gets one comment with 10 images in
  the artifact.
- [ ] **Step 5:** Commit `HORN-<n> ci: every UI pull request carries its screenshots`.

### Task 4: Heavy solves on demand, off the laptop

**Files:**
- Create: `.github/workflows/bem.yml`, `tools/events/bem_job.py`
- Modify: `tools/task` (new subcommand `remote`)
- Test: `tests/test_bem_job.py`

**Interfaces:**
- Workflow `bem.yml`: `on: workflow_dispatch` with input `command` (choice:
  `validate`, `convergence`, `irregular`, `jbl-default`) and `ref` (default `main`);
  `timeout-minutes: 120`; runs `python3 tools/events/bem_job.py <command>`; uploads
  `bem-out/` (JSON numbers, timings, plots) as artifact `bem-<command>-<run_id>`.
- `bem_job.main(command: str, out: Path) -> int`: dispatches to the existing opt-in
  commands of Tasks 3.6/3.7 and writes `summary.json` with `{command, ref, elements,
  frequencies, wall_s, result}`; appends a markdown table to `$GITHUB_STEP_SUMMARY`.
- `tools/task remote <command> [--ref R]`: `gh workflow run bem.yml -f command=... -f ref=...`,
  then polls `gh run list --workflow bem.yml` with numbered polls, downloads the artifact
  into `.superpowers/remote/<run_id>/`, prints `summary.json`.

- [ ] **Step 1: Write the failing tests:** `test_unknown_command_is_refused` (exit 2, message
  names the four choices); `test_summary_has_timing_and_counts` (stubbed solver:
  `summary.json` has all six keys, `wall_s > 0`); `test_step_summary_written_when_env_set`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement; the command table maps to the functions 3.6 and 3.7 expose.
- [ ] **Step 4:** Tests pass; `tools/task remote convergence` completes and downloads.
- [ ] **Step 5:** Commit `HORN-<n> ci: heavy BEM solves run on demand in GitHub Actions`.

### Task 5: Cline hooks guard the agent at the moment it acts

**Files:**
- Create: `tools/events/agent_guard.py`, `.clinerules/hooks/` (thin hook scripts)
- Test: `tests/test_agent_guard.py`

**Interfaces:**
- First step reads the current Cline hooks documentation (hook names, input on stdin,
  how a hook blocks an action) and records the exact names in the ledger; the guard does not
  depend on them.
- Produces: `agent_guard.decide(event: str, payload: dict, state: dict) -> dict` returning
  `{"allow": bool, "message": str}`. Rules:
  - task start / resume: run `tools/task doctor`; allow, but the message carries every FAIL;
  - a shell command containing `gh pr merge`, `git worktree add|remove`, or `jira.py`
    outside `tools/task` -> block, message "use tools/task <subcommand>";
  - a command that is byte-identical to one of the last two commands (loop guard) -> block,
    message "number the poll or use timeout 28 ... until";
  - a foreground command that starts `pytest tests` or `tools/check.sh` without `nohup`
    -> block, message "background it and poll the log".
- `state` persists the last commands in `.superpowers/agent_guard.json` (gitignored).
- Hook scripts pass stdin to `python3 tools/events/agent_guard.py <event>` and translate
  the decision into Cline's block or allow format.

- [ ] **Step 1: Write the failing tests:** `test_raw_merge_is_blocked`,
  `test_merge_inside_tools_task_is_allowed`, `test_third_identical_poll_is_blocked`,
  `test_numbered_polls_are_allowed`, `test_foreground_full_suite_is_blocked`,
  `test_task_start_reports_doctor_failures`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement `decide` as a list of small rule functions; wire the hooks.
- [ ] **Step 4:** Tests pass; in a fresh Cline task, typing a raw `gh pr merge 1` is
  blocked with the message.
- [ ] **Step 5:** Commit `HORN-<n> feat(agent): hooks guard the agent where it acts`, and
  delete the `.clinerules` lines the guard now enforces (report lines before and after).

### Task 6: Weekly hygiene, on request too, and a published image

**Files:**
- Create: `.github/workflows/hygiene.yml`, `tools/events/hygiene.py`,
  `.github/workflows/image.yml`
- Test: `tests/test_hygiene.py`, `tests/test_workflows.py`

**Interfaces:**
- `hygiene.main(gh_json: dict, jira_json: dict | None) -> str` returns markdown: open PRs
  over 4, branches merged but not deleted, PRs open over 7 days, Jira issues whose PR is
  merged but status is not Done.
- **Weekly, by itself:** workflow `hygiene.yml` with `on: schedule` (`23 6 * * 1`, Monday
  morning) and `workflow_dispatch`. It runs `hygiene.main --fix-remote`: deletes remote
  branches whose PR is merged and moves Jira issues to match their PR (through
  `tools/events/jira_sync.py`; skipped with a summary line when the Jira secrets are absent),
  then updates ONE issue titled "Process hygiene" with what it fixed and what is left for the
  owner (creates it once, closes it when nothing is left). `permissions: {contents: write,
  issues: write, pull-requests: read}` (`contents: write` only to delete merged branches).
- **Whenever the owner asks:** `tools/task hygiene [--fix]` runs the same `hygiene.main`
  locally (data from `gh` and `jira.py`) and prints the report; the agent runs it only when
  the owner's message asks for hygiene. `--fix` does the weekly job's items plus the local
  one the runner cannot reach: removing worktrees of merged branches.
- **Both, the same limits:** only safe, reversible items. Neither ever closes, merges or
  rebases a PR: they list those for the owner (old PRs, PR pile) and the local command exits
  1 while any remain. `doctor`, `start` and the hooks never run hygiene.
- `image.yml`: `on: push` to `main` (paths `Dockerfile`, `requirements*.txt`, `hornflow/**`):
  build the Docker image and push `ghcr.io/alleecabral/horn-workflow:main` and `:<sha>`;
  `permissions: {contents: read, packages: write}`. README gains
  `docker compose pull` as the colleague path.

- [ ] **Step 1: Write the failing tests:** `test_empty_report_closes_the_issue`,
  `test_merged_pr_with_open_issue_is_listed`, `test_image_workflow_pushes_two_tags`
  (YAML assertions), `test_hygiene_runs_weekly_and_on_demand` (`schedule` cron
  `23 6 * * 1` and `workflow_dispatch` both present),
  `test_weekly_run_deletes_only_merged_branches` (fake `gh`: a merged and an open branch;
  only the merged one is deleted),
  `test_doctor_and_start_never_run_hygiene` (fake `gh` sees no hygiene calls from them),
  `test_fix_never_touches_an_open_pr`
  (fake `gh`: no merge, close or edit call; exit 1 while an old PR remains),
  `test_fix_is_idempotent` (second run makes no calls).
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Tests pass; run `hygiene.yml` by hand once: the issue appears or stays
  closed; `tools/task hygiene` locally prints the same report; the next merge to `main`
  publishes the image.
- [ ] **Step 5:** Commit `HORN-<n> ci: weekly hygiene, on request too, and a published image`.

### Task 7: Three review layers, no duplicates

**Files:**
- Modify: `tools/task` (`land`), `.clinerules/10-hornflow-workflow.md`,
  `docs/superpowers/plans/2026-12-01-phase3-headless-bem.md` ("How this phase runs", as the
  template later phase plans copy)
- Test: `tests/test_task_tool.py`

**Interfaces:**
- Consumes: the required checks `test` and `proof` from Task 1.
- Produces, as the one review contract:
  1. **CI on every PR** (`test`, `proof`, preflight): the only place the full suite and the
     revert proof run during a phase.
  2. **Batch self-review** (Cline, at most about 10 minutes): the batch diff against its plan
     tasks and spec section, plus `ponytail-review`; it re-runs no tests and writes its
     findings into the ledger. Real findings are fixed before `land`.
  3. **Phase end:** `thermo-nuclear-code-quality-review` on the phase diff (Cline fixes the
     small items, lists the rest), `tools/task remote jbl-default`, the screenshots from
     `ui-shots`, then the owner's review prompt. The owner's reviewer covers correctness,
     physics and visuals; maintainability is covered by the thermo-nuclear step.
- `tools/task land --batch` no longer runs `tools/check.sh` or `tools/revert_proof.py`
  locally; it refuses to arm auto-merge for a PR whose `test` or `proof` check has failed,
  and it refuses when the ledger has no self-review entry for the batch.

- [ ] **Step 1: Write the failing tests:** `test_land_runs_no_local_full_check` (fake
  `check.sh` and `revert_proof.py` record calls: none);
  `test_land_refuses_a_pr_with_a_failed_proof` (fake `gh pr checks`: `proof` failure, no
  `merge --auto` call); `test_land_refuses_without_a_batch_self_review` (ledger without the
  `batch <X> self-review` heading: exit 1 with that message).
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement in `land`; rewrite the "Checks" and "How this phase runs" text to
  the three layers above (the `.clinerules` file gets shorter: report lines before and after).
- [ ] **Step 4:** Tests pass; `tools/check.sh` stays the manual full check for the owner and
  for the phase end on `main`.
- [ ] **Step 5:** Commit `HORN-<n> chore(process): three review layers, no duplicates`.

---

## Issues

One issue per task, under the epic "Process automation" (HORN-131).

| Task | Issue | Content |
| --- | --- | --- |
| 0 | HORN-132 | the plan is committed |
| 1 | HORN-133 | proof and preflight run in CI, not in the agent |
| 2 | HORN-134 | jira follows GitHub events |
| 3 | HORN-135 | screenshots on every UI pull request |
| 4 | HORN-136 | heavy solves on demand, off the laptop |
| 5 | HORN-137 | cline hooks guard the agent at the moment it acts |
| 6 | HORN-138 | weekly hygiene, on request too, and a published image |
| 7 | HORN-139 | three review layers, no duplicates |

## Not doing (and why)

- **A workflow that merges PRs:** merges made with `GITHUB_TOKEN` trigger no workflows, so
  `main` CI and the Jira Done event would silently stop (Decision 2).
- **AWS Lambda or any cloud account:** GitHub Actions gives the same event model for free on
  a public repository and keeps everything beside the code.
- **Bots committing screenshots, HANDOFF or status files to `main`:** noise in history and a
  second writer; artifacts, comments and the hygiene issue carry that information.

## When it runs

After Phase 3 closes and before Phase 4 starts, as one prompt, one Jira issue per task under
a new epic "Process automation". Task 5 may run first if loop stops keep costing time.
Task 7 needs Task 1 (the `proof` check) and lands last.
Owner actions: add the three Jira secrets (Task 2); answer nothing else.
