"""Joints of the skeleton build: pressure, allowed gap, gasket (HORN-163).

Run:  python3 -m pytest tests/test_joints.py -q
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import config, response, theory                                  # noqa: E402
from hornflow.manufacturing import joints                                       # noqa: E402

BRIEF = ROOT / "params" / "horn_jbl_1200b.yaml"


@pytest.fixture(scope="module")
def run():
    params = config.load(BRIEF)
    return params, response.simulate(params)


def test_the_field_at_the_throat_is_the_throat_load(run):
    params, result = run
    f, p, u, _ = joints.field_at(params, 0.0, result)
    assert np.allclose(p / u, result.Zt, rtol=1e-12)


def test_the_field_at_the_mouth_meets_the_mouth_load(run):
    params, result = run
    design = result.design
    f, p, u, _ = joints.field_at(params, design.length, result)
    zm = theory.mouth_impedance(params.simulation.mouth_termination, design.rm, f,
                                design.c, design.rho)
    assert np.allclose(p / u, zm, rtol=1e-9)


def test_the_field_is_quoted_at_the_d2_level(run):
    params, result = run
    _, _, _, drive = joints.field_at(params, 0.0, result)
    assert drive.startswith(f"{params.simulation.gate_voltage:.1f} V rms")


def test_the_pressure_falls_from_the_throat_to_the_mouth(run):
    params, result = run
    xs = np.linspace(0.0, result.design.length, 5)
    ranked = joints.rank_joints(params, xs, result=result)
    assert [r.x_m for r in ranked] == pytest.approx(list(xs))
    assert ranked[0].peak_pa > 3.0 * ranked[-1].peak_pa
    assert 140.0 < ranked[0].level_db < 160.0


def test_a_joint_off_the_horn_is_refused(run):
    params, result = run
    with pytest.raises(ValueError):
        joints.field_at(params, result.design.length + 0.1, result)


def test_the_slit_leak_is_viscous_when_thin_and_an_orifice_when_wide():
    p, length, depth = 500.0, 1.0, 0.02
    thin = joints.leak_flow(p, 1e-5, length, depth)
    assert thin == pytest.approx(p * 1e-15 * length / (12 * joints.AIR_VISCOSITY * depth))
    wide = joints.leak_flow(p, 2e-3, length, depth)
    assert wide == pytest.approx(joints.ORIFICE_CD * 2e-3 * length * math.sqrt(2 * p / 1.205))


def test_the_allowed_gap_meets_the_leak_limit_exactly():
    z = np.array([2e5, 5e5 + 1e5j])
    gap = joints.allowed_gap_m(z, 0.8, 0.02)
    ratio = gap ** 3 * 0.8 * abs(z[1]) / (12 * joints.AIR_VISCOSITY * 0.02)
    assert ratio == pytest.approx(joints.LEAK_LIMIT)


def test_the_allowed_gap_does_not_depend_on_the_drive(run):
    params, result = run
    a = joints.joint_report(params, 0.3, perimeter_m=1.0, result=result)
    louder = config.load(BRIEF, {"simulation": {"amp_max_vrms": 12.0}})
    b = joints.joint_report(louder, 0.3, perimeter_m=1.0, result=result)
    assert b.peak_pa == pytest.approx(a.peak_pa / 2.0, rel=0.02)
    assert b.allowed_gap_mm == pytest.approx(a.allowed_gap_mm)


@pytest.mark.parametrize("flatness, cord", [(0.3, 3.0), (0.5, 4.0), (1.0, 8.0)])
def test_the_gasket_cord_covers_the_flatness(flatness, cord):
    g = joints.pick_gasket(flatness)
    assert g.cord_mm == cord
    assert g.travel_mm >= flatness
    assert g.groove_depth_mm < g.cord_mm < g.groove_width_mm


def test_no_cord_for_a_warped_part():
    with pytest.raises(ValueError, match="flatten"):
        joints.pick_gasket(3.0)


def test_the_latch_load_is_the_peak_pressure_on_one_tile(run):
    params, result = run
    r = joints.joint_report(params, 0.0, perimeter_m=1.0, tile_area_m2=0.2,
                            latches_per_tile=10, result=result)
    assert r.latch_load_n == pytest.approx(r.peak_pa * 0.2 / 10, abs=0.1)


# --------------------------------------------------------------------------- #
#  the corner rail, its latch and the test corner (HORN-228)
# --------------------------------------------------------------------------- #
def test_a_corner_rail_carries_its_latches_and_its_gasket():
    """The rail along one corner: a printable bar, a latch, and the cord it seals."""
    rail = joints.corner_rail(0.15, 120.0)

    assert rail.length_mm == pytest.approx(150.0)
    assert rail.section_mm == joints.RAIL_SECTION_MM
    assert rail.wall_mm == joints.RAIL_WALL_MM
    assert rail.latches == 1
    assert rail.latch_load_n == pytest.approx(120.0)
    assert rail.segments == 1
    assert rail.gasket.cord_mm == 4.0        # 0.5 mm of flatness, as the joint test
    assert rail.fits is True, rail.section_mm


def test_a_long_rail_is_printed_in_bars_and_latched_more_than_once():
    """A rail longer than the bed is one bar per bed length, one latch per 200 mm."""
    rail = joints.corner_rail(1.2, 600.0)

    assert rail.segments == 6               # 200 mm bars on the common bed
    assert rail.latches == 6
    assert rail.latch_load_n == pytest.approx(100.0)
    assert rail.fits is True


def test_every_test_corner_part_has_a_watertight_mesh(run):
    """One mesh per piece the card tells the builder to print (HORN-235)."""
    from hornflow.manufacturing import meshbuild

    params, _result = run
    corner = joints.test_corner_block(params)
    meshes = joints.test_corner_meshes(params)

    expected = []
    for row in corner["parts"]:
        for index in range(1, int(row["count"]) + 1):
            expected.append(row["name"] if row["count"] == 1
                            else f"{row['name']} {index}")
    assert sorted(meshes) == sorted(expected)

    for name, mesh in meshes.items():
        report = meshbuild.edge_manifold_report(mesh)
        assert report["watertight"], (name, report)
        low, high = mesh.bounds()
        size = [float(value) for value in (high - low)]
        assert min(size) > 0.0, (name, size)


def test_the_rail_mesh_is_the_rail_the_card_names(run):
    """The rail is the test corner's leg long, and 30 x 30 mm in section."""
    params, _result = run

    mesh = joints.test_corner_meshes(params)["rail"]
    low, high = mesh.bounds()
    size = [float(value) for value in (high - low)]

    assert max(size) == pytest.approx(joints.TEST_CORNER_MM, abs=1e-6)
    assert sorted(size)[:2] == pytest.approx(list(joints.RAIL_SECTION_MM), abs=1e-6)


def test_a_fresh_run_writes_one_stl_for_every_test_corner_part(tmp_path, run):
    from hornflow.architecture.front_loaded import build_master
    from hornflow.manufacturing.portable import report

    params, _result = run
    _design, master = build_master(params, "folded_horn")
    out = tmp_path / "deliverables"

    written = report.write_run_folder(out, params, master)

    folder = out / "portable" / "test_corner"
    files = sorted(path.name for path in folder.glob("*.stl"))
    assert len(files) == 4, files
    assert sorted(written["test_corner"]) == ["portable/test_corner/" + name for name in files]
    for name in files:
        assert (folder / name).read_text(encoding="ascii").startswith("solid ")


def test_the_build_view_lists_the_test_corner_files_the_run_wrote(tmp_path, run):
    from hornflow.app import view as V
    from hornflow.architecture.front_loaded import build_master
    from hornflow.manufacturing.portable import report

    params, _result = run
    _design, master = build_master(params, "folded_horn")
    out = tmp_path / "deliverables"
    report.write_run_folder(out, params, master)
    written = sorted(path.name for path in (out / "portable" / "test_corner").glob("*.stl"))

    block = report.portable_block(params, master)
    listed = block["build"]["downloads"]["test_corner"]
    view = V.build_view({"portable": block, "validation": {}})

    assert listed["count"] == len(written) == len(listed["files"])
    assert sorted(row["name"] for row in listed["files"]) == written
    assert view["downloads"]["test_corner"] == listed


def test_the_test_corner_is_printed_and_measured_before_the_horn():
    """Two walls, one rail and one latch: the joint is measured on the bench first.

    The corner costs an hour of printing and tells the builder the gap the cord
    must close, the squeeze it gets and the load the latch carries, before any of
    the horn's own parts are made (HORN-228).
    """
    corner = joints.test_corner(load_n=120.0, flatness_mm=0.5)

    assert corner.leg_mm == joints.TEST_CORNER_MM == 150.0
    assert corner.rail.length_mm == pytest.approx(corner.leg_mm)
    assert corner.rail.latches == 1
    assert corner.rail.latch_load_n == pytest.approx(120.0)
    assert corner.gap_mm == pytest.approx(0.5)
    cord = corner.rail.gasket.cord_mm
    assert cord * joints.SQUEEZE_MIN <= corner.squeeze_mm <= cord * joints.SQUEEZE_MAX
    assert corner.spare_mm == pytest.approx(corner.rail.gasket.travel_mm - corner.gap_mm,
                                            abs=0.01)
    assert {part["name"] for part in corner.parts} == {"wall", "rail", "latch"}
    for part in corner.parts:
        assert part["fits"] is True, part
        assert min(part["size_mm"]) > 0.0, part
    assert corner.notes
