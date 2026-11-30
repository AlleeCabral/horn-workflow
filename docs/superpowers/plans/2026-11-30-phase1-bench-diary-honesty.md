# Phase 1: Bench, Diary and Honesty Labels Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (Cline) or superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the owner a live tuning bench, a design diary and a Results tab in the local app, with an evidence label on every number, built on the Phase 0 core.

**Architecture:**
- **New view-model modules:** `hornflow/app/curves.py`, `evidence.py` (extended), `diary.py` and `preview.py` produce JSON. Every number is computed in Python.
- **New browser modules:** `hornflow/viz/viewer/ui/charts.js`, `results.js`, `bench.js` and `diary.js` only draw it, as inline SVG, offline, with no build step.
- **New routes** in `hornflow/app/server.py`, behind the existing request guard.
- **No state schema change:** evidence labels are derived from the source of each number at view time (see Design calls).

**Tech Stack:** Python 3.10 to 3.12, numpy; vanilla JS (ES5 style, like `app.js`), inline SVG; pytest; the existing Chrome DOM tests run in CI.

**Spec:**
- `docs/superpowers/specs/2026-11-26-hornflow-roadmap-design.md` (goals 2, 3, 4; decision D6).
- Roadmap: `docs/superpowers/plans/2026-11-26-hornflow-roadmap.md` (Phase 1 outline, Tasks 1.1 to 1.10).
- Mockups: `docs/ui/mockups/` (01-bench, 04-diary).

## Global Constraints

- **Starting point:** Phase 0 is merged, including Task 15 (HORN-29). Before starting, confirm the names `workflow.gates.excursion_analysis(params, runs)` and `physics.highpass.highpass_response(f, fc_hz, order)` on `main`. If either differs, use the merged name and note it in the ledger.
- **Writers and inputs:**
  - All state writes go through `hornflow/io/state_store.update_state`.
  - All mutating endpoints require `run_id` and refuse a run in progress (Phase 0 Task 3, Task 7).
  - Definitions are loaded through `config.load` (strict validation, Task 12). Run inputs are read through `io.state_store.run_input_path` / `run_params` (snapshots, Task 8).
- **The browser never computes physics, verdicts or completion.** It renders the JSON the model returns (ADR-0013, ADR-0014). A test pins this for every new JS file.
- **Dependencies:** no new production or dev dependencies, and no network at runtime. Charts are inline SVG built with the existing `h()` helper pattern.
- **Wording:** no em dashes or en dashes in any generated or UI text.
- **Tests and checks:** `tools/check.sh` is the full check. During red/green, run only the touched tests (`-k`). Chrome DOM tests skip locally without Chrome and run in CI.
- **Workflow:** follow the "Ways of working" in `.clinerules/10-hornflow-workflow.md`:
  - batches of 3 to 4 tasks, one branch and PR per task, keys `HORN-<n>`;
  - one batch review per batch, no code merge before its verdict;
  - at most 6 unmerged code PRs.

## Design calls made in this plan (owner may override)

1. **Evidence without a schema change.** The roadmap outline proposed storing `{value, unit, evidence}` for every metric (schema 1.3). This plan derives the label at view time from where a number comes from (simulation run fidelity, feasibility = analytical estimate, BEM state, measurement). Same honesty for the owner, no migration of every stored number. A stored per-metric label can follow in Phase 3, when BEM results add a second source.
2. **Bench sliders are inputs, not outputs.**
   - Sliders: cut-off `target.fc`, path length `horn.length`, throat `horn.throat_diameter`, profile `horn.profile`, the DSP high-pass corner and order, and `simulation.amp_max_vrms`.
   - Mouth area is shown as a derived readout, because with fc and length given it follows from the geometry (audit P3).
   - The mockup's mouth slider becomes a readout.
3. **"Save as new run"** writes a variant definition under `.hornflow/generated/` (the existing allow-listed folder), validated by `config.load`, then starts a run with it. The brief/freeze path is unchanged.

## Review Focus

1. **Many fast slider moves:** an older preview response must never overwrite a newer one on screen. Test in Task 6: `test_bench_ignores_stale_preview_responses`.
2. **A run in progress, or an unreadable state, while the bench or diary is open:** the preview and diary endpoints answer with a structured error and the page keeps working. Tests in Task 3 and Task 4.
3. **Comparing two runs with different grids or schema versions:** the overlay refuses with a plain reason, never a misleading curve. Test in Task 3: `test_overlay_refuses_mismatched_grids`.
4. **An out-of-range or unknown slider value posted by hand:** 400 with the field named, nothing written, no run started. Test in Task 4: `test_preview_rejects_unknown_or_out_of_range_keys`.
5. **A headline number whose source is weaker than its claim** (for example an "architecture winner" from 1-D only): the label shows the weakest source and the report wording does not claim more. Test in Task 9: `test_report_claim_never_exceeds_weakest_input`.

---

## Batches

| Batch | Tasks | Branching |
|---|---|---|
| A | 1, 2, 3, 4 | 1 and 2 from main; 3 and 4 stack on 2 (they consume `curves.py`) |
| B | 5, 6, 7, 8 | 5 from main; 6 and 8 stack on 5 (they register tabs through it); 7 from main |
| C | 9, 10, 11, 12 | 9, 10, 11 from main; 12 last |

---

### Task 1: Evidence ranking (HORN: Phase 1 epic)

**Files:**
- Modify: `hornflow/domain/evidence.py`
- Create: `tests/test_evidence.py`

**Interfaces:**
- **Produces:**
  - `EVIDENCE_RANK: dict[str, int]`: `USER_INPUT` 0, `ANALYTICAL_ESTIMATE` 1, `STRUCTURAL_SCREENING` 1, `ONE_DIMENSIONAL_SIMULATION` 2, `BEM_SIMULATION` 3, `FEM_SIMULATION` 3, `MEASURED` 4.
  - `weakest(*labels: str) -> str`: the lowest-ranked label. An unknown label ranks as `ANALYTICAL_ESTIMATE`; no labels returns `ANALYTICAL_ESTIMATE`.
  - `short_label(label: str) -> str`: the UI badge text: "input", "estimate", "1-D model", "3-D BEM", "FEM", "measured", "structural".
  - `labelled(value, unit: str, evidence: str) -> dict`: returns `{"value", "unit", "evidence", "badge"}`. A NaN or inf value becomes `None`.

- [ ] **Step 1: Write the failing tests**

```python
def test_weakest_picks_the_lowest_rank():
    assert weakest("MEASURED", "ONE_DIMENSIONAL_SIMULATION") == "ONE_DIMENSIONAL_SIMULATION"
    assert weakest("BEM_SIMULATION", "ANALYTICAL_ESTIMATE") == "ANALYTICAL_ESTIMATE"
    assert weakest() == "ANALYTICAL_ESTIMATE"
    assert weakest("NOT_A_LABEL", "MEASURED") == "ANALYTICAL_ESTIMATE"

def test_labelled_drops_non_finite_values():
    assert labelled(float("nan"), "dB", "ONE_DIMENSIONAL_SIMULATION")["value"] is None
    assert labelled(104.5, "dB", "ONE_DIMENSIONAL_SIMULATION") == {
        "value": 104.5, "unit": "dB", "evidence": "ONE_DIMENSIONAL_SIMULATION", "badge": "1-D model"}
```

- [ ] **Step 2:** Run `.venv/bin/python3 -m pytest tests/test_evidence.py -q`. Expected: ImportError.
- [ ] **Step 3:** Implement the four names.
- [ ] **Step 4:** Run the tests. Expected: pass.
- [ ] **Step 5:** Commit `HORN-<n> feat(evidence): rank labels and report the weakest`.

### Task 2: Curves in the view model

**Files:**
- Create: `hornflow/app/curves.py`
- Modify: `hornflow/app/view.py` (`build_view` adds `"curves"` and `"headline"`; `VIEW_SCHEMA` becomes `"1.3"`)
- Test: `tests/test_curves.py`, `tests/test_app_view.py`

**Interfaces:**
- **Consumes:** Task 1 `labelled`, `weakest`; `workflow.gates.excursion_analysis`; `physics.highpass.highpass_response`.
- **Produces:**
  - `curves_from_run(run: dict, params, *, analysis: dict | None = None) -> dict`, with keys:
    - `f_hz: list[float]`;
    - `spl_db: list[float|None]`;
    - `impedance_ohm: list[float|None]` (`|Ze|`);
    - `phase_deg`, `group_delay_ms`;
    - `excursion_peak_mm` at the gate voltage, without a high-pass;
    - `excursion_peak_hp_mm` with the configured or recommended high-pass, else `None`;
    - `xmax_one_way_peak_mm: float|None`;
    - `band_hz: [f_low, f_high]`;
    - `drive_vrms`;
    - `evidence` (the run's fidelity).
  - Arrays are rounded to 4 significant digits; NaN becomes `None`.
  - `headline(state: dict, analysis: dict | None) -> list[dict]`: at most 4 `labelled` items (mean level in band, loudest within Xmax at the gate voltage, recommended high-pass, 3-D check status), each with a `label` string.
  - `view["curves"]`: `curves_from_run(simulation_runs[0], ...)` or `None` for a first run. `view["headline"]` likewise.

- [ ] **Step 1: Write the failing tests**

```python
def test_curves_match_the_stored_run(pipeline_run):
    st = load_state_file(pipeline_run / "state.json").to_dict()
    params = run_params(pipeline_run, load_state_file(pipeline_run / "state.json"))
    c = curves_from_run(st["simulation_runs"][0], params)
    assert len(c["f_hz"]) == len(st["simulation_runs"][0]["frequency_hz"])
    assert c["xmax_one_way_peak_mm"] == pytest.approx(11.35, rel=1e-3)
    assert c["evidence"] == "ONE_DIMENSIONAL_SIMULATION"
    assert all(v is None or math.isfinite(v) for v in c["spl_db"])

def test_view_carries_curves_and_labelled_headline(project):
    v = _actions(project).view()
    assert v["view_schema"] == "1.3"
    assert v["curves"]["band_hz"] == [60.0, 200.0]
    assert all(set(h) >= {"label", "value", "unit", "evidence", "badge"} for h in v["headline"])
    assert len(v["headline"]) <= 4
```

- [ ] **Step 2:** Run the two tests. Expected: fail (no module; no key).
- [ ] **Step 3:** Implement. Excursion curves use `excursion_analysis(params, [run])`'s scale factor (gate voltage / simulation voltage) and `domain.excursion` conversions only.
- [ ] **Step 4:** Run the tests, then `tests/test_app_view.py`. A first-run view has `curves is None`.
- [ ] **Step 5:** Commit `HORN-<n> feat(view): curves and labelled headline numbers in the view model`.

### Task 3: Design diary model and endpoints (stack on Task 2)

**Files:**
- Create: `hornflow/app/diary.py`
- Modify: `hornflow/app/actions.py` (`diary`, `diary_diff`, `diary_note`), `hornflow/app/server.py` (routes)
- Test: `tests/test_diary.py`

**Interfaces:**
- **Consumes:** `curves_from_run`, `run_input_path`, `run_params`, `workflow.decisions.last_decision`.
- **Produces:**
  - `timeline(run_root: Path) -> list[dict]`, newest first. Each run has:
    - `run_id`, `created_utc`, `status`;
    - `label` (fold family and fc, from state);
    - `headline` (two numbers: mean level and outside size);
    - `badges` (evidence of its best result, the decision kind if any, the BEM state);
    - `note`.
    - An unreadable run gets `status: "unreadable"` and nothing else. It never raises.
  - `diff(run_root, a: str, b: str) -> dict`: `{"a", "b", "rows": [{"key": "horn.length", "a": 1499, "b": 1600}], "code_version": {"a", "b"}}`. It compares the two snapshot definitions (flattened dotted keys) and lists only keys that differ. A run without a snapshot gets `rows: None` and `reason: "run has no input snapshot (made before schema 1.2)"`.
  - `overlay(run_root, ids: list[str]) -> dict`: `{"series": [{"run_id", "f_hz", "spl_db", "evidence"}], "refused": None | str}`. It refuses (returns the reason, no series) when the frequency grids differ (length or values to 1e-9 relative).
  - `current_card(run_root) -> dict`: `{"run_id", "label", "open_question", "next_step"}` for the newest completed run. `next_step` is that run's `view["next_action"]` text.
  - Routes:
    - `GET /api/diary` returns `{"timeline", "current"}`;
    - `GET /api/diary/diff?a=&b=` and `GET /api/diary/overlay?ids=a,b` (ids validated with `safe_under`);
    - `POST /api/diary/note {run_id, text}` appends `{"event": "note", "text", "utc", "actor"}` to `decision_log` through `update_state`, at most 2000 characters, and refuses a run in progress.
  - Notes never count as decisions: `decisions.last_decision` ignores `event: "note"`. Assert it.

- [ ] **Step 1: Write the failing tests:**
  - `test_timeline_lists_every_run_newest_first_and_survives_a_corrupt_state`;
  - `test_diff_lists_only_changed_input_keys`;
  - `test_overlay_refuses_mismatched_grids`;
  - `test_note_is_saved_and_is_not_a_decision`;
  - `test_diary_routes_require_guard_and_run_id_for_post`.

  Build two runs with `run_pipeline` on the JBL definition, the second with `horn.length` 1600 (use `config.apply_overrides` on a copy of `params/`). Corrupt a third run's `state.json`.
- [ ] **Step 2:** Run. Expected: fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests, then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-<n> feat(app): design diary model, diff, overlay and notes`.

### Task 4: Live Stage 1 preview endpoint (stack on Task 2)

**Files:**
- Create: `hornflow/app/preview.py`
- Modify: `hornflow/app/actions.py` (`preview`), `hornflow/app/server.py` (`POST /api/preview`)
- Test: `tests/test_preview.py`

**Interfaces:**
- **Consumes:** `curves_from_run`, `headline`, `config.load(path, overrides, snapshot=True)`, `WebsterSolver`, `excursion_analysis`.
- **Produces:**
  - `SLIDERS: dict[str, dict]`: one entry per allowed key, each with `min`, `max`, `step`, `unit`, `label`, `kind`. The initial set:

    | Key | Range | Step | Unit |
    |---|---|---|---|
    | `target.fc` | 25 to 200 | 1 | Hz |
    | `horn.length` | 300 to 4000 | 10 | mm |
    | `horn.throat_diameter` | 50 to 600 | 5 | mm |
    | `horn.profile` | enum: exponential, hyperbolic, tractrix | | |
    | `simulation.amp_max_vrms` | 2 to 100 | 0.5 | V |
    | `simulation.highpass.fc_hz` | 10 to 120 | 1 | Hz |
    | `simulation.highpass.order` | enum: 2, 4 | | |

  - `preview(run_dir: Path, state, overrides: dict) -> dict`. It returns:
    - `curves`, `headline`;
    - `derived`: `mouth_area_cm2`, `length_mm`, `outside_size_m` if known;
    - `evidence: "ONE_DIMENSIONAL_SIMULATION"`;
    - `elapsed_ms`;
    - `overrides`: the applied, normalized values.
  - It persists nothing and never starts a run.
  - An unknown key or an out-of-range value raises `ApiError("bad_override", status=400, field=key)`. A `ConfigError` from `config.load` becomes `ApiError("bad_override", 400)` carrying the first error line.
  - `view["bench"] = {"sliders": SLIDERS, "values": <current values from the run snapshot>}` (added in `build_view` when a run exists).
  - Route: `POST /api/preview {run_id, overrides}`. It requires `run_id`, refuses a run in progress (409) and an unreadable state (409 `state_unreadable`).

- [ ] **Step 1: Write the failing tests:**
  - `test_preview_changes_the_curve_and_writes_nothing` (hash the run folder before and after);
  - `test_preview_answers_within_300_ms` (median of 5 calls, after one warm-up);
  - `test_preview_rejects_unknown_or_out_of_range_keys` (`horn.lenght`, `target.fc: 5`, `simulation.voltage`: not allowed);
  - `test_preview_refuses_a_run_in_progress`;
  - `test_view_offers_bench_sliders_with_current_values`.
- [ ] **Step 2:** Run. Expected: fail.
- [ ] **Step 3:** Implement. Load the snapshot definition once per call; no caching of params across calls in this task.
- [ ] **Step 4:** Run the tests, then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-<n> feat(app): live 1-D preview endpoint for the bench`.

---

### Task 5: Charts module and Results tab v1

**Files:**
- Create: `hornflow/viz/viewer/ui/charts.js`, `hornflow/viz/viewer/ui/results.js`
- Modify: `hornflow/viz/viewer/index.html` (load the two scripts after `app.js`), `hornflow/viz/viewer/ui/app.js` (a tab registry; the Results pane delegates to `results.js`), `hornflow/viz/viewer/ui/app.css`
- Test: `tests/test_workflow_ui.py` (static and DOM tests), `tests/test_charts_js.py` (static checks)

**Interfaces:**
- **Consumes:** `view.curves`, `view.headline`, `view.outcome`.
- **Also adds (Python, `hornflow/app/view.py`):** `view["tables"] = {"architecture": [{architecture_id, display_name, feasible, raw_score, score, decisive}], "decisive_winner": str|None, "sensitivity": [{limit, unit, stricter, relaxed, delta_relaxed, no_effect, note}]}`, from `state.architecture_candidates`, `registry.decisive_winner` and `state.sensitivity_runs`. Test: `test_view_tables_match_state` in `tests/test_app_view.py`.
- **Produces:**
  - `window.HornflowTabs = { register(name, label, render), activate(name) }` in `app.js`. `activate` replaces the fixed `['viewer','workflow','results']` list.
  - `window.HornflowCharts.line(svgParent, { x: [...], series: [{name, y, style: "solid"|"dashed"|"ghost", tone}], xLog: true, yLabel, xLabel, band: [lo, hi] | null, hLines: [{y, label, tone}] })`: draws an inline SVG with axes and ticks, and returns the `<svg>`. A `null` y value breaks the line. It is pure rendering, with no math beyond the coordinate mapping (log10 of x is allowed).
  - `results.js` renders:
    - the headline tiles with badges;
    - level, |Ze| and excursion charts (Xmax as an `hLines` entry, with and without the high-pass);
    - the architecture table (shows "No acoustic winner" exactly as the model says);
    - the sensitivity table.
  - The DSP note line is shown when the model provides it.

- [ ] **Step 1: Write the failing tests:**
  - static: `test_new_js_never_computes_physics`. The new JS files must not contain `Math.sqrt`, `Math.pow`, `Math.log(`, `* 1.414`, `20 *` or `10 *` except inside `charts.js`'s coordinate mapping, which may use `Math.log10` only. A whitelist comment marks that one function.
  - DOM (Chrome):
    - `test_results_tab_draws_three_charts_and_the_xmax_line`;
    - `test_results_shows_no_acoustic_winner_verbatim`;
    - `test_headline_badges_match_view_evidence`.
- [ ] **Step 2:** Run. Expected: fail (DOM tests skip locally; static tests fail).
- [ ] **Step 3:** Implement. Charts follow the mockup's colours from `app.css` variables: model cyan, ghost dashed grey, high-pass green, Xmax red dashed.
- [ ] **Step 4:** Run the tests, then `tools/check.sh`. Note in the PR that the DOM tests run in CI.
- [ ] **Step 5:** Commit `HORN-<n> feat(ui): charts module and Results tab v1`.

### Task 6: Bench tab (stack on Task 5)

**Files:**
- Create: `hornflow/viz/viewer/ui/bench.js`
- Modify: `hornflow/viz/viewer/index.html` (tab button "Bench", script)
- Test: `tests/test_workflow_ui.py`

**Interfaces:**
- **Consumes:** `HornflowTabs.register`, `HornflowCharts.line`, `view.bench`, `POST /api/preview`, `POST /api/variant` (Task 7; the button is disabled with a reason until that route answers).
- **Produces:**
  - Sliders from `view.bench.sliders`: `<input type="range">` with a `<label>`, the value shown, enum fields as `<select>`.
  - 150 ms debounce. Each request carries an increasing sequence number; responses with a lower number than the last drawn one are ignored.
  - The ghost is the saved run's `view.curves`.
  - "Reset" restores the snapshot values. "Save as new run" posts the current overrides.
  - It only runs in host mode (`view.host == "local"`). In static `file://` mode the tab shows "open with python3 -m hornflow.app to tune live".

- [ ] **Step 1: Write the failing tests** (DOM, Chrome, with a fake `fetch` that resolves out of order):
  - `test_bench_ignores_stale_preview_responses`;
  - `test_bench_draws_ghost_and_live_curve`;
  - `test_bench_is_read_only_in_static_mode`;
  - static: `test_bench_js_never_computes_physics` (the same rule as Task 5).
- [ ] **Step 2:** Run. Expected: fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests, then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-<n> feat(ui): live tuning bench`.

### Task 7: Save a bench variant as a new run

**Files:**
- Modify: `hornflow/app/actions.py` (`save_variant`), `hornflow/app/server.py` (`POST /api/variant`), `hornflow/app/brief.py` (a helper `write_variant`)
- Test: `tests/test_app_api.py`

**Interfaces:**
- **Consumes:** `preview.SLIDERS` (the same allow-list and bounds), `config.load`, `run_input_path`, `AppActions.start_run`.
- **Produces:**
  - `BriefStore.write_variant(source_definition: Path, overrides: dict, *, parent_run_id: str) -> Path`:
    - writes `.hornflow/generated/<project-slug>-v<n>.yaml`, the source snapshot with the overrides applied;
    - adds a top-level `variant: {parent_run_id, overrides}` block (added to `config_schema.KNOWN_KEYS` as a recorded, unused key);
    - proves the file loads with `config.load` before keeping it.
  - `AppActions.save_variant(*, run_id, overrides) -> dict`: validates like `preview`, writes the variant, starts a run with it (`start_run(definition=<name>)`) and returns `{ "definition", "run": <start_run result> }`. It refuses a run in progress (409) and a second concurrent run (the existing lock).

- [ ] **Step 1: Write the failing tests:**
  - `test_save_variant_writes_a_loadable_definition_and_starts_a_run`;
  - `test_save_variant_rejects_what_preview_rejects`;
  - `test_variant_records_its_parent_run`.
- [ ] **Step 2:** Run. Expected: fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests, then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-<n> feat(app): save a bench variant as a new run`.

### Task 8: Diary tab (stack on Task 5)

**Files:**
- Create: `hornflow/viz/viewer/ui/diary.js`
- Modify: `hornflow/viz/viewer/index.html`
- Test: `tests/test_workflow_ui.py`

**Interfaces:**
- **Consumes:** `/api/diary`, `/api/diary/diff`, `/api/diary/overlay`, `/api/diary/note`, `HornflowCharts.line`.
- **Produces:**
  - a timeline list with badges;
  - the current-state card;
  - pick A and B (two buttons per entry), then the diff table and the overlay chart, or the refusal text;
  - a note textarea with Save (POST).
  - In static mode: a read-only timeline of the current run only, with a hint to open the host.

- [ ] **Step 1: Write the failing tests** (DOM with a fake fetch):
  - `test_diary_shows_refusal_text_for_mismatched_grids`;
  - `test_diary_note_posts_run_id_and_text`;
  - static: `test_diary_js_never_computes_physics`.
- [ ] **Step 2:** Run. Expected: fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests, then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-<n> feat(ui): design diary tab`.

---

### Task 9: Report claims carry their evidence

**Files:**
- Modify: `hornflow/reporting/markdown.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- **Consumes:** Task 1 `weakest`, `short_label`.
- **Produces:** every headline line in the report's summary ends with `[<badge>]`. The "best overall" sentence names the weakest evidence of the scores it compares ("on 1-D results only"). A claim whose weakest input is `ANALYTICAL_ESTIMATE` is worded "estimate", never "result".

- [ ] **Step 1: Write the failing tests:**
  - `test_report_claim_never_exceeds_weakest_input` (on the JBL run, every summary bullet has a badge, and the architecture sentence contains "1-D");
  - `test_estimate_is_never_called_a_result`.
- [ ] **Step 2:** Run. Expected: fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests, then `tools/check.sh`. The legacy baseline is untouched (this is the gated report only).
- [ ] **Step 5:** Commit `HORN-<n> feat(report): every headline names its evidence`.

### Task 10: Depth budget limits the outside size (HORN-41, decision D6)

**Files:**
- Modify: `hornflow/app/brief.py` (`max_depth_mm` maps to `limits.max_outside_depth_mm`, no longer to `horn.length`), `hornflow/workflow/orchestrator.py` (the fold choice filters on `packaging.bbox` depth, and the limit is recorded in `run.inputs.limits`), `hornflow/app/view.py` (question help text)
- Test: `tests/test_app_api.py`, `tests/test_pipeline.py`

**Interfaces:**
- **Produces:**
  - `limits["max_outside_depth_mm"]: float | None`.
  - Fold candidates whose bounding-box depth exceeds it are marked `fits_depth: False` and are never chosen. If none fit, a `StageFailure` with category `GEOMETRY` says "no fold fits the depth budget".
  - The brief field's help text says "outside depth of the finished horn".
  - `horn.length` comes only from the definition or the bench.

- [ ] **Step 1: Write the failing tests:**
  - `test_depth_budget_filters_folds_by_outside_depth`;
  - `test_brief_depth_no_longer_sets_path_length`;
  - `test_no_fold_fits_is_a_typed_failure`.
- [ ] **Step 2:** Run. Expected: fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests, then `tools/check.sh`.
- [ ] **Step 5:** Commit `HORN-<n> fix(brief): depth budget limits the outside size (U6, D6)`.

### Task 11: Retire handoff.md; one start-here path

**Files:**
- Move: `handoff.md` to `docs/archive/handoff.md`; `docs/ui-two-tab-mvp.md` and `docs/jira-issue-flow.md` to `docs/archive/`
- Modify: `README.md` (a short "Start here": install, `python3 -m hornflow.app`, the tabs, links to the spec, roadmap and mockups)
- Test: none beyond `tools/check.sh` (docs only, merge when CI is green)

- [ ] **Step 1:** Move the files with `git mv` and fix every link that pointed at them (`grep -rn` for the old paths).
- [ ] **Step 2:** Write the README "Start here" section, at most 40 lines.
- [ ] **Step 3:** `tools/check.sh`.
- [ ] **Step 4:** Commit `HORN-<n> docs: start-here README; archive superseded handoff and UI drafts`.

### Task 12: Phase close

- [ ] **Step 1:** `tools/check.sh` on `main`. Paste the output.
- [ ] **Step 2:** Give the owner one whole-phase review prompt: Tasks 1 to 11 against this plan and the mockups `01-bench` and `04-diary`, including a manual click-through checklist for the owner.
- [ ] **Step 3:** After the verdict: update `docs/adr.md` with ADR-0017 "Evidence labels derived at view time", and close the Phase 1 epic.
