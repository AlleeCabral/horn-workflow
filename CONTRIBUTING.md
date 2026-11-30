# Contributing to hornflow

## The one rule

**`main` is read-only.** Every change, whether code, tests, docs or config, starts on
a short-lived branch and lands through a pull request. `main` must always be green,
which is what `tools/check.sh` answers: the physics checks and then the test suite.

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
tools/check.sh                     # physics checks, then the test suite
```

It exits non zero if either fails, and it must pass on the branch tip. Paste its real
output into the pull request; `theory: 152/152 checks passed` and the pytest line are
what a green run looks like.

**Do not weaken a numerical tolerance to make a test pass** — if a tolerance looks
wrong, fix the premise and say so in the commit body (see the `%.10g` duplicate-grid
case in `history.md`).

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

Four files carry the project's memory; keep them current in the same PR as the
change they describe:

| file | role |
|---|---|
| `history.md` | run-book: commands, paths, ground rules, and a dated session entry per change |
| `docs/cline/HANDOFF.md` | the prompt to resume work in a fresh session |
| `docs/adr.md` | architecture decisions (problem → alternatives → decision → consequences → validation) |
| `docs/migration-notes.md` | layout, run map, and what is deliberately deferred |

A change that alters behaviour without touching one of these is incomplete.

## Dependencies

Production stays on `numpy`, `scipy`, `PyYAML`, `matplotlib`. Adding anything else
needs an explicit decision recorded in `docs/adr.md`, with its licence, its effect
on reproducibility, and the tests that validate the integration.
