"""What a smaller mouth costs, on a copy of the brief (D14).

The brief's fixed flare: `params/horn_jbl_1200b.yaml` sets `target.fc = 62`.
`hornflow/theory.py:359` uses that value whenever it is set, and
`Design.__post_init__` (`hornflow/theory.py:77`) then overwrites the mouth radius
from the flare; the length check at `hornflow/theory.py:413` only warns.  With the
brief's fc, a smaller mouth and the same length would keep the old flare.  This
module passes a copy with `target.fc = None`, so the flare follows from throat,
mouth and length, and the brief itself is never changed.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from ... import response
from ...physics.oracles import ONE_D_NOTE

FREQUENCIES_HZ = (60.0, 65.0, 80.0, 100.0, 150.0)


@dataclass
class MouthOption:
    """One mouth size: its geometry, its flare and its 1-D sound cost."""

    area_m2: float
    width_m: float
    height_m: float
    flare_fc_hz: float
    spl_db: dict
    mean_db_60_200: float
    mean_db_60_70: float
    ripple_db_60_200: float = 0.0
    ground_spl_db: dict = None
    ground_mean_db_60_200: float = 0.0
    ground_mean_db_60_70: float = 0.0
    ground_ripple_db_60_200: float = 0.0
    delta_db_vs_brief: float = 0.0
    ground_delta_db_vs_brief: float = 0.0
    evidence: str = "ONE_D_SIMULATION"
    note: str = ONE_D_NOTE


def ripple_db(freq_hz, spl_db, low: float = 60.0, high: float = 200.0) -> float:
    """Peak-to-peak ripple of the full curve in a band, not at the spot points."""
    frequencies = np.asarray(freq_hz, dtype=float)
    spl = np.asarray(spl_db, dtype=float)
    band = (frequencies >= low) & (frequencies <= high)
    if not np.any(band):
        return 0.0
    values = spl[band]
    return float(np.max(values) - np.min(values))


def _spl_at(result, frequency: float) -> float:
    return float(np.interp(math.log10(frequency), np.log10(result.f), result.spl))


def mouth_options(params, areas=(1.6, 1.2, 0.9), *, length_m=None) -> list:
    """The 1.60, 1.20 and 0.90 m2 mouths with the flare and SPL each produces.

    ``length_m`` is the resolved master length for a brief that writes
    ``horn.length: auto``; the config leaves it None and only the solved master
    knows it.
    """
    if params.horn is None or params.target is None:
        raise ValueError("mouth options need a horn and a target")
    length = params.horn.length if params.horn.length is not None else length_m
    if length is None:
        raise ValueError("mouth options need a horn length: the flare follows "
                         "from throat, mouth and length")
    options = []
    for area in areas:
        horn = replace(params.horn, length=float(length), mouth_area=float(area),
                       mouth_radius=None)
        target = replace(params.target, fc=None)
        free = response.simulate(replace(
            params, horn=horn, target=target,
            simulation=replace(params.simulation, half_space=False)))
        ground = response.simulate(replace(
            params, horn=horn, target=target,
            simulation=replace(params.simulation, half_space=True)))
        if params.horn.mouth_shape == "rectangular":
            aspect = float(params.horn.mouth_aspect)
            width = math.sqrt(float(area) * aspect)
            height = math.sqrt(float(area) / aspect)
        else:
            width = height = 2.0 * math.sqrt(float(area) / math.pi)
        options.append(MouthOption(
            area_m2=float(area), width_m=width, height_m=height,
            flare_fc_hz=float(free.design.fc),
            spl_db={float(f): _spl_at(free, f) for f in FREQUENCIES_HZ},
            mean_db_60_200=float(free.band_spl(60.0, 200.0)),
            mean_db_60_70=float(free.band_spl(60.0, 70.0)),
            ripple_db_60_200=ripple_db(free.f, free.spl),
            ground_spl_db={float(f): _spl_at(ground, f) for f in FREQUENCIES_HZ},
            ground_mean_db_60_200=float(ground.band_spl(60.0, 200.0)),
            ground_mean_db_60_70=float(ground.band_spl(60.0, 70.0)),
            ground_ripple_db_60_200=ripple_db(ground.f, ground.spl)))
    brief_area = float(params.horn.mouth_area or options[0].area_m2)
    brief = min(options, key=lambda option: abs(option.area_m2 - brief_area))
    for option in options:
        option.delta_db_vs_brief = option.mean_db_60_200 - brief.mean_db_60_200
        option.ground_delta_db_vs_brief = (
            option.ground_mean_db_60_200 - brief.ground_mean_db_60_200)
    return options
