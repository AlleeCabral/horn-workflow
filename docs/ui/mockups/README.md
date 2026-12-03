# HornFlow app mockups (planned UI, Phase 1 to 4)

Static mockups of the planned app, made on 2026-11-27 during roadmap planning.
**All numbers are illustrative examples, not results from a real design.**

Each screen is a self-contained HTML file (open it in a browser; tabs link to each other) plus a
2× screenshot. The HTML file is the editable original.

| Screen | Files | What it shows | Roadmap |
|---|---|---|---|
| Bench | `01-bench.html` / `.png` | Sliders with live 1-D preview, level curve with the saved run as a ghost, cone travel against Xmax with and without the DSP high-pass, headline numbers with their evidence label | Phase 1 (1.3 to 1.6) |
| Viewer: bend | `02-viewer-bend.html` / `.png` | Drag a bend on the folded horn, angle/radius/position, live checks (area law, clearance, bend risk, size, panels), "needs a 3-D check" | Phase 2 (2.3 to 2.7) |
| Sound at the event | `03-sound-at-event.html` / `.png` | Bass level map from above with a dance floor, level over distance (ground vs free-standing), polar coverage, key figures | Phase 3 (3.10, 3.11) |
| Diary | `04-diary.html` / `.png` | Timeline of runs, current state and next step, input diff between two runs, overlaid curves, decision note | Phase 1 (1.7 to 1.9) |
| Build: telescoping | `05-build-telescoping.html` / `.png` | Extended and collapsed horn, section count chooser, sections table, mass limit, printer bed, material, checks, assembly steps | Phase 4 (4.3 to 4.9) |
| Build: portable | `05b-build-portable.html` / `.png` | Throat rings plus Ls or flat sheets, mouth size, parts, checks, downloads | replaces 05 for Build |
| Viewer: telescoping 3-D | `06-viewer-telescoping-3d.html` / `.png` | 3-D view with section colours, collapse slider, explode, latches, print-tile seams, section details | Phase 4 (4.8) |
| Joint detail | `07-joint-detail.html` / `.png` | Cut through a joint: tapered seat, O-ring cord, toggle latch on brass heat-set inserts, shopping list, fitting steps, test joint | Phase 4 (4.4) |

Not yet in the mockups: the transport cart (decision D9, roadmap Task 4.10) and the Workflow tab
(already built, see `docs/ui/`).

Visual language: dark workshop UI, amber accent for actions and selections, cyan for 1-D model
results, amber outline for 3-D BEM, green for measured or passing; evidence badges on every number.
