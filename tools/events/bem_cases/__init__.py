"""The BEM cases, one module per oracle, collected into one registry (HORN-194).

``bem_job`` reads this registry and nothing else: a case's frequencies, its point and
its judge come from the module that owns it, and a case that is not here yet is still
answered by the job's own tables while it moves across.  ``Case.oracle`` names the
``hornflow.bem_oracles`` module the physics lives in, so the walk from a workflow case
to its physics is two file names long.
"""

from __future__ import annotations

from . import (cap, ground, model_check, monopole, mouth_ground, pipe, piston,
               signal, sphere, stage, walls)
# The cases' constants stay importable from here too: ``bem_job`` re-exports them, and
# its tests read a case's frequency list and band from there (HORN-194).
from .signal import GROUP_DELAY_MS, IDENTICAL_DB, IDENTICAL_MS, LEVEL_DB, SIGNAL_CASE
from .monopole import MONOPOLE_DB, MONOPOLE_FREQUENCIES
from .cap import CAP_DB, CAP_FREQUENCIES, CAP_PHASE_DEG
from .piston import PISTON_DB, PISTON_FREQUENCIES, PISTON_PHASE_DEG
from .mouth_ground import MOUTH_BAND_HZ, MOUTH_CASE, MOUTH_POINTS, MOUTH_SIZES
from .pipe import (CLOSED_PIPE_K, CLOSED_PIPE_STATIONS, PIPE_EXPECTED_HZ,
                   PIPE_LEVELS, PIPE_TOLERANCE)
from .model_check import CASE_FORMULATION, DIAGNOSTIC_FREQUENCIES, DIAGNOSTIC_SIDES, MODEL_CHECK_DB
from .walls import WALL_SPL_DB, WALL_THICK_MM
from .sphere import SPHERE_FREQUENCIES, SPHERE_PERCENT
from .common import (BAND_HZ, DIAGNOSTIC_CASES, JBL_EXAMPLE, RECORD_CASES,
                     REFERENCE_POINTS, ROOT, STAGE_CASE, Case, Refused, _adapter,
                     _band, _fit_peak, _jbl_body, _jbl_params, _linear_method,
                     _measured_sha, _pair)

MODULES = (sphere, monopole, piston, cap, walls, model_check, pipe, ground,
           mouth_ground, signal, stage)


def registry() -> dict:
    """Every case a module here owns, by name."""
    out: dict = {}
    for module in MODULES:
        out.update(module.CASES)
    return out


REGISTRY = registry()

__all__ = ["BAND_HZ", "MOUTH_BAND_HZ", "MOUTH_CASE", "MOUTH_POINTS", "MOUTH_SIZES", "CLOSED_PIPE_K", "CLOSED_PIPE_STATIONS", "PIPE_EXPECTED_HZ", "PIPE_LEVELS", "PIPE_TOLERANCE", "CASE_FORMULATION", "DIAGNOSTIC_FREQUENCIES", "DIAGNOSTIC_SIDES", "MODEL_CHECK_DB", "CAP_DB", "CAP_FREQUENCIES", "CAP_PHASE_DEG", "DIAGNOSTIC_CASES", "JBL_EXAMPLE", "MODULES", "MONOPOLE_DB",
           "MONOPOLE_FREQUENCIES", "PISTON_DB", "PISTON_FREQUENCIES", "PISTON_PHASE_DEG",
           "RECORD_CASES", "REFERENCE_POINTS", "REGISTRY",
           "ROOT", "SIGNAL_CASE", "GROUP_DELAY_MS", "IDENTICAL_DB", "IDENTICAL_MS",
           "LEVEL_DB", "SPHERE_FREQUENCIES", "SPHERE_PERCENT", "STAGE_CASE", "WALL_SPL_DB", "WALL_THICK_MM", "Case",
           "Refused", "_adapter", "_band", "_fit_peak", "_jbl_body", "_jbl_params",
           "_linear_method", "_measured_sha", "_pair", "registry"]
