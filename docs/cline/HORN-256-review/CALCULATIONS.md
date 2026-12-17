# HornFlow calculations, brief to cut files and prints

![pipeline](pipeline.png)

Order of calculation = stage number 1 to 6. **RED** (marked ✖) = not implemented, or no independent test found (the "no direct test" items rest on a name search of `tests/` only, so they are unverified).


## 1. Input and screening

| Status | Calculation | What it does |
|---|---|---|
| ✔ | Input audit / limit impact | Checks the brief for units and conflicts; limit effects are qualitative until step 13. |
| ✔ | Feasibility (physics/feasibility.py) | Wavelength, quarter-wave length, mouth and path adequacy, displacement and thermal output limits. |
| ✔ | Architecture screen (architecture/*) | Horn kept; sealed/reflex T/S box models give a screening score only. |
| 🔴 ✖ | Sealed/reflex box models | Classic small-signal responses, screening only. No direct test by name (only test_metrics touches them). |
| ✔ | Ideal master horn (theory.py) | Area law S(x) (exponential/conical), flare cutoff fc, mouth size from fc and length (Kolbrek). |

## 2. Fold geometry

| Status | Calculation | What it does |
|---|---|---|
| ✔ | Fold generation (fold/generators, path_spec) | Centreline length kept exact for any radius and angle (tested). |
| ✔ | Area-law RMS error (fold/evaluate) | Folded duct must keep the master area law (property test). |
| ✔ | Bend risk (fold/bends.py) | Phase-skew screen from hydraulic radius and bend radius, ranked by risk word. |
| 🔴 ✖ | required_radius | Minimum bend radius helper. No direct test found by name (unverified). |
| ✔ | Packaging eta_pack (fold/packaging) | Channel + chamber volume over bounding-box volume. |
| ✔ | Geometry fingerprint (fold/base.py) | Hash of rounded geometry, so 3-D results can be matched to the displayed design. |

## 3. 1-D simulation

| Status | Calculation | What it does |
|---|---|---|
| ✔ | Webster horn + ABCD (theory.py) | Finite-horn throat impedance by transfer matrix; checked against the analytic infinite horn within 2%. |
| ✔ | Piston radiation at mouth | Mouth volume velocity radiates as a piston in an infinite baffle; ground adds half-space doubling. |
| ✔ | Driver network (response.py) | Re, Le, Bl, Mms, Cms, Rms plus rear cavity give current, velocity, excursion and SPL. |
| ✔ | Excursion vs Xmax (domain/excursion.py) | Converts rms excursion to peak and compares with Xmax at the amplifier voltage. |
| ✔ | Butterworth high-pass (physics/highpass.py) | Finds the corner that keeps excursion inside Xmax. |
| ✔ | Band mean SPL and ripple | Mean and ripple over 60-200 Hz for ranking. |
| 🔴 ✖ | Linear voltage rescale of a measurement | 20 log10(V_chart/V_model); assumes linear drive, untested near Xmax. |

## 4. 3-D BEM (optional, bempp)

| Status | Calculation | What it does |
|---|---|---|
| ✔ | Surface mesh (mesh.py) | Closed horn surface with a solid throat plug; ground image mesh for the floor case. |
| ✔ | Helmholtz BEM solve (solvers/bempp.py) | Boundary integral solve per frequency, 50-200 Hz; closed-form oracles recorded (sphere, pipes, cap, monopole pair). |
| ✔ | Field map and event view (physics/field_map.py) | Pressure at mouth plane, arcs and dance-floor points from one solve. |
| 🔴 ✖ | Ground vs free-standing | Floor effect, measured at 4.04 dB mean in the ADR, but from an unvalidated solve. |
| 🔴 ✖ | 1-D vs 3-D offset | Not decided (ADR-0020, migration notes). 3-D above 1-D by +2.71 dB mean, 15 dB worst, unvalidated. |
| 🔴 ✖ | 3-D vs real measurement | Never done: solver agreement is not a margin of error. |

## 5. Build and manufacture

| Status | Calculation | What it does |
|---|---|---|
| ✔ | Mouth size options (portable/mouth_size) | Re-derives the flare for a smaller mouth and reports the ripple cost. |
| ✔ | Wall tile plate mode (manufacturing/tiles) | First (1,1) Navier plate resonance, stiffness D and mass per tile; tested against the formula. |
| 🔴 ✖ | Joint leak and gasket (manufacturing/joints) | Viscous/orifice slit leak, allowed gap, gasket cord, lap step. No independent physical reference seen. |
| ✔ | Cut list and nesting (cutlist) | Develops each wall along the flare, nests tiles on 2500x1250 boards, writes DXF and CSV. |
| ✔ | Printer tiling (printing) | Splits throat parts into the fewest pieces for a 256 mm bed with overlaps. |
| ✔ | Transport packing (packing) | Planning estimate of footprint, height, mass, centre of mass; not an optimum. |
| ✔ | STL writer | Throat ring and shell STL for printing. |
| 🔴 ✖ | STEP, 3MF, VTU exports | Not implemented: only a DEFERRED note is written. |
| 🔴 ✖ | Structural screen (stage_structural) | Package bounds, brace spacing advice; not a structural solver. |

## 6. Check against reality

| Status | Calculation | What it does |
|---|---|---|
| ✔ | Measurement import and align (measure/align) | Moves REW data to the model's distance and drive level. |
| ✔ | Compare (measure/compare) | Deviation and third-octave rows, one diary entry. |
| ✔ | Sensitivity (optimize/sensitivity) | One stricter and one relaxed case per limit, 1-D only. |
| ✔ | Critic (critique/critic) | Rejects a result with bad units, provenance or labels. |
