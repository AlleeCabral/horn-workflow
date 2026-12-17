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

Moved to [`docs/schema.md`](schema.md): the version, the top-level fields, the loading
rule and the migration table.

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

Moved to [`docs/akabak.md`](akabak.md): the ground rules, what HornFlow generates, the
manual-solve state machine, the eight import checks and the way back.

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

## 2026-12-16: 3-D evidence must match the displayed design (HORN-256)

The 3-D stage now uses the design displayed in the Viewer and records its geometry
fingerprint. Stored 3-D results without a matching fingerprint are withheld from
the current design's comparison, field and event views; rerun the design and its
3-D check to restore them. A fingerprint establishes provenance, not agreement
with a physical build. Printed and plywood variants can still use the ranked fold,
so check the Build and report geometry warning before manufacturing.

The ground 3-D versus 1-D offset remains `not decided`: no new acceptance tolerance
or product performance requirement was set. ADR-0020 records the reason and the
proposed measurement-based calibration needed before choosing one. Existing
independent oracle and import tolerances are unchanged.

## 2026-12-17: the geometry fingerprint is rounded to the micrometre (HORN-259)

The CI 3-D stage refused its own points: the 32 solve jobs produced two
`geometry_sha256` values for one design on one commit (20 jobs one hash, 12
another), because the fingerprint hashed full-precision floats and two runners
differ in the last bits. `geometry_fingerprint` now rounds coordinates to the
micrometre before hashing, so the same design keeps one hash on every machine.

A run made before this change stores the unrounded fingerprint, so a CI 3-D
result from now on will not merge into it: start a new run and check it again.
