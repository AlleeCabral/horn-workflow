# HornFlow roadmap: design

Status: approved by the owner on 2026-11-27, with decisions D1 to D8 recorded below. Source material: `docs/audit/2026-11-26-hornflow-audit.md` and the planning conversation of 2026-11-26.

## Intent

HornFlow is the owner's personal tool for designing and building their own horns. Development has felt confusing: two generations of tooling, a fragile manual AKABAK round trip, documents that contradict each other, and no issue tracker.

The goal is a tool the owner enjoys using. It should:
- go from "I have a driver and a box size" to "I have a validated horn I can build and carry to an event";
- give immediate interactive feedback;
- keep a memory of the design history;
- never claim more than its evidence supports.

## Goals

1. **Trustworthy core.** The run record cannot be corrupted or forged. Reports do not overclaim. Every run can be reproduced from its folder. (Audit findings S1 to S12, P1 to P12, B1 to B4, U1, U2, T1, T2.)
2. **Tuning bench.** Sliders on the main geometry and drive parameters. Stage 1 curves redraw immediately, a "ghost" of the previous design stays behind them, and Xmax is drawn on the excursion plot.
3. **Design diary.** A timeline of runs, a diff of inputs between any two runs, overlaid curves, and the reason a design was chosen. It replaces `handoff.md` and the history log.
4. **Honesty labels.** Every reported number carries its evidence level: `ANALYTICAL_ESTIMATE`, `ONE_D_SIMULATION`, `BEM_HEADLESS`, `BEM_AKABAK`, or `MEASURED`. A headline claim can never exceed its weakest input.
5. **Interactive bending.** The owner bends the horn's centreline in the 3-D viewer: drag bend points, set each bend's angle and radius. Length and area law are preserved. Box size, clearances, bend-risk warnings and panel lists update live.
6. **Headless BEM.** Stage 2 runs from Python with an open-source BEM solver (bempp-cl), coupled to the existing Python driver model. AKABAK becomes an occasional cross-check, and `tests/fixtures/bem_export/Akabak-Rad1_23Sept26-*` is the reference to reproduce.
7. **Build companion.**
   - For a folded design: plywood cut lists with real bend angles, and an exploded assembly view.
   - For transport: a **telescoping printed horn** that collapses for carrying to **outdoor events**. Sections nest inside each other, the joints seal and latch, and big sections are split into printable tiles. The tool reports collapsed volume and mass per piece.
8. **Measurement loop.** Import a measurement of the built horn (REW text export) and compare measured against modelled, with the `MEASURED` label.
9. **Nothing to install (optional).** A single offline HTML file that runs Stage 1 in the browser with Pyodide. Nice to have, not required.
10. **Project hygiene.**
    - One "start here" README; superseded documents archived.
    - GitHub Issues with the audit backlog.
    - The legacy and pipeline code paths merged behind one set of services.

## Non-goals

- No rewrite and no framework migration. ADR-0001 (wrap, do not rewrite, the validated core) still holds.
- No accounts, no cloud service, no database. The run folder stays the store.
- No Docker for now.
- The folded-horn preference stays a preference. The tool must never favour it over evidence.

## Anti-goals (failure even if it "works")

- A `BEM_VALIDATED` label, an architecture "win" or a "safe" gate that the evidence does not support.
- A bent or telescoping design shown as "valid" by a check that cannot fail.
- Interactive features that compute results in the browser that the Python model does not own (ADR-0013, ADR-0014).
- A telescoping horn that leaks, buzzes, or cannot be assembled at an event by one person.

## Constraints

- Python 3.12 only (decision D13): one CI job, no matrix. Production dependencies stay `numpy`, `scipy`, `PyYAML`, `matplotlib`.
- New dependencies are optional extras in `requirements-optional.txt`, imported lazily, with a clear message when missing: `bempp-cl` (Phase 3), and possibly `gmsh` (Phase 3). This follows ADR-0010.
- The viewer stays offline with no build step: Three.js r128 is vendored. Any added Three.js module comes from the same r128 release and is vendored too.
- `main` is protected (CONTRIBUTING.md). Every change goes through a `feat/`, `fix/` or `docs/` branch and a pull request, and CI must be green.
- Legacy `run_workflow.py` outputs stay governed by `tests/test_baseline.py`. Any intended change to them regenerates the baseline in the same pull request, with the reason stated.

## Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| A. Fix the audit findings first, then build features on the corrected core | Slower to the first visible feature, but every feature sits on honest data | **Chosen** |
| B. Build the features first, then fix | Fast demos, but the bench, diary and bending would display corrupted or overclaimed results | Rejected |
| C. Rewrite around a web framework | Large risk; throws away a validated core | Rejected (ADR-0001) |

For Stage 2, headless bempp-cl was chosen over scripting the AKABAK GUI, NumCalc, ABEC/ATH and FEM; see the conversation and audit section D.

## Decided by the owner (2026-11-26)

- The headless BEM direction, with AKABAK kept as a cross-check.
- All six creative proposals, plus interactive bending and a telescoping printed horn.
- The telescoping horn is for **transport to outdoor events**.

## Decided by the owner (2026-11-27)

D1 to D8, the eight open decisions, are closed. Each answer is recorded in its Jira issue and applied in the phase named at the end of its entry.

### D1. BEM validation (HORN-31)

Two separate checks.

- **Solver check (amended by the owner on 2026-12-01): exact cases, not AKABAK.** The headless
  solver is checked against problems whose answer is known in closed form: the pulsating sphere
  (done, within 2 percent), the uniform closed-open pipe, whose first resonance must fall inside
  the physical band between the unflanged (0.613 r) and infinite-flange (0.822 r) end corrections
  with a 1 percent margin (52.9 to 54.9 Hz on the JBL throat section), and a rigid circular piston
  in an infinite baffle, whose radiation impedance must match the analytic R1 and X1 within 2 dB
  at ka 0.2, 0.5 and 1.0.
- **Model check:** 1-D against 3-D with the same radiation condition, on all 24 reference
  frequencies. Within 3 dB is "consistent"; above it is an explained difference, never hidden.
- **Cross-check, not a gate:** AKABAK `Rad1_23Sept26`. It put its throat impedance peak on
  101 Hz where the 1-D model and the headless solve both put it on 82 Hz, its pressure per unit
  throat volume velocity was 6 to 9 dB below the 1-D model through 60 to 90 Hz, and the September
  history had already recorded the same 60 to 90 Hz disagreement. The reference set-up (640-triangle
  quarter model, xy symmetry, interior/exterior mouth interface) is to be re-run as a full model;
  that work is tracked as its own issue under the Phase 3 epic.

Raising the tolerance above the default never produces `BEM_VALIDATED`; it produces `BEM_ACCEPTED_WITH_TOLERANCE`. Allowed range 0.5 to 20 dB, default 6 dB. The Phase 0 Task 6 constants stay; the new state name is added in Task 6, the earlier of Task 6 and Task 14.

Applied in: Phase 0 Task 6 (constants and the new state), Phase 3 Task 3.6 (tolerances).

### D2. Excursion safety gate (HORN-32)

Amplifier: MURA LABS JP150, two TAS3251 stages, 4 x 150 W BTL or 2 x 300 W PBTL,
supply 15 to 36 V. PBTL doubles the **current**, not the voltage, so the bass
channel driving one 4 ohm JBL 1200B is **voltage limited**: the amplifier is
modelled by its maximum output voltage, not by a wattage.

- **Pass/fail check:** at the amplifier's maximum output voltage
  (`simulation.amp_max_vrms`, 24.0 V rms for the JP150), over the passband, **with** the DSP high-pass applied.
- **Power is a label, not the basis:** the report states the power at that voltage into the driver's nominal impedance (`P = V^2 / Z_nominal`; 24^2 / 4 = 144 W). Use the driver's `Re` when the driver file has no nominal impedance, and say which one was used.
- **Warning only:** the same voltage without the high-pass, over the full range.
- **The tool recommends the high-pass** for the DSP: the lowest corner frequency (Butterworth, order 2 and 4 shown) that keeps peak excursion at or below one-way peak Xmax at that voltage. The JP150 DSP (ADAU1452) implements each section as cascaded biquads, so `simulation.highpass.order` is accepted from 1 to 8. When no corner inside the simulated band is safe, the report says so ("no corner up to ... keeps travel inside Xmax ... lower amp_max_vrms") instead of recommending one.
- **Target loudness** is not fixed. The report states the maximum SPL reachable at that voltage within Xmax, which is the useful number at an event.

Config, all defaulting to "as before":

```
simulation.amp_max_vrms: float | None = None
simulation.amp_power_w: float | None = None      # reported label only
simulation.highpass: {fc_hz, order, type: "butterworth"} | None = None
simulation.gate_band: "passband" | "full"
driver.nominal_impedance: float | None = None
```

New module `hornflow/physics/highpass.py`:

```
highpass_response(f, fc_hz, order) -> complex ndarray      # applied to the drive voltage
recommend_highpass(params, drive_vrms=None, orders=(2, 4)) -> list[{order, fc_hz, peak_mm}]
```

Tests: the gate runs at `amp_max_vrms` and reports `V^2 / Z_nominal`; with the recommended high-pass the peak stays inside Xmax; without it the warning names the frequency where Xmax is exceeded; the report shows the recommended DSP settings and the biquad note.

Amended by the owner on 2026-11-30: this replaces the earlier "300 W into the
nominal impedance" basis, which assumed a power-limited amplifier. The JP150's
PBTL channel is voltage limited, so a wattage cannot be the gate's basis.

Applied in: Phase 0 Task 15.

### D3. Fold selection (HORN-33)

Lowest bend risk among the folds that fit the size limits. Compactness only breaks ties.

Amended by HORN-209 on 2026-12-11: a bend's clearance is measured at the widest station
through the bend, not at the mean height of the bend. The mean let a U fold whose duct is
0.73 m tall inside a 0.33 m bend read as clear while its inner wall closed by 38 mm; the
live check and the pipeline's validity screen now read one number,
`bends.widest_height`, so the editor and the run cannot disagree about a pinch. The mean
still carries the path difference, the phase skew, the transverse mode and the severity.

On the JBL brief (`params/horn_jbl_1200b.yaml`, 200 Hz, 18 mm wall) the run picked
`u_fold-r0.33-175-bd34` before the amendment (9 candidates, 6 valid, eta_pack 0.411, box
1.297 x 1.635 x 0.823 m, 55.3 kg, 6 panels) and picks `j_fold-r0.34-88-d03e` after it
(9 candidates, 4 valid, eta_pack 0.336, box 1.019 x 1.635 x 1.357 m, 56.0 kg, 6 panels).
Every fold is still high risk at 200 Hz, so compactness still breaks the tie; what
changed is that the two large U folds are refused (inner radius -0.038 m against a
0.732 m station, and -0.023 m against a 1.000 m station) instead of being called clear.

Amended again by HORN-226 on 2026-12-11: a bend's turn now includes the detected run's
last segment, the one its arc length already counted, so a 180 degree U fold measures
180 degrees instead of 175 and a 90 degree J fold 90 instead of 88. The fold ids move
with the measured angle (`u_fold-r0.33-175-bd34` reads `u_fold-r0.32-180-97e2` now, and
the chosen `j_fold-r0.34-88-d03e` is `j_fold-r0.34-90-b9dd`), and the refused U folds
close by 0.046 m and 0.023 m. The chosen fold's box, mass, panel count and eta_pack do
not move: the geometry is the same, only the measurement of it.

Applied in: Phase 2 Task 2.4. Re-baselined in: Phase 6, HORN-209, and Phase 8, HORN-226.

### D4. Folded preference (HORN-34)

Tie-breaker only. `PREFERENCE_BONUS = 1.0` point, `TIE_TOLERANCE_POINTS = 0.5`. Ties are reported as "No acoustic winner".

Applied in: Phase 0 Task 9, where the placeholders become final.

### D5. Build target (HORN-35)

The telescoping printed straight horn comes first (Phase 4 Tasks 4.3 to 4.9). The plywood folded horn moves to the backlog, in HORN-40 "Plywood folded horn build output (cut list, DXF)", in the Phase 4 epic with label `later`. Phase 4 Tasks 4.1 and 4.2 are deferred to that issue.

Applied in: Phase 4 of the roadmap.

### D6. "Max depth" (HORN-36)

"Max depth" is the outside size of the finished horn: box depth when folded, total extended length when straight. Centreline length is derived from it.

A separate limit covers the collapsed length: `transport.max_collapsed_length_mm`, default `None`, which means report only.

The brief lives in HORN-41 "Brief: depth budget limits the outside size, not the path length" (audit U6), in the Phase 1 epic.

Applied in: Phase 1 Task 1.10, referenced from Phase 2 Task 2.4 and Phase 4 Task 4.3.

### D7. Radiation condition (HORN-37)

The horn stands **on the ground outdoors**.

- Stage 1 keeps `half_space: true` as the approximation of ground placement, and the report says "ground placement approximated as half space".
- Phase 3 solves both: (a) a reflecting ground plane under the horn, as the reference, and (b) free-standing, as a comparison. The 1-D against 3-D model check from D1 uses (a).

Applied in: Phase 3 Task 3.8.

### D8. Telescoping horn for a cargo bike (HORN-38)

**Weight:** as light as possible while panel vibration stays tolerable. Every panel's first resonance must lie above `f_high` of the passband (Phase 4 Task 4.7); the design uses the lightest wall plus rib layout that meets it. The report states mass per piece and total mass.

```
transport.max_piece_mass_kg  = 10     # overridable, not a hard limit yet
transport.max_total_mass_kg  = None   # report only
```

**Transport:** the report states collapsed length, width, height, volume and centre of mass, so it can be checked against the cargo bike box. The design adds carry handles and strap anchor points.

**Printer:** not confirmed, so it is a parameter: `manufacturing.printer_bed_mm = [256, 256, 256]` by default, a common consumer size. Every tiling output is recomputed from it.

**Material for sun and rain, best cost-benefit:** PETG with an outdoor UV-protective coating by default; it is cheaper and easier to print. ASA is the alternative when the printer is enclosed, being UV-stable without coating and harder to print. Parameter `manufacturing.material = "PETG" | "ASA"`. The build sheet lists the coating steps for PETG.

**Assembly time:** no hard limit. The build sheet estimates it and lists the steps.

Applied in: Phase 4 Tasks 4.3 to 4.9.

### D10. Playing orientation (open, working assumption recorded)

The 3-D stage needs to know which way the horn faces when it plays. The working
assumption, applied since 2026-12-02 (HORN-144):

- the mouth axis is horizontal and the fold plane is vertical;
- the horn rests on its lowest point, and the floor is the horizontal plane through
  that point, parallel to the mouth axis;
- `x` is up in the pose, the way the side view and the plots already read the model.

The pose is derived from the fold (`hornflow/domain/orientation.py`), not assumed to
be the U fold's drawing: the J fold's mouth fires along `-x` and the straight fold's
section height is `x`, so only the U happened to be drawn in the playing pose. The
brief may override which of the fold's own axes is vertical with the validated field
`placement.up_axis` (`x` / `y` / `z`); absent means "derive it".

This is an assumption until the owner decides: the alternative is a placement the
owner names (on its side, on a wall bracket, mouth at a stated height). Applied in:
Phase 3 review Batch 0 (HORN-144), and recorded in ADR-0018.

## Decided by the owner (2026-11-30)

### D11. Usage and packaging (HORN-77)

D11 Usage: HornFlow is a desk tool for planning and building the horn. It is not used live at events and needs no network access beyond 127.0.0.1. Docker is not needed now; a packaging task (Dockerfile + docker-compose, optional VS Code dev container, for colleagues) is planned at the start of Phase 3.

Applied in: Phase 3 Task 3.0 (packaging), Phase 4 Task 4.10 (event paperwork).

### D12. Desktop only (HORN-101)

HornFlow is a desk tool: it is used at a desk, with a keyboard and a large screen. It is
designed, tested and screenshotted at 1280, 1440 and 1920 px, and there is no phone or
tablet layout. The two 375 px Workflow images stay in `docs/ui/` as the evidence that
ADR-0013 rests on; every other narrow screenshot is removed.

Applied in: the Phase 1 close (HORN-101), and every later UI task.

### D13. Python 3.12 only (HORN-107)

HornFlow runs on Python 3.12, and only on 3.12. The CI runs one job on 3.12 instead of
a 3.10, 3.11 and 3.12 matrix, and README, CONTRIBUTING, the rules and this spec say
"Python 3.12" instead of "3.10 to 3.12". No production code is refactored for 3.12
features now: this decision drops a promise, it does not add a capability.

Applied in: Phase 2 (HORN-107), and every later phase.

## Decided by the owner (2026-12-03)

### D14. Portable horn (HORN-156 to HORN-161)

1. The horn travels on a four-wheel platform pulled by the cargo bike. The platform is sized after the horn, so HornFlow reports packed sizes and does no fit check. A platform width the owner names is the exception: `packing.pack(..., max_width_mm=...)` wraps the rows at that width and reports the real length, width and height, and refuses a width narrower than the widest piece (HORN-219, 2026-12-10).
2. Direction: the combined design. Throat printed and telescoping, following the master's shape. Mouth: flat-pack sheet panels on ribs outside the wall; the air side stays smooth.
3. The buildable mouth: from the split point to the mouth, the cross-section is a sharp-cornered rectangle with the master's local area and local aspect (mesh.section_outline morph), so every wall is flat across its width and unrolls exactly. The area law is the master's, so the 1-D results are unchanged; only the corners differ from the master's soft superellipse. The last printed throat section blends from the master's shape to the build rectangle at the split.
4. Mouth variants: `ls` (four quarters cut on the horizontal and vertical mid-planes, seams at mid-wall) and `flat-sheets` (the four walls travelling flat, bent onto rib frames on site, flanged corner seams). Both come from the same four developed walls. Which one is built is decided after a prototype piece.
5. Mouth-size options 1.60 (the brief), 1.20 and 0.90 m2, same length and throat, with their sound cost. The brief is not changed.
6. HornFlow stays a planning tool. Stiffness, joint and seal design, printer tiling, trailer packing, the variant comparison view and the collapse animation go to the backlog, built only if the prototype shows they are needed.
7. Playing pose unchanged (D10).

The config carries `portable.variant` (`ls` by default), `portable.split_mm` (half the horn length by default), `manufacturing.panel_material` (`polycarbonate_uv` by default) and `manufacturing.panel_thickness_mm` (5 mm by default).

Applied in: Phase 4.

## What is left to the builder

- Exact UI layout of the bench, diary and bending editor, within the existing tab shell (`hornflow/viz/viewer/index.html`, `ui/app.js`).
- Internal module boundaries inside each phase, following the plan's file map.
