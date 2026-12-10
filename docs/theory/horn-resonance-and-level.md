# Horn theory for HornFlow users: resonance and level

What decides where a bass horn has its peaks, and what makes it louder. Written for owners
and colleagues who use HornFlow to plan a horn, not for acousticians. Numbers in the
examples are from the shipped JBL 1200B design (`params/horn_jbl_1200b.yaml`) unless a
section says otherwise.

In short: **resonances are set mainly by the acoustic length, the mouth size and the
driver's chambers. The level comes mainly from the drive voltage, the placement and the
number of horns.** The horn's shape decides how smooth and how deep it plays more than how
loud.

## 1. What sets the resonances (peaks and dips)

A horn is a pipe whose cross-section grows from the throat (at the driver) to the mouth.
Sound runs to the mouth, part of it reflects and runs back, and the back-and-forth
travel creates the peaks.

| Factor | What it does | Example (JBL design) |
|---|---|---|
| **Acoustic length** (path length plus end correction) | The main factor. Peaks sit roughly at odd multiples of c / (4 x acoustic length). A longer horn means lower and more closely spaced peaks. | 1.499 m path; first throat-impedance peak at 82 Hz (1-D and 3-D BEM agree) |
| **Mouth size against wavelength** | A small mouth reflects strongly back into the horn: pronounced peaks and dips (ripple). A mouth whose circumference is about one wavelength at the cut-off radiates evenly and the ripple fades. | 1.6 m2 mouth: good for 60 Hz, not "large" at the very bottom, so some ripple remains |
| **Flare rate and cut-off (fc)** | Sets how low the horn still loads the driver. Below fc it barely acts as a horn. The profile (exponential, hyperbolic) shapes the behaviour around fc. | exponential, fc = 62 Hz |
| **Driver chambers** | The rear box and the moving mass of the driver form a resonance that shifts and accents the lowest peak. A front chamber (between driver and throat) limits the top end. | 28 litre rear box in the AKABAK reference model |
| **Surroundings** | The ground or a wall acts like a larger mouth: less ripple, more bass. | ground placement is the reference (decision D7) |
| **Bends** | Inner and outer paths of a bend differ in length. That matters at higher frequencies, mostly above a bass horn's band. | why a bent design carries the "needs a 3-D check" badge |

### 1.1 End correction and flanges

An open end "sounds" longer than it is: the air just outside the opening still moves with
the air inside. That extra length is the **end correction** (delta), measured in units of
the opening's radius a (for a non-round opening, the radius of a circle with the same area).

- **No rim** (a thin pipe end, free in the air): delta = 0.613 a (Levine and Schwinger).
- **Infinite flange** (the opening flush in a large wall): delta = 0.822 a. No plain
  opening exceeds this at low frequencies; a larger value points at a modelling error.
- **A rim of width w** (a flange of finite size, or a thick wall):
  delta / a = 0.821 - 0.13 (w / a + 0.42)^(-0.54)
  (Dalmont, Nederveen and Joly, J. Sound Vib. 244(3), 2001. The exponent here is
  reconstructed from the two limits above, which it reproduces exactly; check it against the
  paper before relying on a third decimal.)

A **flange** is a flat rim around an opening, like the brim of a hat or a wall the pipe
passes through. It stops the air in front of the opening from escaping sideways, so more
air moves with the opening: the pipe sounds longer and resonates slightly lower.

Example, a test pipe of radius 0.13 m and length 1.499 m, closed at one end:

| Rim width | delta / a | First resonance |
|---|---|---|
| 0 (thin) | 0.613 | 54.32 Hz |
| 18 mm (plywood) | 0.643 | 54.18 Hz |
| 80 mm | 0.693 | 53.96 Hz |
| 160 mm | 0.722 | 53.83 Hz |
| very large | 0.82 | 53.40 Hz |

For a real horn the effect is even smaller: its mouth (equivalent radius about 0.7 m for
1.6 m2) dwarfs any wall thickness. Placement matters far more: the ground is a giant flange.

### 1.2 Why the 3-D model uses 80 mm walls

The 3-D solver (boundary element method, BEM) works on the horn's surfaces, split into small
triangles. When the inside and outside faces of a wall are much closer together than a
triangle is long, the solver cannot tell them apart and becomes inaccurate. HornFlow therefore
models the wall **acoustically thicker** than the 18 mm plywood: at least 0.3 x the triangle
length, 80 mm by default (ADR-0018). Measured effect of 80 against 120 mm: under 0.5 dB.
The side effect is a small rim at the mouth, worth about 0.2 Hz on the test pipe above.

## 2. What raises the level (dB)

| Lever | Typical effect | Example (JBL design) |
|---|---|---|
| **Drive voltage** | Level rises by 20 x log10(voltage ratio): double the voltage, +6 dB. | 2.83 V to 24 V is +18.6 dB: why the Diary shows 104.5 dB "at 2.83 V" and Results 123.1 dB "at 24 V rms" |
| **Placement** | Each boundary close to the mouth (ground, wall, corner) gives up to +6 dB in the bass: the sound cannot spread into that part of space. | free-standing against ground: the open -8.6 dB question (D7) |
| **Number of horns** | Two identical horns side by side give up to +6 dB in the bass for the same drive each: at low frequencies they couple and act like one larger mouth. | the biggest lever for events |
| **Mouth size** | A larger mouth delivers low frequencies more efficiently (more radiation resistance): more bass per watt. | 1.6 m2 |
| **Compression** (throat area against cone area) | A throat smaller than the cone raises efficiency in the band, but also distortion and air noise at high levels. | throat 0.053 m2, about the cone area: hardly compressed, gentle |
| **Xmax and the high-pass** | Not a gain, the **limit**: below the cut-off the cone moves too far. A DSP high-pass lets you drive higher voltages without exceeding Xmax. | "loudest within Xmax" 125.4 dB; the Results tab recommends the high-pass |

### 2.1 Ranked for outdoor events

1. **More horns, placed together on the ground**: often +6 to +12 dB in the bass without a
   new design.
2. **Use the drive fully, with the DSP high-pass** so the cone stays within Xmax. The JBL
   design is amplifier-limited at 24 V, not cone-limited (decision D2).
3. **Mouth size and length**: decide how low and how smoothly it plays. This is what the
   Bench tab tunes.
4. **Chambers**: fine-tune the lowest peak and the top end.
5. **Bends**: matter for the upper band and for transport size.

## 3. Why every level in HornFlow names its conditions

In the bass, wavelengths are much larger than the horn (5.7 m at 60 Hz). The surroundings
then decide where the sound goes, and halving the space roughly doubles the pressure. Two
correct numbers for the same horn can therefore differ by 20 dB (drive) or 6 dB (placement).
That is why every level in the app says how it was taken: drive voltage, distance, and
ground or free-standing.

## 4. The three models HornFlow compares

| Model | What it is | Strength | Limit |
|---|---|---|---|
| **1-D (Webster, "Stage 1")** | The horn as a thin tube whose area follows the area law; plane waves; a formula for the mouth's radiation; the driver as a lumped electro-mechanical model. `hornflow/response.py` | milliseconds: drives the Bench live | cannot see 3-D effects: bends, mouth shape, how the mouth spreads sound |
| **3-D BEM, headless** | Solves the wave equation on the horn's surface, about 5 000 triangles, with `bempp-cl` from Python. The horn is a solid with an open mouth standing in air; the throat is the vibrating piston. | sees the real shape, bends and radiation; automatic | seconds to minutes per frequency; validated against exact cases (ADR-0018) |
| **AKABAK (cross-check)** | A Windows acoustics program, also BEM, set up by hand in a GUI. `Rad1_23Sept26` (September 2026) is the stored reference. | an established, independent tool | a hand-made set-up can carry set-up errors; see HORN-140 |

**Exact cases** used to prove the 3-D solver (ADR-0018): a pulsating sphere (radiation
impedance known in closed form), a pipe closed at both ends (first resonance exactly at
c / (2 L), no end correction), a pipe open at one end (section 1.1), and a rigid piston in an
infinite baffle.

**Two levels of comparison** (decision D1): *acoustics only* (throat impedance, pressure per
volume of air pushed; no driver model involved) tests geometry and solver. *Coupled*
(electrical impedance, sound level, cone excursion) adds the driver, its box and the drive
conventions.

## 5. How the 3-D solver works, and three things that can go wrong

### 5.1 A closed, watertight mesh

The BEM solver only knows surfaces. Everything that is not inside a closed solid counts as
**air**. A modelled wall with a thickness needs four faces to be a closed solid: the inside
face (towards the bore), the outside face, and a **ring face** (an annulus, like a washer)
at each end that closes the gap between the two.

```
intended (wall closed):

   outside face  ===================================
   (wall, 80 mm) |#################################|   <- ring faces close the wall
   inside face   ===================================
   bore (air)    piston ->                     open mouth ->

missing ring faces (wall open at both ends):

   outside face  ===================================
   (air slot!)    ~~~~~~~~~~~ air ~~~~~~~~~~~~~~~~~~     <- a second air channel
   inside face   ===================================
   bore (air)    piston ->                     open mouth ->
```

Without the ring faces, the solver sees a second, ring-shaped air channel wrapped around the
bore and open at the mouth. More air moves with the sound near the opening, so the pipe
"sounds" longer. In Phase 3 this exact defect showed up as a constant extra length of about
0.3 x radius on every mesh, until the ring faces were added (ADR-0018).

Rules every BEM mesh must meet before a solve (the solver refuses otherwise):

- **closed:** no open edges (every edge belongs to exactly two triangles);
- **manifold:** no edge shared by more than two triangles (overlapping faces);
- **outward:** every triangle's normal points into the air;
- **volume check:** the signed volume equals the analytic volume of the solid.

A mesh can look perfect in a viewer and still fail these checks: a face pointing the wrong
way, or a missing one, describes a different object to the solver.

**The driven disk is a small body of its own.** Welding the piston into the back plate
leaves three faces on the bore rim, and a surface like that cannot be trusted. So the piston
is a 2 mm cap whose face sits exactly on the throat plane, and the bore keeps its length:
`bore_length_m` reads 1.499 m from the mesh, and a cap that drifts forward would shorten
the bore and show up there.

### 5.2 Irregular frequencies and Burton-Miller

BEM computes the sound outside an object from its surface. Mathematically, the surface also
"sees" the space inside the object, even when nothing is in there (for example the inside
of a solid wall). At the frequencies at which that inner space would resonate if it were
air, the equations become ambiguous, and the result shows spikes or nonsense at single
frequencies. These **irregular** (fictitious) **frequencies** are an artefact of the
method, not physics.

**Burton-Miller** (Burton and Miller, 1971) solves two surface equations at once, the usual
one and one built from how the pressure changes across the surface, combined with a
weighting factor. Each alone has blind spots at different frequencies; together they have
none, so the answer is unique at every frequency. The cost: a more demanding part of the
equations (called hypersingular) that takes longer to assemble, a system that can be harder
to solve, and more care in the implementation.

When it matters for HornFlow: the first irregular frequency of a solid scales like
c / (2 x its smallest inner size). For an 80 mm wall that is about 2 kHz, far above a bass
horn's band, so it is not needed there. It matters when a model contains a large closed
volume (a driver's rear box, a solid cabinet) whose inner resonances fall into the band, or
when a result shows single spikes that neighbouring frequencies do not have. Task 3.7 (the
irregular-frequency probe) checks for exactly that.

### 5.3 Solving the equations: GMRES or LU

At every frequency BEM produces one large system of equations, one unknown per mesh point
(the pressure there), written A x = b: A says how the surface points influence each other,
b is the drive (the piston), x is the answer.

- **Iterative (GMRES):** start with a guess, measure how wrong it is, improve, repeat.
  Little memory, good for very large meshes. Close to a sharp, real resonance (a pipe or a
  horn at its peak) it can need very many repeats, so one frequency can suddenly take
  minutes.
- **Direct (LU decomposition):** split A into two triangular tables, L (non-zero only below
  the diagonal) and U (only above). Triangular systems are solved from one end to the
  other in a fixed number of steps. Always the same, predictable effort, however resonant
  the system is. The cost grows fast with the mesh: memory with the square of the number of
  unknowns, time with the cube.

| Unknowns | LU memory (approx.) | LU time (approx.) | Better choice |
|---|---|---|---|
| 1 300 (test pipe) | 27 MB | well under 1 s | LU |
| 8 000 | 1 GB | a few seconds | LU, at the limit |
| 50 000 | 40 GB | far too long | GMRES |

HornFlow uses LU up to about 8 000 unknowns and GMRES above, and logs which one ran.

## References

- Burton, A. J., Miller, G. F. (1971). The application of integral equation methods to the
  numerical solution of some exterior boundary value problems. Proc. R. Soc. Lond. A 323,
  201-210.
- Dalmont, J.-P., Nederveen, C. J., Joly, N. (2001). Radiation impedance of tubes with
  different flanges: numerical and experimental investigations. J. Sound Vib. 244(3), 505-534.
- Levine, H., Schwinger, J. (1948). On the radiation of sound from an unflanged circular pipe.
  Phys. Rev. 73(4), 383-406.
- HornFlow: `docs/adr.md` (ADR-0018 headless BEM), `docs/superpowers/specs/` (decisions D1,
  D2, D7), `hornflow/theory.py` and `tests/test_theory.py` (the 152 theory checks).
