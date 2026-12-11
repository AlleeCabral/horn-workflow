# The run state schema (`state.json`)

`state.json` is the authoritative record of one run. It is written only through
`hornflow/io/state_store.py`. The schema itself lives in `hornflow/domain/state.py`
(`SCHEMA_VERSION`, `STATE_FIELDS`, `MIGRATIONS`); this page is the reader's summary, not a
second definition.

## Version and top-level fields

`schema_version = "1.2"`. Top level, in `STATE_FIELDS` order: `run`, `project`,
`requirements`, `driver`, `constraints`, `limit_impacts`, `feasibility`,
`architecture_candidates`, `acoustic_candidates`, `reference_profiles`,
`fold_candidates`, `simulation_runs`, `sensitivity_runs`, `manufacturing_variants`,
`visualization_artifacts`, `validation`, `critic_findings`, `decision_log`,
`final_recommendations`, `stages`.

## The loading rule

A state file whose `schema_version` is not the current one and has no registered
migration raises. The system never silently reinterprets old state.
`hornflow/domain/state.py::MIGRATIONS` holds the chain `1.0 -> 1.1 -> 1.2`, and each
step is recorded in the state's own `migrations` list.

What each step changed (all additive; no value is ever reinterpreted):

| step | issue | change |
|---|---|---|
| 1.0 to 1.1 | HORN-25 | `simulation_runs[].excursion_m` held rms displacement under a name that implied peak. Renamed to `excursion_rms_m`, and `excursion_peak_m` is derived from it. The values are unchanged. |
| 1.1 to 1.2 | HORN-22 | `run.inputs` (the definition and driver copy under `inputs/`, each with its SHA-256, plus the limits and the code version) and `run.status` (`running`, `completed`, `failed`, `interrupted`). A 1.1 run gets `inputs: null` and `status: completed`; a reader must say such a run is not reproducible rather than assume it is. |

Schema 1.0 was the first schema and never shipped outside this repository, so there is no
0.x migration.

## What sits beside it

A run folder holds `state.json`, `logs.jsonl`, `stages/<STAGE>/` and `deliverables/`
(the report, the printed shell, the viewer, the BEM inputs). The report and
`app_view.json` are projections of the state and are rebuilt from it, never edited by
hand; the pipeline, the local host and the CLI all write the state through
`hornflow/io/state_store.py`.

## The portable block, and the skeleton horn inside it

`portable` is written by `hornflow/manufacturing/portable/report.py` for every run: the
configured pieces, the mouth sizes with their 1-D and 3-D levels, and the build card.

`portable.skeleton` is added by HORN-222 and is additive: a reader that does not know
the key ignores it, and no schema version moves. It carries the skeleton horn's build
as the model made it (`hornflow/manufacturing/skeleton.py`), with joint B at every
joint and no frame (HORN-245):

- `printed_to_m` (0.29), `sections` (5), `joints_m` (J1 to J5) and `mouth_m`, the
  stations of the five laps and of the mouth strap, rounded to the millimetre;
- `parts`, one row per part, each with `section` and `ring`, its `size_mm`,
  `mass_kg` and `fits`: 20 tiles, 20 stiff bars (`kind` `stiff`), 4 ribs, the printed
  throat's pieces, the J1 collar, 20 corner rails and 40 latches. No row is a frame;
- `counts`, the six numbers the drawing's legend prints: `straps` (6), `cauls` (20),
  `stiff_bars` (20), `tiles` (20), `ribs` (4), `rails` and `latches`, and `frames` (0);
- `joint_b`, the lapped joint: `lap_mm` (40), `foam`, `step_mm` (the bore step the
  build-up makes, 11.1 mm), `straps`, `cauls`, `screws` (0) and one row per joint,
  `J1` to `J5` and `Mouth`, with its peak pressure, level, allowed bare gap, strap
  and caul counts and load per strap. The mouth row has `seal` false: its strap only
  holds the corners;
- `corner_rails`, the four corner seams of every section: `rails` (20), `latches`
  (40), the one `latch_load_n` every screen prints, the cord, the latch spacing and
  one row per section;
- `section_rows`, one row per section the page reads first: `index` (0 the printed
  throat, 1 to 5 the plywood sections), `label`, `pieces`, `tiles`, `bars`, `prints`,
  `mass_kg`, `heaviest_tile_kg`, `lowest_mode_hz`, `mouth_end_mm` (the bore at the
  section's mouth end), `ribs` and the joint it closes at, then one
  group row for the stiff bars (`group` true, `index` null);
- `cut_sheets`, one tab per kind of part (`tiles`, `bars`, `printed`) with the flat
  `outlines` of every part on it, so no two tabs draw the same shapes;
- `side`, the skeleton horn from the side: `length_mm`, `printed_to_mm`, `joints_mm`,
  `mouth_mm`, `laps` (one row per joint with its 40 mm span, its step and whether it
  seals), `lap_steps` (the 1-D model's level change at each lap and the total), one
  `sections` row per piece (the printed throat and S1 to S5) with its span in
  millimetres and its own closed `outline`, and the mouth's width and height. Build
  draws this instead of the portable side drawing, which is the L build's;
- `files`, every file a fresh run writes for this build (HORN-243): `folder`
  (`skeleton`), `dxf` (one per board, `skeleton/board1.dxf`), `csv`
  (`skeleton/parts.csv`, one row per part with its section, ring and board), `stl`
  (one per printed piece, `skeleton/print/<part>.stl`) and the `boards` and
  `printed` counts. Build offers exactly these and no other file;
- `mouth`, `mass_kg`, `checks` and `notes`. The check that used to read "Frame steps"
  reads "Lap steps, level change", with the 1-D model's number.

Build renders that block as it stands and derives nothing from it: the section and
ring rule is `skeleton.SECTION_NOTE`, the checks are the model's own. A run written
before this key existed has no skeleton block, and Build keeps showing the portable L
pieces for it.

## The test lap

`portable.test_lap` is written by HORN-234 and additive like the skeleton block, and
it became the test lap with HORN-245. It is the joint to build and measure before the
horn is made, from `hornflow/manufacturing/joints.py::test_lap_block`, and it carries:

- `tile_mm` (150), `steps` (five, in the order they are done), `pieces` and
  `parts_summary`, the number of parts and each kind listed once;
- `strap_n` and `strap_text`, the pull one strap should reach and the words the step
  and the numbers both print: the peak pressure at the worst joint times the test
  lap's own seal area. A run whose band the simulation does not cover says the pull
  was not taken and keeps the parts;
- `foam_mm` (3.00), `squeezed_min_mm` and `squeezed_max_mm` (2.10 and 2.55), and
  `step_mm` (11.1), the bore step the lap makes;
- `parts`, the lap's five kinds with their count, size, `made` (`cut` or `bought`) and
  material, `notes`, and `drive`, the station the pull was taken at;
- `evidence` (ANALYTICAL_ESTIMATE) with `badge`, and `stl_note`, which says the lap
  has no printed part and that the corner rails and latches are printed parts of the
  horn.

The same parts are written as `deliverables/portable/test_lap_parts.csv`, one row per
part with its count, its size in millimetres and how it is made.

