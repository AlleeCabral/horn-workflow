"""The realised area is measured from the body mesh, not from the target sections.

Run:  python3 -m pytest tests/test_realised.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, fold, mesh                                  # noqa: E402
from hornflow.architecture.front_loaded import build_master             # noqa: E402
from hornflow.fold import realised as realised_mod                      # noqa: E402
from hornflow.fold.packaging import duct_corners                        # noqa: E402
from hornflow.manufacturing import meshbuild                            # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
LIMITS = {"f_passband_max": 200.0, "wall_mm": 18.0, "min_bend_radius_m": 0.0}


def _master():
    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    return params, master


def _u_folds():
    _, master = _master()
    return master, fold.UFold().generate(master, LIMITS)


def _body(candidate, k: int = 2):
    return meshbuild.body_mesh(
        SimpleNamespace(centreline=candidate.centreline, sections=candidate.sections), k=k)


def test_slice_matches_the_area_law_on_a_real_fold():
    """The ring the mesh writes is the section, so the slice equals the law."""
    master, candidates = _u_folds()
    chosen = next(c for c in candidates if c.fold_id.startswith("u_fold-r0.33"))
    sliced = realised_mod.slice_area(_body(chosen), chosen.centreline, chosen.s)
    law = master.area_law.evaluate(chosen.s)
    assert np.all(np.isfinite(sliced))
    assert float(np.max(np.abs(sliced - law) / law)) < 1e-6


def test_slice_reads_the_mesh_not_the_sections():
    """Narrow one ring in the mesh: the slice must report the mesh's area."""
    master, candidates = _u_folds()
    candidate = next(c for c in candidates if c.fold_id.startswith("u_fold-r0.48"))
    body = _body(candidate)
    station = len(candidate.s) // 2
    nodes = np.asarray(body.nodes, dtype=float)
    centre = np.asarray(candidate.centreline.points[station], dtype=float)
    normal = np.asarray(candidate.centreline.tangents[station], dtype=float)
    on = np.abs((nodes - centre) @ normal) <= 1e-6
    ring_area = mesh.mesh_report(body)["groups"]["wall"]["area_m2"]
    assert ring_area > 0
    nodes[on] = centre + 0.8 * (nodes[on] - centre)
    body.nodes = [tuple(p) for p in nodes]
    law = float(master.area_law.evaluate(candidate.s[station]))
    sliced = realised_mod.slice_area(body, candidate.centreline, candidate.s)
    assert sliced[station] == pytest.approx(0.64 * law, rel=0.02)
    # the corner restatement still reads the sections, so it cannot see this
    corners = realised_mod.realised_area(
        candidate.centreline, duct_corners(candidate.centreline, candidate.sections))
    assert corners[station] == pytest.approx(law, rel=1e-6)
    assert abs(corners[station] - sliced[station]) / law > 0.2


def test_jbl_chosen_fold_passes_the_area_law():
    """The fold the JBL run picks (HORN-209: the J fold) keeps the area law."""
    _, master = _master()
    candidates = [c for gen in fold.generators() for c in gen.generate(master, LIMITS)]
    choice = fold.choose_fold([c for c in candidates if c.valid], LIMITS)
    chosen = choice["chosen"]
    assert chosen is not None and chosen.family == "j_fold", choice["fold_id"]
    assert chosen.valid is True
    assert chosen.area_report.rms < 0.01
    assert chosen.metadata["area_law_failure"] is None


def test_bend_whose_inner_wall_overlaps_is_caught():
    """A negative inner radius is a bent wall through itself: the mesh sees it.

    The station section still has the law's area - the overlap is between rings -
    so the evidence is the enclosed volume falling short of the area integral.
    """
    master, candidates = _u_folds()
    squeezed = next(c for c in candidates if c.fold_id.startswith("u_fold-r0.05"))
    assert min(b.inner_radius_m for b in squeezed.bends) < 0.0
    assert squeezed.valid is False
    body = _body(squeezed, k=4)
    integrated = float(np.trapezoid([s.area for s in squeezed.sections], squeezed.s))
    measured = mesh.mesh_report(body)["volume_m3"]
    assert abs(measured - integrated) / integrated > 0.05
