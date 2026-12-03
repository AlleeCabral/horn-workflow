"""The 3-D mouth check, recorded (HORN-180).

The 1-D table says what a smaller mouth costs by the model; this is the same
question asked of the 3-D solver, on the ground, for the brief's 1.60 m2 mouth,
the 1.20 m2 middle and the 0.90 m2 option, over 32 log-spaced points from 50 to
200 Hz.  It is a diagnostic, never a gate: the case runs when the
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
RUN = 47150587075
COMMIT = "728365859e4751608257627b8ef2b4e4a12914ea"
NUMBERS = {1.60: (107.39, 18.24), 1.20: (106.88, 6.89), 0.90: (101.90, 14.72)}


def labelled(value) -> dict:
    """One mouth number: its value, its unit and the label it can never drop."""
    return {"value": None if value is None else round(float(value), 2),
            "unit": "dB", "label": LABEL}


def table(numbers: dict) -> dict:
    """Every mouth the case measured, each against the biggest, all labelled.

    ``numbers`` maps an area in m2 to its (mean, ripple).  The HORN-180 run gives
    two sizes; the HORN-189 run gives three, and the table grows with whatever it
    is handed.  The two-size differences keep their names so the recorded block
    and the page that reads it cannot disagree.
    """
    measured = {float(area): value for area, value in numbers.items()}
    areas = sorted(measured, reverse=True) or list(AREAS)
    biggest = areas[0]
    biggest_mean = measured.get(biggest, (None, None))[0]
    sizes = []
    for area in areas:
        mean, ripple = measured.get(area, (None, None))
        delta = (None if mean is None or biggest_mean is None
                 else mean - biggest_mean)
        row = {"area_m2": float(area), "label": LABEL,
               "mean_db_60_200": labelled(mean),
               "ripple_db_60_200": labelled(ripple)}
        if area != biggest:
            row["delta_vs_biggest_db"] = labelled(delta)
        sizes.append(row)

    def mean_of(area):
        return measured.get(area, (None, None))[0]

    def ripple_of(area):
        return measured.get(area, (None, None))[1]

    def difference(later, earlier):
        a, b = mean_of(later), mean_of(earlier)
        return None if a is None or b is None else a - b

    def ripple_difference(later, earlier):
        a, b = ripple_of(later), ripple_of(earlier)
        return None if a is None or b is None else a - b

    table_numbers = {
        "label": LABEL, "band_hz": list(BAND_HZ), "sizes": sizes,
        "delta_090_minus_160_db": labelled(difference(0.90, 1.60)),
        "delta_ripple_090_minus_160_db": labelled(ripple_difference(0.90, 1.60))}
    if 1.20 in measured:
        table_numbers["delta_120_minus_160_db"] = labelled(difference(1.20, 1.60))
        table_numbers["delta_ripple_120_minus_160_db"] = labelled(
            ripple_difference(1.20, 1.60))
    return table_numbers



def block() -> dict:
    """The Results tab's block: the run it came from and the table it measured."""
    return {"run": RUN, "commit": COMMIT, **table(NUMBERS)}
