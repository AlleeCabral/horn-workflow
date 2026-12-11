"""The folded body mesh: closed, outward, and tagged for the solver.

Run:  python3 -m pytest tests/test_body_mesh.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, fold, mesh, theory                             # noqa: E402
from hornflow.architecture.front_loaded import build_master                # noqa: E402
from hornflow.manufacturing import meshbuild                               # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
LIMITS = {"f_passband_max": 200.0, "wall_mm": 18.0, "min_bend_radius_m": 0.0}


def _master():
    params = config.load(EXAMPLE)
    _, master = build_master(params, "folded_horn")
    return params, master


def _candidates():
    """Straight, J, U and a two-bend S path, each a real fold candidate.

    The JBL U folds are refused since HORN-209 (their inner wall closes at the
    widest station through the bend), and this test is about the mesh the builder
    makes, not the verdict: the widest-radius U still has to close and face out.
    """
    _, master = _master()
    straight = fold.StraightFold().generate(master, LIMITS)[0]
    j = next(c for c in fold.JFold().generate(master, LIMITS) if c.valid)
    u = max(fold.UFold().generate(master, LIMITS),
            key=lambda c: float(c.metadata["requested_R_m"]))
    spec = fold.PathSpec.serpentine(master.length, 0.4)
    two_bend = fold.evaluate_path(spec, master, LIMITS, family="s_fold")
    return {"straight": straight, "j_fold": j, "u_fold": u, "two_bend": two_bend}


@pytest.mark.parametrize("name", ["straight", "j_fold", "u_fold", "two_bend"])
def test_body_mesh_is_closed_and_outward(name):
    candidate = _candidates()[name]
    m = meshbuild.body_mesh(candidate, wall_mm=18.0, k=2, max_edge_m=0.28)
    report = mesh.mesh_report(m)
    assert report["closed"] is True, report
    assert report["consistent_orientation"] is True, report
    assert report["outward"] is True, report
    assert report["volume_m3"] > 0.0
    assert set(report["groups"]) == {"throat", "wall", "mouth"}


def test_body_volume_is_the_duct_volume():
    """The closed surface encloses the air, so its volume is the area-law integral."""
    params, master = _master()
    candidate = fold.StraightFold().generate(master, LIMITS)[0]
    m = meshbuild.body_mesh(candidate, wall_mm=18.0, k=6, max_edge_m=0.28)
    want = theory.solve_design(params.horn, params.target,
                               c=params.simulation.c, rho=params.simulation.rho).horn_volume_l() / 1000.0
    assert mesh.mesh_report(m)["volume_m3"] == pytest.approx(want, rel=0.03)


def test_mouth_is_the_interface_variant():
    """Without the mouth cap the body is deliberately open; with it, closed."""
    candidate = _candidates()["j_fold"]
    closed = meshbuild.body_mesh(candidate, k=2, with_mouth_interface=True)
    open_end = meshbuild.body_mesh(candidate, k=2, with_mouth_interface=False)
    assert mesh.mesh_report(closed)["closed"] is True
    assert mesh.mesh_report(open_end)["closed"] is False
    assert "mouth" not in open_end.physical.values()


def test_exterior_body_is_the_closed_thick_wall():
    """The air's boundary: inner face, outer face, the lip and the throat plug."""
    candidate = _candidates()["straight"]
    m = meshbuild.exterior_body_mesh(candidate, acoustic_wall_mm=80.0, k=2,
                                     max_edge_m=0.30, stride=4)
    assert set(m.physical.values()) == {"throat", "wall"}
    report = mesh.mesh_report(m)
    assert report["groups"]["throat"]["area_m2"] > 0.0
    assert report["groups"]["wall"]["area_m2"] > 0.0
    manifold = meshbuild.edge_manifold_report(m)
    assert manifold["boundary_edges"] == 0, manifold
    # the throat end is a solid plug: the driven face seals the bore and the
    # wall's back is a disk of its own, so no edge carries three faces
    assert manifold["nonmanifold_edges"] == 0, manifold
    assert report["boundary_edges"] == 0
    assert report["outward"] is True


def test_the_throat_plug_is_driven_over_the_bore_and_closed_behind_it():
    """The driven face is the bore's area at the throat; the plug closes behind."""
    candidate = _candidates()["straight"]
    m = meshbuild.exterior_body_mesh(candidate, acoustic_wall_mm=80.0, k=4)
    nodes = np.asarray(m.nodes, dtype=float)
    tag = m.tag_of("throat")
    area = 0.0
    for n0, n1, n2, t in m.tris:
        if t == tag:
            area += 0.5 * float(np.linalg.norm(
                np.cross(nodes[n1] - nodes[n0], nodes[n2] - nodes[n0])))
    assert area == pytest.approx(float(candidate.sections[0].area), rel=1e-9)
    centre, normal = meshbuild.throat_plane(m)
    assert centre[2] == pytest.approx(0.0, abs=1e-9)
    depth = m.meta["plug_depth_m"]
    assert depth > 0.0
    assert float(np.min(nodes @ normal)) == pytest.approx(-depth, abs=1e-9), \
        "the plug's back is not behind the driven face"


def test_the_body_is_a_sound_mesh_that_encloses_the_wall_solid():
    """The guard passes, and the signed volume is the wall plus the plug slab."""
    from hornflow.physics.solvers import bempp as adapter

    candidate = _candidates()["straight"]
    m = meshbuild.exterior_body_mesh(candidate, acoustic_wall_mm=80.0, k=4)
    report = adapter.require_sound_mesh(m)
    wall = meshbuild.wall_volume_m3(candidate, 80.0)
    # the plug closes the body behind the throat plane: its slab spans the whole
    # outer profile, so the enclosed solid is the wall plus one profile times
    # the plug's depth
    profile = meshbuild.ring_local(candidate.sections[0], m.meta["sides_per_ring"],
                                   m.meta["acoustic_wall_m"])
    xs = [p[0] for p in profile]
    ys = [p[1] for p in profile]
    area = 0.5 * abs(sum(xs[i] * ys[(i + 1) % len(xs)] - xs[(i + 1) % len(xs)] * ys[i]
                         for i in range(len(xs))))
    plug = area * m.meta["plug_depth_m"]
    assert report["signed_volume_m3"] == pytest.approx(wall + plug, rel=1e-6)
    assert report["boundary_edges"] == 0
    assert report["nonmanifold_edges"] == 0


def test_the_piston_face_stays_at_the_throat_and_the_bore_keeps_its_length():
    """The guard against shortening, read from the mesh rather than from the sections."""
    candidate = _candidates()["straight"]
    m = meshbuild.exterior_body_mesh(candidate, acoustic_wall_mm=80.0, k=2)
    centre, normal = meshbuild.throat_plane(m)
    assert centre[2] == pytest.approx(0.0, abs=1e-9)
    assert normal[2] == pytest.approx(1.0, abs=1e-9)
    assert meshbuild.bore_length_m(m) == pytest.approx(1.499, abs=1e-3)
    assert m.meta["bore_length_m"] == pytest.approx(1.499, abs=1e-3)


def test_body_reports_its_wall_thickness_and_sections():
    candidate = _candidates()["u_fold"]
    m = meshbuild.body_mesh(candidate, wall_mm=15.0, k=2)
    assert m.meta["wall_mm"] == pytest.approx(15.0)
    assert m.meta["stations"] == len(candidate.sections)
    assert m.meta["kind"] == "body"
