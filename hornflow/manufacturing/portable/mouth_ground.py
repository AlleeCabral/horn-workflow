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

# The 3-D ground level at every frequency the case solved, per mouth, from run
# 47150587075 (T8, HORN-189): the Build card draws these and reads the low
# limit and the deepest dip from them, so the page computes nothing.
CURVES_HZ = [50.0, 52.287, 54.678, 57.179, 59.794, 62.528, 65.388, 68.378, 71.506, 74.776, 78.196, 81.772, 85.512, 89.422, 93.512, 97.789, 102.261, 106.938, 111.829, 116.943, 122.291, 127.884, 133.733, 139.849, 146.245, 152.933, 159.928, 167.242, 174.89, 182.889, 191.253, 200.0]

CURVES = {
    1.60: [110.368, 111.651, 112.923, 114.132, 115.181, 115.904, 116.034, 114.824, 110.68, 114.224, 114.11, 113.223, 112.188, 111.129, 110.086, 109.075, 108.103, 107.172, 106.285, 105.445, 104.658, 103.929, 103.271, 102.699, 102.243, 101.955, 101.924, 102.306, 103.362, 97.793, 103.245, 103.722],
    1.20: [96.195, 97.426, 98.695, 100.007, 101.369, 102.783, 104.25, 105.751, 107.234, 108.572, 109.543, 109.674, 109.606, 109.484, 108.851, 108.175, 107.578, 107.108, 106.781, 106.595, 106.534, 106.57, 106.658, 106.736, 106.731, 106.662, 106.611, 106.397, 106.038, 105.57, 104.978, 104.244],
    0.90: [88.666, 89.515, 90.365, 91.218, 92.072, 92.931, 93.798, 94.675, 95.568, 96.483, 97.426, 98.403, 99.422, 100.485, 101.593, 102.738, 103.896, 105.023, 106.038, 106.818, 107.227, 107.517, 107.647, 107.429, 106.993, 106.367, 105.472, 104.148, 102.363, 101.525, 101.194, 98.232],
}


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



def curve_summary(frequencies, levels, *, tolerance_db: float = 6.0) -> dict:
    """The low limit and the deepest dip of one 3-D curve, measured not modelled.

    The low limit is the lowest frequency whose level is within ``tolerance_db``
    of the band mean (None when the curve never reaches it).  The deepest dip is
    the lowest level in the whole curve and how far it sits below the band mean,
    which is what tells one ground-reflection notch apart from ripple across the
    band (HORN-184).
    """
    pairs = [(float(f), float(v)) for f, v in zip(frequencies, levels)
             if v is not None]
    band = [(f, v) for f, v in pairs if BAND_HZ[0] <= f <= BAND_HZ[1]]
    if not band:
        return {"mean_db": None, "low_limit_hz": None, "dip_hz": None,
                "dip_db": None, "dip_depth_db": None}
    mean = sum(v for _f, v in band) / len(band)
    low = next((f for f, v in sorted(pairs) if v >= mean - tolerance_db), None)
    dip_f, dip_v = min(band, key=lambda pair: pair[1])
    return {"mean_db": round(mean, 2), "low_limit_hz": low,
            "dip_hz": dip_f, "dip_db": round(dip_v, 2),
            "dip_depth_db": round(mean - dip_v, 2)}


def block() -> dict:
    """The Results tab's block: the run it came from and the table it measured."""
    return {"run": RUN, "commit": COMMIT, **table(NUMBERS)}
