# Mouth size, part 2: the cap oracle and the 3-D mouth check

Goal: replace the failing rigid-piston-in-a-baffle gate row with an oracle a closed
BEM body can contain (the vibrating cap on a rigid sphere), record it with a run and
a commit, and run the 3-D mouth check as a labelled diagnostic whether or not the
badge moves.

Spec: ADR-0018, D1 as amended on 2026-12-03; owner decisions of 2026-12-04:
(a) the baffled-piston row stays as a diagnostic, the cap on a rigid sphere replaces
it as a gate oracle at the same 2 dB and 10 degrees; (b) the 3-D mouth check runs now,
labelled, without waiting for the badge.

State at the start: main at `6bfc124`, five of six oracle rows pass and the baffled
piston fails (+17.54 dB at 84 Hz, worst +18.23 dB at 420 Hz, run 47108101847 on
`a6cb621`). The badge is "3-D BEM, not validated"; HORN-142 and HORN-155 are open.

Decisions
1. The cap oracle is Morse and Ingard 7.2: radius `a` = the sphere oracle's 0.3 m,
   cap half-angle 30 degrees, ka 0.2, 0.5, 1.0 and 2.0 (36.393, 90.984, 181.967 and
   363.934 Hz). The BEM side is the same icosphere with the cap elements tagged, only
   the cap driven, and the DP0 area-weighted face mean of #146.
2. The reference is the Legendre series, read as the area-weighted mean cap pressure
   over the radial velocity, carried until its tail estimate is below 1e-6. The cap
   discontinuity makes the coefficients decay as n^-3/2, so the stop watches a block
   of terms: one small term is not convergence.
3. The band does not move: 2 dB on |Z| and 10 degrees on phase, per ka row.
4. If every gate row passes, the state is `BEM_VALIDATED`, the badge "3-D BEM",
   `jbl-stage` redoes the field map and the event figures, and HORN-142 is closed by
   hand with the runs. If the cap fails, ADR-0018 records whether its error is a
   near-constant dB offset like the old piston's and what theta0 180 measured, and
   the badge stays.
5. The 3-D mouth check is a diagnostic, never a gate: it runs when
   `physics.oracles.state()` is `BEM_VALIDATED` or with `--diagnostic`, and every
   number and the app block carry "3-D BEM, not validated, diagnostic".

Task 1: the cap oracle (HORN-155)
Files: `hornflow/physics/solvers/bempp.py`, `hornflow/bem_validate.py`,
`tools/events/bem_job.py`, `.github/workflows/bem.yml`, `tools/task`,
`tests/test_cap_oracle.py`, `tests/test_bem_job.py`.
Tests: `test_cap_series_converges`,
`test_cap_at_theta0_180_is_the_pulsating_sphere` (series and BEM drive code),
`test_cap_elements_are_tagged`, `test_the_cap_check_reads_the_piston_band`,
`test_the_cap_case_is_the_four_ka_rows`, `test_the_cap_case_fails_on_one_ka_and_names_it`.
Commit: HORN-155 feat(bem): the cap on a rigid sphere replaces the baffled piston gate

Task 2: measure the cap, then write the record (HORN-155)
Land Task 1, run `tools/task remote piston-cap` from main, then fill the row in
`hornflow/physics/oracles.py` and ADR-0018 with the run, the commit and the measured
dB and phase. Keep the baffled piston in the ADR as a diagnostic. If every row
passes, also run `tools/task remote jbl-stage`, record the badge and close HORN-142.
Commit: HORN-155 docs(adr): the cap oracle measured, and the badge the record allows

Task 3: the 3-D mouth check (HORN-180)
Files: `tools/events/bem_job.py`, `.github/workflows/bem.yml`, `tools/task`,
`hornflow/manufacturing/portable/mouth_ground.py`,
`hornflow/manufacturing/portable/report.py`, `hornflow/viz/viewer/ui/results.js`,
`tests/test_mouth_ground.py`, `tests/test_portable_report.py`.
Tests: `test_mouth_ground_without_validation_needs_diagnostic`,
`test_diagnostic_label_on_every_mouth_number`.
The case: the JBL brief at 1.60 and 0.90 m2, same length and throat, on the ground,
16 frequencies log-spaced 50 to 200 Hz. The table and the block report, per size, the
3-D mean level and ripple 60 to 200 Hz, and the difference 0.90 minus 1.60.
Commit: HORN-180 feat(bem): the 3-D mouth check as a labelled diagnostic
The ADR table is a second branch from main after the code lands, so the two never
edit the same paragraph of ADR-0018.

Task 4: END
`tools/task doctor`; CI green on main with the run id; the final review prompt at
`.superpowers/sdd/mouth-size-part-2/final-review-prompt.md`; `HANDOFF.md` at most 30
lines; print the prompt and report in 10 lines.
