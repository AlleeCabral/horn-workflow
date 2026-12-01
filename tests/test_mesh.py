"""Mesh quality: a closed, outward, consistently oriented, resolvable BEM surface.

Run:  python3 -m pytest tests/test_mesh.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, mesh, theory                                 # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
MESH_FREQUENCY = 500.0


def _design():
    p = config.load(EXAMPLE)
    return theory.solve_design(p.horn, p.target, c=p.simulation.c, rho=p.simulation.rho), p


def _mesh(design, c, baffle: float = 0.0, symmetry: str | None = None):
    sug = mesh.suggest_mesh(design, MESH_FREQUENCY, c)
    return mesh.horn_mesh(design, sug["n_around"], sug["n_stations"],
                          baffle_margin=baffle, symmetry=symmetry,
                          max_edge_m=c / MESH_FREQUENCY / 6.0), sug


def test_straight_horn_volume_is_within_one_percent():
    """The closed surface encloses the horn's air, so its volume is the design's."""
    design, params = _design()
    m, _ = _mesh(design, params.simulation.c)
    report = mesh.mesh_report(m)
    want = design.horn_volume_l() / 1000.0
    assert report["closed"] is True
    assert report["outward"] is True
    assert report["volume_m3"] == pytest.approx(want, rel=0.01)


def test_no_reversed_faces():
    """No edge is traversed the same way twice, in a full, half or quarter mesh."""
    design, params = _design()
    for symmetry in (None, "x", "xy"):
        m, _ = _mesh(design, params.simulation.c, symmetry=symmetry)
        report = mesh.mesh_report(m)
        assert report["consistent_orientation"] is True, symmetry
        assert report["reversed_faces"] == 0, symmetry


def test_max_edge_is_at_most_lambda_over_six():
    """Every edge of the closed body resolves lambda/6 at the mesh frequency.

    The optional baffle plane of the legacy AKABAK model is not part of the
    headless body mesh; its flat ring is deliberately left out of this promise.
    """
    design, params = _design()
    m, sug = _mesh(design, params.simulation.c)
    report = mesh.mesh_report(m)
    limit = params.simulation.c / sug["mesh_frequency_hz"] / 6.0
    assert report["max_edge_m"] <= limit * 1.000001, (
        f"{report['max_edge_m'] * 1e3:.1f} mm > {limit * 1e3:.1f} mm; "
        f"worst group {report['max_edge_group']}")


def test_mesh_report_can_fail():
    """A report that cannot say no is decoration: pin both failure modes."""
    design, params = _design()
    m, _ = _mesh(design, params.simulation.c)
    assert mesh.mesh_report(m)["closed"] is True

    opened = mesh.SurfaceMesh(nodes=list(m.nodes), tris=list(m.tris),
                              physical=dict(m.physical))
    opened.tris = [t for t in opened.tris if t[3] != opened.tag_of("interface")]
    assert mesh.mesh_report(opened)["closed"] is False

    flipped = mesh.SurfaceMesh(nodes=list(m.nodes), tris=list(m.tris),
                               physical=dict(m.physical))
    n0, n1, n2, tag = flipped.tris[-1]
    flipped.tris[-1] = (n2, n1, n0, tag)
    report = mesh.mesh_report(flipped)
    assert report["reversed_faces"] > 0
    assert report["consistent_orientation"] is False


def test_report_names_the_groups():
    design, params = _design()
    m, _ = _mesh(design, params.simulation.c)
    report = mesh.mesh_report(m)
    assert set(report["groups"]) == set(m.physical.values())
    assert report["groups"]["source"]["triangles"] == m.count("source")
