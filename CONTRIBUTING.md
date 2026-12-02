# Contributing to hornflow

## The one rule

**`main` is read-only.** Every change, whether code, tests, docs or config, starts on
a short-lived branch and lands through a pull request. `main` must always be green,
which is what `tools/check.sh` answers: the physics checks and then the test suite.

HornFlow runs on Python 3.12, and only on 3.12 (decision D13); use the project's own
interpreter, `.venv/bin/python3`, and not the system one.

A local `pre-commit` hook enforces this (`.githooks/pre-commit`). It refuses to
commit while `HEAD` is `main`. Enable it once per clone:

```bash
git config core.hooksPath .githooks
```

The working rules are in `.clinerules/`, and the Cline skills they name are
installed with `bash tools/setup_cline_superpowers.sh`.

## Branches

```bash
git switch -c feat/HORN-12-workflow-tab  # branch off an up-to-date main
# ... work, commit, test ...
git push -u origin feat/HORN-12-workflow-tab   # GitHub prints the pull request link
```

Start from a fresh `main`:

```bash
git switch main && git pull
git switch -c <type>/HORN-<n>-<slug>
```

| type | use for |
|---|---|
| `feat` | a new capability (e.g. `feat/HORN-27-m4-local-host`) |
| `fix` | a defect fix (e.g. `fix/HORN-19-vips-crlf-parse`) |
| `docs` | documentation only |
| `test` | tests only |
| `refactor` | behaviour-preserving change |
| `perf` | performance |
| `build` / `ci` | packaging, dependencies, automation |
| `chore` | everything else |

Slug rules: lowercase, `-` separated, describes the change not the ticket. One
branch is one logical change. The branch carries the Jira key and so does the title
of its pull request. Delete the branch after the merge.

Every task has a Jira issue in project HORN, filed before the branch exists; the plan
task is its description.

## Commits

Conventional Commits, imperative mood, ≤ 72 characters in the subject, starting with
the Jira key:

```
HORN-<n> <type>(<scope>): <summary>

<why it was needed, and what it costs>
```

Scopes are the package names: `app`, `bem`, `fold`, `mfg`, `viz`, `workflow`,
`docs`, `tests`, `deps`.

```
HORN-55 feat(ui): live tuning bench
HORN-45 fix(bem): only an accepting attempt may pin the Graph_Group
HORN-31 docs(adr): record ADR-0011 (local-first UI, no Jira)
HORN-11 test(fold): pin the J-fold centreline length
```

Rules:
* one logical change per commit; do not mix a refactor with a feature;
* never rewrite published history (`main` is never force-pushed);
* a commit that changes behaviour must say *why* in the body, and must record any
  regression risk.

## Before you push

```bash
tools/check.sh --fast              # preflight, then only the tests your change touches
tools/check.sh                     # preflight, the physics checks, then the whole suite
```

`tools/task ship` runs the preflight and only the test files the branch changes, then
pushes and opens the pull request; it refuses while either is red. CI is the gate: the
`test` check runs the whole suite and the `proof` check runs the preflight and the revert
proof, and both are required before a merge. `tools/task ci-log <pr>` reads a red run back
as the failing test ids and the log tail. `tools/check.sh` stays the manual full check, and
a green run on `main` is what a phase end records.

`tools/revert_proof.py` is the honest check on the other half of a fix: it puts the
production files back to their state on `main`, runs the tests the branch adds, and
prints every one that passed anyway. A test that passes without the change proves
nothing, and a reviewer would say so.

**Do not weaken a numerical tolerance to make a test pass** — if a tolerance looks
wrong, fix the premise and say so in the commit body (see the `%.10g` duplicate-grid
case in `docs/archive/history.md`).

If you touch the acoustic core, `tests/test_baseline.py` must still match the frozen
JBL numbers byte-for-byte.

## What belongs in git

`.gitignore` is the contract. The short version:

* **tracked:** `hornflow/`, `tests/` (including `tests/fixtures/`), `params/`,
  `docs/`, `tools/`, the `requirements*.txt` files, the top-level docs, and the
  vendored three.js under `hornflow/viz/viewer/vendor/`;
* **ignored:** `runs/` and `results/` (both generated), `AKABAK/` (426 MB of
  third-party Windows binaries), `.hypothesis/`, `.pytest_cache/`, `__pycache__/`.

Test data that the suite *reads* lives under `tests/fixtures/` — that is why the
real AKABAK `.vips` exports are copied to `tests/fixtures/bem_export/` rather than
read out of `results/`.

`.gitattributes` pins line endings: `tests/fixtures/**` and `*.vips` are marked
`-text` so nothing is ever normalised, because `tests/test_baseline.py` asserts
their sha256.

## The working documents

Three files carry the project's memory, and the board carries its state:

| file | role |
|---|---|
| `HANDOFF.md` (untracked) | at most 30 lines: the next step, and the pull requests that are open |
| `docs/adr.md` | architecture decisions (problem, alternatives, decision, consequences, validation) |
| `docs/migration-notes.md` | layout, run map, and what is deliberately deferred |

Status is Jira, project HORN: one issue per task, In Progress, then In Review, then Done.
The session log is archived in `docs/archive/history.md` and is not added to. A phase ledger
is local while the phase is open and copied into `docs/superpowers/plans/` when it closes;
it records the rulings, not the status.

A change that alters behaviour without updating the decision record it touches is incomplete.


## Dependencies

Production stays on `numpy`, `scipy`, `PyYAML`, `matplotlib`. Adding anything else
needs an explicit decision recorded in `docs/adr.md`, with its licence, its effect
on reproducibility, and the tests that validate the integration.
