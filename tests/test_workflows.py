"""The workflows and the branch ruleset are code: these tests read them.

Task 1 of the automation plan moves the revert proof and the preflight into CI,
so these read `.github/workflows/ci.yml` and `docs/github-ruleset.json` and
assert the contract `tools/task` relies on.

Run:  python3 -m pytest tests/test_workflows.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / ".github" / "workflows" / "ci.yml"
RULESET = ROOT / "docs" / "github-ruleset.json"


def _steps(job: dict) -> str:
    return "\n".join(str(step) for step in job.get("steps", []))


def test_ci_has_a_proof_job_on_pull_requests():
    workflow = yaml.safe_load(CI.read_text(encoding="utf-8"))

    assert "proof" in workflow["jobs"]
    job = workflow["jobs"]["proof"]
    steps = job.get("steps", [])
    text = _steps(job)
    assert "tools/preflight.py" in text
    assert "tools/revert_proof.py --base origin/main" in text
    checkout = next(step for step in steps
                    if str(step.get("uses", "")).startswith("actions/checkout"))
    assert checkout["with"]["fetch-depth"] == 0
    # the same install as the test job: the proof runs the real tests
    assert "-r requirements-optional.txt" in text


def test_the_proof_job_runs_on_pull_requests():
    workflow = yaml.safe_load(CI.read_text(encoding="utf-8"))
    triggers = workflow[True] if True in workflow else workflow.get("on", {})
    assert "pull_request" in triggers


def test_ci_has_four_shards_and_a_test_gate():
    workflow = yaml.safe_load(CI.read_text(encoding="utf-8"))
    jobs = workflow["jobs"]
    shards = [f"pytest-{number}" for number in range(1, 5)]

    for number, name in enumerate(shards, start=1):
        assert name in jobs, f"{name} is not a job"
        text = _steps(jobs[name])
        assert f"--splits 4 --group {number}" in text
        assert "-n 4" in text
        assert "tests/" in text
        assert "-k " not in text and "--ignore" not in text

    for name in ("legacy", "baseline", "pipeline", "cli"):
        assert name in jobs, f"{name} is not its own job"
    assert "test_theory.py" in _steps(jobs["legacy"])
    assert "test_baseline.py" in _steps(jobs["baseline"])
    assert "run_pipeline.py" in _steps(jobs["pipeline"])
    assert "viewer.html" in _steps(jobs["pipeline"])
    assert "run_workflow.py" in _steps(jobs["cli"])

    gate = jobs["test"]
    assert "always()" in str(gate.get("if", ""))
    assert set(shards + ["legacy", "baseline", "pipeline", "cli"]) <= set(gate["needs"])
    text = _steps(gate)
    for name in shards + ["legacy", "baseline", "pipeline", "cli"]:
        assert f"needs.{name}.result" in text

    durations = json.loads((ROOT / ".test_durations").read_text(encoding="utf-8"))
    assert len(durations) >= 100
    assert "pytest-split" in (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")


def test_ruleset_requires_test_and_proof():
    data = json.loads(RULESET.read_text(encoding="utf-8"))
    checks = {check["context"]
              for rule in data["rules"] if rule["type"] == "required_status_checks"
              for check in rule["parameters"]["required_status_checks"]}

    assert checks == {"test", "proof"}
