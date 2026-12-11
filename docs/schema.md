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
