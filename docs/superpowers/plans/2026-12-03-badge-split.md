# Badge Split Implementation Plan

Goal: split the 3-D badge from the 1-D model check (owner decision, 2026-12-03), record every
exact oracle on a GitHub run, and close HORN-142 only if every one of them passes.

Architecture: one module (`hornflow/physics/oracles.py`) holds the oracle table and the rule
that turns it into `BEM_VALIDATED` or `BEM_UNVALIDATED`; every badge in the pipeline, the field
map, the adapter and the app reads it. The four oracles that were only measured on the laptop
get their own `bem.yml` cases, so each row names a run and a commit. The 1-D model check keeps
its per-frequency table and stops being a gate.

Spec: ADR-0018, D1 as amended on 2026-12-03 (exact oracles gate the badge; the 1-D model check
describes the 1-D model). Issue HORN-142.

State at the start: main green at `e772770` (checks run 47039973635). Pipe oracle 54.69 Hz
(+1.35 percent, run 46964038794) and 53.55 Hz (-0.77 percent, run 46964779006) on `fecaef1`.
The model check fails at five of 24 frequencies, worst -6.36 dB at 96.1 Hz (run 46970203804 on
`734232a`), and the diagnosis says the mesh is not the cause (run 47037956109 on `94f14f9`,
moves of at most 0.30 dB). The Burton-Miller combined field was withdrawn (runs 46999336569,
47000176905).

Decisions
1. The badge is a claim about the solver: every exact oracle passes on a commit that contains
   the solid plug, DP0 and quadrature 8, or the badge stays "3-D BEM, not validated".
2. The 1-D model check is recorded and shown as a property of the 1-D model, with the sentence
   the owner wrote, and it enters no solver verdict.
3. A row passes only when it names run, commit, measured, expected and verdict `pass`, and the
   commit is an ancestor of the checkout. No tolerance changes anywhere.
4. One table, one reader: `physics.oracles` is imported by the pipeline record, the field map,
   the adapter's validity flags and the app. The ADR table and the module are the same table.
5. The four oracles without a GitHub run get `bem.yml` cases (`sphere`, `pipe-closed`, `piston`,
   `monopole`); one case, one run, one number.

Review Focus
1. A badge printed from a row the checkout cannot place: the state refuses it and says which.
2. A shallow CI clone that cannot place any row: the jobs that read the badge check out full
   history.
3. The 1-D note read as a solver verdict: it is one view-model field, printed beside the 1-D
   curves, and no test calls it a badge.
4. A run id quoted in the ADR that no summary carries: the ADR test reads the module and the
   section together.
5. The field map and the event figures produced before the badge moved: the stage runs after
   the record is complete and the figures come from that run.

Task 1: The oracle record and its refusals
Files: `hornflow/physics/oracles.py`, `tests/test_oracles.py`.
Tests: `test_validated_badge_requires_every_oracle_record` (missing run, failing verdict and a
commit from another root each refuse the state and name the oracle),
`test_a_row_without_a_commit_is_not_placed_and_a_half_filled_row_is_refused`,
`test_the_shipped_record_is_every_row_filled_or_none_of_it`,
`test_the_adr_table_names_every_oracle_and_its_run`, `test_the_one_d_note_is_the_owner_sentence`.
Commit: HORN-142 feat(bem): the oracle record the 3-D badge stands on

Task 2: Four oracles as their own cases
Files: `tools/events/bem_job.py`, `.github/workflows/bem.yml`, `tools/task`,
`hornflow/bem_validate.py` (sphere and monopole geometry), `tests/test_bem_job.py`.
Tests: the four cases and their bands, the closed pipe judged against c / 2L, a failing sphere
and a failing piston named by frequency, the `jbl-stage` gate and the full-history checkout.
Commit: HORN-142 feat(bem): four exact oracles, one case each, and the stage case

Task 3: The badge reads the record
Files: `hornflow/workflow/orchestrator.py`, `hornflow/physics/field_map.py`,
`hornflow/physics/solvers/bempp.py`, `hornflow/app/evidence.py`,
`hornflow/reporting/markdown.py`, `hornflow/app/view.py`, `hornflow/viz/viewer/ui/results.js`.
Tests: the record's state in `validation["three_d"]["state"]`, the badge equals
`oracles.badge()` everywhere, `one_d_note` in the view and in the results DOM.
Commit: HORN-142 feat(app): one badge, one 1-D note, both read from the oracle record

Task 4: Measure, then write the record
Run, one at a time, with `tools/task remote` on the branch: `sphere`, `pipe-closed`, `piston`,
`monopole`. Fill each row with its run id, commit and measured number. If any row fails: record
it, keep "3-D BEM, not validated", STOP. If every row passes: the state is `BEM_VALIDATED`, the
badge is "3-D BEM", HORN-142 is Done, and `jbl-stage` runs to redo the field map and the event
figures with the new badge.
Commit: HORN-142 docs(adr): every oracle on its own run, and the badge the record allows

Task 5: END
`tools/task doctor`; CI green on main (quote the run id); the final review prompt at
`.superpowers/sdd/badge-split/final-review-prompt.md`; `HANDOFF.md` at most 30 lines.
