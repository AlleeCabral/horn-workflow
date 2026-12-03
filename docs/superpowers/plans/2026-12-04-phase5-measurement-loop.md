# Phase 5: Measurement Loop Implementation Plan
Goal: the owner measures the built horn (or a prototype) with REW and sees measured against modelled in the app, aligned and labelled MEASURED, so the model can be trusted or corrected. Before that, a small Batch 0 removes CI waiting, and Task 1 makes the Phase 4 mouth-size table fit for the size decision.
Spec: roadmap spec item 8 (measurement loop), roadmap plan Phase 5 outline (Tasks 5.1 to 5.4); D10 (playing pose: on the ground); the evidence labels (ADR-0017).

Global constraints: measured curves MEASURED; modelled curves keep their labels (ONE_D_SIMULATION; 3-D with its badge, today "3-D BEM, not validated"); no tolerance or label is loosened; Python 3.12 stdlib and numpy only for parsing; the brief is never changed by an import.

Review Focus
1. A REW file with a decimal comma, a semicolon separator, or a header without units: parsed correctly, or refused with the line number.
2. A measurement without distance or drive level: refused unless the user gives them; never assumed.
3. A measurement taken too close to a big mouth: the comparison carries a near-field warning (distance below twice the mouth diagonal).
4. Measured on the ground compared with a free-space model (or the reverse): the comparison uses the matching model or refuses.
5. A 3-D curve in the overlay read as validated: it carries the current badge text.

## Batch 0 (small, CI and Jira only)

B1 Faster CI, free (ci.yml only): one run of today's job step timings goes into the PR description as "before". The pytest step becomes 4 shards (pytest-split, --splits 4 --group N, each -n 4) balanced by a committed .test_durations; legacy checks, the frozen baseline, the pipeline run with the viewer shell check, and the legacy CLI become their own jobs beside the shards. A final job named test needs all of them and fails if any failed or was cancelled, so the required checks test and proof are unchanged. Cache the installed environment (key: hash of the three requirements files) only if the before timings show the install above 30 seconds. No test is skipped or moved off pull requests. Test: test_ci_has_four_shards_and_a_test_gate (parse ci.yml). "After" timings in the final review; target: the test check in about a third of the before time.

B2 Ship does not wait: tools/task ship starts one background watcher for the PR's checks run and returns at once; the watcher writes .superpowers/ci/<pr>.status (pending, success, or failure with the failed job names); tools/task status prints every open PR's status in one call. Add to .clinerules/10-hornflow-workflow.md: "After ship, start the next task. Read CI only with tools/task status, at land or when a later task needs the result." plus the three lines from RULES. Tests: test_ship_returns_before_the_run_ends; test_status_prints_each_open_pr.

B3 Jira shows start and finish: tools/events/jira_sync.py, when it moves an issue to In Progress, sets the Start date field (found by name via /rest/api/3/field) if it is empty; when it moves to Done, sets the Due date to the merge date and the resolution Done if the transition offers it. A field that does not exist is skipped with a summary line, never a red run. Tests with the existing http stub: test_in_progress_sets_the_start_date_once; test_done_sets_the_finish_date; test_missing_field_is_a_skip.

## Task 1 Mouth-size table fit for the decision (Phase 4 follow-up)
portable/mouth_size.py and the Portable build section. Each MouthOption gains ripple_db_60_200 (max minus min of the full 1-D curve, 60 to 200 Hz) and the same values on the ground (simulation.half_space true, the playing pose D10) next to free space. The table shows both, labelled. Tests: test_ripple_is_read_from_the_full_curve (a synthetic curve with a narrow dip between the spot frequencies); test_ground_and_free_rows_both_present. Commit: HORN-<n> feat(portable): ripple and the ground case in the mouth table.

## Task 2 REW importer
hornflow/measure/__init__.py, hornflow/measure/rew.py; tests/test_rew.py with small fixture files.
read_rew_txt(path, *, distance_m=None, drive_vrms=None, on_ground=None) -> Measurement(freq_hz, spl_db, phase_deg | None, kind ("spl" or "impedance"), distance_m, drive_vrms, on_ground, source_name). Lines starting with "*" are header; the column header names the unit (dB or ohm); separators space, tab, comma or semicolon; a decimal comma is accepted. distance_m, drive_vrms and on_ground are required for kind spl, from the arguments; a missing one is refused with its name.
Tests: test_reads_a_rew_spl_export; test_reads_a_decimal_comma_file; test_reads_an_impedance_export; test_refuses_a_file_without_units (line number in the message); test_refuses_a_missing_distance. Commit: HORN-<n> feat(measure): read REW text exports.

## Task 3 Alignment
hornflow/measure/align.py; tests/test_align.py.
align(measurement, model_distance_m, model_vrms, mouth_diagonal_m) -> Aligned(freq_hz, spl_db, rules: list[str], warnings: list[str]). spl + 20 log10(d_meas / d_model) + 20 log10(V_model / V_meas); every applied rule is written as one line in rules; a warning when d_meas is below twice the mouth diagonal ("near field: level and shape are not comparable below ...").
Tests: test_distance_rule (2 m to 1 m adds 6.02 dB); test_drive_rule (1 V to 2.83 V adds 9.04 dB); test_near_field_warning; test_rules_are_recorded. Commit: HORN-<n> feat(measure): align distance and drive level.

## Task 4 Compare and store
hornflow/measure/compare.py, the diary (hornflow/app/diary.py); tests/test_compare.py.
compare(aligned, model_curves) -> Comparison(deviation_db per frequency, third_octave rows 50 to 250 Hz with mean deviation, worst_db and worst_hz, label MEASURED). The 1-D model is run with half_space equal to the measurement's on_ground; a 3-D curve is compared only if the run has one, and its rows carry the current badge text. The comparison is stored as one diary entry with the source file name, the rules and the warnings.
Tests: test_identical_curves_give_zero_deviation; test_ground_measurement_uses_the_ground_model; test_three_d_rows_carry_the_badge; test_comparison_is_stored_in_the_diary. Commit: HORN-<n> feat(measure): measured against modelled.

## Task 5 UI and END
The Results tab (hornflow-ui skill), the app server action for an upload. An "Import measurement" panel: file, distance, drive level, on the ground; then the measured curve as an overlay on the Results SPL chart and in the bench, labelled MEASURED, with the rules and warnings under the chart and the third-octave table. ui-shots shows it with a fixture file.
Tests: test_import_panel_refuses_without_distance; test_overlay_is_labelled_measured; test_results_tab_shows_the_comparison_table. Commit: HORN-<n> feat(measure): import panel and overlay.
Then tools/task doctor; CI green on main (run id); final review prompt at .superpowers/sdd/phase5/final-review-prompt.md (at most 60 lines): PRs, the CI before and after timings, the Jira start and finish dates of one Phase 5 issue, the new mouth table (free and ground, with ripple), one comparison from the fixture, the click-through (Results, Import measurement, the overlay, the diary entry). HANDOFF.md at most 30 lines. Print the review prompt in full, then report in 10 lines.

