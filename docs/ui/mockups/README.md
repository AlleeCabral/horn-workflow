# HornFlow app mockups (planned UI, Phase 1 to 4)

Static mockups of the planned app, made on 2026-11-27 during roadmap planning.
**All numbers are illustrative examples, not results from a real design.**

Each screen is a self-contained HTML file (open it in a browser; tabs link to each other) plus a
2× screenshot. The HTML file is the editable original.

## One target per screen (owner's ruling, 2026-12-11)

One screen, one mockup: a second image of the same screen is not a second opinion, it is a
target that drifts. These five are the targets; every number on a screen comes from the run,
and the mockups' own numbers are illustrative.

| Screen | Target | Retired |
|---|---|---|
| Build | `05c-build-skeleton.html` / `.png` | `round3/09-build-skeleton` and `round3/12-build-leftovers`, both retired on 2026-12-11: 09's layout moved to 05c, and 12's four items (test corner position, one latch value, the estimate badge, the Throat label) are part of the same ticket |
| Viewer | `06b-viewer-skeleton-3d.html` / `.png` | `02-viewer-bend` (superseded, no fold) and `06-viewer-telescoping-3d` |
| Joint detail | `07b-joint-frames.html` / `.png` | `07-joint-detail` (toggle latch and O-ring cord, not this build) |
| Bench | `01-bench.html` / `.png` | none |
| Diary | `04-diary.html` / `.png`, and `round3/08-diary-compare.html` / `.png` for two runs | none |

Round 3's other screens stay as records beside the target they explain: `round3/08-diary-compare`
is the Diary's second state (two runs), `round3/10-test-corner` is the card Task 5 places under the
side view, and `round3/11-viewer-colours` is where the Viewer's colours and legend come from.

The 3-D picture in 06b is a drawing, not the app's renderer. Latch force and cord length are
estimates, and every 3-D number keeps the label "3-D BEM, not validated".

## The round 1 and 2 screens (kept as history)

| Screen | Files | What it shows |
|---|---|---|
| Bench | `01-bench.html` / `.png` | Sliders with live 1-D preview, level curve with the saved run as a ghost, cone travel against Xmax with and without the DSP high-pass, headline numbers with their evidence label |
| Viewer: bend (superseded) | `02-viewer-bend.html` / `.png` | Drag a bend on the folded horn, angle/radius/position, live checks, "needs a 3-D check" |
| Sound at the event | `03-sound-at-event.html` / `.png` | Bass level map from above with a dance floor, level over distance, polar coverage, key figures |
| Diary | `04-diary.html` / `.png` | Timeline of runs, current state and next step, input diff between two runs, overlaid curves, decision note |
| Build: telescoping (superseded by 05c) | `05-build-telescoping.html` / `.png` | Extended and collapsed horn, section count chooser, sections table, mass limit, printer bed, material, checks, assembly steps |
| Build: portable (superseded by 05c) | `05b-build-portable.html` / `.png` | Throat rings plus Ls or flat sheets, mouth size, parts, checks, downloads |
| Viewer: telescoping 3-D (superseded by 06b) | `06-viewer-telescoping-3d.html` / `.png` | 3-D view with section colours, collapse slider, explode, latches, print-tile seams |
| Joint detail (superseded by 07b) | `07-joint-detail.html` / `.png` | Cut through a joint: tapered seat, O-ring cord, toggle latch on heat-set inserts |

## Round 3 (2026-12-11)

| Screen | Files | What it shows | Standing |
|---|---|---|---|
| Diary: comparison | `round3/08-diary-compare.html` / `.png` | Two designs as built: one sentence for two mouths, the 3-D numbers, real names, what differs | The Diary's second state, beside 04 |
| Build: skeleton | `round3/09-build-skeleton.html` / `.png` | The skeleton horn first: side view, one row per section, the cut sheets | Retired 2026-12-11, 05c is the target |
| Test corner | `round3/10-test-corner.html` / `.png` | The corner to print and measure before the horn, with its load, parts and CSV | The Test corner card's drawing, placed by 05c |
| Viewer: colours | `round3/11-viewer-colours.html` / `.png` | The skeleton horn in 3-D, one part per section in its colour, the legend, two toggles | The Viewer's colours and legend |
| Build: leftovers | `round3/12-build-leftovers.png` (image only) | A legible Throat label, the test corner in the Make group, one latch pull, Mouth size one card down | Retired 2026-12-11: its four items are part of 05c |

Round 3's Viewer is the colour round only: Orbit, its drag and zoom, the Top and Side buttons
and the Dimensions panel keep working, and Explode, Cutaway, the tile seams and the details
panel stay for the rest of HORN-221, from `06b-viewer-skeleton-3d`.

Not yet in the mockups: the transport cart (decision D9, roadmap Task 4.10) and the Workflow tab
(already built, see `docs/ui/`).

Visual language: dark workshop UI, amber accent for actions and selections, cyan for 1-D model
results, amber outline for 3-D BEM, green for measured or passing; evidence badges on every number.
