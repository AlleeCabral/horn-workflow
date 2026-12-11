"""The BEM validation harness: one facade over the per-oracle modules (HORN-194).

Every oracle and every shared helper lives in ``hornflow.bem_oracles``; this module
re-exports the whole surface so ``from hornflow import bem_validate`` and
``bem_validate.<name>`` keep working unchanged, and it keeps the command line.

    python3 -m hornflow.bem_validate --convergence
    python3 -m hornflow.bem_validate --wall-sensitivity
    python3 -m hornflow.bem_validate --solver-check

Nothing here decides the D1 verdict.  The target (1 to 2 dB) is the ADR's; these
commands measure and print, and a person writes the number down.
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np

from .bem_oracles.common import (  # noqa: F401
    decibels, ratio, _straight_candidate, _reference, _mesh, _measure, _mic_point,
    _measure_pair, finish_at, _finish, _one_dimensional, one_dimensional_pressure,
    peak_frequency, EXAMPLE,
    REFERENCE_DIR, LIMITS, WALLS_MM, D1_LOW_DB, D1_HIGH_DB, D1_SOLVER_DB, C_AIR,
    RHO_AIR, REFERENCE, CONTROLS, CHANNEL_CURVE, CHANNELS, DESIGN_CURVES)

from .bem_oracles.harness import (  # noqa: F401
    convergence, wall_sensitivity, reference, magnitude, channels, worst_of,
    solver_verdict, control_verdict, triangulation, stage_a, solver_check, verdict,
    _table, STAGE_A_FREQUENCIES, P_REF_PA)

from .bem_oracles.pipe import (  # noqa: F401
    _Pipe, pipe_candidate, pipe_mesh, pipe_resonances, pipe_impedance, _pipe_solve,
    pipe_cavity_mesh, closed_pipe_impedance, closed_pipe_peak, pipe_length_from_mesh,
    pipe_peak, _pipe_built, end_correction_prediction, pipe_peak_within,
    PIPE_RADIUS, PIPE_AREA, PIPE_LENGTH, PIPE_END_CORRECTION, PIPE_ORACLE_LEVELS)

from .bem_oracles import pipe as _pipe_module


def pipe_oracle(start: float = 52.0, stop: float = 58.0, levels=None,
                tolerance: float = 0.03) -> dict:
    """The pipe oracle with its sweep taken from this module (HORN-194).

    The oracle moved into ``hornflow.bem_oracles.pipe``; the sweep is handed in
    from here so a test that replaces ``bem_validate.pipe_peak`` still reaches it,
    which is how this module behaved while the two lived side by side.
    """
    if levels is None:
        levels = PIPE_ORACLE_LEVELS
    return _pipe_module.pipe_oracle(start, stop, levels, tolerance, peak=pipe_peak)

from .bem_oracles.piston import (  # noqa: F401
    piston_mesh, piston_impedance_analytic, piston_impedance, piston_check,
    PISTON_RADIUS, PISTON_THICKNESS, PISTON_SEGMENTS)

from .bem_oracles.sphere import (  # noqa: F401
    _icosphere, sphere_mesh, pulsating_sphere_impedance, sphere_pressure,
    SPHERE_RADIUS, SPHERE_SUBDIVISIONS)

from .bem_oracles.cap import (  # noqa: F401
    cap_mesh, cap_frequency, cap_frequencies, _hankel_ratios, cap_series,
    cap_impedance_series, cap_impedance, cap_check, CAP_RADIUS, CAP_THETA0_DEG, CAP_KA,
    CAP_DB, CAP_PHASE_DEG, CAP_TERMS)

from .bem_oracles.monopole import (  # noqa: F401
    _monopole, monopole_image, MONOPOLE_RADIUS, MONOPOLE_HEIGHT, MONOPOLE_SUBDIVISIONS)



def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--convergence", action="store_true",
                        help="graded meshes at one frequency")
    parser.add_argument("--pipe-peak", nargs=3, type=float,
                        metavar=("START", "STOP", "STEP"),
                        help="sweep and fit the pipe resonance")
    parser.add_argument("--closed-pipe", nargs=3, type=float,
                        metavar=("START", "STOP", "STEP"),
                        help="closed pipe: the c/2L split")
    parser.add_argument("--pipe-stations", type=int, default=16)
    parser.add_argument("--lip-mm", type=float, default=WALLS_MM[0])
    parser.add_argument("--pipe-sweep", nargs=3, type=float,
                        metavar=("START", "STOP", "STEP"),
                        help="|Z| of the uniform pipe oracle")
    parser.add_argument("--triangulation", action="store_true",
                        help="1-D, headless and AKABAK on the 24 frequencies")
    parser.add_argument("--stage-a", action="store_true",
                        help="solver only: |Z| and p/q_u at 60, 100 and 150 Hz")
    parser.add_argument("--solver-check", action="store_true",
                        help="3-D BEM against Rad1_23Sept26 on its 24 frequencies")
    parser.add_argument("--wall-sensitivity", action="store_true",
                        help="80 against 120 mm at the sweep frequencies")
    parser.add_argument("--frequency", type=float, default=60.0)
    parser.add_argument("--sides", default="4,8,16",
                        help="comma separated sides per ring for --convergence")
    parser.add_argument("--frequencies", default="60,120,200")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not (args.convergence or args.wall_sensitivity or args.solver_check
            or args.stage_a
            or args.triangulation or args.pipe_sweep or args.pipe_peak
            or args.closed_pipe):
        parser.error("choose --convergence, --wall-sensitivity, --solver-check or "
                         "--stage-a")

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
    def report(frequency: float):
        """One line per frequency: a 25 minute run must show it is moving."""
        measured = _measure_pair(frequency, sides, WALLS_MM[0])
        print(f"  {frequency:6.1f} Hz  |Z| {abs(measured[2]):8.1f}  {measured[1]:5.1f} s",
              flush=True)
        return measured

    sides = [int(n) for n in args.sides.split(",") if n.strip()][0]
    if args.closed_pipe:
        result = closed_pipe_peak(*args.closed_pipe, k=sides,
                                  stations=args.pipe_stations)
        print(f"closed pipe: {len(pipe_cavity_mesh(k=sides, stations=args.pipe_stations).tris)} "
              f"triangles, length {result['length']:.4f} m, "
              f"c/2L {result['expected']:.2f} Hz", flush=True)
        for f_hz, magnitude in result["points"]:
            print(f"{f_hz:8.2f} Hz  |Z| {magnitude:12.1f}", flush=True)
        print(f"peak {result['peak']:.2f} Hz (grid {result['at_grid']:.2f}) "
              f"against c/2L {result['expected']:.2f} Hz: "
              f"{100.0 * (result['peak'] - result['expected']) / result['expected']:+.2f} percent")
    if args.pipe_peak:
        from .manufacturing import meshbuild

        built = _pipe_built(sides, args.lip_mm, args.pipe_stations)
        length = pipe_length_from_mesh(built)
        plane, normal = meshbuild.throat_plane(built)
        print(f"pipe mesh: {len(built.tris)} triangles, stations "
              f"{args.pipe_stations}, rings {4 * sides}, lip {args.lip_mm:g} mm")
        print(f"piston face at {plane[2]:+.4f} m along z, normal "
              f"({normal[0]:+.2f}, {normal[1]:+.2f}, {normal[2]:+.2f})")
        print(f"piston face to lip face: {length:.4f} m (1.499 expected), "
              f"c = {C_AIR:g} m/s, rho = {RHO_AIR:g} kg/m3")
        result = pipe_peak(*args.pipe_peak, k=sides, wall_mm=args.lip_mm,
                           stations=args.pipe_stations,
                           solve=lambda f: _pipe_solve(f, mesh=built))
        for point_frequency, magnitude in result["points"]:
            print(f"{point_frequency:8.2f} Hz  |Z| {magnitude:12.1f}", flush=True)
        prediction = end_correction_prediction(args.lip_mm)
        delta = C_AIR / (4.0 * result["peak"]) - length
        peak_hz = result["peak"]
        grid_hz = result["at_grid"]
        print(f"peak {peak_hz:.2f} Hz (grid {grid_hz:.2f}), "
              f"delta {delta:.4f} m, delta/a {delta / PIPE_RADIUS:.3f} "
              f"against {prediction:.3f}")
    if args.pipe_sweep:
        start, stop, step = args.pipe_sweep
        built = pipe_mesh(k=sides)
        rows = []
        frequency = float(start)
        while frequency <= float(stop) + 1e-9:
            magnitude = abs(_pipe_solve(float(frequency), mesh=built))
            rows.append({"frequency": frequency, "z_magnitude": magnitude})
            print(f"{frequency:8.2f} Hz  |Z| {magnitude:12.1f}", flush=True)
            frequency += float(step)
        peak = max(rows, key=lambda row: row["z_magnitude"])
        print("peak " + format(peak["frequency"], ".2f") + " Hz")
        for index, value in enumerate(pipe_resonances(count=2), start=1):
            print(f"analytic {index}: {value:.2f} Hz")
    if args.triangulation:
        result = triangulation(sides=sides,
                                measure=None if args.json else report)
        zcols = ["frequency", "z_1d", "z_bem", "z_akabak",
                 "z_bem_minus_1d", "z_akabak_minus_1d"]
        pqcols = ["frequency", "pq_1d", "pq_bem", "pq_akabak",
                  "pq_bem_minus_1d", "pq_akabak_minus_1d"]
        print("triangulation: acoustics only, free-standing 4 pi, 24 frequencies")
        print(_table([{c: r[c] for c in zcols} for r in result["rows"]], zcols))
        print(_table([{c: r[c] for c in pqcols} for r in result["rows"]], pqcols))
        print("peaks: " + ", ".join(f"{k} {v:g} Hz"
                                     for k, v in result["peaks"].items()))
    if args.stage_a:
        result = stage_a()
        rows = result["rows"]
        columns = ["frequency", "z_bem", "z_ref", "z_db", "pq_bem", "pq_ref", "pq_db"]
        print(f"stage A against {REFERENCE}: solver only, no driver model")
        print(_table([{name: row[name] for name in columns} for row in rows], columns))
        print("worst |dB|: " + ", ".join(
            f"{name} {value:.2f}" for name, value in result["worst"].items()))
        print(f"Stage A: {'inside' if result['verdict']['passed'] else 'outside'}"
              f" the {D1_SOLVER_DB:g} dB band")
    if args.solver_check:
        result = solver_check(sides=sides, measure=None if args.json else report)
        rows = [{"frequency": float(f),
                 "z_db": result["rows"]["z_db"][i][1],
                 "spl_db": result["rows"]["spl_db"][i][1],
                 "excursion_db": result["rows"]["excursion_db"][i][1]}
                for i, f in enumerate(result["frequency"])]
        if args.json:
            print(json.dumps({"rows": rows, "worst": result["worst"],
                              "controls": result["controls"]}, indent=2))
        else:
            print(f"solver check against {REFERENCE}: {len(rows)} frequencies, "
                  f"{result['elements'][0]} elements, {sides} sides per ring")
            print(_table(rows, ["frequency", "z_db", "spl_db", "excursion_db"]))
            print("worst |dB|: " + ", ".join(
                f"{name} {value:.2f}" for name, value in result["worst"].items()))
            print(f"D1 solver check: {'inside' if result['verdict']['passed'] else 'outside'}"
                  f" the {D1_SOLVER_DB:g} dB band")
            for design, control in result["controls"].items():
                print(f"negative control {design}: "
                      + ("rejected, as it must be" if control["failed"]
                         else "ACCEPTED, which voids the check"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
