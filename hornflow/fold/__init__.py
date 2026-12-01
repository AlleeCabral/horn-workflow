"""hornflow.fold - fold topology generation and evaluation (layers 7 + 8)."""

from ..domain.geometry import Centreline
from . import paths
from .base import Bend, FoldCandidate, FoldEvaluator, FoldGenerator, sections_along
from .bends import analyze_bends, required_radius
from .evaluate import AREA_LAW_TOLERANCE, build_fold_candidate, fold_id
from .generators import JFold, StraightFold, UFold, generators
from .live import (check_path, choose_fold, evaluate_path,
                   report_from_candidate)
from .packaging import package_report
from .path_spec import Arc, Leg, PathSpec, bounds_ok
from .realised import realised_area

__all__ = [
    "Centreline", "paths",
    "Bend", "FoldCandidate", "FoldEvaluator", "FoldGenerator", "sections_along",
    "analyze_bends", "required_radius", "build_fold_candidate", "fold_id",
    "AREA_LAW_TOLERANCE", "realised_area",
    "check_path", "choose_fold", "evaluate_path", "report_from_candidate",
    "Arc", "Leg", "PathSpec", "bounds_ok",
    "StraightFold", "JFold", "UFold", "generators", "package_report",
]
