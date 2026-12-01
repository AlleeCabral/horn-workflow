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


def test_ruleset_requires_test_and_proof():
    data = json.loads(RULESET.read_text(encoding="utf-8"))
    checks = {check["context"]
              for rule in data["rules"] if rule["type"] == "required_status_checks"
              for check in rule["parameters"]["required_status_checks"]}

    assert checks == {"test", "proof"}
