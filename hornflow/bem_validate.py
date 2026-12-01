"""The 3.6 validation harness: convergence and wall sensitivity, measured.

The 3-D numbers come from the exterior thick-wall body (ADR-0018) and the
reference is the 1-D Webster throat impedance of the same design, so the ratio is
like for like: the same geometry, the same frequency, the same mouth termination.

    python3 -m hornflow.bem_validate --convergence
    python3 -m hornflow.bem_validate --convergence --frequency 200
    python3 -m hornflow.bem_validate --wall-sensitivity

Nothing here decides the D1 verdict. The target (1 to 2 dB) is the ADR's; this
module only measures and prints, and a person writes the number down.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

EXAMPLE = Path(__file__).resolve().parents[1] / "params" / "horn_jbl_1200b.yaml"
LIMITS = {"f_passband_max": 200.0, "wall_mm": 18.0, "min_bend_radius_m": 0.0}
WALLS_MM = (80.0, 120.0)
D1_LOW_DB, D1_HIGH_DB = 1.0, 2.0


def decibels(value: float) -> float:
    """20 log10, undefined at zero."""
    if value <= 0.0:
        raise ValueError("a ratio of zero or less has no decibel value")
    return 20.0 * math.log10(value)


def ratio(measured: complex, reference: complex) -> float:
    """|measured| / |reference|, the like-for-like magnitude ratio."""
    return abs(complex(measured)) / abs(complex(reference))


def _straight_candidate():
    from . import config, fold
    from .architecture.front_loaded import build_master

    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    return params, fold.StraightFold().generate(master, LIMITS)[0]


def _reference(frequency: float) -> complex:
    """The 1-D Webster throat impedance of the same design at the frequency."""
    from . import theory

    params, _candidate = _straight_candidate()
    sim = params.simulation
    design = theory.solve_design(params.horn, params.target, c=sim.c, rho=sim.rho)
    z = theory.finite_throat_impedance(design, np.array([float(frequency)]),
                                       sim.mouth_termination, sim.segments)
    return complex(z[0])


def _mesh(sides: int, wall_mm: float):
    from .manufacturing import meshbuild

    _params, candidate = _straight_candidate()
    return meshbuild.exterior_body_mesh(candidate, acoustic_wall_mm=float(wall_mm),
                                        k=int(sides))


def _measure(frequency: float, sides: int, wall_mm: float):
    """(elements, seconds, throat impedance) for one graded mesh."""
    from .physics.solvers import bempp as adapter

    params, _candidate = _straight_candidate()
    mesh = _mesh(sides, wall_mm)
    started = time.perf_counter()
    z = adapter.exterior_throat_impedance(mesh, frequency=float(frequency),
                                          c=params.simulation.c,
                                          rho=params.simulation.rho)
    return len(mesh.tris), time.perf_counter() - started, complex(z)


def _field(frequency: float, sides: int, wall_mm: float) -> complex:
    """The on-axis pressure one metre past the mouth, per unit throat velocity."""
    from .physics.solvers import bempp as adapter

    params, candidate = _straight_candidate()
    mesh = _mesh(sides, wall_mm)
    end = np.asarray(candidate.centreline.points[-1], dtype=float)
    direction = end - np.asarray(candidate.centreline.points[-2], dtype=float)
    direction = direction / np.linalg.norm(direction)
    point = end + direction * 1.0
    p = adapter.exterior_field(mesh, frequency=float(frequency),
                               c=params.simulation.c, rho=params.simulation.rho,
                               points=np.array([point]))
    return complex(p[0])


def convergence(frequency: float, sides, *, wall_mm: float = WALLS_MM[0],
                measure=None, reference=None) -> list[dict]:
    """One row per mesh: sides, elements, seconds, |Z|/|Z_1D| and its decibels."""
    measure = measure or _measure
    want = complex(reference) if reference is not None else _reference(frequency)
    rows = []
    for count in sides:
        elements, seconds, z = measure(float(frequency), int(count), float(wall_mm))
        magnitude = ratio(z, want)
        rows.append({"sides": int(count), "elements": int(elements),
                     "seconds": float(seconds), "ratio": magnitude,
                     "db": decibels(magnitude)})
    return rows


def wall_sensitivity(frequencies, *, walls=WALLS_MM, sides: int = 8,
                     measure=None, field=None) -> list[dict]:
    """The 80 against 120 mm difference in throat impedance and in on-axis SPL."""
    measure = measure or _measure
    field = field or _field
    thin, thick = float(walls[0]), float(walls[1])
    rows = []
    for frequency in frequencies:
        z_thin = measure(float(frequency), int(sides), thin)[2]
        z_thick = measure(float(frequency), int(sides), thick)[2]
        p_thin = field(float(frequency), int(sides), thin)
        p_thick = field(float(frequency), int(sides), thick)
        rows.append({"frequency": float(frequency),
                     "impedance_db": decibels(ratio(z_thick, z_thin)),
                     "spl_db": decibels(ratio(p_thick, p_thin))})
    return rows


def verdict(rows: list[dict]) -> str:
    """The best ratio, read against the ADR's 1 to 2 dB band.

    This is the convergence trend against the 1-D reference, not the D1 solver
    check (which is 3-D against AKABAK on the 24 frequencies); the two numbers are
    near enough in size that the band is stated here.
    """
    if not rows:
        return "no rows"
    best = min(row["db"] for row in rows)
    if best < D1_LOW_DB:
        return (f"{best:.2f} dB: tighter than the {D1_LOW_DB:g} dB floor, check the "
                "reference is like for like")
    if best <= D1_HIGH_DB:
        return f"{best:.2f} dB: inside the {D1_LOW_DB:g} to {D1_HIGH_DB:g} dB band"
    return f"{best:.2f} dB: outside the {D1_LOW_DB:g} to {D1_HIGH_DB:g} dB band"


def _table(rows: list[dict], columns: list[str]) -> str:
    head = "| " + " | ".join(columns) + " |"
    rule = "|" + "|".join("---" for _ in columns) + "|"
    body = []
    for row in rows:
        cells = []
        for name in columns:
            value = row[name]
            cells.append(f"{value:.3f}" if isinstance(value, float) else str(value))
        body.append("| " + " | ".join(cells) + " |")
    return "\n".join([head, rule, *body])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--convergence", action="store_true",
                        help="graded meshes at one frequency")
    parser.add_argument("--wall-sensitivity", action="store_true",
                        help="80 against 120 mm at the sweep frequencies")
    parser.add_argument("--frequency", type=float, default=60.0)
    parser.add_argument("--sides", default="4,8,16",
                        help="comma separated sides per ring for --convergence")
    parser.add_argument("--frequencies", default="60,120,200")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not (args.convergence or args.wall_sensitivity):
        parser.error("choose --convergence or --wall-sensitivity")

    if args.convergence:
        levels = [int(n) for n in args.sides.split(",") if n.strip()]
        rows = []
        if not args.json:
            print(f"convergence at {args.frequency:g} Hz")
        for level in levels:
            measured = convergence(args.frequency, [level])
            rows.extend(measured)
            if not args.json:
                print(_table(measured, ["sides", "elements", "seconds", "ratio", "db"]))
                sys.stdout.flush()
        if args.json:
            print(json.dumps(rows, indent=2))
        print("convergence band: " + verdict(rows))
    if args.wall_sensitivity:
        frequencies = [float(f) for f in args.frequencies.split(",") if f.strip()]
        rows = wall_sensitivity(frequencies)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            print("wall sensitivity, "
                  + " against ".join(f"{w:g}" for w in WALLS_MM) + " mm")
            print(_table(rows, ["frequency", "impedance_db", "spl_db"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
