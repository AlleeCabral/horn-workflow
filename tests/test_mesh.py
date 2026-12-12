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


def test_the_ground_image_of_the_chosen_fold_carries_no_coincident_faces():
    """The run's chosen J fold rests on a flat face, and the mirror used to double it.

    The double layer's kernel is 1/|r|, so a triangle whose mirror image lies on the
    same three points is 1/0 in the assembly: the LU then refused the matrix with
    "array must not contain infs or NaNs" at every frequency of the 3-D mouth check.
    The face in the ground is not part of the air's boundary, so it is dropped from
    both copies and the two share the nodes that are left on the plane.
    """
    sys.path.insert(0, str(ROOT / "tools" / "events"))
    from bem_cases.common import _jbl_body

    _params, body, _mic = _jbl_body()
    ground = mesh.ground_image_mesh(body)
    nodes = np.asarray(ground.nodes, dtype=float)

    assert np.isfinite(nodes).all()
    report = mesh.mesh_report(ground)
    assert report["closed"] is True, report
    assert report["outward"] is True, report
    assert ground.meta["ground_contact_faces"] > 0
    seen = set()
    for n0, n1, n2, _tag in ground.tris:
        key = tuple(sorted(tuple(float(v) for v in np.round(nodes[i], 9))
                           for i in (n0, n1, n2)))
        assert key not in seen, f"two triangles sit on the same points: {key}"
        seen.add(key)

    """D7a: the reflecting ground is an image mesh, not a half-space Green's function.

    The mirror must stay a closed outward surface (a reflection reverses the
    winding, so it has to be reversed back) and it must touch the body at the
    plane, otherwise the two are not one image pair.
    """
    design, params = _design()
    body, _ = _mesh(design, params.simulation.c)
    image = mesh.ground_image_mesh(body)
    assert len(image.tris) == 2 * len(body.tris)
    report = mesh.mesh_report(image)
    assert report["closed"] is True and report["outward"] is True
    assert report["consistent_orientation"] is True
    low, high = body.bounds()
    # x is up: the ground is the horizontal plane through the body's foot, not
    # the throat plane z = 0, where both ends of a fold lie
    plane = float(low[0])
    assert image.meta["ground_plane_m"] == pytest.approx(plane)
    assert image.meta["ground_plane"] == f"x = {plane:.3f} m"
    assert image.meta["ground_images"] == 2
    nodes = np.asarray(image.nodes, dtype=float)
    # the pair is symmetric about the plane, and the body's lowest node maps onto
    # itself, so the two touch instead of floating apart
    assert nodes[:, 0].min() == pytest.approx(2.0 * plane - float(high[0]))
    assert nodes[:, 0].max() == pytest.approx(float(high[0]))
    assert any(abs(q[0] - plane) < 1e-12 for q in image.nodes)
    # the driven group is still driven, with twice the area
    assert image.count("source") == 2 * body.count("source")
    groups = report["groups"]
    assert groups["source"]["area_m2"] == pytest.approx(
        2.0 * mesh.mesh_report(body)["groups"]["source"]["area_m2"], rel=1e-9)
    assert high[1] > plane

