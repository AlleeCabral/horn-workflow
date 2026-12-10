"""The 3-D mouth check: what a smaller mouth costs on the ground (HORN-180/189).

One case lives here: ``mouth-ground``, a diagnostic that never gates.
"""

from __future__ import annotations

from .common import Case, Refused, _jbl_body

# The 3-D mouth check (HORN-180, extended by HORN-189): the brief's 1.60 m2 mouth, the
# 1.20 m2 middle and the 0.90 m2 option, 32 log-spaced frequencies from 50 to 200 Hz, on
# the ground.
MOUTH_CASE = "mouth-ground"
MOUTH_BAND_HZ = (50.0, 200.0)
MOUTH_POINTS = 32
MOUTH_SIZES = (1.60, 1.20, 0.90)


def frequencies() -> list:
    """The mouth check's 32 log-spaced frequencies, 50 to 200 Hz."""
    start, stop = MOUTH_BAND_HZ
    ratio = (stop / start) ** (1.0 / (MOUTH_POINTS - 1))
    return [round(start * ratio ** index, 3) for index in range(MOUTH_POINTS)]


def point(case: str, frequency: float, adapter) -> dict:
    """One frequency: both mouths, on the ground, one solve each.

    The SPL is read at each design's own mic point (the mouth axis plus the brief's
    observation distance) through the same driver network the 1-D table uses, so a
    size's level moves only with what the 3-D solve changed.  The point carries its own
    SPL because the driver network is algebraic in the measured impedance at one
    frequency; collect only averages and subtracts.
    """
    from hornflow import bem_validate as bv
    from hornflow import mesh as meshmod

    level = {}
    elements = {}
    for area in MOUTH_SIZES:
        params, body, mic = _jbl_body(area)
        ground = meshmod.ground_image_mesh(body)
        z, p = adapter.exterior_response(ground, frequency=float(frequency),
                                         c=params.simulation.c, rho=params.simulation.rho,
                                         points=mic)
        spl = bv.finish_at([float(frequency)], [complex(z)], [complex(p[0])],
                           half_space=True)["spl_db"]
        level[area] = round(float(spl[0]), 3)
        elements[area] = len(body.tris)
    # One level per size, keyed by the area: the case measures as many mouths as
    # MOUTH_SIZES names, and collect averages whatever it finds (HORN-189).
    return {"z": None, "p": None, "elements": elements[MOUTH_SIZES[0]],
            "extra": {"spl": {f"{area:.2f}": level[area] for area in MOUTH_SIZES},
                      "elements_by_mouth": {f"{area:.2f}": elements[area]
                                            for area in MOUTH_SIZES}}}


def judge(case: str, points: list) -> tuple:
    """Mean and ripple per size, each against the biggest, with no band and no verdict.

    The numbers are a diagnostic, and ``mouth_ground.table`` puts the label on every
    one of them.  The sizes are whatever the case measured, so one run can answer the
    1.60, 1.20 and 0.90 m2 question (HORN-189).
    """
    from hornflow.manufacturing.portable import mouth_ground

    readings = []
    for row in points:
        spl = {float(key): float(value)
               for key, value in (row.get("spl") or {}).items()}
        readings.append((float(row["frequency"]), spl))
    areas = sorted({area for _frequency, spl in readings for area in spl}, reverse=True)
    if not areas:
        raise Refused("mouth-ground points carry no mouth level")
    band = [row for row in readings
            if mouth_ground.BAND_HZ[0] <= row[0] <= mouth_ground.BAND_HZ[1]]
    if not band:
        raise Refused("mouth-ground has no point inside 60 to 200 Hz")
    numbers = {}
    for area in areas:
        values = [spl[area] for _frequency, spl in band if area in spl]
        if len(values) != len(band):
            raise Refused(f"mouth {area:.2f} m2 has no reading at every band point")
        numbers[area] = (sum(values) / len(values), max(values) - min(values))
    table = mouth_ground.table(numbers)
    result = {"diagnostic": True, "points": len(readings), "band_points": len(band),
              **table}
    rows = [(f"{frequency:g}",
             ", ".join(f"{area:.2f}: {spl[area]:.2f} dB" for area in areas
                       if area in spl), point_row)
            for (frequency, spl), point_row in zip(readings, points)]
    return "diagnostic", result, rows


CASES = {"mouth-ground": Case(name=MOUTH_CASE, oracle="harness",
                              frequencies=frequencies, point=point, judge=judge,
                              diagnostic=True)}
