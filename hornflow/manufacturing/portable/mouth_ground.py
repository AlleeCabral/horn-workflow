"""The 3-D mouth check, recorded (HORN-180).

The 1-D table says what a smaller mouth costs by the model; this is the same
question asked of the 3-D solver, on the ground, for the brief's 1.60 m2 mouth and
the 0.90 m2 option.  It is a diagnostic, never a gate: the case runs when the
oracle record is ``BEM_VALIDATED`` or when the run is labelled ``--diagnostic``,
and every number here carries the label below so no reader can mistake it for a
validated result.

The numbers are the ``mouth-ground`` run's summary, recorded beside ADR-0018's
table; the Results tab's Portable build block reads this module, so the page
prints what the run measured and computes nothing.
"""

from __future__ import annotations

LABEL = "3-D BEM, not validated, diagnostic"
BAND_HZ = (60.0, 200.0)
AREAS = (1.60, 0.90)

# Filled by the record run: the run id, the commit it measured, and per area the
# mean level and the ripple over 60 to 200 Hz.
RUN = 47119832378
COMMIT = "e01b35f014efee2a84bd9ff5ff9c45514588a2e4"
NUMBERS = {1.60: (107.60, 16.12), 0.90: (101.30, 15.33)}


def labelled(value) -> dict:
    """One mouth number: its value, its unit and the label it can never drop."""
    return {"value": None if value is None else round(float(value), 2),
            "unit": "dB", "label": LABEL}


def table(numbers: dict) -> dict:
    """The two sizes and the 0.90 minus 1.60 differences, every number labelled."""
    sizes = []
    for area in AREAS:
        mean, ripple = numbers.get(area, (None, None))
        sizes.append({"area_m2": float(area), "label": LABEL,
                      "mean_db_60_200": labelled(mean),
                      "ripple_db_60_200": labelled(ripple)})
    complete = all(area in numbers for area in AREAS)
    mean_delta = numbers[AREAS[1]][0] - numbers[AREAS[0]][0] if complete else None
    ripple_delta = numbers[AREAS[1]][1] - numbers[AREAS[0]][1] if complete else None
    return {"label": LABEL, "band_hz": list(BAND_HZ), "sizes": sizes,
            "delta_090_minus_160_db": labelled(mean_delta),
            "delta_ripple_090_minus_160_db": labelled(ripple_delta)}


def block() -> dict:
    """The Results tab's block: the run it came from and the table it measured."""
    return {"run": RUN, "commit": COMMIT, **table(NUMBERS)}
