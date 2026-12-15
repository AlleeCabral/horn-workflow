# HornFlow project rules

## Changes and review

- Keep `main` read-only. Work on a branch and use a pull request; enable the local
  protections with `git config core.hooksPath .githooks`. Follow the branch and
  commit conventions in `CONTRIBUTING.md`. `tools/task` can assist with the
  workflow; `tools/task land` checks merge prerequisites.
- Use Jira project HORN to track planned work. The GitHub workflow updates the
  board for keyed branches and pull requests; local work does not require a Jira
  credential. Never put tokens in code, logs or generated files.
- Test the changed behavior and relevant edge cases. Run focused tests during
  development, and rely on the required CI checks before merging. Report failures,
  skips and checks that could not run; never claim an unobserved pass. Review the
  diff in proportion to its risk. For UI changes, consult
  `.cline/skills/hornflow-ui/SKILL.md` and visually inspect affected workflows.
- Use Python 3.12 and the project environment. Adapt command execution to the
  actual host and available resources rather than assuming a particular terminal.
  Avoid concurrent expensive solves or test suites on resource-limited machines.

## Integrity and conventions

- Distinguish estimates, 1-D models, 3-D results and measurements. Name conditions
  and provenance; do not present unmatched or missing evidence as verified.
- Use `hornflow/domain/excursion.py` for rms/peak and Xmax conversions and
  `hornflow/io/state_store.py` for state writes. The browser renders the view model;
  it does not calculate physics or verdicts.
- Preserve existing data, accessibility and numerical tolerances. Investigate an
  incorrect tolerance rather than weakening a test to pass.
- Do not add a production dependency without the decision and validation described
  in `CONTRIBUTING.md`. Keep optional dependencies optional and lazily imported.
- Mockups and historical plans are references, not authority over a usable,
  accurate application or the user's current direction.
