# HornFlow project rules

## Where things are
- Spec `docs/superpowers/specs/2026-11-26-hornflow-roadmap-design.md`, plans and roadmap
  `docs/superpowers/plans/`, audit (`S1`, `P3`, `B2`) `docs/audit/2026-11-26-hornflow-audit.md`.
- Status lives in Jira, project HORN, and nowhere else. `HANDOFF.md`, untracked, is at most
  30 lines: the next step and the open pull requests. `docs/archive/history.md` is history; do
  not add to it. A phase ledger is local while the phase is open and copied into
  `docs/superpowers/plans/` when it closes: it records why, never what is left to do.

## One task = one Jira issue = one branch = one pull request
- Issue first, then branch `<type>/HORN-<n>-<slug>` from the latest `main` (or from the branch
  it depends on, and say so in the pull request).
- The commit subject starts with that key; `.githooks/commit-msg` refuses a subject whose key
  names another task.
- The pull request title starts with the key, and its body follows
  `.github/pull_request_template.md`, linking the issue and the plan task. Jira moves
  In Progress, then In Review, then Done.
- Never commit to `main` (`.githooks/pre-commit`). Enable both with
  `git config core.hooksPath .githooks`.
- A batch ends when its PRs are merged into `main`. The next batch branches from `main`
  only; stacking is allowed inside one batch, at most two deep.
- At the start of every Cline task: `gh pr list --state open`. If more than 4 are open,
  land them before writing new code.

## Checks
- `tools/check.sh --fast` while working: preflight, then the tests that touch your modules.
- `tools/check.sh` once before the push: theory, preflight, the whole suite. Run
  `tools/revert_proof.py` too; it reverts the production diff and names any new test that
  still passes.
- Python 3.12 only (decision D13): `.venv/bin/python3`, never the system interpreter. A command that runs over 30 s goes in
  the background (`nohup ... > /tmp/x.log &`) and you read the log back; short commands are
  read from the command itself. Never wait for CI. At the batch boundary, after the
  self-review, run `gh pr merge <n> --auto --squash` for each of the batch's PRs, bottom
  of any stack first; GitHub merges when CI is green. Reports are at most 10 lines.
- A long command: poll it with `timeout 28 bash -c 'until grep -q "^check:" /tmp/x.log; do sleep 2; done'`, one numbered echo per call, never the same fixed sleep twice.
- A fresh Cline task starts each batch; `HANDOFF.md` and Jira carry the state.

## Logins
Never guess or skip a credential: stop and ask the owner, then wait. Never write a token
anywhere.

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

