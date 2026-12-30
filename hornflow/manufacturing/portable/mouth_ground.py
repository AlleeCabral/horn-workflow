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

LABEL = "3-D BEM, diagnostic: no exact answer to check this case against"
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

# The 1-D ground model at the same 32 frequencies, for the same length (1.499 m)
# and half space on (2 pi): the path mouth_size.mouth_options uses, sampled at the
# 3-D run's own frequencies so the Build chart can overlay them.
CURVES_1D = {
    1.6: [93.912, 95.048, 96.196, 97.357, 98.533, 99.727, 100.939, 102.162, 103.378, 104.539, 105.567, 106.343, 106.764, 106.798, 106.53, 106.097, 105.633, 105.23, 104.943, 104.799, 104.806, 104.942, 105.16, 105.368, 105.444, 105.291, 104.899, 104.373, 103.867, 103.515, 103.406, 103.571],
    1.2: [94.183, 95.355, 96.547, 97.763, 99.007, 100.288, 101.61, 102.972, 104.351, 105.68, 106.817, 107.548, 107.711, 107.332, 106.628, 105.827, 105.081, 104.469, 104.031, 103.783, 103.733, 103.872, 104.174, 104.566, 104.916, 105.041, 104.798, 104.218, 103.485, 102.81, 102.341, 102.158],
    0.9: [94.492, 95.701, 96.936, 98.204, 99.513, 100.875, 102.3, 103.789, 105.31, 106.754, 107.887, 108.373, 108.081, 107.227, 106.162, 105.126, 104.233, 103.528, 103.03, 102.75, 102.695, 102.867, 103.261, 103.834, 104.469, 104.927, 104.899, 104.276, 103.283, 102.257, 101.434, 100.933],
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
    band (HORN-184).  The maths is `hornflow/metrics.py`'s, so the card and the
    page cannot disagree (6.1, HORN-202).
    """
    from ...metrics import band_dip, band_mean, band_ripple, low_limit

    pairs = [(float(f), float(v)) for f, v in zip(frequencies, levels)
             if v is not None]
    f = [pair[0] for pair in pairs]
    spl = [pair[1] for pair in pairs]
    mean = band_mean(f, spl, BAND_HZ[0], BAND_HZ[1])
    if mean != mean:                       # NaN: the band held no sample
        return {"mean_db": None, "low_limit_hz": None, "ripple_db": None,
                "dip_hz": None, "dip_db": None, "dip_depth_db": None}
    dip = band_dip(f, spl, BAND_HZ[0], BAND_HZ[1])
    return {"mean_db": round(mean, 2),
            "low_limit_hz": low_limit(f, spl, BAND_HZ[0], BAND_HZ[1],
                                      tolerance_db=tolerance_db),
            "ripple_db": round(band_ripple(f, spl, BAND_HZ[0], BAND_HZ[1]), 2),
            "dip_hz": dip["dip_hz"],
            "dip_db": None if dip["dip_db"] is None else round(dip["dip_db"], 2),
            "dip_depth_db": (None if dip["dip_depth_db"] is None
                             else round(dip["dip_depth_db"], 2))}


def block() -> dict:
    """The Results tab's block: the run it came from and the table it measured."""
    return {"run": RUN, "commit": COMMIT, **table(NUMBERS)}
