# Phase 2: Interactive Bending Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (Cline) or
> superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the owner bend a horn's centreline in the local app: drag a bend or type its
angle and radius, see the box, the clearances, the bend risk, the panel count and the mass
update live, and save the bend as a fold candidate that starts a real run.

**Architecture:**
- **One path description:** `hornflow/fold/path_spec.py` defines `PathSpec` (legs and arcs)
  and turns it into the centreline the whole pipeline already uses. The straight, J, U and
  serpentine generators become presets of it, so there is no second geometry path.
- **The model owns the checks:** `hornflow/fold/live.py` answers a `LiveReport` (box,
  clearances, self-intersection, per-bend risk, panel count, estimated mass) in Python, from
  the realised geometry, not from the target area law.
- **The browser only draws and posts:** `hornflow/viz/viewer/ui/bend.js` sends a `PathSpec`
  and renders the reply. Drag handles come from Three.js r128 `TransformControls`, vendored
  like the other modules, with no build step.
- **No new dependency.**

**Tech Stack:** Python 3.10 to 3.12, numpy; vanilla JS (ES5 style) plus the vendored
Three.js r128; pytest; the existing Chrome DOM tests run in CI.

**Spec:**
- `docs/superpowers/specs/2026-11-26-hornflow-roadmap-design.md` (goal 5; decisions D3 and
  D6; D12 desktop only).
- Roadmap: `docs/superpowers/plans/2026-11-26-hornflow-roadmap.md` (Phase 2 outline, Tasks
  2.1 to 2.7).
- Audit: `docs/audit/2026-11-26-hornflow-audit.md` (P2, U5).
- Mockup: `docs/ui/mockups/02-viewer-bend.html`.
- Phase 1 plan, for the shape of this one:
  `docs/superpowers/plans/2026-11-30-phase1-bench-diary-honesty.md`.

## Global Constraints

- **Starting point:** Phase 1 is merged. Before Task 2.1, confirm on `main`:
  `fold/base.py` `sections_along`, `fold/evaluate.py` `FoldEvaluator`, `fold/generators.py`,
  `workflow/orchestrator.py` fold choice, and `app/preview.py` `SLIDERS`. If a name differs,
  use the merged name and record it in the ledger.
- **One writer each:** every `state.json` write goes through `hornflow/io/state_store.py`;
  run inputs are read through `run_input_path` / `run_params`; definitions through
  `config.load` (strict).
- **The browser never computes physics, verdicts or completion** (ADR-0013, ADR-0014). The
  bend editor sends a path and draws the model's reply; a test pins it for `bend.js`.
- **Excursion conversions** stay in `hornflow/domain/excursion.py`.
- **Evidence labels** come from the view model; the 1-D curve is labelled "unchanged by
  bending (1-D model)" until Phase 3 has `BEM_HEADLESS`.
- **D6 and the existing limits:** `limits.max_outside_depth_mm` is the outside size of the
  finished horn (box depth when folded); `bbox_m` is compared with it directly, and the
  centreline length is reported beside it, never substituted for it.
  `limits.min_bend_radius_m` is the bend limit, and it already exists: `fold/generators.py`
  line 40, `fold/evaluate.py` line 57, and the CLI's `--min-bend-radius-m`. The plan uses
  those two keys and introduces no `transport.*` key.
- **D12:** desktop only, 1280, 1440 and 1920 px. No phone or tablet layout, test or
  screenshot.
- **No absolute paths** in code or generated files. **No em dashes or en dashes.**
- **Tests and checks:** `tools/check.sh --fast` in the loop, `tools/check.sh` and
  `tools/revert_proof.py` before each push. `tools/check.sh` puts the browser on `PATH` and
  fails without one: a DOM test that skips is not a pass, and `revert_proof` learns the same
  rule in batch 0 (HORN-100).
- **UI work:** read `.cline/skills/hornflow-ui/SKILL.md` first; section 9 (visual check) and
  section 10 (checklist) are part of every UI pull request.


## Design calls made in this plan (owner may override)

1. **`PathSpec` replaces the generators' private path building.** `Leg(length_m)` and
   `Arc(radius_m, angle_deg, plane_deg)` describe a path; `to_centreline(total_length_m)`
   builds it and the last leg absorbs the difference, so the total length is exact
   (ADR-0007). The straight, J, U and serpentine generators call it with their own presets,
   and their output is unchanged (the baseline test proves it).
   Cost if wrong: a generator that needs a shape `PathSpec` cannot express has to grow a new
   primitive.
2. **The live checks measure the realised geometry.** `realised_area` samples the generated
   wall polygons; the comparison with the master law is a measurement, not a restatement.
   Cost if wrong: a slightly slower check per drag step.
3. **A bend preview is a preview, not a run.** `POST /api/bend/preview` persists nothing and
   starts nothing; "Save as fold candidate" is the only path to a run, through the existing
   variant / freeze route. Cost if wrong: the owner must press Save to keep a bend.
4. **The editor is a mode on the Viewer tab, not a new tab.** The mockup draws a toolbar
   with "Edit bends" over the 3-D view; a separate tab would duplicate the scene. Cost if
   wrong: the Viewer tab grows a side panel.
5. **Bend risk is banded from the radius ratio** (`radius / hydraulic radius`), with the
   thresholds in one module and shown with the numbers that produced them. The band is an
   `ANALYTICAL_ESTIMATE` and never claims a BEM result. Cost if wrong: a band that reads too
   optimistic, which the "needs a 3-D check" badge bounds.
6. **Selection follows D3:** among the folds that fit the size limits the lowest bend risk
   wins, and compactness only breaks ties; a tie is shown as a tie. Cost if wrong: a slightly
   larger box than "most compact" would choose.

## Review Focus

1. **A bend that pinches the area law:** the live report and the pipeline both fail it, and
   the failure names `area_law_rms`, not a pass. Test in Task 2.1:
   `test_a_pinched_bend_fails_the_area_law`.
2. **Many fast drags:** an older answer never overwrites a newer one, and an answer for the
   previous run never paints. Test in Task 2.6: `test_bend_ignores_a_stale_answer`.
3. **A run in progress, or an unreadable state, while bending:** the endpoint refuses with a
   structured error and the editor stays usable. Test in Task 2.5:
   `test_bend_preview_refuses_a_run_in_progress`.
4. **Four u_fold radii, one id (U5):** each candidate gets its own id, and an older
   annotation maps through the migration note. Test in Task 2.2:
   `test_fold_ids_differ_when_only_the_bend_radius_changes`.
5. **A bent design shown as acoustically known:** the curve is labelled unchanged by
   bending, and the panel says a 3-D check is needed. Test in Task 2.7:
   `test_bending_is_labelled_unchanged_in_one_dimension`.

## Batches

| Batch | Tasks | Branching |
|---|---|---|
| 0 | 0.1, 0.2, 0.3, 0.4, 0.5 | Phase 1 polish; one PR each, all from main, merged before batch A starts |
| A | 2.1, 2.2, 2.3 | all from main; each touches a different module |
| B | 2.4, 2.5, 2.6 | 2.4 from main; 2.5 stacks on 2.4 (2.3 is on main after batch A); 2.6 stacks on 2.5 |
| C | 2.7 | from main, after B is merged |

| Task | Jira | One line |
|---|---|---|
| 0.1 | HORN-100 | `revert_proof` fails a run in which a target test skipped |
| 0.2 | HORN-102 | the diary overlay names its axes, its A and B, and its drive |
| 0.3 | HORN-103 | the bench mouth area reads in m2 above 1 m2, with the unbuildable note |
| 0.4 | HORN-104 | no unit under "Not run yet" |
| 0.5 | HORN-105 | the Tune selects use the design tokens |
| 2.1 | HORN-92 | the area law is measured from the walls, not restated |
| 2.2 | HORN-93 | a fold id names the geometry that made it, and reads |
| 2.3 | HORN-94 | one `PathSpec` for every generator and every bend |
| 2.4 | HORN-95 | live checks inside 250 ms, selection by bend risk (D3, D6) |
| 2.5 | HORN-96 | the bend preview endpoint (report and GLB), and the saved path |
| 2.6 | HORN-97 | the bend editor on the Viewer tab |
| 2.7 | HORN-98 | a bent curve says it is a 1-D result |

---

## Batch 0: Phase 1 polish

Five small pull requests, one issue each, all merged before task 2.1 starts. They close what
the review of this plan found in Phase 1's screens. None of them changes a computed number.

### Task 0.1: `revert_proof` fails when a target test skips HORN-100

**Files:** `tools/revert_proof.py`, `tests/test_revert_proof.py`

**Interfaces:** each candidate runs with `-rs`; a node that reports `SKIPPED` is printed as
`revert_proof: test X did not run without the change` and the tool exits 1. A skip is not
evidence that the change was unnecessary.

- [ ] **Step 1:** A failing test that builds a test file whose test skips (`pytest.skip` when
  a marker is absent) and asserts the tool reports it as not run, not as passed.
- [ ] **Step 2:** Run it; expect the tool to call it a pass.
- [ ] **Step 3:** Parse the skip lines and fail the run.
- [ ] **Step 4:** `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-100 fix(tools): a skipped target test fails the revert proof`.

### Task 0.2: the diary overlay names its axes, its A and B, and its drive HORN-102

**Files:** `hornflow/app/diary.py`, `hornflow/viz/viewer/ui/diary.js`,
`tests/test_diary.py`, `tests/test_workflow_ui.py`

**Interfaces:** `overlay()` returns `title`, `x_label: "Frequency (Hz)"`,
`y_label: "Level (dB)"`, and per series `label` (the run's label), `drive_vrms` and
`distance_m`. The title says the drive and the distance the curves were solved at, for
example "Level at 24 V rms, 1 m"; the rows keep their own 2.83 V and say so.

- [ ] **Step 1:** Failing tests: the payload names the drive and the distance; a DOM test
  reads the title, both axis labels and an A/B legend in the pane.
- [ ] **Step 2:** Run; expect no such keys.
- [ ] **Step 3:** Implement in the model and the renderer.
- [ ] **Step 4:** `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-102 fix(diary): the overlay says what it plots and at what drive`.

### Task 0.3: the bench mouth area in m2, and the unbuildable note HORN-103

**Files:** `hornflow/app/preview.py`, `hornflow/viz/viewer/ui/bench.js`,
`tests/test_preview.py`, `tests/test_workflow_ui.py`

**Interfaces:** `derived.mouth_area_buildable: bool`, decided by the model (a positive mouth
area inside the limits); the readout prints m2 above 1 m2 and cm2 below it, as the UI skill
says, and a false flag prints "unbuildable" with the reason.

- [ ] **Step 1:** Failing tests: the unit switches at 1 m2; a false flag prints the note.
- [ ] **Step 2:** Run; expect cm2 at every size and no note.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-103 fix(bench): the mouth area in m2, and a word when it cannot be built`.

### Task 0.4: no unit under "Not run yet" HORN-104

**Files:** `hornflow/viz/viewer/ui/results.js`, `tests/test_workflow_ui.py`

**Interfaces:** a missing value renders `item.text` and no `tile-unit` line; a value keeps
its unit; the badge stays absent.

- [ ] **Step 1:** Failing test: the 3-D tile has "Not run yet", no `tile-unit` and no chip;
  the mean-level tile keeps its "dB".
- [ ] **Step 2:** Run; expect the unit under the text.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-104 fix(ui): a value that does not exist carries no unit`.

### Task 0.5: the Tune selects use the tokens HORN-105

**Files:** `hornflow/viz/viewer/ui/app.css`, `tests/test_ui_tokens.py`

**Interfaces:** `select` reads `--bg`, `--text`, `--border`, `--radius-control`, the control
height and a `--focus` ring; no colour literal.

- [ ] **Step 1:** Failing static test: the CSS carries the select rule with those tokens.
- [ ] **Step 2:** Run; expect no rule.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-105 fix(ui): the Tune selects are controls, not browser defaults`.

---


### Task 2.1: Non-circular fold validation (audit P2) HORN-92

**Files:**
- Create: `hornflow/fold/realised.py`
- Modify: `hornflow/fold/evaluate.py`
- Test: `tests/test_fold_evaluate.py`

**Interfaces:**
- **Consumes:** the centreline and the wall polygons a generator returns.
- **Produces:**
  - `realised_area(centreline, walls) -> np.ndarray`: the cross-section area at every
    station, measured from the generated walls.
  - `AREA_LAW_TOLERANCE = 0.05`; a worst station above it fails with
    `category="GEOMETRY"` and a message naming the station, the realised area and the law.
  - `FoldCandidate` gains `area_law_max_rel`; `area_law_rms` is computed from the realised
    measurement.

- [ ] **Step 1: Write the failing tests**
  - `test_a_pinched_bend_fails_the_area_law`: squeeze one bend's walls to 60 percent and
    require a `GEOMETRY` failure naming `area_law_rms`.
  - `test_a_clean_fold_reports_a_small_realised_rms`: the JBL U fold stays at or below 1e-3.
- [ ] **Step 2:** Run both. Expected: the pinched one passes today (rms 0.0), so it fails.
- [ ] **Step 3:** Implement `realised.py` and the comparison.
- [ ] **Step 4:** Run `tests/test_fold_evaluate.py` and `tests/test_pipeline.py`, then
  `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-92 fix(fold): measure the realised area, not the target law`.

### Task 2.2: Fold ids include every generator parameter (audit U5) HORN-93

**Files:**
- Modify: `hornflow/fold/evaluate.py` (the id function)
- Modify: `docs/migration-notes.md`
- Test: `tests/test_fold_evaluate.py`

**Interfaces:**
- **Produces:** `fold_id(candidate) -> str`: the geometry only, readable plus a short hash:
  `<family>-r<radius>-<angle>-<hash>`, for example `u_fold-r0.10-180-ab12`. It names the
  family, the wall and every bend (radius, angle, plane, position), and nothing else: two
  candidates that differ only in bend radius differ in id, and two identical geometries get
  the same id whatever limits produced them.
- Old ids stay readable; the migration note says why the id changed and that no number moved.

- [ ] **Step 1: Write the failing tests**
  - `test_fold_ids_differ_when_only_the_bend_radius_changes`: radii 0.05, 0.10, 0.20 and
    0.33 give four ids;
  - `test_a_fold_id_reads_as_its_geometry`: the shape above, with the family, the first bend
    radius and angle legible;
  - `test_a_fold_id_ignores_the_limits_that_made_it`: the same candidate under two limit
    sets has one id.
- [ ] **Step 2:** Run them. Expected: one id for the four radii, no readable shape.
- [ ] **Step 3:** Implement the readable id and the migration note.
- [ ] **Step 4:** Run `tests/test_fold_evaluate.py`, then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-93 fix(fold): a fold id names its geometry and reads like it`.

### Task 2.3: One path specification for every bend HORN-94

**Files:**
- Create: `hornflow/fold/path_spec.py`
- Modify: `hornflow/fold/generators.py` (presets)
- Test: `tests/test_path_spec.py`

**Interfaces:**
- **Produces:**
  - `Leg(length_m)`, `Arc(radius_m, angle_deg, plane_deg)`, `PathSpec(parts)`.
  - `PathSpec.to_centreline(total_length_m) -> Centreline`: the last leg absorbs the
    length difference, so the arc length is exactly `total_length_m` (ADR-0007).
  - `PathSpec.to_dict()` / `PathSpec.from_dict()` for the API and the brief.
  - Presets `PathSpec.straight(...)`, `PathSpec.u_fold(...)`, `PathSpec.j_fold(...)`,
    `PathSpec.serpentine(...)`.
  - `bounds_ok(spec, limits) -> list[str]`: arc radii against `limits.min_bend_radius_m`
    (already in `fold/generators.py` and `fold/evaluate.py`) and the box against
    `limits.max_outside_depth_mm` (D6, written by Phase 1 Task 10), each message naming both
    numbers. No `transport.*` key.
- [ ] **Step 1: Write the failing tests**
  - `test_the_centreline_length_is_exact_for_any_radius_and_angle`;
  - `test_the_u_fold_preset_matches_the_generator_it_replaces` (stations to 1e-9);
  - `test_a_depth_budget_rejects_a_path_whose_box_is_deeper`.
- [ ] **Step 2:** Run. Expected: ImportError.
- [ ] **Step 3:** Implement; move the generators onto the presets without changing output.
- [ ] **Step 4:** Run `tests/test_path_spec.py`, `tests/test_pipeline.py`, then
  `tools/check.sh`. The baseline must be untouched.
- [ ] **Step 5:** Commit `HORN-94 feat(fold): one path specification for every bend`.

---


### Task 2.4: Live fold checks, selection by bend risk (D3, D6) HORN-95

**Files:**
- Create: `hornflow/fold/live.py`
- Modify: `hornflow/workflow/orchestrator.py` (selection and the recorded limits)
- Test: `tests/test_fold_live.py`, `tests/test_pipeline.py`

**Interfaces:**
- **Produces:**
  - `check_path(spec, master, limits) -> LiveReport` with `bbox_m`, `clearance_ok`,
    `self_intersection`, `bends[i] = {index, angle_deg, radius_m, risk, radius_ratio}`,
    `min_radius_ok`, `panel_count`, `est_mass_kg`, `centreline_length_m`, `depth_limit_mm`
    (from `limits.max_outside_depth_mm`), `fits_depth`, `evidence: "ANALYTICAL_ESTIMATE"`.
  - `risk` is one of `low`, `medium`, `high`, from `radius / hydraulic_radius`, with the
    thresholds as module constants.
  - `choose_fold(candidates, limits) -> dict`: D3, the lowest worst-bend risk among the folds
    that fit the size limits (`fits_depth` from `limits.max_outside_depth_mm`, and
    `bounds_ok` against `limits.min_bend_radius_m`), compactness only breaking a tie, and
    `tie: True` when the top two are equal within `RISK_TIE_EPSILON`.
  - The orchestrator records `run.inputs.limits.max_outside_depth_mm` and the chosen
    candidate's `area_law_rms`, `worst_risk` and `tie` in `state.json`.
- **D3 moves the JBL baseline.** The JBL example's fold choice changes: today it is the most
  compact package, and with D3 it is the fold with the lowest worst-bend risk among those
  that fit. The test asserts the new choice and the reason (the risk numbers and the fits),
  and `docs/migration-notes.md` records that the JBL baseline's chosen fold changed and why.
- [ ] **Step 1: Write the failing tests**
  - `test_a_pinched_path_is_refused_by_the_live_check`;
  - `test_the_jbl_u_fold_answers_within_250_ms`: median of 5 calls after one warm-up, the
    median printed; the assertion is 250 ms, and 50 ms is the target the pull request
    reports;
  - `test_two_folds_with_equal_risk_are_reported_as_a_tie`;
  - `test_selection_names_the_depth_budget_when_no_fold_fits`;
  - `test_d3_changes_the_jbl_fold_choice`: the chosen id, its worst risk and the folds it
    beat, with the reason in the assertion message.
- [ ] **Step 2:** Run. Expected: ImportError, then failures.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the five, `tests/test_pipeline.py`, then `tools/check.sh`; the baseline
  change is stated in the pull request with its numbers.
- [ ] **Step 5:** Commit `HORN-95 feat(fold): live checks, and bend risk picks the fold`.


### Task 2.5: Bend preview endpoint HORN-96

**Files:**
- Create: `hornflow/app/bend.py`
- Modify: `hornflow/app/actions.py` (`bend_preview`, and `save_bend` through the brief
  store), `hornflow/app/server.py` (`POST /api/bend/preview`, and the folder the save
  writes), `hornflow/app/view.py` (`view["bend"]` with the run's path spec and limits),
  `hornflow/config_schema.py` (`fold.path_spec`), `hornflow/workflow/orchestrator.py` (build
  the saved path as a fold candidate)
- Test: `tests/test_bend.py`, `tests/test_app_api.py`, `tests/test_pipeline.py`
- **Stacks on task 2.4 only.** Task 2.3 is on `main` after batch A; this branch takes `main`
  and 2.4.

**Interfaces:**
- **Consumes:** `check_path`, `PathSpec.from_dict`, the existing GLB writer, the run lock,
  `BriefStore.write_variant`.
- **Produces:**
  - `bend_preview(run_dir, state, path_spec) -> dict`: `{"report", "glb_base64",
    "path_spec", "elapsed_ms"}`, from the run's own definition through `run_input_path` /
    `run_params`.
  - `ApiError("bad_path", 400, field=...)` for a malformed spec or an unknown key; 409
    `run_in_progress` and 409 `state_unreadable`.
  - The route requires `run_id` and passes the guard like every other POST.
  - It writes nothing: the test hashes the run folder before and after.
  - **A definition may carry the saved path.** `fold.path_spec` is a strict config key:
    `config.load` accepts it as a `PathSpec` mapping (`{"parts": [{"leg_m": ...} |
    {"radius_m": ..., "angle_deg": ..., "plane_deg": ...}]}`), refuses an unknown key inside
    it, and `config_schema.KNOWN_KEYS` lists it. "Save as fold candidate" writes it through
    `BriefStore.write_variant`, so the variant is a normal definition with a `fold` block.
  - **The orchestrator builds the saved path** as a fold candidate beside the generator
    presets, and it competes under D3 like them; the run's `state.fold_candidates` carries it
    with its id and its live-check numbers, and the chosen fold is the saved path when it
    wins.
- [ ] **Step 1: Write the failing tests**
  - `test_bend_preview_returns_the_report_and_a_glb_and_writes_nothing`;
  - `test_bend_preview_refuses_a_run_in_progress`;
  - `test_bend_preview_rejects_an_unknown_key_in_the_path`;
  - `test_a_definition_with_fold_path_spec_loads_and_an_unknown_key_is_refused`;
  - `test_a_saved_path_spec_produces_a_run_whose_chosen_fold_has_that_path`.
- [ ] **Step 2:** Run. Expected: 404 and errors, then the config refusal missing.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `tests/test_bend.py`, `tests/test_app_api.py`, `tests/test_pipeline.py`,
  then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-96 feat(app): a bend preview, and a saved path a run can start from`.

### Task 2.6: The bend editor on the Viewer tab HORN-97

**Files:**
- Create: `hornflow/viz/viewer/ui/bend.js`,
  `hornflow/viz/viewer/vendor/TransformControls.js` (r128, same release as the other vendored
  modules)
- Modify: `hornflow/viz/viewer/index.html`, `hornflow/viz/viewer/ui/app.js` (the Viewer tab
  hands the scene to the editor), `hornflow/viz/viewer/ui/app.css`
- Test: `tests/test_workflow_ui.py`

**Interfaces:**
- **Consumes:** `view.bend`, `POST /api/bend/preview`, the tab registry from Phase 1.
- **Produces:**
  - the toolbar of mockup 02: Orbit, Cutaway, Dimensions, Edit bends, and the presets
    Straight, J, U, S;
  - one drag handle per bend, and the angle, radius and position sliders with readouts;
  - the Live checks block (area law, wall clearance, self-intersection, bend risk, outside
    size, panels and mass), all from the report;
  - the box outline with its dimensions and the "needs a 3-D check" note;
  - "Save as fold candidate" posts through the existing variant route and starts a run;
  - a 150 ms debounce and a sequence guard: an older answer never paints, and neither does
    an answer for the previous run.
- [ ] **Step 1: Write the failing tests** (DOM, a fake `/api/bend/preview`)
  - `test_the_viewer_offers_the_bend_editor_and_draws_the_live_checks`;
  - `test_bend_ignores_a_stale_answer` (two drags, the older answer released last, with the
    `#bend-done` marker discipline HORN-91 installed for the bench);
  - `test_bend_editor_never_computes_physics` (static: no `Math.sqrt`, `Math.pow`, `20 *`).
- [ ] **Step 2:** Run. Expected: fail.
- [ ] **Step 3:** Implement. The editor sends a path and draws the reply; no geometry
  arithmetic in JS beyond placing the handles at the model's points.
- [ ] **Step 4:** Run `tests/test_workflow_ui.py`, then `tools/shoot_ui.sh` and the UI skill
  section 9 (each screenshot next to `02-viewer-bend.html`, one line per region in the pull
  request), then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-97 feat(ui): bend the horn in the viewer`.


### Task 2.7: A bent design says its curve is 1-D unchanged HORN-98

**Files:**
- Modify: `hornflow/app/view.py`, `hornflow/app/curves.py`,
  `hornflow/viz/viewer/ui/results.js`, `hornflow/viz/viewer/ui/bench.js`
- Test: `tests/test_app_view.py`, `tests/test_workflow_ui.py`

**Interfaces:**
- **Produces:**
  - `view["acoustics"] = {"bent": bool, "label": "unchanged by bending (1-D model)" | null,
    "needs_3d": bool, "reason": str | null, "evidence": "ANALYTICAL_ESTIMATE"}`.
  - `needs_3d` is true when any bend's risk is `medium` or `high`, and stays true until the
    run has a `BEM_HEADLESS` result.
  - The Results and Bench charts print the label and the badge; no wording in JS.
- [ ] **Step 1: Write the failing tests**
  - `test_bending_is_labelled_unchanged_in_one_dimension` (a bent run's view says it, a
    straight run's does not);
  - `test_a_medium_risk_bend_needs_a_three_dimensional_check` (and a low one does not);
  - a DOM test that the Results pane shows both strings.
- [ ] **Step 2:** Run. Expected: fail (no key).
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the three, then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-98 feat(view): a bent curve says it is a 1-D result`.

---

## How this phase runs (one prompt)

Give the session this section and the plan; it needs nothing else.

1. **Batches of three or four tasks.** Batch 0 is the five Phase 1 polish tasks (0.1 to
   0.5); batch A is 2.1, 2.2, 2.3; batch B is 2.4, 2.5, 2.6; batch C is 2.7. Batch 0 is merged
   before any Phase 2 code starts. One Jira issue, one branch `<type>/HORN-<n>-<slug>` from the latest `main`
   (or from the branch it stacks on), and one pull request per task, titled with the key.
2. **After each batch, a self-review in a NEW Cline task.** Hand that task only the diff
   (`git diff <base>...<branch>`), the plan tasks a batch covers and the spec section; use
   the `new_task` tool. Fix every real finding, then run `tools/check.sh` and
   `tools/revert_proof.py` on the batch's last branch, and merge each pull request when its
   CI is green. No code merge before its batch review is answered. Run
   `tools/revert_proof.py` with the browser on `PATH`; after batch 0 a skipped target test
   fails the proof instead of passing it (HORN-100).
3. **UI tasks follow the `hornflow-ui` skill.** Task 2.6 is a UI task: read
   `.cline/skills/hornflow-ui/SKILL.md` first; section 9 (screenshots from the live app, one
   line per region next to the mockup) and section 10 (the reviewer's checklist) are part of
   its pull request.
4. **Start a new Cline task when the context passes about half**, and at every batch
   boundary. The handover is `HANDOFF.md`: at most 30 lines, the next step and the open pull
   requests. Jira carries the status.
5. **At most six unmerged pull requests.** Stop only for a login or for an owner decision;
   record every other judgment as a ruling in the local ledger.
6. **The phase ends** with `tools/check.sh` on `main`, fresh screenshots at 1440 px from the
   live app, and a whole-phase review prompt for the owner: tasks 2.1 to 2.7 against this
   plan, mockup `02-viewer-bend`, decisions D3, D6 and D12, and the owner's click-through
   checklist.

