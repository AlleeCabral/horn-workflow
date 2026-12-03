"""The 3.6 validation harness: convergence and wall sensitivity, measured.

The 3-D numbers come from the exterior thick-wall body (ADR-0018) and the
reference is the 1-D Webster throat impedance of the same design, so the ratio is
like for like: the same geometry, the same frequency, the same mouth termination.

    python3 -m hornflow.bem_validate --convergence
    python3 -m hornflow.bem_validate --convergence --frequency 200
    python3 -m hornflow.bem_validate --wall-sensitivity
    python3 -m hornflow.bem_validate --solver-check

`--solver-check` is the D1 solver check: the 3-D solve against the 24 exact
`Rad1_23Sept26` frequencies on three channels (throat impedance, on-axis SPL at
the mic and excursion), plus the two negative controls, which must be rejected.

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
REFERENCE_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "bem_export"
LIMITS = {"f_passband_max": 200.0, "wall_mm": 18.0, "min_bend_radius_m": 0.0}
WALLS_MM = (80.0, 120.0)
D1_LOW_DB, D1_HIGH_DB = 1.0, 2.0
D1_SOLVER_DB = 2.0
C_AIR = 343.0
RHO_AIR = 1.205
REFERENCE = "Rad1_23Sept26"
CONTROLS = ("Jbl1200B_horn_19Sept26", "Rad1_22Sept26")
# which AKABAK curve each channel is read from; a design without the curve is not
# compared on that channel (Rad1_22Sept26 exports no radiation impedance and no mic)
CHANNEL_CURVE = {"z_db": "RadImp1", "spl_db": "Mic1", "excursion_db": "LE1"}
CHANNELS = tuple(CHANNEL_CURVE)
DESIGN_CURVES = {"Rad1_23Sept26": ("RadImp1", "Mic1", "LE1"),
                 "Jbl1200B_horn_19Sept26": ("RadImp1", "Mic1", "LE1"),
                 "Rad1_22Sept26": ("LE1",)}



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
                     pair=None) -> list[dict]:
    """The 80 against 120 mm difference in throat impedance and in on-axis SPL."""
    pair = pair or _measure_pair
    thin, thick = float(walls[0]), float(walls[1])
    rows = []
    for frequency in frequencies:
        z_thin, p_thin = pair(float(frequency), int(sides), thin)[2:]
        z_thick, p_thick = pair(float(frequency), int(sides), thick)[2:]
        rows.append({"frequency": float(frequency),
                     "impedance_db": decibels(ratio(z_thick, z_thin)),
                     "spl_db": decibels(ratio(p_thick, p_thin))})
    return rows


def reference(design: str, curve: str, folder=None) -> tuple:
    """``(frequency, values)`` of one AKABAK export; pressure curves are dB SPL."""
    from . import bem

    folder = Path(folder or REFERENCE_DIR)
    path = folder / f"Akabak-{design}-{curve}.vips"
    parsed = bem.parse_any(path.read_text(encoding="utf-8", errors="replace"))
    labels = list(parsed["curves"])
    wanted = next((name for name in labels if name.startswith(curve)), labels[0])
    return (np.asarray(parsed["freq"], dtype=float),
            np.asarray(parsed["curves"][wanted], dtype=float))


def magnitude(design: str, curve: str, folder=None) -> tuple:
    """``(frequency, amplitude)`` of one AKABAK export, with no dB conversion.

    A Peak column (LE1, LE4) and a SoundPressure column (Mic1, LE5) both come back
    as the stored amplitude, which is what an amplitude ratio needs.
    """
    from . import bem

    folder = Path(folder or REFERENCE_DIR)
    parsed = bem.parse_any((folder / f"Akabak-{design}-{curve}.vips").read_text(
        encoding="utf-8", errors="replace"))
    labels = list(parsed["magnitude"])
    wanted = next((name for name in labels if name.startswith(curve)), labels[0])
    return (np.asarray(parsed["freq"], dtype=float),
            np.asarray(parsed["magnitude"][wanted], dtype=float))


def _mic_point() -> np.ndarray:
    """The AKABAK Mic1 point: one observation distance on axis past the mouth."""
    params, candidate = _straight_candidate()
    end = np.asarray(candidate.centreline.points[-1], dtype=float)
    out = end - np.asarray(candidate.centreline.points[-2], dtype=float)
    out = out / np.linalg.norm(out)
    return end + out * float(params.simulation.observation_distance)


def _measure_pair(frequency: float, sides: int = 4, wall_mm: float = WALLS_MM[0]):
    """(elements, seconds, throat impedance, pressure at the mic) from ONE solve."""
    from .physics.solvers import bempp as adapter

    params, _candidate = _straight_candidate()
    mesh = _mesh(sides, wall_mm)
    started = time.perf_counter()
    z, p = adapter.exterior_response(mesh, frequency=float(frequency),
                                     c=params.simulation.c, rho=params.simulation.rho,
                                     points=_mic_point())
    return len(mesh.tris), time.perf_counter() - started, complex(z), complex(p[0])


def finish_at(frequencies, z, p_per_volume_velocity, *, half_space: bool = False):
    """Load the 1-D driver network with a measured throat impedance: SPL and excursion.

    ``response.simulate`` holds the driver two-port on its own frequency grid, so the
    measured impedances are interpolated onto that grid (real and imaginary parts
    separately), the network is solved once, and the outputs are read back on
    ``frequencies``.  The grid is dense (400 points), so the interpolation only fills
    the gaps between two measured points.  ``half_space`` is the configuration's own
    mounting: off is free-standing 4 pi, which is what the D1 comparison needs, and on is
    the 2 pi the 3.8 ground case compares with.
    """
    from . import response, theory

    from dataclasses import replace

    params, _candidate = _straight_candidate()
    params = replace(params, simulation=replace(params.simulation,
                                                half_space=bool(half_space)))
    grid = np.asarray(params.simulation.frequencies(), dtype=float)
    measured = np.asarray(frequencies, dtype=float)
    z = np.asarray(z, dtype=complex)
    on_grid = np.interp(grid, measured, z.real) + 1j * np.interp(grid, measured, z.imag)
    coupled = response.simulate(params, throat_impedance=on_grid)
    volume_velocity = np.interp(measured, grid, (coupled.velocity * params.driver.Sd).real) \
        + 1j * np.interp(measured, grid, (coupled.velocity * params.driver.Sd).imag)
    p_obs = np.asarray(p_per_volume_velocity, dtype=complex) * volume_velocity
    spl = 20.0 * np.log10(np.maximum(np.abs(p_obs), 1e-12) / theory.P_REF)
    excursion = np.interp(measured, grid, np.abs(coupled.excursion))
    return {"spl_db": spl, "excursion": excursion}


def _finish(z, p_per_volume_velocity):
    """The D1 harness's own call: the 24 reference frequencies, 1-D against 3-D."""
    return finish_at(reference(REFERENCE, "Mic1")[0], z, p_per_volume_velocity)



def channels(freq, data: dict, design: str, folder=None) -> dict:
    """The per-frequency difference on every channel this design exports."""
    freq = np.asarray(freq, dtype=float)
    out: dict = {}
    for name, curve in CHANNEL_CURVE.items():
        if curve not in DESIGN_CURVES.get(design, ()):
            continue
        ref_freq, ref_values = reference(design, curve, folder)
        want = np.interp(freq, ref_freq, ref_values)
        if name == "z_db":
            values = 20.0 * np.log10(np.abs(np.asarray(data["z"], dtype=complex)) / want)
        elif name == "spl_db":
            values = np.asarray(data["spl_db"], dtype=float) - want
        else:
            # AKABAK's LE1 is labelled Peak; the driver model carries rms.
            values = 20.0 * np.log10(np.sqrt(2.0) * np.abs(np.asarray(data["excursion"]))
                                     / want)
        out[name] = [[float(f), float(v)] for f, v in zip(freq, values)]
    return out


def worst_of(rows: dict) -> dict:
    """The largest ``|dB|`` of each channel, the number the band is read against."""
    return {name: max(abs(value) for _f, value in values) for name, values in rows.items()}


def solver_verdict(worst: dict) -> dict:
    """The D1 solver check: every channel within 2 dB of AKABAK on the 24 frequencies."""
    channels_pass = {name: abs(float(value)) <= D1_SOLVER_DB for name, value in worst.items()}
    return {"band_db": D1_SOLVER_DB, "channels": channels_pass,
            "passed": bool(channels_pass) and all(channels_pass.values())}


def control_verdict(design: str, worst: dict) -> dict:
    """A negative control passes when the check REJECTS it: some channel over the band."""
    over = {name: abs(float(value)) > D1_SOLVER_DB for name, value in worst.items()}
    return {"design": design, "over_band": over, "failed": any(over.values())}


PIPE_RADIUS = 0.13
PIPE_AREA = 0.0530929          # [m^2] the JBL throat
PIPE_LENGTH = 1.499            # [m]
PIPE_END_CORRECTION = 0.6      # x the equivalent radius, unflanged open end


class _Pipe:
    """The minimum a body mesh needs: a centreline and its sections."""

    fold_id = "pipe"

    def __init__(self, centreline, sections):
        self.centreline = centreline
        self.sections = sections


def pipe_candidate(area: float = PIPE_AREA, length: float = PIPE_LENGTH,
                   stations: int = 16, aspect: float = 1.0):
    """A uniform pipe of the JBL throat section: a closed-open tube."""
    from .domain.geometry import Centreline, Section

    z = np.linspace(0.0, float(length), int(stations))
    points = np.column_stack([np.zeros_like(z), np.zeros_like(z), z])
    sections = [Section.from_area(float(s), float(area), float(aspect)) for s in z]
    return _Pipe(Centreline(points), sections)


def pipe_mesh(k: int = 3, wall_mm: float = WALLS_MM[0], stations: int = 16):
    from .manufacturing import meshbuild

    return meshbuild.exterior_body_mesh(pipe_candidate(stations=stations),
                                        acoustic_wall_mm=float(wall_mm), k=int(k))


def pipe_resonances(c: float = 343.0, length: float = PIPE_LENGTH,
                    area: float = PIPE_AREA, count: int = 3,
                    end_correction: float = PIPE_END_CORRECTION) -> list:
    """Closed-open pipe resonances with the open-end correction: (2n-1)c/4(L+0.6r)."""
    r_eq = math.sqrt(float(area) / math.pi)
    effective = float(length) + float(end_correction) * r_eq
    return [(2 * n - 1) * float(c) / (4.0 * effective) for n in range(1, int(count) + 1)]


def pipe_impedance(frequency: float, *,
                   solve=None) -> complex:
    """|Z_throat| of the uniform pipe from the same exterior solve as the horn."""
    solve = solve or _pipe_solve
    return complex(solve(float(frequency)))


def _pipe_solve(frequency: float, mesh=None) -> complex:
    from .physics.solvers import bempp as adapter

    built = mesh if mesh is not None else pipe_mesh()
    return adapter.exterior_throat_impedance(built, frequency=float(frequency),
                                             c=C_AIR, rho=RHO_AIR)


def pipe_cavity_mesh(k: int = 5, stations: int = 32, radius: float = PIPE_RADIUS,
                    length: float = PIPE_LENGTH):
    """A closed pipe: rigid tube, piston cap at one end, rigid lid at the other.

    Tag 1 is the driven piston face, tag 2 everything rigid. The problem is an
    interior one (a closed cavity), so it has no end correction at all: its first
    |Z| peak is c / 2L by construction, which is what splits an error at the throat
    end from an error at the mouth.
    """
    from .mesh import SurfaceMesh

    n = 4 * int(k)
    z = np.linspace(0.0, float(length), int(stations))
    angle = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    ring = np.column_stack([radius * np.cos(angle), radius * np.sin(angle)])
    nodes = [(float(x), float(y), float(zz)) for zz in z for x, y in ring]
    centre_low = len(nodes)
    nodes.append((0.0, 0.0, 0.0))
    centre_high = len(nodes)
    nodes.append((0.0, 0.0, float(length)))
    tris = []
    for i in range(len(z) - 1):
        for a in range(n):
            b = (a + 1) % n
            i0, i1 = i * n + a, i * n + b
            j0, j1 = (i + 1) * n + a, (i + 1) * n + b
            tris.append((i0, j1, j0, 2))
            tris.append((i0, i1, j1, 2))
    for a in range(n):
        b = (a + 1) % n
        tris.append((centre_low, b, a, 1))                       # piston, outward -z
        tris.append((centre_high, (len(z) - 1) * n + a, (len(z) - 1) * n + b, 2))
    m = SurfaceMesh()
    m.nodes, m.tris = nodes, tris
    m.physical = {1: "throat", 2: "wall"}
    m.meta = {"kind": "closed-pipe", "length_m": float(length),
              "radius_m": float(radius), "rings": n, "stations": int(stations)}
    return m


def closed_pipe_impedance(frequency: float, *, mesh=None, probe_m: float = 0.01,
                          length: float = PIPE_LENGTH) -> complex:
    """Throat impedance of the closed cavity, probe just inside the piston face."""
    from .physics.solvers import bempp as adapter

    built = mesh if mesh is not None else pipe_cavity_mesh()
    probe = np.array([[0.0, 0.0, float(probe_m)]])
    return complex(adapter.interior_throat_impedance(built, frequency=float(frequency),
                                                     c=C_AIR, rho=RHO_AIR, probe=probe))


def closed_pipe_peak(start: float, stop: float, step: float, *, k: int = 5,
                     stations: int = 32) -> dict:
    """Sweep and fit the first |Z| peak of the closed pipe (c / 2L expected)."""
    built = pipe_cavity_mesh(k=k, stations=stations)
    result = pipe_peak(start, stop, step,
                       solve=lambda f: closed_pipe_impedance(f, mesh=built))
    result["expected"] = C_AIR / (2.0 * pipe_length_from_mesh(built))
    result["length"] = pipe_length_from_mesh(built)
    return result


def pipe_length_from_mesh(mesh) -> float:
    """Piston face to lip face, measured on the mesh nodes.

    The exterior body closes behind the throat plane with the plug's back, so its
    plain coordinate range runs longer than the bore by the plug's depth: the
    driven face at the throat plane is what the acoustics sees, and
    ``bore_length_m`` measures from that face.  The closed cavity has no plug and
    its range is the length.
    """
    if mesh.meta.get("kind") == "exterior-body":
        from .manufacturing import meshbuild

        return meshbuild.bore_length_m(mesh)
    z = np.asarray(mesh.nodes, dtype=float)[:, 2]
    return float(z.max() - z.min())


def pipe_peak(start: float, stop: float, step: float, *, k: int = 3,
              wall_mm: float = WALLS_MM[0], stations: int = 16,
              solve=None, mesh=None) -> dict:
    """Sweep the band, then fit a parabola to the three points around the maximum.

    A grid maximum is quantised to the step; the vertex of the parabola through the
    best point and its two neighbours is the resonance with sub-step precision.
    """
    built = mesh if mesh is not None else _pipe_built(k, wall_mm, stations)
    solve = solve or (lambda f: _pipe_solve(f, mesh=built))
    points = []
    frequency = float(start)
    while frequency <= float(stop) + 1e-9:
        points.append((frequency, abs(complex(solve(frequency)))))
        frequency += float(step)
    best = max(range(len(points)), key=lambda i: points[i][1])
    peak, value = points[best][0], points[best][1]
    if 0 < best < len(points) - 1:
        (x0, y0), (x1, y1), (x2, y2) = points[best - 1], points[best], points[best + 1]
        # vertex of the parabola through the three points: x1 + h (y0 - y2) / (2 D),
        # D = y0 - 2 y1 + y2, which is negative when the middle point is the highest
        curvature = y0 - 2.0 * y1 + y2
        if curvature < 0.0:
            peak = x1 + (x1 - x0) * (y0 - y2) / (2.0 * curvature)
    return {"peak": float(peak), "at_grid": float(points[best][0]),
            "magnitude": float(value), "points": points,
            "elements": int(len(built.tris)),
            "sides_per_ring": 4 * int(built.meta.get("sides_per_ring") or k),
            "stations": int(built.meta.get("stations") or stations)}


def _pipe_built(k: int, wall_mm: float, stations: int):
    return pipe_mesh(k=int(k), wall_mm=float(wall_mm), stations=int(stations))


def end_correction_prediction(lip_mm: float, radius: float = PIPE_RADIUS) -> float:
    """Dalmont, Nederveen and Joly (2001) finite-lip correction, delta / a.

    delta/a = 0.821 - 0.13 (w/a + 0.42) ** -0.54, with w the lip width. The exponent
    is reconstructed from the two published limits (thin and infinite flange), which
    is recorded in ADR-0018.
    """
    w = float(lip_mm) * 1e-3 / float(radius)
    return 0.821 - 0.13 * (w + 0.42) ** -0.54


def pipe_peak_within(frequency: float, *, tolerance: float = 0.03,
                     solve=None) -> dict:
    """Is the |Z| peak within ``tolerance`` of ``frequency``?

    Three solves: the analytic resonance and one either side of the band. A peak
    inside the band makes the middle value the largest of the three.
    """
    solve = solve or _pipe_solve
    low = abs(pipe_impedance(frequency * (1.0 - tolerance), solve=solve))
    centre = abs(pipe_impedance(frequency, solve=solve))
    high = abs(pipe_impedance(frequency * (1.0 + tolerance), solve=solve))
    return {"frequency": float(frequency), "low": low, "centre": centre, "high": high,
            "within": bool(centre > low and centre > high)}


PIPE_ORACLE_LEVELS = ({"k": 5, "stations": 32, "step": 0.5},
                      {"k": 8, "stations": 64, "step": 1.0})


def pipe_oracle(start: float = 52.0, stop: float = 58.0, levels=PIPE_ORACLE_LEVELS,
                tolerance: float = 0.03) -> dict:
    """The pipe oracle on the mesh levels the review measured (HORN-142).

    ``levels`` are dicts of ``k`` (segments per ring / 4, so 5 is the 20-segment
    ring), ``stations`` and the sweep ``step``.  The step is coarser on 32 x 64
    because one solve there assembles sixteen times the pairs of 20 x 32, and the
    job that runs it has a 120-minute timeout.  The reference is the finite-lip
    (Dalmont) prediction for the pipe's 80 mm acoustic wall, 53.96 Hz; the band is
    3 percent around it.
    """
    radius = math.sqrt(PIPE_AREA / math.pi)
    delta = end_correction_prediction(WALLS_MM[0]) * radius
    expected = C_AIR / (4.0 * (PIPE_LENGTH + delta))
    rows = []
    for level in levels:
        out = pipe_peak(start, stop, float(level.get("step", 0.5)),
                        k=int(level["k"]), stations=int(level["stations"]))
        peak = float(out["peak"])
        rows.append({"sides_per_ring": int(out["sides_per_ring"]),
                     "stations": int(out["stations"]),
                     "elements": int(out["elements"]),
                     "step_hz": float(level.get("step", 0.5)),
                     "peak_hz": round(peak, 2),
                     "at_grid_hz": round(float(out["at_grid"]), 2),
                     "magnitude": round(float(out["magnitude"])),
                     "error_pct": round(100.0 * (peak - expected) / expected, 2),
                     "within": bool(abs(peak - expected) <= tolerance * expected)})
    return {"expected_hz": round(expected, 2), "tolerance": float(tolerance),
            "levels": rows, "pass": all(row["within"] for row in rows)}


PISTON_RADIUS = 0.13            # [m], the JBL throat radius
PISTON_THICKNESS = 0.006        # [m], thin enough that the rim is not a duct
PISTON_SEGMENTS = 48


def piston_mesh(radius: float = PISTON_RADIUS, thickness: float = PISTON_THICKNESS,
                segments: int = PISTON_SEGMENTS):
    """A thin disk driven as one rigid plate: a piston in a rigid baffle.

    The two faces carry opposite normal velocities (the plate moves in one
    direction), so the mid-plane of the disk is a nodal surface for the normal
    velocity and acts as the rigid infinite baffle.  Driving them outward like a
    breathing lens instead would fill the 6 mm gap and measure the gap, not the
    piston; that is what the first run of this oracle did (HORN-142, 2026-12-03).

    Tag 1 is the driven face at z = t (outward +z), tag 3 the other face (outward
    -z, velocity -v), tag 2 the rim (a translation leaves it tangential, so 0).
    """
    from .mesh import SurfaceMesh

    n = int(segments)
    angle = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    ring = np.column_stack([radius * np.cos(angle), radius * np.sin(angle)])
    nodes = [(float(x), float(y), 0.0) for x, y in ring]
    nodes += [(float(x), float(y), float(thickness)) for x, y in ring]
    nodes += [(0.0, 0.0, 0.0), (0.0, 0.0, float(thickness))]
    low, high = 2 * n, 2 * n + 1
    tris = []
    for i in range(n):
        j = (i + 1) % n
        tris.append((low, i, j, 3))                      # face at z = 0, outward -z
        tris.append((high, n + j, n + i, 1))             # face at z = t, outward +z
        tris.append((i, n + i, n + j, 2))                # rim
        tris.append((i, n + j, j, 2))
    m = SurfaceMesh()
    m.nodes, m.tris = nodes, tris
    m.physical = {1: "throat", 2: "wall", 3: "back"}
    m.meta = {"kind": "piston-in-baffle", "radius_m": float(radius),
              "thickness_m": float(thickness), "segments": n}
    return m


def piston_impedance_analytic(frequency: float, *, radius: float = PISTON_RADIUS,
                              c: float = C_AIR, rho: float = RHO_AIR) -> complex:
    """Rayleigh: Z = rho c S (R1 + j X1), with R1 = 1 - 2 J1(x)/x, X1 = 2 H1(x)/x."""
    from scipy.special import j1, struve

    k = 2.0 * np.pi * float(frequency) / float(c)
    x = 2.0 * k * float(radius)
    area = np.pi * float(radius) ** 2
    resistance = 1.0 - 2.0 * j1(x) / x
    reactance = 2.0 * struve(1, x) / x
    return complex(float(rho) * float(c) * area * complex(resistance, reactance))


def piston_impedance(frequency: float, *, solve=None) -> complex:
    """The baffled piston impedance, one face of the translating plate."""
    from .physics.solvers import bempp as adapter

    if solve is not None:
        return complex(solve(float(frequency)))
    return complex(adapter.exterior_translating_impedance(
        piston_mesh(), frequency=float(frequency), c=C_AIR, rho=RHO_AIR,
        plus="throat", minus="back"))


def piston_check(frequencies=(84.0, 210.0, 420.0), *, solve=None) -> list:
    """|Z| and phase against the analytic piston, ka 0.2, 0.5 and 1.0."""
    rows = []
    for frequency in frequencies:
        got = piston_impedance(float(frequency), solve=solve)
        want = piston_impedance_analytic(float(frequency))
        diff_db = 20.0 * np.log10(abs(got) / abs(want))
        phase = float(np.degrees(np.angle(got)) - np.degrees(np.angle(want)))
        rows.append({"frequency": float(frequency), "z_bem": abs(got), "z_analytic": abs(want),
                     "db": float(diff_db), "phase_deg": phase,
                     "within": bool(abs(diff_db) <= 2.0 and abs(phase) <= 10.0)})
    return rows


SPHERE_RADIUS = 0.3              # [m], the pulsating-sphere oracle
SPHERE_SUBDIVISIONS = 3         # 1 280 triangles, the level the 2 percent is read on
MONOPOLE_RADIUS = 0.3           # [m], the sphere and its mirror in the plane
MONOPOLE_HEIGHT = 0.5           # [m], the sphere's centre above the ground plane
MONOPOLE_SUBDIVISIONS = 2


def _icosphere(subdivisions: int) -> tuple:
    """A unit icosphere: vertices and outward-CCW triangles."""
    t = (1.0 + math.sqrt(5.0)) / 2.0
    verts = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
             (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9),
             (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2),
             (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
             (8, 6, 7), (9, 8, 1)]
    for _ in range(int(subdivisions)):
        cache: dict = {}
        refined = []

        def mid(a, b):
            key = (min(a, b), max(a, b))
            if key not in cache:
                verts.append(tuple((verts[a][i] + verts[b][i]) / 2.0 for i in range(3)))
                cache[key] = len(verts) - 1
            return cache[key]

        for a, b, c in faces:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            refined += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        faces = refined
    unit = np.asarray(verts, dtype=float)
    return unit / np.linalg.norm(unit, axis=1)[:, None], np.asarray(faces, dtype=int)


def sphere_mesh(radius: float = SPHERE_RADIUS, subdivisions: int = SPHERE_SUBDIVISIONS,
                driven: bool = False):
    """The sphere oracle's surface: an icosphere, every face in one group.

    ``driven`` tags the group ``throat``, which is the source of the two-monopole
    image; the pulsating-sphere oracle drives every boundary face instead.
    """
    from .mesh import SurfaceMesh

    unit, faces = _icosphere(subdivisions)
    nodes = unit * float(radius)
    m = SurfaceMesh(nodes=[tuple(p) for p in nodes],
                    tris=[(int(a), int(b), int(c), 1) for a, b, c in faces],
                    physical={1: "throat" if driven else "wall"})
    m.meta = {"kind": "icosphere", "radius_m": float(radius),
              "subdivisions": int(subdivisions)}
    return m


def cap_mesh(radius: float = SPHERE_RADIUS, theta0_deg: float = 30.0,
             subdivisions: int = SPHERE_SUBDIVISIONS):
    """The sphere oracle's surface with the cap elements tagged ``throat``.

    The cap is the set of faces whose own centroid lies inside the cone of
    half-angle ``theta0`` about ``+z``; a face that straddles the rim belongs to
    the side its centroid is on.  Everything else is the rigid ``wall``.  The
    mesh is the same icosphere the pulsating-sphere oracle uses.
    """
    from .mesh import SurfaceMesh

    unit, faces = _icosphere(subdivisions)
    nodes = unit * float(radius)
    limit = math.cos(math.radians(float(theta0_deg)))
    tris = []
    for a, b, c in faces:
        centroid = unit[a] + unit[b] + unit[c]
        centroid = centroid / float(np.linalg.norm(centroid))
        tris.append((int(a), int(b), int(c), 1 if centroid[2] >= limit - 1e-12 else 2))
    m = SurfaceMesh(nodes=[tuple(p) for p in nodes], tris=tris,
                    physical={1: "throat", 2: "wall"})
    m.meta = {"kind": "spherical-cap", "radius_m": float(radius),
              "theta0_deg": float(theta0_deg), "subdivisions": int(subdivisions)}
    return m


CAP_RADIUS = SPHERE_RADIUS          # [m], the sphere the cap sits on
CAP_THETA0_DEG = 30.0               # the cap half-angle the case drives
CAP_KA = (0.2, 0.5, 1.0, 2.0)       # the four ka rows of the replacement oracle
CAP_DB, CAP_PHASE_DEG = 2.0, 10.0   # the band the baffled piston row had
CAP_TERMS = 200000                  # a runaway guard, not a truncation plan


def cap_frequency(ka: float, *, radius: float = CAP_RADIUS, c: float = C_AIR) -> float:
    """The frequency at which a sphere of ``radius`` sits on ``ka``."""
    return float(ka) * float(c) / (2.0 * math.pi * float(radius))


def cap_frequencies(kas=CAP_KA, *, radius: float = CAP_RADIUS,
                    c: float = C_AIR) -> list:
    """The case's frequency list: one frequency per ka row."""
    return [cap_frequency(ka, radius=radius, c=c) for ka in kas]


def pulsating_sphere_impedance(frequency: float, *, radius: float = SPHERE_RADIUS,
                               c: float = C_AIR, rho: float = RHO_AIR) -> complex:
    """The analytic surface pressure over radial velocity of a pulsating sphere.

    In HornFlow's ``exp(+j w t)`` convention it is
    ``rho c (x^2 + j x) / (1 + x^2)`` with ``x = k a``: the n = 0 term of the cap
    series, and the check that the series and the BEM drive agree on a cap that
    covers the whole sphere.
    """
    x = 2.0 * math.pi * float(frequency) * float(radius) / float(c)
    return complex(float(rho) * float(c) * (x * x + 1j * x) / (1.0 + x * x))


def _hankel_ratios(x: float):
    """Yield ``h_n(x) / h_n'(x)`` for n = 0, 1, 2, ... by an upward recurrence.

    ``scipy.special.spherical_yn`` overflows around order 150 at small ``x``, and
    the cap series needs orders in the thousands: the cap's Legendre coefficients
    decay only as ``n ** -3/2``.  The ratios themselves stay bounded, so they come
    from the recurrence ``u_n = h_n / h_{n-1}``, which is stable in the growing
    direction, instead of from the values.
    """
    from scipy.special import spherical_jn, spherical_yn

    def h(n):
        return spherical_jn(n, x) + 1j * spherical_yn(n, x)

    def dh(n):
        return spherical_jn(n, x, True) + 1j * spherical_yn(n, x, True)

    yield h(0) / dh(0)
    u = h(1) / h(0)
    yield 1.0 / (1.0 / u - 2.0 / x)
    n = 2
    while True:
        u = (2.0 * n - 1.0) / x - 1.0 / u
        yield 1.0 / (1.0 / u - (n + 1.0) / x)
        n += 1


def cap_series(frequency: float, *, radius: float = CAP_RADIUS,
               theta0_deg: float = CAP_THETA0_DEG, c: float = C_AIR,
               rho: float = RHO_AIR, tolerance: float = 1e-6,
               max_terms: int = CAP_TERMS, block: int = 128) -> dict:
    """The cap impedance's Legendre series, and how far it was carried.

    Morse and Ingard 7.2.  For a rigid sphere of radius ``a`` driven with radial
    velocity ``v0`` inside the cone ``theta < theta0`` and held still outside it,
    the pressure is ``sum_n A_n h_n(k r) P_n(cos theta)`` with
    ``A_n = i rho c B_n / h_n'(ka)`` and ``B_n = v0 (2n + 1) / 2 * I_n``, where
    ``I_n = int_{cos theta0}^{1} P_n(x) dx`` is the mode overlap with the cap.
    The area-weighted mean of the surface pressure over the cap is what the BEM
    oracle measures, so

        Z = i rho c / (1 - cos theta0) sum_n (2n + 1) / 2 I_n^2 h_n / h_n',

    returned in HornFlow's convention.  ``I_n = (P_{n-1}(c0) - P_{n+1}(c0)) / (2n + 1)``
    makes the cap's discontinuity at the rim cost only ``n ** -3/2`` per mode, so
    the sum converges as ``n ** -2`` and the terms oscillate: a single small term
    is not evidence of convergence.  The loop therefore watches a block of
    ``block`` terms and stops when the tail that block implies,
    ``|block sum| n / (2 block)``, is below ``tolerance`` of the sum; ``tail``
    reports that estimate.
    """
    x = 2.0 * math.pi * float(frequency) * float(radius) / float(c)
    if x <= 0.0:
        raise ValueError("the cap oracle needs a positive ka")
    c0 = math.cos(math.radians(float(theta0_deg)))
    if not -1.0 <= c0 < 1.0:
        raise ValueError("theta0 must be in (0, 180] degrees")
    ratios = _hankel_ratios(x)
    total = 0j
    window = 0j
    tail = 0.0
    terms = 0
    previous, current = 1.0, c0
    for n in range(int(max_terms)):
        if n == 0:
            integral = 1.0 - c0
        else:
            following = ((2.0 * n + 1.0) * c0 * current - n * previous) / (n + 1.0)
            integral = (previous - following) / (2.0 * n + 1.0)
            previous, current = current, following
        term = (2.0 * n + 1.0) / 2.0 * integral * integral * next(ratios)
        total += term
        window += term
        terms = n + 1
        if terms % int(block) == 0:
            if terms >= 2 * int(block) and abs(total) > 0.0:
                tail = abs(window) * (terms - 1.0) / (2.0 * int(block)) / abs(total)
                if tail <= float(tolerance):
                    break
            window = 0j
    else:
        raise ValueError(f"the cap series did not reach {tolerance:g} in "
                         f"{max_terms} terms")
    z = np.conjugate(1j * float(rho) * float(c) / (1.0 - c0) * total)
    return {"z": complex(z), "terms": terms, "tail": float(tail)}


def cap_impedance_series(frequency: float, *, radius: float = CAP_RADIUS,
                         theta0_deg: float = CAP_THETA0_DEG, c: float = C_AIR,
                         rho: float = RHO_AIR, tolerance: float = 1e-6,
                         max_terms: int = CAP_TERMS) -> complex:
    """The cap's radiation impedance from the Legendre series (Morse and Ingard)."""
    return cap_series(frequency, radius=radius, theta0_deg=theta0_deg, c=c, rho=rho,
                      tolerance=tolerance, max_terms=max_terms)["z"]


def cap_impedance(frequency: float, *, radius: float = CAP_RADIUS,
                  theta0_deg: float = CAP_THETA0_DEG, solve=None) -> complex:
    """The cap impedance from the BEM drive: the cap patch, the rest rigid."""
    from .physics.solvers import bempp as adapter

    if solve is not None:
        return complex(solve(float(frequency)))
    return complex(adapter.exterior_patch_impedance(
        cap_mesh(radius, theta0_deg), frequency=float(frequency), c=C_AIR, rho=RHO_AIR,
        patch="throat"))


def cap_check(kas=CAP_KA, *, radius: float = CAP_RADIUS,
              theta0_deg: float = CAP_THETA0_DEG, solve=None) -> list:
    """|Z| and phase against the series at each ka: the replacement gate's rows."""
    rows = []
    for ka in kas:
        frequency = cap_frequency(ka, radius=radius)
        got = cap_impedance(frequency, radius=radius, theta0_deg=theta0_deg, solve=solve)
        want = cap_impedance_series(frequency, radius=radius, theta0_deg=theta0_deg)
        diff_db = 20.0 * math.log10(abs(got) / abs(want))
        phase = float(np.degrees(np.angle(got)) - np.degrees(np.angle(want)))
        rows.append({"ka": float(ka), "frequency": frequency,
                     "z_bem": abs(got), "z_analytic": abs(want),
                     "db": float(diff_db), "phase_deg": phase,
                     "within": bool(abs(diff_db) <= CAP_DB
                                    and abs(phase) <= CAP_PHASE_DEG)})
    return rows


def _monopole(radius: float, frequency: float, points) -> np.ndarray:
    """The exact outside field of a uniformly driven sphere: a monopole of its strength."""
    k = 2.0 * math.pi * float(frequency) / C_AIR
    amp = (RHO_AIR * C_AIR * 1j * k * np.exp(1j * k * radius)
           / (1.0 + 1j * k * radius))
    r = np.linalg.norm(np.asarray(points, dtype=float), axis=1)
    return amp * np.exp(-1j * k * r) / (4.0 * math.pi * r)


def sphere_pressure(frequency: float, *, radius: float = SPHERE_RADIUS,
                    subdivisions: int = SPHERE_SUBDIVISIONS, solve=None) -> dict:
    """The pulsating sphere against its analytic field, at radius + 1 m and + 2 m.

    The adapter conjugates once, so real and imaginary parts agreeing here pin the
    time convention and the jump relation; ``percent`` is the worst of the two ranges.
    """
    from .physics.solvers import bempp as adapter

    r = np.array([radius + 1.0, radius + 2.0])
    points = np.array([[0.0, 0.0, value] for value in r])
    built = sphere_mesh(radius, subdivisions)
    got = (solve or (lambda mesh, f: adapter.exterior_pressure(
        mesh, frequency=f, c=C_AIR, rho=RHO_AIR, normal_velocity=1.0,
        points=points)))(built, float(frequency))
    k = 2.0 * math.pi * float(frequency) / C_AIR
    want = (RHO_AIR * C_AIR * (1j * k * radius) / (1.0 + 1j * k * radius)
            * (radius / r) * np.exp(-1j * k * (r - radius)))
    return {"measured": np.asarray(got, dtype=complex), "analytic": want,
            "percent": float(100.0 * np.max(np.abs(got - want) / np.abs(want))),
            "elements": len(built.tris)}


def monopole_image(frequency: float, *, radius: float = MONOPOLE_RADIUS,
                   height: float = MONOPOLE_HEIGHT,
                   subdivisions: int = MONOPOLE_SUBDIVISIONS, solve=None) -> dict:
    """The ground-image oracle: a driven sphere and its mirror against the two monopoles.

    The image plane, the per-patch drive and the reflection are all in the mesh, so a
    share of the drive or the wrong axis misses this by decibels, not percent.
    """
    from . import mesh as meshmod
    from .physics.solvers import bempp as adapter
    from .mesh import SurfaceMesh

    body = sphere_mesh(radius, subdivisions, driven=True)
    lifted = np.asarray(body.nodes, dtype=float) + np.array([float(height), 0.0, 0.0])
    body = SurfaceMesh(nodes=[tuple(q) for q in lifted], tris=list(body.tris),
                       physical=dict(body.physical))
    image = meshmod.ground_image_mesh(body, axis=0, at=0.0)
    points = np.array([[float(height) + 1.0, 0.0, 0.0]])
    got = (solve or (lambda mesh, f: adapter.exterior_response(
        mesh, frequency=f, c=C_AIR, rho=RHO_AIR, points=points,
        throat="throat")[1]))(image, float(frequency))
    want = sum(_monopole(radius, frequency, points - np.array([centre, 0.0, 0.0]))
               for centre in (height, -height))
    db = float(20.0 * np.log10(abs(complex(got[0])) / abs(complex(want[0]))))
    return {"measured": complex(got[0]), "analytic": complex(want[0]), "db": db,
            "elements": len(image.tris), "ground_plane_m": image.meta["ground_plane_m"]}


def _one_dimensional(freq) -> tuple:
    """(throat impedance, pressure per throat volume velocity) from Webster.

    Free-standing: `half_space` off, so the piston transfer uses 4 pi, the same
    mounting the AKABAK reference and the headless solve use.
    """
    from dataclasses import replace

    from . import theory

    params, _candidate = _straight_candidate()
    sim = replace(params.simulation, half_space=False)
    design = theory.solve_design(params.horn, params.target, c=sim.c, rho=sim.rho)
    freq = np.asarray(freq, dtype=float)
    z = theory.finite_throat_impedance(design, freq, sim.mouth_termination, sim.segments)
    w = 2.0 * np.pi * freq
    r = float(sim.observation_distance)
    k = theory.k_of(freq, sim.c)
    transfer = 1j * w * sim.rho * np.exp(-1j * k * r) / (4.0 * np.pi * r)
    ratio = theory.mouth_volume_velocity(design, freq, np.ones_like(freq),
                                        sim.mouth_termination, sim.segments)
    return np.asarray(z, dtype=complex), np.abs(transfer * ratio)


def peak_frequency(freq, values) -> float:
    """The frequency of the largest magnitude."""
    values = np.abs(np.asarray(values))
    return float(np.asarray(freq)[int(np.argmax(values))])


def triangulation(*, sides: int = 4, wall_mm: float = WALLS_MM[0], measure=None,
                  folder=None) -> dict:
    """Which of the three is the odd one out, on the 24 reference frequencies.

    (a) the 1-D Webster model free-standing, (b) the headless 3-D solve, (c) AKABAK.
    All three report the throat impedance and the pressure at Mic1 per unit throat
    volume velocity, so the driver model is out of the loop.
    """
    measure = measure or _measure_pair
    mic_f, mic_spl = reference(REFERENCE, "Mic1", folder)
    freq = np.asarray(mic_f, dtype=float)
    q_f, q_peak = magnitude(REFERENCE, "LE4", folder)
    z_f, z_akabak = magnitude(REFERENCE, "RadImp1", folder)
    z_1d, pq_1d = _one_dimensional(freq)
    z_ak = np.interp(freq, z_f, z_akabak)
    pq_ak = (P_REF_PA * 10.0 ** (np.interp(freq, mic_f, mic_spl) / 20.0)
             * np.sqrt(2.0) / np.interp(freq, q_f, q_peak))
    rows = []
    for i, f in enumerate(freq):
        one = measure(float(f))          # one solve gives both channels
        z_bem, p_bem = complex(one[2]), complex(one[3])
        rows.append({"frequency": float(f),
                     "z_1d": abs(z_1d[i]), "z_bem": abs(z_bem), "z_akabak": float(z_ak[i]),
                     "z_bem_minus_1d": float(20.0 * np.log10(abs(z_bem) / abs(z_1d[i]))),
                     "z_akabak_minus_1d": float(20.0 * np.log10(z_ak[i] / abs(z_1d[i]))),
                     "pq_1d": float(pq_1d[i]), "pq_bem": abs(p_bem),
                     "pq_akabak": float(pq_ak[i]),
                     "pq_bem_minus_1d": float(20.0 * np.log10(abs(p_bem) / pq_1d[i])),
                     "pq_akabak_minus_1d": float(20.0 * np.log10(pq_ak[i] / pq_1d[i]))})
    peaks = {"z_1d": peak_frequency(freq, z_1d),
             "z_bem": peak_frequency(freq, [row["z_bem"] for row in rows]),
             "z_akabak": peak_frequency(freq, z_ak),
             "pq_1d": peak_frequency(freq, pq_1d),
             "pq_bem": peak_frequency(freq, [row["pq_bem"] for row in rows]),
             "pq_akabak": peak_frequency(freq, pq_ak)}
    return {"rows": rows, "peaks": peaks, "frequency": np.asarray(freq, dtype=float)}


STAGE_A_FREQUENCIES = (60.0, 100.0, 150.0)
P_REF_PA = 20.0e-6


def stage_a(frequencies=STAGE_A_FREQUENCIES, *, measure=None, folder=None) -> dict:
    """Stage A: the solver alone, with no driver model in the loop.

    Two channels at the chosen frequencies: the throat radiation impedance against
    `RadImp1`, and the pressure at the Mic1 point per unit throat volume velocity
    against `Mic1` over `LE4`. Both are amplitude ratios, so neither the drive
    level nor the rear enclosure can enter.
    """
    measure = measure or _measure_pair
    mic_f, mic_spl = reference(REFERENCE, "Mic1", folder)
    q_f, q_peak = magnitude(REFERENCE, "LE4", folder)
    z_f, z_ref = magnitude(REFERENCE, "RadImp1", folder)
    rows = []
    for frequency in frequencies:
        measured = measure(float(frequency))
        z_bem, p_bem = complex(measured[2]), complex(measured[3])
        spl = float(np.interp(frequency, mic_f, mic_spl))
        q_at = float(np.interp(frequency, q_f, q_peak))
        # peak pressure from the rms-referenced SPL, over the peak volume velocity
        pq_ref = P_REF_PA * 10.0 ** (spl / 20.0) * np.sqrt(2.0) / q_at
        rows.append({"frequency": float(frequency),
                     "z_bem": abs(z_bem), "z_ref": float(np.interp(frequency, z_f, z_ref)),
                     "pq_bem": abs(p_bem), "pq_ref": float(pq_ref),
                     "z_db": float(20.0 * np.log10(abs(z_bem)
                                                   / float(np.interp(frequency, z_f, z_ref)))),
                     "pq_db": float(20.0 * np.log10(abs(p_bem) / float(pq_ref)))})
    worst = {name: max(abs(row[name]) for row in rows) for name in ("z_db", "pq_db")}
    return {"rows": rows, "worst": worst, "verdict": solver_verdict(worst)}


def solver_check(*, sides: int = 4, wall_mm: float = WALLS_MM[0], measure=None,
                 finish=None, folder=None) -> dict:
    """The D1 solver check: 3-D BEM against ``Rad1_23Sept26`` on its 24 frequencies.

    One solve per frequency gives both the throat impedance and the mic pressure,
    so the three channels (impedance, SPL, excursion) come from the same dataset.
    """
    measure = measure or _measure_pair
    finish = finish or _finish
    freq, _spl = reference(REFERENCE, "Mic1", folder)
    measured = [measure(float(f)) for f in freq]
    data = {"z": np.array([row[2] for row in measured], dtype=complex),
            "spl_db": None, "excursion": None}
    done = finish(data["z"], np.array([row[3] for row in measured], dtype=complex))
    data["spl_db"], data["excursion"] = done["spl_db"], done["excursion"]
    rows = channels(freq, data, REFERENCE, folder)
    worst = worst_of(rows)
    return {"frequency": np.asarray(freq, dtype=float), "data": data, "rows": rows,
            "worst": worst, "elements": [row[0] for row in measured],
            "seconds": [row[1] for row in measured],
            "verdict": solver_verdict(worst),
            "controls": {design: control_verdict(design, worst_of(
                channels(freq, data, design, folder))) for design in CONTROLS}}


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
