# Phase 3 execution ledger (HornFlow)

Plan: `docs/superpowers/plans/2026-12-01-phase3-headless-bem.md` (merged as #80, `fa1236c`)
Epic: HORN-7 "Phase 3 Headless BEM"

This is the copy of `.superpowers/sdd/phase3/ledger.md` taken when the epic closed
(HORN-146, 2026-12-02). It records why, never what is left to do: the open items are
in Jira (HORN-142, worked in Part 3 of this run; HORN-124, HORN-140, HORN-143 and
HORN-68 leave the epic with a note).



## Rulings made before task 0.1

- **The self-review has no `new_task` tool in this harness.** As in Phase 2, each
  batch gets a written self-review against the diff, the plan task and the spec,
  performed after the last task of the batch and before the merge. Cost if wrong:
  the second pair of eyes is the author's; the owner's whole-phase review is the
  gate that compensates.
- **The plan's `2026-12-01` file name stays.** The owner wrote it; renaming it
  would break the plan's own references.

## 2026-12-01: task 0.1, one bend-risk model (HORN-108)

`Bend.risk` is now the merged word (radius ratio, phase skew, transverse mode; the
strictest wins) and D3, the view and the report read it.

- **Ruling: D3 ranks the folded candidates; the straight reference is the fallback,
  chosen only when no fold fits.** Without that, the straight candidate wins every
  vote by having no bends to flag, which switches the folded architecture off
  silently. Cost if wrong: an owner who wants the straight horn whenever it fits the
  brief has to say so.
- **Ruling: a saved path gets the choice when it passes the hard checks** (design
  call 1), as `live.choose_saved`; task 0.4 adds the recorded reason and the Viewer
  sentence. Cost if wrong: a saved path that is valid but acoustically poor is built
  without a D3 comparison, which is what design call 1 asks for.
- **The JBL's chosen fold changes to the most compact U fold** (`u_fold-r0.33-175`,
  high risk) because the merged word marks every folded candidate high at 200 Hz.
  The migration note's D3 numbers are rewritten in task 0.7.


## 2026-12-01: task 0.3, bend editor correctness (HORN-110)

- **Rulings: the editor's three view buttons are removed, not repaired.** Orbit,
  Cutaway and Dimensions did nothing in the bend toolbar, and the page's own 3-D
  toolbar already has all three; a second row of dead buttons was the honest
  choice to delete. Cost if wrong: the mockup 02 layout in task 0.5 has to place
  those controls somewhere else, which it does.
- **"Add a bend" no longer invents a radius.** It copies the model's suggested J
  bend from `view.bend.presets`, so the browser has no bend arithmetic left.
- **The S preset on the JBL duct is a failed check, not a pass.** Any radius that
  fits the 1.5 m path makes the 1.0 m duct cross its inner wall, so the test pins
  that the S is *evaluated* (two bends, opposite turns, checks present) rather
  than refused. Cost if wrong: an owner who expected a buildable S on this horn
  will read the failed check as a bug; the geometry says otherwise.
- **A path that cannot fit is a 200 with `fits_length: false`**, and the editor
  keeps the last scene and report. 400 stays for malformed input.


## 2026-12-01: task 0.5, the bend view as mockup 02 (HORN-112)

- **The 2-D side view is the main view; "3-D view" is one click away.** It is drawn
  from `hornflow/fold/side_view.py`, computed once in the orchestrator and carried
  in the chosen candidate's metadata, so the page has it at load. The in-plane half
  width is the section's height; the plane is whichever of x-z or y-z the path turns
  in.
- **The header truncates instead of wrapping.** The strip keeps the full text in a
  title and shows the readable part of the run id (no `run_` prefix). The old test
  that required the strip to wrap is updated to require the ellipsis and the title.
  Cost if wrong: a very long project name is now shortened rather than wrapped, and
  the tooltip is the only way to read it whole.
- **The parts list is a `details` Layers menu** in the shipped shell.


## 2026-12-01: owner rulings accepted before Batch A

- **D3 ranks the folded candidates only.** The straight reference stays the
  fallback, never a contender, so folded architectures are not switched off by
  the candidate that has no bends. Revisit in Phase 4: the telescoping printed
  horn is straight and becomes a real build option there.
- **A saved path wins when it passes the hard checks** (design call 1). D3
  ranks the generated presets only.

## 2026-12-01: speed rules for the rest of the phase (owner, batch 0)

1. Never run two heavy jobs at once: no docker build or `docker compose run` while a
   pytest or `tools/check.sh` runs, and only one `tools/check.sh` at a time.
2. Per pull request: `tools/check.sh --fast` plus CI. The full `tools/check.sh` and
   `tools/revert_proof.py` run once per batch, on the batch's last branch.
3. One git worktree per branch (`git worktree add ../horn-<key> <branch>`), not stash
   and switch in the main folder.
4. Task 0.9 (Docker) is parked and finished as the last item of Batch 0, in one go:
   git in the image and a bind-mount of the repository for the check service; one
   build, one check run, two lines pasted.
5. Tests of `tools/revert_proof.py` itself are exempt from the revert proof (undoing
   the tool undoes the prover). `--exclude tests/test_revert_proof.py` is passed and the
   exemption is noted in the pull request.

Cost if any is wrong: the batch's single full check misses a regression that a per-PR
full check would have caught earlier; CI on each pull request is the compensating gate.


## 2026-12-01: task 0.6, maintainability refactors (HORN-113)

- **`app.js` keeps its own `fmt` and `post`.** The shared `dom.js` holds the copies
  that were identical; `app.js`'s `fmt` prints strings (not "n/a") and its `post` names
  the host in its error text, so unifying them would change what the page says.
  Cost if wrong: two of the three helpers still have a second copy, which the review
  named but whose behaviour differs.
- **`evaluate_path` takes an optional `stations`** so the straight reference keeps its
  80-point sampling while every caller goes through one function.
- **The history rule is a preflight rule, not a review note.** It fails on `review item`,
  `Review Focus item` and `used to` in `hornflow/` and `tools/`; its own pattern line is
  `preflight:ignore`.

## 2026-12-01: task 0.9, Docker (HORN-116)

- **The check service bind-mounts the repository and uses the image's interpreter.**
  `working_dir: /src`, `.:/src`, `HORNFLOW_PYTHON=/app/.venv/bin/python3`, and
  `tools/check.sh` honours `HORNFLOW_PYTHON`. The image runs `git config --system
  --add safe.directory '*'` so `git ls-files` works on the mounted copy.
  Cost if wrong: the check reads a bind-mounted tree, so a colleague's uncommitted
  edits are what gets checked, which is what the owner's own `tools/check.sh` does too.


## 2026-12-01: Batch 0 closed

Nine pull requests, one issue each: #81 HORN-108, #82 HORN-109, #83 HORN-110,
#84 HORN-111, #85 HORN-112, #87 HORN-114, #88 HORN-113, #86 HORN-115, and
#89 HORN-116 (Docker, the batch's last branch). The batch self-review is
`batch-0-review.md`; it found one wording bug in `_finished_state`, fixed inside
HORN-116 before the merge.

Batch evidence, on HORN-116's branch after rebasing onto the merged batch:
`tools/check.sh` 680 passed, `check: green`; `tools/revert_proof.py --exclude
tests/test_revert_proof.py` 4 new tests, all failed without the change; the Docker
check ran once in the image (666 passed, 1 skipped, green).

Carried to the next Batch 0: `docker compose run check` writes `__pycache__` into the
bind-mounted tree; `app.js` keeps its own `fmt` and `post`.

## 2026-12-01: Batch A closed

Four pull requests, one issue each: #90 HORN-117, #91 HORN-118, #92 HORN-119,
#93 HORN-120. Branch chain for the stacked three is `fix/HORN-117-mesh-quality`
-> `feat/HORN-118-body-mesh` -> `feat/HORN-119-realised-slice`; #93 is off `main`.

Evidence on the integration tip (3.1 + 3.2 + 3.2b + 3.3 merged into
`batch/A-integration`): `tools/check.sh` theory 152/152, preflight ok (7 rules),
701 passed, `check: green`. `tools/revert_proof.py --exclude
tests/test_revert_proof.py`: 19 new tests, all failed without the change. The
full check overlapped a one-off bempp sphere experiment, so its 392 s is not a
timing claim; no timing in this batch is.

Rulings:

- **`body_mesh` is the closed air boundary** (throat disk, inner wall, mouth
  disk), not the solid shell. It is the only surface that is both closed and
  tagged `throat`/`wall`/`mouth`, and it is what the solver and the slice need;
  the thick wall stays `shell_mesh` for the printable body and the GLB. Cost if
  wrong: the "thick-wall body" wording in the plan reads narrower than built.
- **The realised-area slice reads the mesh's own station rings.** The body mesh
  writes the section the law wrote at each station, so the slice equals the law
  by construction for a clean fold; the mesh can still disagree through a
  bent-in-on-itself wall (the squeezed-bend test pins the enclosed volume
  falling short of the area integral). A bend-aware sweep that deforms the
  section is not in this phase. Cost if wrong: the audit's "the number cannot
  fail" concern is reduced, not eliminated, until Phase 4 geometry.
- **The optional baffle ring is outside the lambda/6 promise.** It is a legacy
  AKABAK plane, not part of the headless body, and its outer edge is set by the
  baffle size, not the wavelength. Cost if wrong: an AKABAK cross-check mesh is
  coarser than the promise at the baffle only.

Self-review (`ponytail-review` on the batch diff): fixed in the batch, (a)
`mesh_report` missed reversed faces whose repeated direction sorted the other
way; (b) `_add_ring_quads(flip=True)` reordered the triangles without reversing
them, so `shell_mesh`'s outer wall carried the inner winding. Noted, not fixed:
`suggest_mesh` and `horn_mesh` both walk 120 section outlines (one to size, one
to grade); `WebsterRadiation.pressure_per_volume_velocity` is a piston
approximation for off-axis points.

## 2026-12-01: Batch B stopped at the D1 decision

Pull requests: #94 HORN-121 (registry), #95 HORN-122 (bempp adapter), #96 HORN-123
(ADR-0018). Branch chain `feat/HORN-121-solver-registry` ->
`feat/HORN-122-bempp-adapter` -> `feat/HORN-123-validation`, on top of Batch A's
`feat/HORN-119-realised-slice`.

Rulings:

- **Stage 10 runs the headless solver only when `limits.run_3d` asks.** The suite
  must not pay a 24-frequency solve, and the pipeline still writes the AKABAK
  cross-check inputs until HORN-126 retires the import. Cost if wrong: the default
  pipeline does not produce a 3-D result until the app or the owner asks for one.
- **`tools/check.sh` fails without bempp-cl** unless `HORNFLOW_ALLOW_NO_BEM=1`; a
  skipped BEM test is not a pass (plan Global Constraints). Cost if wrong: a
  colleague without the optional wheel has to pass the flag or install it.
- **The bempp adapter is interior-rigid for now.** The mouth is rigid; the coupled
  interior/exterior interface is the missing model. Cost if wrong: nothing can be
  called a validated 3-D horn result, which is the truthful state.

Measured on 2026-12-01, alone, with bempp's JIT warm:

- pulsating sphere, radius 0.3 m, 60 and 200 Hz: worst 1.8 percent of the analytic
  magnitude (1280-element icosphere) - the time-convention pin;
- driven interior sphere, 60 Hz: pressure magnitude within 0.5 percent of analytic;
- straight JBL cavity, 60 Hz throat impedance: `0.4 + 194 j` against the 1-D rigid
  mouth `3033 j`. The gap is the missing radiation, not a tolerance.

**Owner decision (2026-12-01, accepted): no coupled interface.** The adapter is
now the **exterior** formulation on an open thick-wall body: the bore is part of
the exterior domain, the throat patch is the driven Neumann surface (unit volume
velocity), the inner and outer faces are rigid and the mouth is open. The acoustic
wall is at least 0.3 x max_edge (80 mm at 200 Hz); the 80/120 mm sensitivity check
is the evidence still owed. The capped-cavity solve stays only as the jump-relation
test.

Measured 60 Hz convergence against Webster, straight JBL cavity (the manifold mesh
without the throat-rim weld): `|Z|/|Z_W|` = 2.98 at 1548 triangles, 1.73 at 4316,
1.31 at 11084. Right trend, so discretisation, not convention. **Not yet run:** the
80/120 mm sensitivity, lambda/6 vs lambda/10, the 24 exact Rad1_23Sept26
frequencies, the two negative controls, and the 1 Hz sweep. No D1 value is claimed
and no `BEM_VALIDATED` state is written. 3.7 and Batch C (HORN-124 to HORN-128) are
not started. The D1 1-to-2 dB target is unchanged.

## What this phase still has to do after Batch 0

Batches A, B and C (HORN-117 to HORN-128) are not started: mesh quality and the body
mesh, the injectable radiation seam, the solver registry and the bempp adapter, the
Rad1_23Sept26 validation and the ADR, the ground-versus-free-standing answer, the
generalised import, and the two UI screens. `bempp-cl==0.4.2` is installed in `.venv`
and listed in `requirements-optional.txt`.

## 3.6 rulings, 2026-12-01 (second pass, HORN-123 reopened)

- The 1-D against 3-D comparison at 60 Hz (1.05 dB at 5 104 elements, 1.18 dB at
  10 208) is the **D1 model check** (3 dB) and it **passes**. The 1 to 2 dB band belongs
  to the D1 **solver** check, headless against AKABAK.
- `568.7 + 5314.9 j` is the `piston_infinite_baffle` 1-D value, not a rigid-mouth one;
  AKABAK `RadImp1` says `270 - 5150 j` at 60 Hz, so the 1-D model and AKABAK agree to
  0.3 dB. The old 2.98/1.73/1.31 numbers were the same reference at coarser meshes.
- The negative controls share a dataset with the reference check: the same 3-D numbers
  are compared against the wrong design. `Jbl1200B_horn_19Sept26` and
  `Rad1_22Sept26` are the same older horn (both -37 dB on mic and excursion), so the
  two controls test the mic and the excursion channels respectively. Their `RadImp1`
  is identical to the reference in magnitude, so impedance cannot discriminate them.
- Solve timings measured while other jobs ran are not evidence: only a timing measured
  on an idle machine goes into the ADR.
- `tools/task doctor` counts a freshly started branch (no commits yet) as a merged
  branch still checked out. Workaround used: commit before starting the next task.
  Filed as a Batch 0 item.
- Wall sensitivity measured alone (80 against 120 mm, sides 8, single-layer exterior):
  impedance 0.080 / 0.342 / 0.347 dB and SPL -0.309 / 0.340 / 0.339 dB at 60, 120
  and 200 Hz. Under the 0.5 dB the ADR promises, so the acoustic wall choice does not
  move the answer.
- D1 solver check, 24 Rad1_23Sept26 frequencies, 5 104 elements, single-layer exterior,
  measured alone: worst 15.5 dB on |Z| (at 101 Hz), 11.9 dB on the SPL (at 154 Hz),
  9.3 dB on the excursion (at 82 Hz). Inside 2 dB only at 60 Hz on |Z| (1.36 dB).
  Both negative controls rejected, so the check discriminates. Verdict: outside the
  band, stopped for the owner. Nothing shipped, nothing landed.
- The early "0.14 dB at 60 Hz" reading was wrong: `spl[0]` was the 20 Hz point of a
  400-point grid, not 60 Hz. The 24-row table is the evidence; a single printed number
  from a broadcast array is not.

## 2026-12-02: 3.6 parked, 3.7 parked, Batch C opens

- **Ruling: a parked task needs a park transition in `tools/task`.** `tools/task land`
  moves the issue to Done and there is no other way to the board, so HORN-123 reads Done
  while the validation it scoped is unfinished. The parked scope lives in HORN-142 and in
  ADR-0018's "Parked" table. A `tools/task park <key> <reason>` that moves the issue back
  to In Progress and writes the reason is a Batch 0 candidate; filed here, not built.
- **3.7 (HORN-124) is parked, not dropped.** The irregular frequencies of the 80 mm wall
  start near 2 kHz, outside the 60 to 200 Hz band, so the probe is not evidence for D1.
  The branch stays, the probe is rebased on main with its four tests green, and the
  comment on the issue links it to HORN-142.
- **Every 3-D number carries "3-D BEM, not validated"** from the view model until HORN-142
  closes: the badge is the parked state of ADR-0018, not a wording choice.

## 2026-12-02: 3.9 the retired manual states (HORN-126, PR #103)

- **Ruling: 3.9 went before 3.8 and the rest of Batch C.** 3.9 was the only Batch C task
  that was already half-built on its branch and needs no BEM solve and no live screenshot,
  so it is the one that could be finished and landed inside the context box. Cost if
  wrong: Batch C lands out of order and 3.8, 3.10 and 3.11 wait for the next task.
- **The two retired states are migrated, not rewritten.** A run written before today keeps
  its bytes; the view, the import path and the decision rules read the migrated name
  through `manual.migrate`, and the view's chain drops the retired names so the page shows
  the machine it runs under. The stored chain in an old state file is exactly the kind of
  stale bookkeeping this task is about.
- **AKABAK is documented as a cross-check appendix** in `docs/app-local-multitab.md`, which
  is what the 2026-12-01 D1 amendment made it. The W5 checklist stays as a memory aid.
- **Still owed in this batch:** 3.8 (HORN-125, worktree open, issue In Progress), 3.10
  (HORN-127), 3.11 (HORN-128), the batch self-review, and the phase-end steps (full check on
  main, the default 3-D solve with its time, screenshots at 1280 and 1440, thermo-nuclear on
  the phase diff, the review prompt).

## 2026-12-02: 3.8 ground against free-standing (HORN-125)

Both cases solved on one body mesh, recorded in the run (`validation.three_d`), in a
Diary note, in the report's section 11 and in the app's Results tab with the badge.

Measured alone, JBL U fold, 24 frequencies 60 to 200 Hz, one mesh for both cases
(1 424 triangles, 705 nodes, image 2 848 / 1 410), whole pipeline 661.6 s:

- ground against free-standing at the mic, 1 m on the mouth axis: **+0.78 dB mean,
  worst 9.18 dB** (from -1.85 dB at the bottom of the band to +9.18 dB near 190 Hz);
- the same on |Z_throat|: **-1.41 dB mean**, -3.76 to +7.74 dB per frequency;
- the ground case against the 1-D half-space model at the same point: **+8.74 dB mean,
  worst 17.3 dB**, so outside D1's 3 dB model-check band.

**Ruling: the -8.6 dB offset stands, and it is not a placement effect.** The image moves
the mic level by only +0.78 dB mean, so the ground-versus-free-standing difference does
not explain an offset of that size; the headless 3-D SPL sits 8.7 dB above the 1-D
half-space model at 1 m where AKABAK's was 6 to 9 dB below it, which is the parked
question HORN-142 owns. The verdict is computed by the model
(`_ground_comparison`) and reaches the user as the run's Diary note, the app's block and
the report line, never as a closed claim. Cost if wrong: the offset is explained by
something the 3-D run cannot see (the AKABAK reference body), and this run says so.

**Ruling: the stage-10 solve grid is the 24-point geometric passband grid**, not the
400-point curve grid. The plan's budget is 24 frequencies and the reference exports 24
points across 60 to 200 Hz; the coupled driver network has its own grid, so the 24
throat impedances are interpolated onto it and the outputs read back at the 24
frequencies (the recipe `bem_validate._finish` already used). Cost if wrong: the 3-D
curve has 24 points and the driver coupling between them is interpolated.

**Ruling: 3.8 solves a comparison mesh (k=4, every second station, 1 424 triangles), not
the lambda/6 body.** A lambda/6 body of this geometry is 16 224 triangles and 8 065
unknowns; one such solve already costs more than the plan's whole 10-minute budget and
the pair cannot run at all. Both cases share the mesh, so the difference is one mesh's
difference, and the record carries `max_edge_over_lambda` = 0.353 (the longest edge,
0.61 m, sits where the ring frame turns 55 degrees in the last station of the bend).
Cost if wrong: absolute 3-D levels on this fold carry mesh error; every number keeps
"3-D BEM, not validated".

**Ruling: the image carries the same source as the body.** The mirror doubles the throat
area, so a drive normalised by the total area halves each patch and cancels the ground
gain exactly (measured on 2026-12-02: 6.02 dB short). `meta["ground_images"]` is what
`_exterior_drive` divides by.

**Ruling: the 3-D cases stay out of `Pipeline.runs`.** The excursion gate and the DSP
recommendation read that mapping and require one frequency grid across it
(`gates.py`), while the 3-D runs are the 24-point grid; keeping them there raised
"the simulation runs do not share one frequency grid". They live in
`state.simulation_runs` and `validation.three_d` instead, so the gated curve stays the
1-D model's. Cost if wrong: the Xmax gate does not see the 3-D excursion.

**Carried to the next Batch 0:** the folded body mesh's longest edge is 0.61 m where the
ring frame turns 55 degrees in the last station of the bend, so a k=12 body still has
lambda/4.1; the body mesh needs the same lambda/6 station refine the straight mesh got in
3.1. Nothing in the plan promised it for the folded body.


## 2026-12-02: 3.10 design before it starts (context rule at 85 percent)

Stopped after 3.8 shipped (#104 armed): the next task, 3.10, is a full field-map and polar
task and would have started on a context with no room to finish it. HANDOFF.md carries the
state; these are the decisions already taken so the next run does not re-derive them.

- **Ruling: the field grid is evaluated inside the solver's per-frequency solve**, not by a
  second pass over the points. One boundary solve answers the observation point and every
  grid point (the single-layer potential is cheap once the surface unknown exists), so a
  mouth grid plus two arcs costs a fraction of a frequency. Cost if wrong: `SimulationRun`
  grows a grid-shaped block in `metrics`, and every point set is bounded by memory rather
  than by solve time.
- **Ruling: the map is the ground case**, because D7 makes the standing horn the reference;
  3.11's ground-against-free-standing curves then reuse the same function with
  `case="free"` on the same body mesh.
- **Ruling: the GLB carries per-vertex colours** (`COLOR_0`), added to `gltf.write_glb` as
  one optional accessor per part; a part without colours keeps its `baseColorFactor` and
  the scene is byte-identical. Cost if wrong: one more attribute the vendored Three.js
  r128 loader has to accept (it does since r125).
- **Ruling: the polar plot is a coordinate map in `charts.js`**, inside the marked
  coordinates-only block, like the line chart; the angles and dB arrive from the model.

## 2026-12-02: 3.8 follow-up, the ground plane and the oracle (HORN-125, PR #105)

- **Ruling: the ground is the horizontal plane through the body's foot, x = -1.218 m.** The
  horn stands on its foot: x is up, z is the horn axis, y is the width. The mirror #104 used
  was a side plane (y = -0.88 m), which is why ground against free read +0.78 dB where a floor
  gives about +6 dB. Cost if wrong: the standing orientation is stated, not configurable.
- **Ruling: no -8.6 dB conclusion while HORN-142 is open.** The 1-D against 3-D numbers are
  recorded with their reason; the run, the Diary note, the report and the Results tab say
  "not decided: 3-D BEM not validated (HORN-142)" and nothing more.
- **The oracle is the guard:** pulsating sphere radius 0.3 m, centre 0.5 m above the plane,
  mic 1 m from the centre, 60 and 120 Hz, against the sum of the two analytic monopoles within
  1 dB. Either of the two errors (wrong plane, shared drive) misses it by decibels.
- Rerun, same 24 frequencies and one 1 424-triangle mesh: **+6.95 dB mean** ground against free
  (+6.32 dB at 60 Hz, worst 10.08 dB), **+0.04 dB** on |Z_throat|, 1-D against 3-D ground
  +14.92 dB mean (recorded, not decided). ADR-0018 carries the orientation and the numbers.

## 2026-12-02: 3.10 the field map and the polars (HORN-127, PR #106)

- **Ruling: the grid is evaluated inside the per-frequency solve.** One solve answers the
  observation point and every grid point (`observation_points`), so six frequencies, a 7 x 11
  mouth grid and 74 arc points cost 6 solves, not 60. Cost if wrong: a big grid is bounded by
  memory, not by solve time.
- **Ruling: the map is the ground case** (D7's reference); 3.11 reuses `evaluate` with
  `case="free"` on the same body mesh.
- **Ruling: the mouth grid is inset from the lip and the key says so.** With 0.6 m elements the
  field within one element length of a wall is not readable, so the map's 101.7 to 134.3 dB
  spread at 124 Hz is a shape, not a level; the badge and the note say it, and no number from
  the map is quoted alone.
- **Ruling: only the mouth part carries `COLOR_0`.** Every other GLB part keeps its
  `baseColorFactor`, so the duct, the markers and the centreline are byte-identical to 3.8.
- Measured: 54 solves, pipeline 401.5 s (3.8's comparison unchanged at +6.95 dB mean), legend
  5 stops from 134 to 102 dB, 6 curves per polar, screenshots at 1280 and 1440.

## 2026-12-02: Batch C self-review

`batch-c-review.md`, on the batch diff `1066a5a..09593d7` (29 files, +1 351 / -103: 3.9, 3.8,
the 3.8 follow-up, 3.10). No Critical. Three Important: the comparison mesh is lambda/2.8 at
0.61 m (HORN-142 owns the refine; the badge and the record carry it), the Results tab prints
the field key before 3.11 draws the map that belongs beside it, and `_exterior_drive` keeps
an unused `ids` (Batch 0). Four deferred minors. Written as a reviewer reading the diff, not
as the author: the one finding that would have been Critical (a verdict on the -8.6 dB
question while HORN-142 is open) was found and fixed before the review, in #105.

**Batch C is not complete:** 3.11 (HORN-128) is not started. The context rule stopped this
run after 3.10 shipped, so the batch self-review covers what exists and 3.11 stays open with
its design in `field-map-draft.py`'s successor notes and the mockup 03 regions.

## 2026-12-02: 3.11 sound at the event, and the thermo-nuclear move (HORN-128, PR #107)

- **Ruling: the event view reuses 3.10's polar for coverage.** 3.11 asks for "polar coverage"
  and the arcs are already solved; a second arc solve would give the same numbers. The page
  therefore shows the polar twice (field block and event block); the map, the distance curves
  and the figures are the new data. Cost if wrong: one duplicated chart on the Results tab.
- **Ruling: the map is one frequency, 80 Hz**, the bass anchor of the mockup, and the distance
  curves are the straight-ahead line at ear height for both cases. The floor's placement is an
  assumption, not a measurement: near edge 10 m ahead, centred on the axis, size from
  `brief.dance_floor_m` (10 x 8 m default). The review prompt says so.
- **Ruling (thermo-nuclear): the three 3-D evidence blocks moved to `app/evidence.py`.**
  `view.py` had reached 1 388 lines with 91 of them the blocks this phase added; it is back to
  1 301 and assembles instead of owning the words. Filed, not fixed: `orchestrator.py`'s stage-10
  bookkeeping (837 lines), the mesh policy inside the solver, the duplicated band-frequency
  helper, the amber ramp in two places.
- Measured: 56 solves, pipeline 360.9 s. Figures at 80 Hz: 104 dB 10 m ahead at ear height,
  ground +7.9 dB against free-standing at 10 m, 3 dB-down width 22 m at 10 m.

## 2026-12-02: Phase 3 end

- Full check on the batch tip (#107): `tools/check.sh` and `tools/revert_proof.py` green in
  `tools/task land`; the fast check on the branch was 580 passed.
- The default 3-D solve with `run_3d`: 56 solves, 360.9 s, on the JBL run.
- Screenshots at 1280 and 1440 from the live app: `docs/ui/phase3/results-1280px.png` and
  `results-1440px.png` (ground comparison, field key and polars, sound at the event).
- `thermo-nuclear-review.md`: one finding fixed in the phase (the evidence blocks moved to
  `app/evidence.py`), four filed for the next Batch 0.
- `final-review-prompt.md`: the owner's click-through checklist and the honest state of the
  numbers.
- **Not closed by this phase:** HORN-142 (no 3-D number is validated), HORN-124 (parked),
  HORN-143 (theory doc), the 0.61 m body-mesh edge, and the four filed maintenance items.

## 2026-12-02: Batch 0 after the phase review (HORN-144, HORN-145)

- **Blocking group, HORN-144, PR #108.** The playing pose derived from the fold
  (`domain/orientation.py`, `placement.up_axis` can override the vertical axis), the
  conditions printed on every 3-D level, the field-map note corrected, and the Viewer's
  "Run 3-D check" button posting `run_3d: true` through the run lock. D10 recorded as an
  open decision with the working assumption in the spec and at the end of ADR-0018.
- **Should-fix group, HORN-145, PR #109.** One field-map scale, at the frequency the map
  shows, read by the key, the legend and the GLB colours; ground-case arc points below the
  floor emitted as null (96 on the JBL U fold); the 3 dB-down width interpolated from the
  two crossings on a row at exactly 10 m (19 m, where cell counting said 22 m); the dead
  `_event_block` deleted; `brief.dance_floor_m` a strict pair, validated, settable in the
  Workflow brief and kept on freeze; and the stage at one body mesh and two solves, with
  the field map and the event read off them (48 solves, 295.4 s; it was 56 solves and most
  of 661.6 s). The mic stays the level point whatever points are passed.
- **Ruling: the event frequency is the band row nearest 80 Hz** (77.95 Hz on the JBL band)
  rather than an extra 80 Hz solve. Cost if wrong: the event reads 78 Hz instead of 80.
- **Ruling: the polars draw six of the band's own rows** instead of a second six-point
  grid. Cost if wrong: the curves sit on the band grid, not on a denser one of their own.
- **Ruling: `p_obs` is not written into `state.json`** for the 3-D runs (0.7 MB per case,
  nothing reads it there); the per-point field is recorded in `validation["field"]` and
  `validation["event"]`.
- **State corrected at the epic close (HORN-146):** HORN-128 was In Review while its PR
  #107 was already on main; it moves to Done. HORN-68, HORN-124, HORN-140, HORN-142 and
  HORN-143 leave the epic, each with a note; HORN-142 is worked in Part 3 of the run.
