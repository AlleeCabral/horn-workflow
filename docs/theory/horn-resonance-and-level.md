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

## 5. Why the 3-D answer can be trusted

A 3-D number is worth what the model and the solve behind it are worth. Four things decide
that.

**The surface has to be watertight.** The 3-D solver (BEM) turns the horn into a surface
and solves for the air on it. A gap in that surface lets the air leak through, and the
answer is quietly wrong: an 80 mm annular gap at each end made the test pipe of
section 1.1 resonate 3 percent low, which at 54 Hz is almost 2 Hz. The body HornFlow solves
on is therefore closed: the inner face of the wall, its outer face, the lip at the mouth,
the back plate at the throat, and the driven disk at the throat. The JBL body at the coarse
level is 5 184 triangles with no boundary edge, no edge shared by three triangles, and a
signed volume of 0.3379 m3: the wall solid the area law gives (0.3378 m3) plus the 2 mm
driven cap. A mesh that fails any of those is refused before it is solved
(`require_sound_mesh`), because the failure is invisible in the answer itself.

**The driven disk is a small body of its own.** Welding the piston into the back plate
leaves three faces on the bore rim, and a surface like that cannot be trusted. It is a
2 mm cap whose face sits exactly on the throat plane, so the bore keeps its length:
`bore_length_m` reads 1.499 m from the mesh, and a cap that drifts forward would shorten
the bore and show up there.

**The solve has to suit the size.** Up to about 8 000 unknowns HornFlow factorises the
fully populated matrix directly (dense LU): no tolerance, no risk of stopping early, the
same answer on every run. Above that the matrix stops fitting comfortably in memory and
factorising it is too slow, so the solve becomes iterative (GMRES), which never forms the
matrix and needs a handful of passes over the surface. Every solve prints which one it
used, so a run's log says what the minutes went on.

**The formulation has a known blind spot.** The equation HornFlow solves (a single layer of
sources on the surface) is exact outside the horn, but it can invent a spurious peak at a
frequency where the surface would resonate with an *interior* of its own, the "irregular
frequencies". The cure is the Burton-Miller combination: the same equation with a fraction
of its partner added, paid for with one more operator per frequency. HornFlow probes for
those spurious peaks before switching the combination on, because the combination costs
real time and is only worth it where the single layer is wrong.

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
