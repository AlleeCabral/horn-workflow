# HornFlow project rules

## Where things are
- Spec `docs/superpowers/specs/2026-11-26-hornflow-roadmap-design.md`, plans and roadmap
  `docs/superpowers/plans/`, audit (`S1`, `P3`, `B2`) `docs/audit/2026-11-26-hornflow-audit.md`.
- Read plans, ledgers, ADRs and the spec by section: `grep -n` for the heading, then
  that line range. Files under 100 lines may be read whole.
- Status lives in Jira, project HORN, and nowhere else. `HANDOFF.md`, untracked, is at most
  30 lines: the next step and the open pull requests. `docs/archive/history.md` is history; do
  not add to it. A phase ledger is local while the phase is open and copied into
  `docs/superpowers/plans/` when it closes: it records why, never what is left to do.

## One round = one branch = one pull request
- Start, ship and land every task with `tools/task` (doctor at the start of each Cline
  task). Never call `gh pr merge`, `git worktree` or `jira.py` directly: the tool is the
  only path, so the cap, the branch key, the clean tree and the merge order are checked once.
- Issue first. `tools/task start HORN-<n> <type> <slug>` fetches, branches
  `<type>/HORN-<n>-<slug>` from `origin/main` and prints the worktree path.
- The board follows the code: `.github/workflows/jira.yml` moves the issue to In Progress
  on the branch's first push, to In Review when the pull request opens, and to Done (or
  back to In Progress for an unmerged close) when it closes. `tools/task` makes no Jira
  call, so start, ship and land need no credential.
- The commit subject starts with that key; `.githooks/commit-msg` refuses a subject whose
  key names another task. The pull request title is that subject, and its body follows
  `.github/pull_request_template.md`.
- Never commit to `main` (`.githooks/pre-commit`). Enable both with
  `git config core.hooksPath .githooks`; `tools/task doctor --fix` does the same.
- A batch ends when its PRs are merged into `main`, and the next batch branches from
  `main`. `tools/task land --batch` runs the checks once, arms auto-merge and drops each
  worktree.

## Batching (owner, 2026-12-12)
- Collect, then check: make every change of a round, run only the changed test files
  locally, then push ONCE and wait for CI ONCE. Never wait for CI between two changes.
- One PR may close several tickets when they touch the same screen or the same files.
  Name all of them in the title and the description.
- No stacked PRs. If two changes touch the same file, they go in the same PR.
- Several PRs at once: open them all, then wait for their CI runs together (they run in
  parallel), not one after another.
- Red CI: fix every failure found in that run in one push, not one push per failure.
- Wait for CI with `gh pr checks <n> --watch` or `gh run watch <id> --exit-status`,
  never a sleep loop.

## Checks and reviews
Three layers, no duplicates:
- **CI on every pull request**: `test` (the whole suite), `proof` (the revert proof and the
  preflight) and, for a UI pull request, the `ui-shots` artifact and its one comment. Never
  re-run the full suite or the proof locally during a phase.
- **Batch self-review** before `tools/task land --batch`: the batch diff against its plan
  tasks and spec, plus `ponytail-review`; no tests, findings into the ledger. `land`
  refuses a batch whose ledger has no `batch <X> self-review` entry and a pull request
  whose `test` or `proof` failed.
- **Phase end**: `thermo-nuclear-code-quality-review` on the phase diff, then the owner's
  reviewer.
- While working: `tools/check.sh --fast` (preflight, then the tests that touch your
  modules) while the change is red; `tools/task ship` runs the preflight and only the test
  files the branch changes (60 s cap), refuses unless they are green, and opens the pull
  request. `tools/check.sh` stays the manual full check for the owner and for the phase end
  on `main`; `tools/task ci-log <pr>` prints the failing test ids and the log tail from a
  red CI run.
- Long runs get one background watcher, started once: `setsid nohup sh -c 'gh run watch <id> --exit-status > /tmp/hfl/watch_<id>.log 2>&1; echo "EXIT $?" >> /tmp/hfl/watch_<id>.log' < /dev/null > /dev/null 2>&1 &`.
- Then work the next step that does not depend on it, and read `tail -3 /tmp/hfl/watch_<id>.log` between steps: `EXIT 0` is green, any other EXIT is `tools/task ci-log <pr>`. Never send the same poll twice in a row.
- Python 3.12 only (decision D13): `.venv/bin/python3`, never the system interpreter.
  Reports are at most 10 lines.
- WSL has 6 GB: no BEM solve, no revert proof and no pytest -n on the laptop; local pytest
  only for edited files, prefixed with OMP_NUM_THREADS=2 NUMBA_NUM_THREADS=2
  OPENBLAS_NUM_THREADS=2, one process at a time.
- Never write green, pass or validated before the result line exists.
- No ' - ' used as a dash either.
- After the round's one push, start the next step that does not need the open PR. When
  nothing else can be done, wait for CI with `tools/task status` and the detached
  watcher, then land. Ending your turn is never a way to wait.
- The guard enforces what used to be prose (`tools/events/agent_guard.py`): the raw
  forms of the commands this tool owns, a full suite in the foreground and the third
  identical command in a row are blocked, each with the fix in the message.

## Terminal (Background Exec)
The terminal sees a command end, and kills any command still running after 30 seconds.
- Every command finishes in under 25 seconds.
- Anything longer (`tools/task ship`, local pytest, `run_pipeline.py`, the app, Playwright,
  `gh run watch`) starts detached:
  `setsid nohup sh -c '<command>; echo "EXIT $?"' > /tmp/hfl/<name>.log 2>&1 < /dev/null &`.
- Read it with `tail -5 /tmp/hfl/<name>.log`, and do the next independent step between reads.
  Sleep at most 20 before a read, never send the same poll twice in a row, and never put a
  sleep longer than 20 in a command.
- `HANDOFF.md` and Jira carry the state, and `HANDOFF.md` is written only at a phase end
  or a STOP item.
- Never stop because of context size: Cline compacts the context itself.
- There is no turn budget. Every reply without a tool call ends the task, so write no
  progress reports and no Next paragraphs: report only at a STOP item, a `BLOCKED:`
  item, or the phase end.

## Logins
Never guess or skip a credential: stop and ask the owner, then wait. Never write a token
anywhere.

## End of every phase
At the end of every phase, in this order:
1. `tools/task doctor`
2. CI green on main, with the run id
3. the final review prompt at `.superpowers/sdd/<phase>/final-review-prompt.md` (at most 60 lines)
4. `HANDOFF.md` at most 30 lines
5. print the review prompt, then report in 10 lines

From then on, prompts only say what the review must contain.

## Conventions (spec, Global Constraints)
- rms/peak and Xmax only through `hornflow/domain/excursion.py`; `state.json` writes only
  through `hornflow/io/state_store.py`; the browser renders what the view model emits and
  computes no completion, verdict or physics.
- Implementation: follow `.cline/skills/ponytail/SKILL.md` at level lite; Superpowers TDD
  and the HornFlow conventions win where they differ.
- Batch self-review: apply `.cline/skills/ponytail-review/SKILL.md` to the batch diff.
- Phase end: run `.cline/skills/thermo-nuclear-code-quality-review/SKILL.md` on the phase
  diff before writing the owner's review prompt; fix what is small, file the rest for the
  next Batch 0.
- No new production dependencies (optional ones in `requirements-optional.txt`, imported
  lazily). No absolute paths in code or generated files. No em dashes or en dashes.
- UI work: read `.cline/skills/hornflow-ui/SKILL.md` first; its section 9 visual check and section 10 checklist are part of every UI pull request.

