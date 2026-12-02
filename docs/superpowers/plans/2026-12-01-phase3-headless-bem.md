# Phase 3: Headless BEM Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (Cline). Steps use
> checkbox (`- [ ]`) syntax. This phase runs in ONE prompt; read "How this phase runs" first.

**Goal:** Stage 2 runs from Python. The horn's 3-D acoustics are solved headless with
bempp-cl, validated against the AKABAK reference `Rad1_23Sept26`, and shown in the app as
`3-D BEM` evidence: on the Results tiles, as a sound map and polars, and as the answer to the
open "-8.6 dB" question. AKABAK becomes an occasional cross-check. Batch 0 first repairs what
the Phase 2 review found, and Task 3.0 packages the app for colleagues.

**Architecture:**
- **One body mesh** (`hornflow/mesh.py`, `manufacturing/meshbuild.py`): closed, outward,
  tagged `throat`, `wall`, `mouth`; the same mesh feeds the solver, the GLB and the
  realised-area check.
- **One radiation seam** (`physics/radiation.py`): `response.simulate` takes a throat
  impedance and a transfer function from any `RadiationModel`; Webster stays the default.
- **One solver registry** (`physics/solvers/registry.py`): Stage 10 runs the registered
  3-D solver (`bempp`) or records `skipped: solver unavailable` with the install hint.
- **The browser draws, the model decides** (ADR-0013/0014/0017): maps, polars and badges come
  from the view model.

**Tech stack:** Python 3.12 (D13), numpy, scipy; optional `bempp-cl==0.4.2` (pure-Python
wheel, numba backend, no GPU or OpenCL; first solve pays about 35 s of JIT, then about 7 s per
frequency for 2 000 P1 elements on a laptop CPU); vanilla JS; pytest; Chrome DOM tests.

**Spec and inputs:** spec goal 6 and decisions D1, D2, D6, D7, D11, D12, D13; roadmap Phase 3
outline (Tasks 3.0 to 3.10); audit B3, B7, B9, P2; mockup `docs/ui/mockups/03-sound-at-event`
and `02-viewer-bend`; fixtures `tests/fixtures/bem_export/Akabak-Rad1_23Sept26-*` (reference),
`Akabak-Jbl1200B_horn_19Sept26-*` and `Akabak-Rad1_22Sept26-*` (negative controls).

## Global Constraints

- Everything from the Phase 2 plan's Global Constraints still holds (one writer per file,
  strict config, excursion conversions in `domain/excursion.py`, no absolute paths, no em or
  en dashes, D6 key `limits.max_outside_depth_mm`, D12 desktop widths, D13 Python 3.12).
- **bempp-cl is optional** (ADR-0010): listed in `requirements-optional.txt`, imported lazily,
  `DependencyMissing("bempp-cl", purpose)` with the install line when absent. CI and the Docker
  image install it. `tools/check.sh` fails when it is missing, unless
  `HORNFLOW_ALLOW_NO_BEM=1` (same rule as the browser): a skipped BEM test is not a pass.
- **Time convention:** HornFlow uses `exp(+j w t)` (`response.py`: `j w L`, `exp(-j k r)`);
  bempp uses `exp(-i w t)` (Green's function `exp(+i k r)`). Convert ONCE, at the adapter
  boundary (complex conjugate of pressures and impedances), and pin it with the pulsating
  sphere test (Task 3.5). A sign error shows up as the imaginary part of the radiation
  impedance flipping while the real part matches.
- **Evidence:** a headless result is `BEM_SIMULATION` with `solver: bempp-cl`; the D1 checks
  decide `BEM_ACCEPTED` / `BEM_ACCEPTED_WITH_TOLERANCE` / rejected. The report and app never
  call a 1-D number a 3-D result.
- **Speed budget:** the default solve (24 frequencies, lambda/6 at f_max of the band) must
  finish in under 10 minutes on the owner's laptop; the convergence study (lambda/10) is a
  separate, opt-in command. Tests use a coarse mesh and at most 3 frequencies.
- **Skills (new this phase):** implementation follows `ponytail` at level `lite`; each batch's
  self-review uses `ponytail-review`; the phase ends with `thermo-nuclear-code-quality-review`
  before the owner's review prompt (see "How this phase runs").

## Design calls (owner may override)

1. **A saved bend is the owner's choice.** A path saved from the editor is built as the
   chosen fold unless it fails a hard check (area law, clearance, self-intersection, depth
   budget). D3 risk ranking applies to the generated presets only. If the saved path fails,
   the run says which check failed and falls back to D3, and the Viewer says so.
   Cost if wrong: an owner who wanted D3 to overrule a saved bend has to say so.
2. **One bend-risk model.** The older `bends.reflection_risk` (phase skew plus transverse mode)
   and Phase 2's radius-ratio band merge into one `Bend.risk` with both reasons listed. The
   stricter of the two wins. `needs_3d` is true when the chosen fold's worst bend is medium or
   high and no accepted 3-D result exists.
3. **The realised area is measured from the body mesh** (Task 3.2b), by slicing the closed
   mesh with the plane normal to the centreline at each station. Measuring corners built from
   the target sections restates the law (Phase 2 review, blocking item 1).
4. **Interface variant first, then exterior.** The AKABAK reference is an interior/exterior
   interface model; matching it first gives the solver check a fair target. The exterior
   Burton-Miller model follows for the sound map.
5. **Ground plane by image source** (D7a): the reflecting ground is modelled by mirroring the
   mesh, not by a half-space Green's function; free-standing (D7b) is the same solve without
   the mirror.

## Review Focus

1. A wrong time convention (imaginary part flipped): `test_pulsating_sphere_matches_analytic`.
2. A mesh that is open, inward or too coarse: `test_body_mesh_is_closed_and_outward`,
   `test_max_edge_is_at_most_lambda_over_six`.
3. A pass that should fail: the negative controls must fail the solver check.
4. A 1-D number shown as 3-D: tiles, report and diary keep their labels.
5. The bend editor and the run disagree about which fold was built.

## Batches

| Batch | Content | Notes |
|---|---|---|
| 0 | Phase 2 repairs, refactors, skills, packaging | one PR each; 0.1 first |
| A | 3.1 mesh quality, 3.2 body mesh, 3.2b realised area, 3.3 radiation seam | 3.2b stacks on 3.2 |
| B | 3.4 registry and record, 3.5 bempp adapter, 3.6 validation, 3.7 irregular frequencies | from main after Batch A is merged |
| C | 3.8 ground vs free-standing, 3.9 generalised import, 3.10 viewer field map, 3.11 sound at the event | 3.11 stacks on 3.10 |

Create one Jira issue per task under the Phase 3 epic (HORN-7) and put the keys here.

| Task | Issue | Content |
| --- | --- | --- |
| 0.1 | HORN-108 | one bend-risk model |
| 0.2 | HORN-109 | the realised-area label, interim |
| 0.3 | HORN-110 | bend editor correctness |
| 0.4 | HORN-111 | saved bend honesty |
| 0.5 | HORN-112 | the bend view as mockup 02 |
| 0.6 | HORN-113 | maintainability refactors |
| 0.7 | HORN-114 | docs and small fixes |
| 0.8 | HORN-115 | vendor ponytail and thermo-nuclear |
| 0.9 | HORN-116 | packaging for colleagues (D11) |
| 3.1 | HORN-117 | mesh quality tests and fixes |
| 3.2 | HORN-118 | folded body mesh |
| 3.2b | HORN-119 | realised area from mesh slices |
| 3.3 | HORN-120 | injectable radiation |
| 3.4 | HORN-121 | solver registry and result record |
| 3.5 | HORN-122 | bempp adapter |
| 3.6 | HORN-123 | validation against Rad1_23Sept26 |
| 3.7 | HORN-124 | irregular-frequency probe |
| 3.8 | HORN-125 | the -8.6 dB question (D7) |
| 3.9 | HORN-126 | generalise import |
| 3.10 | HORN-127 | viewer field map and polars |
| 3.11 | HORN-128 | sound at the event |

---

## Batch 0: Phase 2 repairs, refactors, skills, packaging

### 0.1 One bend-risk model (Phase 2 review, blocking 2) HORN-108
- Files: `fold/bends.py`, `fold/live.py`, `app/view.py`, `reporting/markdown.py`; tests
  `tests/test_fold_live.py`, `tests/test_app_view.py`.
- `Bend` gains `risk` (`low|medium|high`) and `risk_reasons` (radius ratio, phase skew,
  transverse mode, with their numbers); `live.bend_risk` and `hydraulic_radius` move into
  `bends.py` or go. D3, `view.acoustics.needs_3d`, `view.annotations` and the report read
  `Bend.risk` only.
- Failing test first: on the JBL run, `needs_3d` equals "worst risk of the chosen fold is
  medium or high", and the report's bend table shows the same word as the view.

### 0.2 The realised-area test must be able to fail (blocking 1, interim) HORN-109
- Until 3.2b lands, mark `area_law_rms` in the view and report as
  `measured from target sections (restated)` and keep `ANALYTICAL_ESTIMATE`; delete the
  `contraction=` hook from production code (move it into a test helper).
- Test: replacing the measurement with the law restatement must fail a test (revert proof).

### 0.3 Bend editor correctness (should-fix 3, 4, 6, 7, 8) HORN-110
- `path_spec.py`: a negative arc angle turns the other way (no cusp); the S preset passes
  `check_path`. Test: tangent continuity at every arc start.
- One position convention end to end: the server returns, per bend, `leg_before_m`,
  `angle_deg` (signed), `radius_m`, `plane_deg`; the editor edits those and sends them back
  unchanged. Test: open, do nothing, send: the spec is byte-identical.
- The run stores the `PathSpec` of every candidate; the editor opens on the chosen fold's
  stored spec (no rebuild from measured bends). Test: editor spec equals the built fold's.
- Presets come from `view.bend.presets` (server-built `PathSpec`s); delete the JS preset and
  radius arithmetic. The angle slider runs -180 to 180.
- Verdicts and words come from the report: `ok/bad` per check, the needs-3-D sentence, the
  chip text. Extend the static test: no numeric literal compared with a report value in
  `bend.js`.
- A well-formed path that is physically impossible returns 200 with a failed check
  (`fits_length: false`, the message), not 400; 400 stays for malformed input. The editor
  keeps the last valid geometry visible and marks the failing check.
- Toolbar: Orbit, Dimensions and Cutaway work, or the buttons are removed.

### 0.4 Saved bend honesty (should-fix 5, design call 1) HORN-111
- Implement design call 1. `fold_selection` records `saved_path: {used, reason}`; the Viewer
  shows "Your saved bend was built" or "Your saved bend failed <check>: the run used <fold>".
- Test: save a U at r=0.25 that passes the hard checks: the next run builds it.

### 0.5 The bend view as mockup 02 (UI skill) HORN-112
- A 2-D side view of the path in SVG from the model's points: duct outline, centreline,
  the selected bend's handle, the box with its outside dimensions, driver and mouth labels.
  Dragging the handle posts a preview (same guard). The 3-D view stays one click away.
- One right panel (Bend N, sliders, live checks, the 3-D note, "Save as fold candidate");
  the parts list moves into a collapsible "Layers" menu.
- One box size on screen, labelled `outside` (the D6 number); the inner duct box, if shown,
  labelled `inside`.
- The header fits one line at 1280 px (shorten the run id; status strip truncates with a
  tooltip). DOM test at 1280.
- Skill section 9: screenshots next to `02-viewer-bend`, one line per region.

### 0.6 Refactors from the maintainability review (thermo-nuclear list, items 2 to 8) HORN-113
- `actions.py`: one `_finished_state(run_id)` replaces the four load/refuse blocks; one
  `_save_definition(run_dir, state, overrides)` serves `save_variant` and `save_bend`.
- `view.py`: `_acoustics`, `_bend_block`, `_BendShim` move to `app/bend.py`
  (`bend_view`, `acoustics_view`); one `chosen_fold(state)` helper replaces three copies.
- One path-to-candidate function: `live.evaluate_path(spec, master, limits)` used by
  `check_path`, `bend.py` and the orchestrator; delete the unused `bend.saved_path`.
- `evaluate.build_fold_candidate` split: the area-law block becomes
  `realised.area_law_check(...)`.
- `ui/dom.js` (`window.HornflowDom`: `el`, `post`, `fmt`) replaces the copies in bend.js,
  bench.js, diary.js, results.js and app.js.
- Comments that retell review history ("whole-phase review item N", "used to ...") become
  one-line why-comments or go. Preflight gets a rule for the phrases
  `review item`, `Review Focus item`, `used to` in `hornflow/` and `tools/`.
- No behaviour change: the full suite and `revert_proof` stay green; no new tests needed
  beyond moved ones.

### 0.7 Docs and small fixes (should-fix 9, nits 10 to 12) HORN-114
- `docs/migration-notes.md` D3 section: the chosen fold's outside box before and after
  (1.30 x 1.64 x 0.82 m to 1.05 x 1.64 x 1.42 m), the real chosen id, no "tie" claim, the
  missing blank line.
- `RISK_TIE_EPSILON` applies to the risk score, not `eta_pack`;
  `test_d3_changes_the_jbl_fold_choice` asserts the chosen id; dead branch at `view.py:1131`.
- `revert_proof`: a parametrised test id (`test_x[p]`) counts for `test_x`.

### 0.8 Skills: ponytail and thermo-nuclear HORN-115
- Vendor, with their MIT licences and the source commit in a header line:
  `docs/skills/vendor/ponytail/` from `DietrichGebert/ponytail` (skills `ponytail`,
  `ponytail-review`) and `docs/skills/vendor/thermo-nuclear-code-quality-review/` from
  `cursor/plugins` (`thermos/skills/thermo-nuclear-code-quality-review`).
  `tools/setup_cline_superpowers.sh` copies them into `.cline/skills/`.
- One line each in `.clinerules/10-hornflow-workflow.md`:
  "Implementation: follow `.cline/skills/ponytail/SKILL.md` at level lite; Superpowers TDD
  and the HornFlow conventions win where they differ." /
  "Batch self-review: apply `.cline/skills/ponytail-review/SKILL.md` to the batch diff." /
  "Phase end: run `.cline/skills/thermo-nuclear-code-quality-review/SKILL.md` on the phase
  diff before writing the owner's review prompt; fix what is small, file the rest for the
  next Batch 0."
- No hooks, no Node plugin, no metrics band (those are Claude Code features).

### 0.9 Task 3.0 Packaging for colleagues (D11) HORN-116
- `Dockerfile` (python:3.12-slim, Chromium for the DOM tests, `requirements*.txt` including
  the optional bempp-cl), `docker-compose.yml` with two services: `app` (binds
  `127.0.0.1:8765` only) and `check` (runs `tools/check.sh`). Optional
  `.devcontainer/devcontainer.json` using the same image.
- README "Start here" gains a three-line Docker path. Test: a static test that the compose file
  binds only 127.0.0.1 and that the image's Python is 3.12; `docker compose run check` is run
  once by hand and its last two lines pasted in the PR.

---

## Batch A

### 3.1 Mesh quality tests and fixes (audit B7) HORN-117
- `mesh_report(msh) -> {closed, consistent_orientation, outward, volume_m3, max_edge_m,
  groups}`; fix the interface fan winding; element size so `max_edge <= lambda(f_max)/6`.
- Tests: `test_straight_horn_volume_is_within_one_percent` (analytic 0.680 m3),
  `test_no_reversed_faces`, `test_max_edge_is_at_most_lambda_over_six`.

### 3.2 Folded body mesh (audit B3) HORN-118
- A closed, outward, thick-wall body from `meshbuild.shell_mesh` with tagged `throat`,
  `wall` (and `mouth` for the interface variant), for any fold candidate, including a
  saved `PathSpec`.
- Tests: `test_body_mesh_is_closed_and_outward` for straight, J, U and a two-bend path.

### 3.2b Realised area from mesh slices (audit P2, finishes 0.2) HORN-119
- `realised.slice_area(mesh, centreline, s) -> np.ndarray`: intersect the inner duct surface
  with the plane normal to the centreline at each station and measure the polygon.
- `area_law_rms` and the GEOMETRY failure use it; the "restated" label from 0.2 goes.
- Tests: a bend whose inner wall overlaps (inner radius below half the duct width) fails;
  the JBL chosen fold passes; revert proof shows the restatement fails the test.

### 3.3 Injectable radiation (audit B9) HORN-120
- `physics/radiation.py`: `RadiationModel` protocol with `throat_impedance(f)` and
  `pressure_per_volume_velocity(f, points)`; `response.simulate(params, *,
  throat_impedance=None, transfer=None)`, Webster by default.
- Test: the default path is bit-identical to today (baseline untouched); a constant
  radiation model changes `|Ze|` as the analytic two-port says.

## Batch B

### 3.4 Solver registry and result record HORN-121
- `physics/solvers/registry.py`; `SimulationRun` gains `solver`, `solver_version`,
  `mesh_sha256`, `n_elements`, `max_edge_over_lambda`, `formulation`, `radiation_condition`,
  `observation_points`, `z_throat`, `p_obs`, `c`, `rho`, `settings_hash`.
- Stage 10 runs the registered solver or records `skipped: solver unavailable` with the
  install hint. Test both branches (the second with bempp hidden).

### 3.5 bempp adapter HORN-122
- `physics/solvers/bempp.py`: exterior Helmholtz (Burton-Miller switchable) and the
  interior/exterior interface variant; unit volume velocity on `throat`; returns
  `z_throat(f)` and `p(f, points)` in HornFlow's time convention.
- Tests: `test_pulsating_sphere_matches_analytic` (radius 0.3 m, 60 and 200 Hz, real and
  imaginary parts within 2 percent; this pins the conjugation), a coarse straight horn whose
  throat impedance approaches the Webster value at low ka.

### 3.6 Validation harness against Rad1_23Sept26 HORN-123
- Stage A acoustics only (RadImp1, Mic1/LE4); Stage B coupled (LE2 |Ze|, LE1, Mic1 SPL) on
  the 24 exact frequencies. Convergence at lambda/6 and lambda/10 as an opt-in command
  (`python3 -m hornflow.bem_validate --convergence`), its result recorded in the ADR.
- D1 two levels: the solver check (headless vs AKABAK; target 1 to 2 dB, the number fixed
  from the convergence study and written into the ADR) and the model check (1-D vs 3-D,
  3 dB consistent). Negative controls `Jbl1200B_horn_19Sept26`, `Rad1_22Sept26` must fail.
- New ADR-0018 "Headless BEM is the Stage 2 solver" with the measured numbers.

### 3.7 Irregular-frequency probe HORN-124
- 1 Hz sweep 100 to 130 Hz with and without Burton-Miller, plus a power-balance check
  (radiated power from the far field equals `Re(Z_throat)|U|^2` within 5 percent). Opt-in
  command; a 3-frequency version runs in the suite.

## Batch C

### 3.8 The -8.6 dB question (D7) HORN-125
- Solve (a) reflecting ground (image mesh, the reference and the D1 model check) and
  (b) free-standing on the same mesh. Record both and the difference in the run and in a
  diary note; keep or close the -8.6 dB offset with the reason. Stage 1 keeps
  `half_space: true` and the report says "ground placement approximated as half space"
  (model text).

### 3.9 Generalise import HORN-126
- "External solver result" import (AKABAK cross-check) with the Phase 0 provenance rules;
  delete the unreachable `INPUTS_GENERATED` and `MANUAL_SOLVE_COMPLETED` states with an
  in-memory migration; the AKABAK recipe and checklist become a cross-check appendix.
- Test: an old run with those states loads and reads as the migrated state.

### 3.10 Viewer field map and polars HORN-127
- Vertex colours on the mouth plane in the GLB (SPL from the BEM field points), a legend with
  the dB scale from the model; SVG polar plots (horizontal and vertical, 63 to 200 Hz).
  Badges `3-D BEM` with the D1 verdict. Skill section 9 against `03-sound-at-event`.

### 3.11 Sound at the event (mockup 03) HORN-128
- A Results sub-view: bass level map from above with the dance-floor rectangle (size from
  the brief, default 10 x 8 m), level over distance (ground vs free-standing), polar coverage,
  key figures. All numbers from the BEM field evaluation at a grid the model chooses.
- DOM tests for the map legend, the two distance curves and the evidence badges.

---

## How this phase runs (one prompt)

1. Batches 0, A, B, C in order; one Jira issue, branch and PR per task. The open-PR cap is
   checked by `tools/task start`; the batch lands when its pull requests are merged.
2. The one review contract has three layers:
   - **CI on every pull request** (`test`, `proof`, preflight): the only place the full
     suite and the revert proof run during a phase. `tools/task land` refuses to arm a
     pull request whose `test` or `proof` check failed.
   - **Batch self-review** (at most about 10 minutes): the batch diff against its plan
     tasks and spec section, plus `ponytail-review`; it re-runs no tests and records its
     findings in the ledger. `tools/task land` refuses a batch whose ledger has no
     `batch <X> self-review` entry. Real findings are fixed before the merge.
   - **Phase end**: `thermo-nuclear-code-quality-review` on the phase diff (fix the small
     items, list the rest), `tools/check.sh` on main, the screenshots from the `ui-shots`
     artifact at 1280 and 1440, then the owner's review prompt.
3. UI tasks follow the `hornflow-ui` skill, including reading the screenshots next to the
   mockup.
4. Context: write `HANDOFF.md` (at most 30 lines) at every batch boundary.
5. Stop only for a login or an owner decision; record every other judgement as a ruling.
6. Phase end also runs the default BEM solve on the JBL run with its timing, and writes
   `.superpowers/sdd/phase3/final-review-prompt.md` with the click-through checklist:
   run a design, run the 3-D check, see the badges change, open the sound map, compare
   ground vs free-standing.
