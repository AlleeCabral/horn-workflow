---
name: hornflow-ui
description: Guidance for accurate, accessible HornFlow browser UI changes.
---

# HornFlow UI

Make the primary workflow easy to understand: identify the design, show what
changed, and make the evidence and its limits clear. Existing screens and
`docs/ui/mockups/` are useful references, not pixel-perfect requirements. Explain
meaningful design trade-offs in the pull request.

## Numbers and charts

- Render numbers and verdicts from the view model, not physics in JavaScript.
  Show units, evidence source and, for SPL, voltage and distance when known.
  Label unknown conditions and never attribute historical or unmatched evidence
  to the current design.
- Charts should have readable axes and units, increasing values upward, named
  series, clear limits and a text alternative. Choose scales that do not exaggerate
  small differences.
- Use the existing design tokens and visual conventions; don't rely on colour
  alone to communicate meaning.

## Interaction and accessibility

- Make controls keyboard accessible with visible focus, labels and usable targets.
  Respect reduced-motion preferences. Avoid clipping, overlapping and horizontal
  overflow at supported desktop widths (1280, 1440 and 1920 px).
- Handle relevant loading, empty, error, read-only and stale-response states.
  Explain what happened and what the user can do next.

## Verification

Test behavior introduced or fixed, including meaningful data and state boundaries.
Inspect affected screens in a live app where practical, including interaction and
keyboard use; use the CI `ui-shots` artifact when available. Record limitations
and material differences in the pull request. Do not equate matching a mockup or
passing a layout test with a usable or scientifically correct workflow.
