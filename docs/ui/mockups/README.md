# HornFlow app mockups (planned UI, Phase 1 to 4)

Static mockups of the planned app, made on 2026-11-27 during roadmap planning.
**All numbers are illustrative examples, not results from a real design.**

Each screen is a self-contained HTML file (open it in a browser; tabs link to each other) plus a
2× screenshot. The HTML file is the editable original.

| Screen | Files | What it shows | Roadmap |
|---|---|---|---|
| Bench | `01-bench.html` / `.png` | Sliders with live 1-D preview, level curve with the saved run as a ghost, cone travel against Xmax with and without the DSP high-pass, headline numbers with their evidence label | Phase 1 (1.3 to 1.6) |
| Viewer: bend (superseded, no fold) | `02-viewer-bend.html` / `.png` | Drag a bend on the folded horn, angle/radius/position, live checks (area law, clearance, bend risk, size, panels), "needs a 3-D check" | Phase 2 (2.3 to 2.7) |
| Sound at the event | `03-sound-at-event.html` / `.png` | Bass level map from above with a dance floor, level over distance (ground vs free-standing), polar coverage, key figures | Phase 3 (3.10, 3.11) |
| Diary | `04-diary.html` / `.png` | Timeline of runs, current state and next step, input diff between two runs, overlaid curves, decision note | Phase 1 (1.7 to 1.9) |
| Build: telescoping (superseded by 05c) | `05-build-telescoping.html` / `.png` | Extended and collapsed horn, section count chooser, sections table, mass limit, printer bed, material, checks, assembly steps | Phase 4 (4.3 to 4.9) |
| Build: portable (superseded by 05c) | `05b-build-portable.html` / `.png` | Throat rings plus Ls or flat sheets, mouth size, parts, checks, downloads | replaces 05 for Build |
| Viewer: telescoping 3-D (superseded by 06b) | `06-viewer-telescoping-3d.html` / `.png` | 3-D view with section colours, collapse slider, explode, latches, print-tile seams, section details | Phase 4 (4.8) |
| Joint detail (superseded by 07b) | `07-joint-detail.html` / `.png` | Cut through a joint: tapered seat, O-ring cord, toggle latch on brass heat-set inserts, shopping list, fitting steps, test joint | Phase 4 (4.4) |

## Current targets for the skeleton horn (2026-12-10)

These three replace 02, 05, 05b, 06 and 07. Unlike the older screens, their numbers come from the
model: the brief `params/horn_jbl_1200b.yaml`, `cutlist.cut_list(design, printed_to_m=0.29)` and the
joint check at 24 V rms. A printed throat to 0.29 m, three sections of 9 mm birch plywood tiles,
15 mm frames at every joint, mouth 1.60 × 1.00 m.

| Screen | Files | What it shows | Ticket |
|---|---|---|---|
| Build: skeleton | `05c-build-skeleton.html` / `.png` | Side view to scale, cut boards, sections with mass and lowest tile mode, checks, downloads | HORN-222 |
| Viewer: skeleton 3-D | `06b-viewer-skeleton-3d.html` / `.png` | Exploded 3-D view with frames and tile seams, one pressed view button, selected section details | HORN-221 |
| Joint detail: frames | `07b-joint-frames.html` / `.png` | Section through a joint: two frame bars, EPDM cord in its groove, inserts, latch, seal table per joint | HORN-223 |

The 3-D picture in 06b is a drawing, not the app's renderer. Latch force and cord length are
estimates. 01 Bench and 04 Diary stay the targets, at 24 V rms and without AKABAK (HORN-224).

## Round 3 (2026-12-11): the repair's screens

Made after the Phase 8 repair, from the same model: the comparison, the skeleton Build, the
test corner and the Viewer's colours. Each is the target for its ticket, and each replaces the
older screen beside its name.

| Screen | Files | What it shows | Ticket |
|---|---|---|---|
| Diary: comparison | `round3/08-diary-compare.html` / `.png` | Two designs as built: one sentence for two mouths, the 3-D numbers, real names, what differs | HORN-233 |
| Build: skeleton | `round3/09-build-skeleton.html` / `.png` | The skeleton horn first: side view, one row per section, the cut sheets | HORN-222 |
| Test corner | `round3/10-test-corner.html` / `.png` | The corner to print and measure before the horn, with its load, parts and CSV | HORN-234 |
| Viewer: colours | `round3/11-viewer-colours.html` / `.png` | The skeleton horn in 3-D, one part per section in its colour, the legend with part lengths, two toggles | HORN-221 |
| Build: leftovers | `12-build-leftovers.png` (image only) | The four leftovers of HORN-234 and HORN-222: a legible Throat label, the test corner in the Make group, one latch pull, Mouth size and Cut sheets one card down | HORN-238 |

Mockup 12 is the image alone: it revises screens 09 and 10 of this set, and its four red
pins are the whole specification.

Round 3's Viewer is the colour round only: Orbit, its drag and zoom, the Top and Side buttons
and the Dimensions panel keep working, and Explode, Cutaway, the tile seams and the details
panel stay for the rest of HORN-221, from `06b-viewer-skeleton-3d`.

Not yet in the mockups: the transport cart (decision D9, roadmap Task 4.10) and the Workflow tab
(already built, see `docs/ui/`).

Visual language: dark workshop UI, amber accent for actions and selections, cyan for 1-D model
results, amber outline for 3-D BEM, green for measured or passing; evidence badges on every number.
