---
name: hornflow-ui
description: Use before building, changing or reviewing anything in the HornFlow browser app (hornflow/viz/viewer/ui/, app.css, charts.js, bench.js, diary.js, results.js) or the view model fields it renders. Covers layout to the mockups, the design tokens, charts, evidence labels, states, accessibility, desktop widths, and the visual check before a pull request.
---

# HornFlow UI

The app is a desk tool for planning and building a horn. A good screen answers three
questions at a glance: what is this design, how good is it, and how sure are we.
The mockups in `docs/ui/mockups/` are the target. When the code and a mockup differ, the
mockup wins unless a plan or ruling says otherwise; say which in the pull request.

## 1. Before you write code

1. Open the mockup for the screen (`01-bench`, `04-diary`, ...) in a browser, at 1440 px.
2. List its regions (header, left panel, tiles, charts, side notes) and, for each, the
   view-model field that feeds it. A region with no field is either new view-model work
   (Python, tested) or out of scope: say which, never invent the number in JavaScript.
3. Write the DOM test first (see section 8), then build.

## 2. Tokens, never literals

- Colours only through the `:root` tokens in `app.css`: `--bg --header --panel --panel-2
  --border --text --muted --accent --accent-ink --model --ok --bad --ghost`.
  No hex, `rgb()` or `rgba()` outside the token block, in CSS or JS.
- Meaning of colour is fixed: accent (amber) = action or selection; model (cyan) = 1-D
  model result; amber outline = 3-D BEM; ok (green) = measured or passing; bad (red) =
  failing or over a limit; ghost (grey) = previous/saved run. Never reuse a meaning colour
  for decoration, and never use colour as the only signal (add text or a shape).
- Type: Space Grotesk for the wordmark, headings and big numbers; Inter for everything else.
  Fonts are vendored (offline). Sizes: 13-14 px body, 12 px labels, 22-28 px tile numbers.
- Shape: cards radius 12, controls radius 8, primary buttons 44 px high, 8 px spacing grid.

## 3. Layout

- One primary action per screen, in accent, bottom of its panel ("Save as new run").
  Secondary actions are outlined. Destructive actions are never primary.
- Bench: Tune panel left (each control: label and value with unit on one row, the
  full-width slider or select below it), four headline tiles on top that follow the
  live preview, level chart, then cone travel vs Xmax and "what changed".
- A control is never narrower than 150 px; a slider whose track collapses is unusable.
- Diary: timeline left (newest first), comparison right (input diff, overlaid curves, note).
- Group with cards, not lines; a card has a title in sentence case.
- Sentence case everywhere. No em or en dashes. Units always shown, with a space ("62 Hz").

## 4. Numbers and evidence (the HornFlow rule)

- Every number shows its unit and its source badge: `estimate`, `1-D model`, `3-D BEM`,
  `measured`. The badge comes from the view model (`short_label`), never from JS.
- Every level names its conditions: drive voltage and distance ("at 2.83 V, 1 m" or "at the
  24 V gate"). Two screens may show different levels for the same run only if their
  conditions are printed next to them.
- A value that does not exist is not a number: show "Not run yet" or "n/a" with no evidence
  badge, never a strong badge on an empty value.
- Round for reading: dB to 0.1, Hz to whole numbers, mm to whole numbers, areas in m2 above
  1 m2. If a readout is physically unbuildable (huge mouth, negative length), say so beside it.

## 5. Charts

- y grows UPWARD: the largest value is at the top. x for frequency is logarithmic with ticks
  20, 50, 100, 200, 500 Hz. Both axes have a title with the unit.
- Pick the y range from the data plus padding, but keep dB charts honest: never start a
  level axis so close to the data that a 1 dB wiggle looks like a cliff.
- Series: current = solid in the meaning colour, previous/saved = dashed ghost, limits
  (Xmax, the passband) = a labelled line or band. A legend names every series.
- A limit crossing is called out in words under the chart ("Without the high-pass the cone
  passes Xmax below 32 Hz").
- The chart has a text alternative (`role="img"` + `aria-label` with the key fact).

## 6. States

Every view has these, worded by the view model:
- loading (keep the old content visible, show a quiet "updating"),
- empty ("Pick two runs to overlay their level curves"),
- error (what happened + what to do next, never a stack trace),
- read-only/static (no buttons that cannot work; say how to start the app),
- stale answers: an older response never overwrites a newer one (sequence guard).
Live controls debounce input (about 150 ms) and never block the slider while waiting.

## 7. Accessibility and screen widths

- Text contrast at least 4.5:1 (3:1 for big numbers and UI borders). Test every token pair
  that is actually used as text on a background.
- Keyboard: every control reachable with Tab, visible `:focus-visible`, sliders change with
  arrow keys, tabs work as a tablist (`role="tab"`, `aria-selected`).
- Touch targets at least 44 x 44 px.
- Desktop only (decision D12): the app is used at a desk. Supported widths are 1280, 1440
  and 1920 px. At each one nothing scrolls sideways
  (`documentElement.scrollWidth <= width`), the header fits on one line, and charts keep
  axis labels readable. Phone and tablet widths are not designed, tested or screenshotted.
- Respect `prefers-reduced-motion` for any animation.

## 8. Tests that a UI change needs

- DOM test per region: the text the view model emitted is in the page.
- Chart direction: the pixel y of the max value is above the min value.
- No horizontal overflow at 1280 px on every tab.
- Token test: no colour literal outside the token block (hex, rgb, rgba; CSS and JS).
- State tests: empty, error, read-only, stale-answer guard.
- Each new test must fail without the change; the `proof` check in CI verifies it. Do not run
  the revert proof locally.

## 9. Visual check before the pull request

1. A pull request that touches `hornflow/viz/**`, `hornflow/app/view.py` or
   `hornflow/app/bend.py` gets the `ui-shots` workflow automatically: it runs one fresh
   design, starts the LIVE app, shoots every tab at 1280 and 1440 and posts one comment
   with the artifact. Read that artifact; do not shoot the same screens again on the
   laptop. `tools/shoot_ui.sh` is the fallback when the workflow did not run.
2. Drag at least one slider in the live app and shoot it again: the tiles, the chart and
   the readouts must all follow it. The workflow cannot do this, so it stays yours.
3. Put each screenshot next to its mockup and write, in the pull request, one line per
   region: matches / differs (why) / not built (which issue).
4. Look at the screenshots yourself: axis direction, units, badges, truncation, overlap,
   empty space, alignment of numbers (right-aligned, same decimals in a column).
5. Link the artifact (or attach the screenshots when the workflow did not run).

## 10. Review checklist (for the reviewer)

- [ ] Regions match the mockup, or the pull request says why not
- [ ] No number without unit, source badge and (for levels) conditions
- [ ] Charts: y up, log frequency axis, legend, limit called out
- [ ] Empty, error, read-only and stale states present and worded by the view model
- [ ] 1280 px: no sideways scroll; keyboard and focus work
- [ ] No colour literal outside the tokens; contrast test covers the pairs used
- [ ] The browser computes no completion, verdict or physics
