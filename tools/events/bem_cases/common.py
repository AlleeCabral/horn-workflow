"""What every BEM case shares: the descriptor, the refusal and the small helpers.

Split out of ``tools/events/bem_job.py`` (HORN-194).  One module per oracle sits
beside this one, and ``bem_cases`` collects them into the registry the job reads.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[3]
JBL_EXAMPLE = "params/horn_jbl_1200b.yaml"
BAND_HZ = (60.0, 200.0)
REFERENCE_POINTS = 24
STAGE_CASE = "jbl-stage"
# Diagnostics, never gates: `mc-level2` asks whether the 96.1 Hz failure is the mesh
# level or the single-layer formulation's interior eigenvalue (HORN-152), and
# `mouth-ground` asks what a smaller mouth costs on the ground (HORN-180).
DIAGNOSTIC_CASES = ("mc-level2", "mouth-ground")
# The cases whose numbers go into a record (ADR-0018's oracle table and its model-check
# table).  A record row must name a commit ``main`` contains; a diagnostic enters none.
RECORD_CASES = ("sphere", "pipe-20x32", "pipe-32x64", "pipe-closed", "monopole",
                "piston", "piston-cap", "model-check")


class Refused(Exception):
    """A collect cannot fit or judge, and says why instead of writing a number."""


@dataclass(frozen=True)
class Case:
    """One case: what it asks of the solver, how it is judged, and where it lives.

    ``oracle`` names the ``hornflow.bem_oracles`` module its numbers come from, so a
    reader goes from a case in the workflow to the physics behind it in one step.
    ``formulation`` states the solve the case needs when it is not the adapter's
    default, so a record cannot inherit a stale one from an earlier solve.  A module
    that moves the frequencies in first leaves ``frequencies`` empty and the job's own
    list answers until it does (HORN-194).
    """

    name: str
    oracle: str
    frequencies: Callable[[], list] | None = None
    point: Callable[..., dict] | None = None
    judge: Callable[..., tuple] | None = None
    diagnostic: bool = False
    formulation: str = ""
    notes: str = ""


def _band() -> list[float]:
    """The 24 reference frequencies: 60 to 200 Hz, logarithmic, as the D1 work states them.

    Pure arithmetic on purpose: the plan job prints this list before any dependency is
    installed, and a matrix that needs numpy to be named would fail where it must not.
    """
    ratio = (BAND_HZ[1] / BAND_HZ[0]) ** (1.0 / (REFERENCE_POINTS - 1))
    return [round(BAND_HZ[0] * ratio ** index, 3) for index in range(REFERENCE_POINTS)]


def _adapter():
    from hornflow.physics.solvers import bempp

    return bempp


def _linear_method(adapter) -> dict:
    """What the adapter's last solve chose: the DP0 unknowns and dense LU or GMRES."""
    last = getattr(adapter, "last_solve", None)
    record = dict(last() if last is not None else {})
    return {"unknowns": record.get("unknowns"), "method": record.get("method")}


def _jbl_params():
    """The shipped example's parameters, as every 3.8 number reads them."""
    from hornflow import config

    return config.load(ROOT / JBL_EXAMPLE)


def _jbl_body(mouth_area: float | None = None):
    """The shipped example's chosen fold, built the way the 3-D stage builds it.

    A ground case on any other body would not be comparable with the stage's numbers:
    the pose puts the mouth horizontal and the horn on its lowest point, and the same
    acoustic wall, mesh order and stride give the same surface.  ``mouth_area`` builds
    the same brief with one mouth-size change: same length, same throat, and the flare
    derived from the three (the 1-D mouth table's own recipe), so the 1.60 and 0.90 m2
    bodies differ only in the mouth.
    """
    import numpy as np
    from dataclasses import replace

    from hornflow.architecture.front_loaded import build_master
    from hornflow.domain import orientation
    from hornflow.fold import generators as fold_generators
    from hornflow.fold import live as fold_live
    from hornflow.manufacturing.meshbuild import exterior_body_mesh

    params = _jbl_params()
    if mouth_area is not None:
        params = replace(
            params,
            horn=replace(params.horn, mouth_area=float(mouth_area), mouth_radius=None),
            target=replace(params.target, fc=None))
    _params, master = build_master(params, "folded_horn")
    limits = {"f_passband_max": params.target.f_high, "c": params.simulation.c,
              "wall_mm": 18.0, "min_bend_radius_m": 0.0,
              "max_fold_count": 99, "area_rms_tol": 0.15}
    candidates = [cand for gen in fold_generators() for cand in gen.generate(master, limits)]
    valid = [cand for cand in candidates if cand.valid]
    chosen = fold_live.choose_fold(valid, limits)["chosen"]
    posed = orientation.playing_candidate(chosen, orientation.up_axis_for(params))
    body = exterior_body_mesh(posed, acoustic_wall_mm=80.0, k=4, stride=2)
    mouth = np.asarray(posed.centreline.points[-1], dtype=float)
    out = np.asarray(posed.centreline.tangents[-1], dtype=float)
    mic = (mouth + out * float(params.simulation.observation_distance))[None, :]
    return params, body, mic


def _pair(real, imag):
    """A complex value as two JSON numbers, or None when the point has none."""
    if real is None or imag is None:
        return None, None
    return float(real), float(imag)


def _fit_peak(frequencies, magnitudes) -> dict:
    """The parabola vertex through the best point and its two neighbours."""
    best = max(range(len(magnitudes)), key=lambda index: magnitudes[index])
    if best in (0, len(magnitudes) - 1):
        raise Refused(f"the |Z| maximum sits at {frequencies[best]:g} Hz, the sweep edge; "
                      "peak at the sweep edge, widen the window")
    x0, y0 = frequencies[best - 1], magnitudes[best - 1]
    x1, y1 = frequencies[best], magnitudes[best]
    x2, y2 = frequencies[best + 1], magnitudes[best + 1]
    curvature = y0 - 2.0 * y1 + y2
    peak = x1 if curvature >= 0.0 else x1 + (x1 - x0) * (y0 - y2) / (2.0 * curvature)
    return {"peak_hz": float(peak), "at_grid_hz": float(x1), "magnitude": float(y1)}


def _measured_sha() -> str:
    """The commit this job checked out: the code its numbers belong to.

    ``GITHUB_SHA`` is the ref the workflow was dispatched from, which is ``main``
    even when the job then checks out a branch; only the checkout knows what it
    measured.  A number without this is a number nobody can place.
    """
    done = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                          capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""
