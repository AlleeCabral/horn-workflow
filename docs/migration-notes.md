# Migration notes — Milestone 0 + vertical slice

## What was added (all additive; nothing validated was removed)

A gated, state-driven folded-horn design pipeline sits **on top of** the
existing HornFlow engine. The legacy `run_workflow.py` command and every file it
produces are unchanged.

New packages (all under `hornflow/`):

| package | layer | contents |
|---|---|---|
| `domain/` | 1 | `ids`, `evidence`, `limits`, `failures`, `geometry` (AreaLaw, Centreline, RMF, AcousticMaster), `state` (versioned) |
| `io/` | 2, 15 | `artifacts` (content-addressed, atomic), `state_store`, `logs` (JSONL) |
| `physics/` | 3, 6 | `feasibility`, `solvers/{base,webster,akabak}` |
| `architecture/` | 4 | `base`, `front_loaded`, `folded`, `sealed`, `reflex`, `box_models`, `registry` |
| `fold/` | 7, 8 | `base`, `paths`, `generators`, `evaluate`, `bends`, `packaging` |
| `manufacturing/` | 10 | `base`, `meshbuild`, `additive`, `plywood`, `exporters` |
| `viz/` | 11 | `gltf` (GLB writer), `export`, `viewer/` (offline Three.js) |
| `optimize/` | 12 | `sensitivity` |
| `reporting/` | 13 | `limit_impact`, `markdown` |
| `workflow/` | 14 | `stages` (16-stage DAG), `gates`, `orchestrator` |
| `critique/` | 14 | `critic` |
| `cli.py` | — | new pipeline CLI |

## How to run

```bash
# legacy (unchanged)
python3 run_workflow.py params/horn_jbl_1200b.yaml
python3 run_workflow.py params/horn_jbl_1200b.yaml --build

# new gated pipeline
python3 -m hornflow.cli params/horn_jbl_1200b.yaml --out runs
# or
python3 run_pipeline.py params/horn_jbl_1200b.yaml
```

Outputs land in `runs/<run_id>/`:

```
runs/<run_id>/
  state.json            # the authoritative versioned design state
  logs.jsonl            # structured stage log
  stages/<STAGE>/…      # intermediate artifacts
  deliverables/
    report.md           # the 20-section report
    limit_impact? (also under stages/LIMIT_IMPACT_ANALYSIS/)
    printed.stl         # watertight printed shell
    viewer/viewer.html  # offline interactive 3D (open in a browser)
    viewer/scene.glb    # glTF 2.0 binary
    step.DEFERRED.txt   # deliberate stub + reason
    3mf.DEFERRED.txt
    vtu.DEFERRED.txt
    bem/…               # AKABAK-compatible inputs for the folded mesh
```

## State schema

`schema_version = "1.2"`. Top level (see `domain/state.py::STATE_FIELDS`):
`run, project, requirements, driver, constraints, limit_impacts, feasibility,
architecture_candidates, acoustic_candidates, reference_profiles, fold_candidates,
simulation_runs, sensitivity_runs, manufacturing_variants,
visualization_artifacts, validation, critic_findings, decision_log,
final_recommendations, stages`.

Loading a state file whose `schema_version` is not the current one and has no
registered migration raises — the system never silently reinterprets old state.
`domain/state.py::MIGRATIONS` holds the chain `1.0 -> 1.1 -> 1.2`, and each step
is recorded in the state's own `migrations` list.

What each step changed (all additive; no value is ever reinterpreted):

| step | issue | change |
|---|---|---|
| 1.0 to 1.1 | HORN-25 | `simulation_runs[].excursion_m` held rms displacement under a name that implied peak. Renamed to `excursion_rms_m`, and `excursion_peak_m` is derived from it. The values are unchanged. |
| 1.1 to 1.2 | HORN-22 | `run.inputs` (the definition and driver copy under `inputs/`, each with its SHA-256, plus the limits and the code version) and `run.status` (`running`, `completed`, `failed`, `interrupted`). A 1.1 run gets `inputs: null` and `status: completed`; a reader must say such a run is not reproducible rather than assume it is. |

Schema 1.0 was the first schema and never shipped outside this repository, so
there is no 0.x migration.

## Evidence labels

Every number is labelled `USER_INPUT`, `MEASURED`, `ANALYTICAL_ESTIMATE`,
`ONE_DIMENSIONAL_SIMULATION`, `BEM_SIMULATION`, `FEM_SIMULATION` or
`STRUCTURAL_SCREENING`. The report states the label per section.

## Dependency policy (per-milestone)

* Production (`requirements.txt`): numpy, scipy, PyYAML, matplotlib.
* Test-only (`requirements-dev.txt`): pytest 9, hypothesis 6.
* Optional, requires approval (`requirements-optional.txt`): pyarrow, trimesh,
  meshio, gmsh, pyvista, vtk, CadQuery — **none installed yet**.

## Deliberately deferred (not faked)

* **STEP** / **3MF** / **VTU** — need a CAD kernel / dedicated writer; stubs write
  a `.DEFERRED.txt` with the reason.
* **3-D BEM solve** — AKABAK runs under Wine via its GUI; the pipeline generates
  the complete BEM input (mesh + LE script + manifest + checklist) and marks the
  external solve `pending`. Stage `THREE_DIMENSIONAL_VERIFICATION` is `skipped`
  by design. See the dedicated section below.
* **Spiral / serpentine / 3-D folds** — extension points exist
  (`fold/generators.py`, `fold/paths.py`); straight, J and U are wired.

## Manual AKABAK solve: inputs, hand-over, validation (added this milestone)

The AKABAK step stays **manual by design** - this is not an unimplemented
feature. Verified environment (authoritative, do not re-litigate):

| fact | value |
|---|---|
| solver | AKABAK **Free 3.3.2 build 144** (`AKABAK_Demo_64r.exe`) |
| host | Linux, executed through the **Wine GUI** |
| head-less solve | **none usable** in this setup - unattended solving is not implemented |
| solved BEM state | the Free/demo build **does not write `.akpbe`**; it stays in RAM |
| exportable artifact | `.vips` spectra, exported manually, imported + validated by HornFlow |

### What HornFlow generates automatically

`deliverables/bem/` (pipeline) or `results/<project>/bem/` (legacy) receives:

* `bem.msh` - MSH 2.2 surface mesh (fold-aware cavity for the pipeline);
* `driver_le.txt` - the lumped-element driver script;
* `bem_manifest.json` - **run manifest**: run id, UTC timestamp, project, solver
  and version, the expected `export_dir`, the expected export globs, and the
  SHA-256 + size of every input handed over;
* `akabak_recipe.md` - the **run-specific checklist** (run id, exact paths,
  expected filenames, tick-as-you-go manual actions, troubleshooting, and the
  import command printed at the end).

### New modules

| module | responsibility |
|---|---|
| `physics/solvers/manual.py` | `ManualSolveState` + legal transitions + `RunManifest` I/O + the checklist builder |
| `physics/solvers/bem_manual.py` | the eight validation checks, the 1-D comparison, the import report |
| `workflow/bem_import.py` | `--bem-import` resume: validate, compare, advance the state machine, rewrite `state.json` |
| `bem.py` (extended) | real `.vips` parser, `parse_any` dispatch, shared folder/ranking/comparison helpers |

### Manual-solve state machine

```
GUI_REQUIRED -> MANUAL_SOLVE_PENDING -> VIPS_IMPORTED -> BEM_COMPARISON_COMPLETED
  -> BEM_VALIDATED | BEM_REJECTED
```

Two states were retired on 2026-12-02 (task 3.9): `INPUTS_GENERATED` and
`MANUAL_SOLVE_COMPLETED`. The pipeline never entered either (the verification stage jumps
straight to `GUI_REQUIRED`, and an import goes from the pending state to `VIPS_IMPORTED`),
so they were bookkeeping a user never saw. A run written before that date still loads: the
state is migrated in memory on read (`physics/solvers/manual.py::migrate`),
`INPUTS_GENERATED` reading as `GUI_REQUIRED` and `MANUAL_SOLVE_COMPLETED` as
`VIPS_IMPORTED`, and the state file is never rewritten.

The two decided states may only return to `VIPS_IMPORTED` (an explicit
**re-import** edge: a fresh export supersedes an earlier decision, and the old
decision stays in `decision_log`). A candidate can **never** be
`BEM_VALIDATED` before a `.vips` import *plus* comparison has run - the pipeline
leaves stage 10 at `GUI_REQUIRED`.

### The eight import checks

`expected_file_exists`, `files_non_empty`, `frequency_grid_valid`,
`required_spectrum_present`, `values_numeric_finite`,
`export_timestamp_after_inputs` (hard) and `belongs_to_run`,
`run_manifest_matches` (soft/provenance). A hard failure leaves the state at
`MANUAL_SOLVE_PENDING` and says what to fix; only a full pass reaches
`VIPS_IMPORTED`.

### The `.vips` parser

Real AKABAK 3.3.2 format: CRLF, `//` header, `Key=Value` metadata, a `Data` …
`Data_End` block. Complex rows are `freq re im` (one pair per curve; polar
observations carry one pair per angle from `Param_Coord_x2`). Pressure columns
(`Data_BaseUnit=Pa`) are converted to **rms-referenced** dB SPL by removing the
peak-rendering convention (3.0103 dB) - verified against the documented
checkpoint `Rad1_23Sept26 Mic1 @60 Hz = 87.73 dB`.

### Commands

```bash
# generate the inputs + the run checklist (also writes the manifest)
python3 run_workflow.py params/horn_jbl_1200b.yaml --stage 2

# after the manual GUI solve, validate + compare the exported .vips
python3 run_workflow.py params/horn_jbl_1200b.yaml --bem-import <export-dir>
python3 -m hornflow.cli params/horn_jbl_1200b.yaml --bem-import <export-dir> \
        [--bem-tolerance-db 6]
```

The pipeline CLI detects an export folder that lives inside a run directory and
**resumes that run** instead of starting a new one.

## Regression status at the end of this milestone

* legacy `tests/test_theory.py`: **147/147**
* pytest suite: **122 passed** (baseline, domain, fold/mfg, properties, pipeline,
  bem_manual, app_view)
* JBL baseline `curves.csv`: byte-identical to the frozen fixture

## Still deliberately deferred (not faked)

* **STEP** / **3MF** / **VTU** - need a CAD kernel / dedicated writer; stubs write
  a `.DEFERRED.txt` with the reason.
* **Unattended 3-D BEM solve** - not possible in this environment (see above).
  Inputs, the manifest and the checklist are generated; the GUI solve is human.
* **Spiral / serpentine / 3-D folds** - extension points exist
  (`fold/generators.py`, `fold/paths.py`); straight, J and U are wired.

## Schema migrations applied in this milestone

### curves.csv v1 -> v2 (header-based, in memory)

v1 header: `... I_abs, excursion_peak_mm, p_abs_Pa, spl_db, di_db` (11 columns).
The column called `excursion_peak_mm` held **rms** displacement.

v2 header: `... I_abs, excursion_rms_mm, excursion_peak_mm, p_abs_Pa, spl_db, di_db`
(12 columns). `excursion_peak_mm = sqrt(2) x excursion_rms_mm`.

`report.read_csv()` returns a `CurveTable` with `schema`, `migrated_from` and
`notes`. A v1 file is renamed in memory — **the numbers are never reinterpreted and
the file on disk is never rewritten**. `tests/test_excursion_convention.py` covers
detection, the values, and v1/v2 agreement.

### state.json 1.0 -> 1.1 (registered migration)

`simulation_runs[].excursion_m` (rms values under a peak-sounding name) becomes
`excursion_rms_m` plus a derived `excursion_peak_m`. The applied migration is
recorded in the new `state.migrations` list, so it is explicit and inspectable
rather than silent. `hornflow/domain/state.py` refuses any version with no
registered path forward.

### state.json 1.1 -> 1.2 (registered migration, Phase 0 Task 8)

A 1.2 run records the inputs it was started from. `run.inputs` holds
`definition` (`inputs/definition.yaml`), `definition_sha256`, `driver`
(`inputs/<driver name>`, or null when the definition carries the driver inline),
`driver_sha256`, `limits` and `code_version` (`git describe --always --dirty`,
or `hornflow.__version__` when git is not available). The definition and the
driver are copied byte for byte into the run, so `state.json` plus the run folder
say what was built even after the original files are edited or moved.

Loading a 1.1 state adds `run.inputs = null` and `run.status = "completed"` when
they are missing, and records the step in `state.migrations`. A 1.1 run has no
snapshot: `hornflow.io.state_store.run_input_path` answers with the recorded path
and logs that the run is "not reproducible". Top-level keys this reader does not
know are kept under `DesignState.extra` and written back, so loading and saving
an old file with a newer writer cannot drop fields.

The BEM manifest follows the same rule: when it is written for a run, its paths
are stored relative to the run directory and resolved back to absolute paths when
it is read. Frozen briefs also stop overwriting themselves: revision `n` writes
`.hornflow/generated/<slug>-r<n>.yaml`, so an earlier run keeps the definition it
used.

### view_schema 1.1 -> 1.2 (the Workflow stages)

1.2 adds to `app_view.json`: `completion` (per-field `accepted`, per-group and
per-wave completion, a flat `blockers` list, `next_required_field`),
`workflow_stages` (the nine progressive stages with status, counts, lock reason and
`open_by_default`), `brief_actions`, and `current_stage` inside `current_state`.
Field records in 1.2 carry `key`/`label`/`help`/`required`/`accepted`/`source`
(1.1 had `name`, no labels and no acceptance flag).

The view model is a *derived* artifact - it is regenerated from `state.json`, so
there is nothing to migrate and no risk of reinterpreting a stored number. A run
whose `viewer.html` predates 1.2 simply renders the nine-stage tab as a labelled
"this page has no workflow stages" message with the re-render command; regenerate
it with `--emit-ui` and it picks up the new schema.

### view_schema 1.2 -> 1.3 (the local host and the manual loop)

1.3 adds to `app_view.json`: per-stage `manual_open` and `note` (an open manual BEM
loop keeps *Verification and AKABAK* `in_progress` - ADR-0015), `accept_reasons`,
and, when the page is served by the local host, `live`, `definitions`, `runs`,
`brief_draft` and `brief_actions`. The same renderer handles both: a snapshot simply
has `host: "snapshot"` and no `live` block, and every mutating action degrades to a
copyable command.

### The brief: new local files, deliberately outside the repo

M4 introduces three files, all under the git-ignored `.hornflow/` directory:

| file | what it holds |
|---|---|
| `.hornflow/brief.draft.yaml` | the editable draft (what the user has typed) |
| `.hornflow/brief.yaml` | the frozen record: revision, `input_hash`, timestamp, author, what it applied, its warnings and its limits |
| `.hornflow/generated/<slug>.yaml` | the definition file a run loads |

The generated definition is a **copy of an existing definition with a `brief:` block
added**, so `config.py` and the pipeline are unchanged and `python3 run_workflow.py
.hornflow/generated/<slug>.yaml` works directly. `freeze()` writes it to a staging
name, runs the real `config.load()` on it, and only then renames it into place: a
freeze that would produce an unloadable definition is refused and leaves nothing
behind. `draft()` overlays the draft on the frozen record, so after a freeze the
current brief is still visible without re-typing it.

Nothing here reinterprets an existing project: a project with no `.hornflow/` has an
empty brief, and the pipeline path is untouched.

### Deliberate baseline regeneration (once)

`tests/fixtures/baseline/{manifest.json,jbl_1200b_curves.csv}` were regenerated for
the header change. Every physical metric is unchanged (`spl_band_mean_db` 104.5344,
`spl_band_variation_db` 8.0293, `ze_min_ohm` 4.0424, ...); the manifest now records
`excursion_rms_max_mm` = 0.54858 alongside `excursion_peak_max_mm` = 0.77581
(= 0.54858 x sqrt(2)), plus the `curves_schema` and `state_schema` it belongs to.

## 2026-11-30: a variant's driver copy is `<slug>-v<n>.driver.yaml`

The copy written beside a variant used to end in `-driver.yaml`, and the definition
list hid every generated name with that suffix, so a user definition that happened
to use the same suffix could never be offered (HORN-73). New copies are named
`<slug>-v<n>.driver.yaml` and only that suffix is hidden. Variants written before
this change keep working: their `driver:` field still names the old file, which is
still loadable beside them.

## 2026-12-01: the JBL baseline's fold choice changes (D3)

The JBL example's chosen fold used to be the most compact package. Decision D3 makes it
the fold with the lowest worst-bend risk among those that fit the size limits, with
compactness only breaking a tie. Bend risk is banded from `radius / hydraulic radius`:
at or above 3.0 is low, at or above 1.5 is medium, below that is high, and the band is
an `ANALYTICAL_ESTIMATE`.

Amended by Phase 3 task 0.1: that band is only one of the bend's three drivers. The
phase skew and the transverse mode, which used to be a second word (`reflection_risk`),
are now merged into the same `Bend.risk`, the strictest band wins, and `risk_reasons`
lists each driver with its number. `view.acoustics`, the report and D3 read that one
word.

For the JBL design the chosen fold is `u_fold-r0.33-175-bd34`, an outside box of
1.30 x 1.64 x 0.82 m. Every folded candidate is high risk at 200 Hz - the duct is
1.6 m wide, so a 90 degree turn already carries more than 90 degrees of phase skew -
and the run says so: `fold_selection.tie` is true and the reason says compactness broke
the tie. The straight reference reads low risk; it is the fallback, and D3 ranks the
folded candidates so a folded architecture still folds.

Nothing acoustic moved: the master, the 1-D curve and the baseline manifest are
unchanged, because the fold keeps the area law and the path length. What changes is
which fold the run builds, and `state.validation.fold_selection` records why
(worst risk, whether the risk was tied, the folds it beat and the numbers behind each).

## 2026-12-01: a fold id names its geometry

A fold's id is now `<family>-r<radius>-<angle>-<hash>`, for example
`u_fold-r0.10-175-6b1e`: the family, the first bend's measured radius and angle, and a
four-character hash of the whole duct - the wall, every bend's radius, angle, plane and
position, and the sections. The angle is the bend's own measured turn, so a U fold
reads about 175 rather than the 180 its preset asked for: the sampled arc loses its
first and last chord.

The old form, `fold_<16 hex>`, hashed the family, the master, the length and the station
count. None of those sees a bend radius, so the four U folds at four radii shared one
id (audit U5) and a diary annotation could point at the wrong candidate.

Nothing computed moved: no number, verdict, gate or package reads the id. A run made
before this change keeps its stored ids; they stay readable in `state.json` and in the
report, and its own bend table is found through the id that run still carries. A new
run mints the new form.
