# AKABAK: the manual 3-D check, its ground rules, and the way back

The 3-D check is manual by design; it is not an unimplemented feature. HornFlow writes
every input the AKABAK GUI needs, the owner solves and exports the spectra, and the
import validates them against the 1-D model. The ground rules lived only in
`docs/archive/history.md`, which stays as history; this page is the current one.

Verified environment (authoritative, do not re-litigate):

| fact | value |
|---|---|
| solver | AKABAK **Free 3.3.2 build 144** (`AKABAK_Demo_64r.exe`) |
| host | Linux, executed through the **Wine GUI** |
| head-less solve | **none usable** in this setup; unattended solving is not implemented |
| solved BEM state | the Free/demo build **does not write `.akpbe`**; it stays in RAM |
| exportable artifact | `.vips` spectra, exported manually, imported and validated by HornFlow |

## Where everything lives

| what | path |
|---|---|
| the run's BEM inputs | `runs/<run id>/deliverables/bem/` |
| the run's export folder | `runs/<run id>/deliverables/bem/export/` (the `.vips` files AKABAK writes) |
| the run's checklist | `runs/<run id>/deliverables/bem/akabak_recipe.md` |
| the GUI project (Windows/Wine side) | `~/AI projects/horn design/Saved/*.akp` |
| the launcher | `AKABAK/akabak.sh`, `AKABAK/free/AKABAK_Demo_64r.exe`, `AKABAK/free/VACS/VacsViewer.exe` |
| Wine settings | `~/.wine/drive_c/users/alex/Local Settings/Application Data/RDTeam/Akabak.ini` |

## Ground rules (learned the hard way)

1. **The demo cannot write the BEM result file (`*.akpbe`).** The solved BEM state lives in
   RAM only. Consequence: `BEM-Meshing` and `BEM-Solving` are expensive and must not be
   re-run without need; `LE-Solving`, `Ob Spectra` and `Ob Fields` are cheap because they
   use superposition, *"as long as we do not change the acoustic boundary condition the
   BEM-part does not need to be re-solved"* (Appendix/Processing).
2. **Always save the project (`File → Save As…`, new name) before an experiment.**
   Result files are never saved, so the model is the only thing worth keeping.
3. **Symmetry is a property of the mesh, not a solver switch.** `Symmetry = xy` requires the
   *cut* quarter mesh (`bem_quarter.msh`, nothing in the x=0 / y=0 planes). With it: 640
   elements, about 17 s solve instead of 50 min. Tick it *before* solving.
4. **`Global → Meshing → Edge Length` stays empty** for the production run. `0.1 m`
   refines 640 to 1398 elements and costs 4 min instead of 17 s for no audible gain at
   200 Hz.
5. **Driver terminals (Elec-Dyn Driver):** `s`/`t` = voice coil (source / GND),
   `u` = diaphragm **front** → `Rad1` → driven BEM group `Throat`, `v` = diaphragm **rear**
   → `Encl` (Vb = 0.028 m³). Acoustic pair on one edge, front above rear.
   An `Enclosure` has a single free pole (the other pole is implicitly ground:
   LEM-Part/Cmps/Enclosure.html, *"a two-pole, where one pole is always grounded"*).
6. **Couple the diaphragm to the mesh only once**: either `Rad1` (*Ref to BEM = Throat*)
   with `Diaph front`/`rear` = `- not referenced -`, **or**
   `Diaph front → Reference = Elements (mesh file) - Throat` with `Rad1` deleted. Never
   both.
7. **Status bar:** *"BE-Meshing, BE-Solving, LE-Solving, Ob Fields, Ob Spectra indicate the
   state of the calculation stack. **Green means done. Red means unfinished.**"*
   (Desktop/_Index.html). Red means press that stage. The leftmost icon is *Result File
   Saving*, crossed = disabled (demo / no release code), which is why no `.akpbe` appears.
8. **AKABAK's dB is peak-referenced** (`p0 = √2·20 µPa`), which is +3.01 dB above
   rms-referenced dB SPL. Its `Data_LevelType` in the `*.vips` files tells you which
   convention a curve uses (`Peak` / `SoundPressure` / `Impedance10`). The import removes
   the peak convention, so every stored curve is rms-referenced.
9. **Export setup** (set once): `Options → Preferences → VACS` = `File` + `Text format`,
   folder `Z:\home\alex\AI projects\horn-workflow\results\jbl_1200b\bem\export`.
   Observation stages only write files when they *run*; changing the preference
   afterwards re-emits nothing.
10. Known cosmetic issue: the driven element group is literally named **`Thoat`** (typo)
    and `RadImp1` references it. Harmless, leave it.

## What HornFlow generates

`runs/<run id>/deliverables/bem/` receives:

* `bem.msh`: the MSH 2.2 surface mesh (fold-aware cavity for the pipeline);
* `driver_le.txt`: the lumped-element driver script;
* `bem_manifest.json`: the run manifest (run id, UTC timestamp, project, solver and
  version, the expected `export_dir`, the expected export globs, and the SHA-256 and size
  of every input handed over);
* `akabak_recipe.md`: the run-specific checklist (run id, exact paths, expected
  filenames, the tick-as-you-go actions, troubleshooting, and the import command at the
  end).

## The manual-solve state machine

```
GUI_REQUIRED -> MANUAL_SOLVE_PENDING -> VIPS_IMPORTED -> BEM_COMPARISON_COMPLETED
  -> BEM_VALIDATED | BEM_REJECTED
```

Two states were retired on 2026-12-02: `INPUTS_GENERATED` and
`MANUAL_SOLVE_COMPLETED`. The pipeline never entered either, so they were bookkeeping a
user never saw. A run written before that date still loads, because the state is migrated
in memory on read (`hornflow/physics/solvers/manual.py::migrate`), with
`INPUTS_GENERATED` reading as `GUI_REQUIRED` and `MANUAL_SOLVE_COMPLETED` as
`VIPS_IMPORTED`, and the state file is never rewritten.

The two decided states may only return to `VIPS_IMPORTED` (an explicit **re-import**
edge: a fresh export supersedes an earlier decision, and the old decision stays in
`decision_log`). A candidate can never be `BEM_VALIDATED` before a `.vips` import plus
comparison has run.

## The eight import checks

`expected_file_exists`, `files_non_empty`, `frequency_grid_valid`,
`required_spectrum_present`, `values_numeric_finite`,
`export_timestamp_after_inputs` (hard) and `belongs_to_run`,
`run_manifest_matches` (soft, provenance). A hard failure leaves the state at
`MANUAL_SOLVE_PENDING` and says what to fix; only a full pass reaches `VIPS_IMPORTED`.

## The way back

After the GUI solve, export the `.vips` spectra into the run's export folder and import
them:

```bash
python3 -m hornflow.cli import runs/<run id>/deliverables/bem/export
```

The app's **Import and validate** button calls the same function
(`hornflow/app/actions.py::import_export`), so the shell and the page validate, compare
and advance the state the same way. The import writes the report and `app_view.json`
from the new state, and the Sound tab's ground card reads the same record. The tolerance
defaults to the manifest's value and then to 6 dB; anything outside 0.5 to 20 dB is
refused (`python3 -m hornflow.cli import --help`).

## Where the code is

| module | responsibility |
|---|---|
| `hornflow/physics/solvers/manual.py` | `ManualSolveState` and its legal transitions, the run manifest, the checklist text |
| `hornflow/physics/solvers/bem_manual.py` | the eight checks, the 1-D comparison, the import report |
| `hornflow/workflow/bem_import.py` | validate, compare, advance the state machine, rewrite `state.json` |
| `hornflow/app/actions.py::import_export` | the app's and the CLI's one import path (lock, tolerance, confinement, refresh) |
| `hornflow/bem.py` | the `.vips` parser and the shared folder, ranking and comparison helpers |
