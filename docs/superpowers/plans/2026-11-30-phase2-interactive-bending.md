# Phase 2: Interactive Bending Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (Cline) or
> superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the owner bend a horn's centreline in the local app: drag a bend or type its
angle and radius, see the box, the clearances, the bend risk, the panel count and the mass
update live, and save the bend as a fold candidate that starts a real run.

**Architecture:**
- **One path description:** `hornflow/fold/path_spec.py` defines `PathSpec` (legs and arcs)
  and turns it into the centreline the whole pipeline already uses. The J, U and serpentine
  generators become presets of it, so there is no second geometry path.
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
- **D6:** `transport.max_depth_mm` limits the outside size of the finished horn (box depth
  when folded). `bbox_m` is compared with it directly; the centreline length is reported
  beside it, never substituted for it.
- **D12:** desktop only, 1280, 1440 and 1920 px. No phone or tablet layout, test or
  screenshot.
- **No absolute paths** in code or generated files. **No em dashes or en dashes.**
- **Tests and checks:** `tools/check.sh --fast` in the loop, `tools/check.sh` and
  `tools/revert_proof.py` before each push. Chrome DOM tests skip locally without Chrome and
  run in CI.
- **UI work:** read `.cline/skills/hornflow-ui/SKILL.md` first; section 9 (visual check) and
  section 10 (checklist) are part of every UI pull request.


## Design calls made in this plan (owner may override)

1. **`PathSpec` replaces the generators' private path building.** `Leg(length_m)` and
   `Arc(radius_m, angle_deg, plane_deg)` describe a path; `to_centreline(total_length_m)`
   builds it and the last leg absorbs the difference, so the total length is exact
   (ADR-0007). The J, U and serpentine generators call it with their own presets, and their
   output is unchanged (the baseline test proves it).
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
| A | 2.1, 2.2, 2.3 | all from main; each touches a different module |
| B | 2.4, 2.5, 2.6 | 2.4 from main; 2.5 stacks on 2.3 and 2.4; 2.6 stacks on 2.5 |
| C | 2.7 | from main, after B is merged |

| Task | Jira | One line |
|---|---|---|
| 2.1 | HORN-92 | the area law is measured from the walls, not restated |
| 2.2 | HORN-93 | a fold id names the radius and angle that made it |
| 2.3 | HORN-94 | one `PathSpec` for every generator and every bend |
| 2.4 | HORN-95 | live checks in 50 ms, selection by bend risk (D3, D6) |
| 2.5 | HORN-96 | the bend preview endpoint (report and GLB) |
| 2.6 | HORN-97 | the bend editor on the Viewer tab |
| 2.7 | HORN-98 | a bent curve says it is a 1-D result |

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
- **Produces:** `fold_id(candidate) -> str`: a hash of the generator name, the wall, every
  bend (radius, angle, plane, position) and the packaging limits, sorted, so two candidates
  that differ only in bend radius differ in id.
- Old ids stay readable; the migration note says why the id changed and that no number moved.

- [ ] **Step 1: Write the failing test**
  - `test_fold_ids_differ_when_only_the_bend_radius_changes`: radii 0.05, 0.10, 0.20 and
    0.33 give four ids.
- [ ] **Step 2:** Run it. Expected: one id for all four.
- [ ] **Step 3:** Implement the hash and the migration note.
- [ ] **Step 4:** Run `tests/test_fold_evaluate.py`, then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-93 fix(fold): an id names every parameter that made it`.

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
  - Presets `PathSpec.u_fold(...)`, `PathSpec.j_fold(...)`, `PathSpec.serpentine(...)`.
  - `bounds_ok(spec, limits) -> list[str]`: arc radii against
    `transport.min_bend_radius_mm` (new, default five wall thicknesses) and the box against
    `transport.max_depth_mm` (D6), each message naming both numbers.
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
    `min_radius_ok`, `panel_count`, `est_mass_kg`, `centreline_length_m`, `depth_limit_mm`,
    `fits_depth`, `evidence: "ANALYTICAL_ESTIMATE"`.
  - `risk` is one of `low`, `medium`, `high`, from `radius / hydraulic_radius`, with the
    thresholds as module constants.
  - `choose_fold(candidates, limits) -> dict`: D3, the lowest worst-bend risk among the folds
    that fit the size limits (`fits_depth` and `bounds_ok`), compactness only breaking a tie,
    and `tie: True` when the top two are equal within `RISK_TIE_EPSILON`.
  - The orchestrator records `run.inputs.limits.max_outside_depth_mm` and the chosen
    candidate's `area_law_rms`, `worst_risk` and `tie` in `state.json`.
- [ ] **Step 1: Write the failing tests**
  - `test_a_pinched_path_is_refused_by_the_live_check`;
  - `test_the_jbl_u_fold_answers_within_50_ms` (median of 5 after one warm-up);
  - `test_two_folds_with_equal_risk_are_reported_as_a_tie`;
  - `test_selection_names_the_depth_budget_when_no_fold_fits`.
- [ ] **Step 2:** Run. Expected: ImportError, then failures.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the four, `tests/test_pipeline.py`, then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-95 feat(fold): live checks, and bend risk picks the fold`.


### Task 2.5: Bend preview endpoint HORN-96

**Files:**
- Create: `hornflow/app/bend.py`
- Modify: `hornflow/app/actions.py` (`bend_preview`), `hornflow/app/server.py`
  (`POST /api/bend/preview`), `hornflow/app/view.py` (`view["bend"]` with the run's path
  spec and limits)
- Test: `tests/test_bend.py`, `tests/test_app_api.py`

**Interfaces:**
- **Consumes:** `check_path`, `PathSpec.from_dict`, the existing GLB writer, the run lock.
- **Produces:**
  - `bend_preview(run_dir, state, path_spec) -> dict`: `{"report", "glb_base64",
    "path_spec", "elapsed_ms"}`, from the run's own definition through `run_input_path` /
    `run_params`.
  - `ApiError("bad_path", 400, field=...)` for a malformed spec or an unknown key; 409
    `run_in_progress` and 409 `state_unreadable`.
  - The route requires `run_id` and passes the guard like every other POST.
  - It writes nothing: the test hashes the run folder before and after.
- [ ] **Step 1: Write the failing tests**
  - `test_bend_preview_returns_the_report_and_a_glb_and_writes_nothing`;
  - `test_bend_preview_refuses_a_run_in_progress`;
  - `test_bend_preview_rejects_an_unknown_key_in_the_path`.
- [ ] **Step 2:** Run. Expected: 404 and errors.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `tests/test_bend.py`, `tests/test_app_api.py`, then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-96 feat(app): a bend preview that computes in the model`.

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

1. **Batches of three or four tasks.** Batch A is 2.1, 2.2, 2.3; batch B is 2.4, 2.5, 2.6;
   batch C is 2.7. One Jira issue, one branch `<type>/HORN-<n>-<slug>` from the latest `main`
   (or from the branch it stacks on), and one pull request per task, titled with the key.
2. **After each batch, a self-review in a NEW Cline task.** Hand that task only the diff
   (`git diff <base>...<branch>`), the plan tasks a batch covers and the spec section; use
   the `new_task` tool. Fix every real finding, then run `tools/check.sh` and
   `tools/revert_proof.py` on the batch's last branch, and merge each pull request when its
   CI is green. No code merge before its batch review is answered. Run
   `tools/revert_proof.py` with the browser on `PATH`: a skipped DOM test reads as a pass
   (HORN-100).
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

