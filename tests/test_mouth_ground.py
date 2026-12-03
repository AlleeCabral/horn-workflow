"""The 3-D mouth check is a diagnostic, and every number says so (HORN-180).

The case asks the 3-D solver what a smaller mouth costs on the ground.  It is not a
gate: it runs when the oracle record is validated or when the run is labelled
`--diagnostic`, and every number it writes carries "3-D BEM, not validated,
diagnostic" so it cannot be read as a validated result.

Run:  python3 -m pytest tests/test_mouth_ground.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "events"))

import bem_job                                                            # noqa: E402
from hornflow.manufacturing.portable import mouth_ground                   # noqa: E402
from hornflow.physics import oracles                                       # noqa: E402


def test_mouth_ground_without_validation_needs_diagnostic(capsys):
    """Unvalidated and unlabelled refuses; the flag or a validated record runs it."""
    assert not bem_job.mouth_ground_allowed(False, state=oracles.UNVALIDATED_STATE)
    assert bem_job.mouth_ground_allowed(True, state=oracles.UNVALIDATED_STATE)
    assert bem_job.mouth_ground_allowed(False, state=oracles.VALIDATED_STATE)

    calls = []

    def gh(args):
        calls.append(args)
        return 0, "", ""

    code = bem_job.remote("mouth-ground", state=oracles.UNVALIDATED_STATE, gh=gh)
    assert code == 2 and not calls, calls
    assert "diagnostic" in capsys.readouterr().err


def _walk(node, seen):
    if isinstance(node, dict):
        if "value" in node:
            seen.append(node)
        for value in node.values():
            _walk(value, seen)
    elif isinstance(node, (list, tuple)):
        for value in node:
            _walk(value, seen)


def test_diagnostic_label_on_every_mouth_number(tmp_path):
    """No mouth number can be read without the diagnostic label, the block included."""
    table = mouth_ground.table({1.60: (101.25, 6.5), 0.90: (99.75, 7.25)})
    assert table["label"] == mouth_ground.LABEL
    assert table["delta_090_minus_160_db"]["value"] == -1.5
    assert table["delta_ripple_090_minus_160_db"]["value"] == 0.75

    seen = []
    _walk(table, seen)
    # two sizes x two numbers, one delta for the smaller size, and two differences
    assert len(seen) == 7
    for number in seen:
        assert number["label"] == mouth_ground.LABEL, number
    for row in table["sizes"]:
        assert row["label"] == mouth_ground.LABEL, row

    block = mouth_ground.block()
    assert block["label"] == mouth_ground.LABEL
    assert block["run"] == mouth_ground.RUN
    seen = []
    _walk(block, seen)
    assert seen and all(number["label"] == mouth_ground.LABEL for number in seen)


def _write_point(out, frequency, spl_160, spl_090):
    record = {"case": "mouth-ground", "frequency": round(float(frequency), 3),
              "z_re": None, "z_im": None, "p_re": None, "p_im": None,
              "unknowns": 1600, "method": "dense LU", "seconds": 20.0,
              "measured_sha": "c0ffee00" + "a" * 32,
              "spl": {"1.60": spl_160, "0.90": spl_090},
              "elements_by_mouth": {"1.60": 1600, "0.90": 1500},
              "diagnostic": True}
    target = Path(out) / "mouth-ground" / f"{float(frequency):.3f}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record), encoding="utf-8")


def test_collect_labels_every_mouth_number(tmp_path):
    """The summary and its markdown carry the label, and the difference is 0.90 - 1.60."""
    frequencies = bem_job.case_frequencies("mouth-ground")
    for index, frequency in enumerate(frequencies):
        _write_point(tmp_path, frequency, 100.0 + 2.0 * (index % 3),
                     99.0 + 3.0 * (index % 2))
    assert bem_job.main("collect", tmp_path, case="mouth-ground", env={},
                        diagnostic=True) == 0
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["diagnostic"] is True
    assert summary["verdict"] == "diagnostic"
    assert summary["result"]["label"] == mouth_ground.LABEL
    assert [row["area_m2"] for row in summary["result"]["sizes"]] == [1.6, 0.9]
    seen = []
    _walk(summary["result"], seen)
    assert len(seen) == 7
    assert all(number["label"] == mouth_ground.LABEL for number in seen)
    expected = (summary["result"]["sizes"][1]["mean_db_60_200"]["value"]
                - summary["result"]["sizes"][0]["mean_db_60_200"]["value"])
    assert summary["result"]["delta_090_minus_160_db"]["value"] == pytest.approx(expected)
    markdown = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert f"- label: {mouth_ground.LABEL}" in markdown


def test_the_case_is_32_log_spaced_points_from_50_to_200():
    frequencies = bem_job.case_frequencies("mouth-ground")
    assert len(frequencies) == 32
    assert frequencies[0] == 50.0 and frequencies[-1] == 200.0
    ratios = [b / a for a, b in zip(frequencies, frequencies[1:])]
    assert max(ratios) - min(ratios) < 1e-3
    assert "mouth-ground" in bem_job.CASES
    assert "mouth-ground" in bem_job.DIAGNOSTIC_CASES
    assert "mouth-ground" not in bem_job.RECORD_CASES
    assert "mouth-ground" in bem_job.POINT_TABLE and "mouth-ground" in bem_job.JUDGE


def test_the_adr_table_names_the_mouth_run_and_numbers():
    """The module is the record: ADR-0018 carries the same run, commit and numbers."""
    text = (ROOT / "docs" / "adr.md").read_text(encoding="utf-8")
    start = text.index("## ADR-0018")
    end = text.index("\n## ADR-", start + 1) if "\n## ADR-" in text[start + 1:] \
        else len(text)
    section = text[start:end]
    assert str(mouth_ground.RUN) in section
    assert mouth_ground.COMMIT[:9] in section
    assert mouth_ground.LABEL in section
    for mean, ripple in mouth_ground.NUMBERS.values():
        assert f"{mean:.2f}" in section and f"{ripple:.2f}" in section
    sizes = list(mouth_ground.NUMBERS.values())
    assert f"{sizes[1][0] - sizes[0][0]:+.2f}" in section
    assert f"{sizes[1][1] - sizes[0][1]:+.2f}" in section


def test_the_portable_block_carries_the_three_d_mouth_table():
    from hornflow import config
    from hornflow.architecture.front_loaded import build_master
    from hornflow.manufacturing.portable import report

    params = config.load(ROOT / "params" / "horn_jbl_1200b.yaml")
    _design, master = build_master(params, "folded_horn")
    block = report.portable_block(params, master)["mouth_3d"]
    assert block["label"] == mouth_ground.LABEL
    assert [row["area_m2"] for row in block["sizes"]] == [1.6, 1.2, 0.9]
    assert block["delta_090_minus_160_db"]["label"] == mouth_ground.LABEL


# ---------------------------------------------------------------------------
#  the second run: three mouths, 32 points (T8, HORN-189)
# ---------------------------------------------------------------------------
def test_the_case_covers_three_mouths_over_32_log_spaced_points():
    """1.60, 1.20 and 0.90 m2, 32 points from 50 to 200 Hz, evenly in log f."""
    assert bem_job.MOUTH_SIZES == (1.60, 1.20, 0.90)

    frequencies = bem_job.case_frequencies("mouth-ground")

    assert len(frequencies) == 32
    assert frequencies[0] == pytest.approx(50.0)
    assert frequencies[-1] == pytest.approx(200.0)
    ratios = [later / earlier for earlier, later in zip(frequencies, frequencies[1:])]
    assert max(ratios) - min(ratios) < 1e-3


def test_the_judge_reads_a_level_for_every_mouth_the_case_measured():
    """A point carries one level per size; the table reports each against 1.60."""
    points = [
        {"frequency": 100.0, "spl": {"1.6": 106.0, "1.2": 104.0, "0.9": 100.0}},
        {"frequency": 120.0, "spl": {"1.6": 108.0, "1.2": 105.0, "0.9": 103.0}},
    ]

    verdict, result, rows = bem_job.JUDGE["mouth-ground"]("mouth-ground", points)

    assert verdict == "diagnostic"
    sizes = {row["area_m2"]: row for row in result["sizes"]}
    assert sorted(sizes) == [0.9, 1.2, 1.6]
    assert sizes[1.6]["mean_db_60_200"]["value"] == pytest.approx(107.0)
    assert sizes[1.2]["mean_db_60_200"]["value"] == pytest.approx(104.5)
    assert sizes[1.2]["delta_vs_biggest_db"]["value"] == pytest.approx(-2.5)
    assert sizes[0.9]["delta_vs_biggest_db"]["value"] == pytest.approx(-5.5)
    assert result["delta_090_minus_160_db"]["value"] == pytest.approx(-5.5)
    assert result["band_hz"] == [60.0, 200.0]
    assert len(rows) == 2


def test_the_judge_refuses_a_mouth_that_is_missing_from_a_point():
    points = [{"frequency": 100.0, "spl": {"1.6": 106.0, "1.2": 104.0}},
              {"frequency": 120.0, "spl": {"1.6": 108.0}}]

    with pytest.raises(bem_job.Refused):
        bem_job.JUDGE["mouth-ground"]("mouth-ground", points)

# ---------------------------------------------------------------------------
#  the Build card's mouth decision (T3, HORN-184)
# ---------------------------------------------------------------------------
def test_the_recorded_curves_carry_32_points_for_three_mouths():
    assert len(mouth_ground.CURVES_HZ) == 32
    assert mouth_ground.CURVES_HZ[0] == 50.0 and mouth_ground.CURVES_HZ[-1] == 200.0
    assert sorted(mouth_ground.CURVES) == [0.9, 1.2, 1.6]
    for area, levels in mouth_ground.CURVES.items():
        assert len(levels) == 32, area
        assert all(isinstance(v, float) for v in levels), area


def test_the_low_limit_is_the_first_frequency_within_six_db_of_the_mean():
    frequencies = [50.0, 60.0, 80.0, 100.0, 120.0, 150.0, 200.0]
    levels = [90.0, 92.0, 97.0, 100.0, 90.0, 100.0, 98.0]

    summary = mouth_ground.curve_summary(frequencies, levels)

    # band 60 to 200: 92, 97, 100, 90, 100, 98 means 96.17
    assert summary["mean_db"] == pytest.approx(96.17)
    # 60 Hz is the first frequency within 6 dB of the mean (92 >= 90.17); 50 Hz is not
    assert summary["low_limit_hz"] == 60.0
    # the deepest dip is inside the band: 90 dB at 120 Hz, 6.17 dB under the mean
    assert summary["dip_hz"] == 120.0
    assert summary["dip_db"] == pytest.approx(90.0)
    assert summary["dip_depth_db"] == pytest.approx(6.17)


def test_a_curve_with_no_point_in_the_band_has_no_low_limit():
    summary = mouth_ground.curve_summary([210.0, 220.0], [90.0, 92.0])
    assert summary["low_limit_hz"] is None
    assert summary["mean_db"] is None
