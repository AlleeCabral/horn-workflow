"""The JBL 1200B's thermal rating and the 3-frequency BEM probe (HORN-47, HORN-124).

Run:  python3 -m pytest tests/test_thermal_rating.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow import bem_probe, config                                   # noqa: E402
from hornflow.physics import feasibility                                 # noqa: E402
from hornflow.reporting import markdown                                  # noqa: E402

EXAMPLE = ROOT / "params" / "horn_jbl_1200b.yaml"
DRIVER_REFERENCE = ("jbl.com", "SC00515", "page 1", "250Wrms")


def test_the_jbl_driver_stores_the_rating_and_its_official_source():
    params = config.load(EXAMPLE)

    assert params.driver.thermal_power == 250.0
    source = params.driver.thermal_power_source or ""
    for part in DRIVER_REFERENCE:
        assert part in source, source


def test_the_rating_makes_the_thermal_limit_a_number_not_an_unknown():
    params = config.load(EXAMPLE)
    thermal = feasibility._thermal_spl(params.driver, 1.205, 343.0)

    assert thermal is not None and thermal > 0.0
    without = SimpleNamespace(**{
        name: getattr(params.driver, name)
        for name in ("fs", "Vas", "Qes")})
    assert feasibility._thermal_spl(without, 1.205, 343.0) is None


def test_a_bad_rating_is_refused_before_a_run(tmp_path):
    (tmp_path / "drivers").mkdir()
    driver = (ROOT / "params" / "drivers" / "jbl_1200b.yaml").read_text(
        encoding="utf-8").replace("thermal_power: 250.0", "thermal_power: -1")
    (tmp_path / "drivers" / "jbl_1200b.yaml").write_text(driver, encoding="utf-8")
    brief = tmp_path / "horn.yaml"
    brief.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ValueError):
        config.load(brief)


def test_the_report_names_the_limit_that_binds_and_the_source():
    fz = SimpleNamespace(limiting_factors=["displacement-limited"])
    lines = markdown.feasibility_rating_lines(
        fz, config.load(EXAMPLE).driver)

    assert any("250 W rms" in line and "page 1" in line for line in lines), lines
    assert any("limit that binds: **displacement**" in line for line in lines), lines
    unknown = markdown.feasibility_rating_lines(
        SimpleNamespace(limiting_factors=["thermal-limit-unknown"]), None)
    assert "declares none" in unknown[0]
    assert "not decided" in unknown[1]


def test_the_probe_solves_three_frequencies_and_judges_the_peak():
    def solve(frequency):
        # |Z| peaks at 115 Hz, where the closed pipe's c / 2L sits.
        return complex(1.0 + 10.0 * max(0.0, 1.0 - abs(115.0 - frequency) / 15.0),
                       0.0)

    rows = bem_probe.probe(solve=solve)

    assert [row["frequency"] for row in rows] == [100.0, 115.0, 130.0]
    assert [round(row["magnitude"], 3) for row in rows] == [1.0, 11.0, 1.0]
    verdict = bem_probe.verdict(rows)
    assert verdict["pass"] is True, verdict
    assert 100.0 <= verdict["expected_hz"] <= 130.0


def test_a_flat_probe_fails_its_own_verdict():
    rows = bem_probe.probe(solve=lambda frequency: 2.0 + 0.0j)

    verdict = bem_probe.verdict(rows)

    assert verdict["pass"] is False, verdict


def test_ci_runs_the_probe_only_on_pull_requests_that_change_bem_code():
    workflow = ROOT / ".github" / "workflows" / "bem-probe.yml"
    text = workflow.read_text(encoding="utf-8")

    assert "pull_request:" in text and "paths:" in text
    assert '"hornflow/physics/solvers/bempp.py"' in text
    assert '"hornflow/bem_probe.py"' in text
    assert "bem_job.py irregular" in text
