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
as the model made it (`hornflow/manufacturing/skeleton.py`):

- `printed_to_m` (0.29), `sections` (5) and `joints_m`, the joints from the printed
  throat to the mouth, rounded to the millimetre;
- `parts`, one row per part, each with `section` and `ring`, its `size_mm`,
  `mass_kg`, `fits`, and for a tile its `stiffness_nm`, `first_mode_hz` and `verdict`;
- `joint_b`, the lapped joint: `lap_mm`, `foam`, `straps`, `cauls`, `end_bars`,
  `screws` (0, and the block says so) and one row per joint with its peak pressure,
  level, allowed bare gap, strap count and load per strap;
- `section_rows`, one row per section the page reads first: `index` (0 the printed
  throat, 1 to 5 the plywood sections, 6 the mouth frame), `label`, `pieces`,
  `mass_kg` and the `joint_m` the section closes at;
- `cut_sheets`, one tab per kind of part (`tiles`, `frames`, `printed`) with the
  flat `outlines` of every part on it, so no two tabs draw the same shapes;
- `side`, the skeleton horn from the side: `length_mm`, `printed_to_mm`, `joints_mm`,
  one `sections` row per piece (the printed throat and S1 to S5) with its span in
  millimetres and its own closed `outline`, and the mouth's width and height. Build
  draws this instead of the portable side drawing, which is the L build's;
- `mouth`, `mass_kg`, `checks` and `notes`.

Build renders that block as it stands and derives nothing from it: the section and
ring rule is `skeleton.SECTION_NOTE`, the checks are the model's own. A run written
before this key existed has no skeleton block, and Build keeps showing the portable L
pieces for it.
