# Phase 4 execution ledger (HornFlow)

Plan: `docs/superpowers/plans/2026-12-03-phase4-portable-horn.md`
Epic: HORN-8 "Phase 4 Build companion and telescoping horn"

This is the copy of `.superpowers/sdd/phase4/ledger.md` taken when the phase
closed (HORN-161, 2026-12-03). It records why, never what is left to do: the
open items are Jira backlog HORN-162 to HORN-169 (each labelled `later`) and
HORN-40, the plywood deferral.

Issues and pull requests: step 0 HORN-156 (#130), task 1 HORN-157 (#131),
task 2 HORN-158 (#132), task 3 HORN-159 (#133), task 4 HORN-160 (#134),
task 5 HORN-161 (this ledger's pull request).

## 2026-12-03: step 0, the plan, the by-section rule, MCP warnings (HORN-156)

- `tools/task doctor` reads `HORNFLOW_MCP_SETTINGS` (default
  `~/.cline/data/settings/cline_mcp_settings.json`), prints one WARN per server
  without `disabled: true`, prints `OK mcp: no settings found` for a missing or
  unreadable file, and never reads or prints an env value. WARN does not fail.
- The rule "read by section" is in `.clinerules/10-hornflow-workflow.md`.
- The Phase 4 plan is committed verbatim from the prompt.
- Tests: `tools/task doctor` runs, then `tests/test_task_tool.py -k doctor`
  (7 passed) and `tools/preflight.py` (ok, 9 rules, 302 tracked files).

- **batch step0 self-review** (diff against Step 0 and the plan): `mcp_lines`
  returns `(kind, text)` and the report prints it; the four tests pin one WARN
  per enabled server, silence for disabled servers, the missing-file line, and
  that `SECRET123` never reaches stdout or stderr. No new dependency, no
  absolute path, no duplication of the Jira settings reader (it stays separate
  because it needs the env and this reader must not touch it). Ponytail: the
  smallest change that meets the step; the `HORNFLOW_MCP_SETTINGS` line in the
  test `_env` keeps the old doctor tests off the owner's real settings file.
- Landed: PR #130, `test` and `proof` green on run 47078351650.

## 2026-12-03: task 1, D14 in the spec and the config (HORN-157)

- D14 is in the spec, with the two config blocks. `portable.variant` and
  `manufacturing.panel_material` are closed enums in `config_schema.py`, so a
  typo is refused before a run starts; `portable.split_mm` and
  `manufacturing.panel_thickness_mm` are POSITIVE.
- `Params.portable` and `Params.manufacturing` carry the values, and an absent
  `portable.split_mm` becomes half of `horn.length` (749.5 mm on the brief).
- Tests: `tests/test_config.py` (35 passed) and `tools/preflight.py` (ok, 9
  rules, 302 tracked files). RED first: the three new tests failed with
  `unknown section 'portable'` and a missing `params.portable`.

- **batch task1 self-review** (diff against Task 1 and D14): the schema owns
  the enum wording and the dataclasses own the same rule for a caller that
  builds `Params` directly; the two messages name the dotted key. The default
  split is computed once in `build`, not in the geometry code. Ponytail: no
  new module, no second config reader.
- Landed: PR #131, `test` and `proof` green on run 47079115102.

## 2026-12-03: task 2, cut patterns for the mouth pieces (HORN-158)

- `build_section.build_rect` keeps the master's area exactly and takes the
  section-outline aspect morph; `wall_strip` gives the four walls on that
  rectangle; `develop` unrolls a wall along its profile arc length (the wall is
  straight across, so the development is exact); `mouth_pieces` gives the four
  flat walls or the four ls quarters with their mid-plane seams; `throat_sections`
  gives the default ten sections with the last exactly the build rectangle.
- `PortableTransformer` refuses a folded candidate with a straight-master
  message and reports the piece count, area and sheet mass; the orchestrator
  runs it next to the additive and plywood variants.
- `Piece` records `quadrant` (the two signs of the ls corner) so the test pins
  the two mirror pairs instead of assuming four identical pieces.
- Tests: `tests/test_portable_pieces.py` (10 passed) and `tools/preflight.py`
  (ok, 9 rules, 303 tracked files). RED first: `ModuleNotFoundError` for the
  new package.
- **Ruling: the flat pattern is canonical, the quadrant carries the corner.**
  `Strip.half` puts the mid-wall seam at across = 0 and the outer edge at a
  positive across, so a mirror pair cuts one flat shape twice; the `quadrant`
  signs record which 3-D corner each piece fills. Cost if wrong: a shop that
  wants a handedness printed on the sheet loses it, which a flat sheet does not
  need.
- **Ruling: the throat stations use the build rectangle's area and aspect.**
  `meshbuild` already sweeps rectangular rings, and the build-rect aspect is the
  same section_outline morph as the master, so the split is continuous in area
  and aspect; only the soft corners are sharp from the throat on. Cost if wrong:
  the printed throat's corners are sharper than the acoustic master, which the
  1-D result does not see.

- **batch task2 self-review** (diff against Task 2 and D14): the development is
  exact by construction (straight generators), the ls seam sits at zero across,
  and the area test uses an independent 4001-station surface integral. The
  transformer refuses a folded family before it touches the geometry, and the
  orchestrator passes the config values once. Ponytail: no nesting optimisation,
  no second mesh writer, no per-piece class hierarchy.

## 2026-12-03: task 3, what a smaller mouth costs (HORN-159)

- The brief's fixed flare: `hornflow/theory.py:359` uses `target.fc` when it is
  set, `Design.__post_init__` (`hornflow/theory.py:77`) overwrites the mouth
  radius from that flare, and `hornflow/theory.py:413` only warns. `mouth_options`
  works on a copy with `fc = None`, so the flare follows from throat, mouth and
  length and the brief is untouched.
- **Ruling: the plan's expected direction is wrong for the exponential profile.**
  With the same length and throat, `m = ln(Sm/St)/L`, so a smaller mouth lowers
  the flare: 62.0, 56.8 and 51.5 Hz for 1.60, 1.20 and 0.90 m2. At 2.83 V the
  1-D mean SPL at 60-70 Hz is 100.76, 101.43 and 102.11 dB, so it rises slightly
  rather than falls. D14.5 asks for the sound cost, not a sign, so the tests pin
  the model and say why. Cost if wrong: the owner reads a smaller mouth as not
  losing low bass in the 1-D model; a 3-D check is the next evidence and is
  backlog.
- Tests: `tests/test_portable_mouth_size.py` (5 passed) and `tools/preflight.py`
  (ok, 9 rules, 303 tracked files). RED first: `ModuleNotFoundError`.

- **batch task3 self-review** (diff against Task 3 and D14): one module, one
  dataclass, one copy of the params per option; the brief comparison is the
  option nearest the brief's area, so the 1.60 row is exactly zero. Ponytail: no
  new SPL model, no second simulation, no stored brief.
- Landed: PR #133, `test` and `proof` green on run 47081579942. The rebase
  onto Task 2 resolved the `portable/__init__.py` add/add by keeping both sets
  of exports.

## 2026-12-03: task 4, exports and the piece list (HORN-160)

- `build.write_dxf` keeps its signature and writes R12 (AC1009), one LINE per
  segment, mm; `tests/test_theory.py` pins the new format.
- `portable/report.py` writes the run folder (one DXF per piece for both
  variants, `pieces.csv`, one STL per throat section, `mouth_options.csv`) and
  the Results-tab block. The Results tab gets one "Portable build" section.
- Tests: `tests/test_portable_report.py` (6 passed, including the browser DOM
  check), `tests/test_theory.py` (23 passed), the `view_tables_match_state` test,
  and `tools/task ship` (88 passed in 40.78 s). RED first: `ImportError` for
  `report`.
- **Ruling: the per-section throat STL is a planning shell.** Each STL is the
  two-station rectangle tube between consecutive `throat_sections`, not the final
  telescoping joint; D14.6 puts the joint design in the backlog. Cost if wrong:
  the printed throat's real segmentation and joints are not represented yet.
- **Ruling: the Results block lives in `state.extra["portable"]`.** The state
  reader keeps unknown top-level keys in `extra` and writes them back, so no
  schema migration is needed for one UI block. Cost if wrong: a later schema
  cleanup promotes it to a field.

- **batch task4 self-review** (diff against Task 4 and D14): the DXF writer keeps
  its signature and one test parses the LINEs back to the input points; the
  piece CSV carries the sheet-only mass and the ribs note; the UI section reuses
  `table-box`, `tbl`, `chart-title` and `muted`, so no new token or colour. The
  portable block carries its own labels and the 1-D note. Ponytail: no new DXF
  module, no new CSS, no new state field.
- **The full suite found an auto-length brief.** `tests/test_pipeline.py::
  test_auto_limits_are_never_reported_as_a_fixed_zero` ran a brief whose
  `horn.length` is auto: the config leaves `params.horn.length` None and only
  the solved master knows the length, so the report raised. `mouth_options` now
  takes `length_m`, the report passes `master.length`, and the regression test
  `test_auto_length_is_taken_from_the_master` pins it (RED: `TypeError`, GREEN:
  62.0 Hz).
- **Ruling: the view emits `tables["portable"]` only when the run has one.** The
  existing app-view table test then stays untouched, and the Results section is
  absent on a run that never wrote the block. Cost if wrong: a caller expecting
  the key to always exist gets no key on an older run, which is what `None`
  meant anyway.

## 2026-12-03: task 5, the phase close (HORN-161)

- This file is the phase ledger copied into the plans directory. The final
  review prompt and `HANDOFF.md` are untracked; the backlog is HORN-162 to
  HORN-169, each labelled `later` and each saying "build only if the prototype
  shows it is needed". HORN-40, the plywood deferral, stays as it was.
- Phase 4 ship PRs: #130, #131, #132, #133, #134 and this ledger's pull request;
  each landed with `test` and `proof` green.
- **batch task5 self-review**: this pull request changes only the ledger; the
  code PRs it records are already on `main`, and no test or production file is
  touched.
