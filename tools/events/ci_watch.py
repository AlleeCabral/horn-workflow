"""One background watcher for a pull request's checks run.

``tools/task ship`` starts this once and returns.  The watcher writes
``.superpowers/ci/<pr>.status``: ``pending``, ``success``, or
``failure: <failed job names>``.  ``tools/task status`` reads those files.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

STATUS = Path(os.environ["HORNFLOW_CI_STATUS"])
SLEEP_S = float(os.environ.get("HORNFLOW_CI_WATCH_SLEEP", "5"))
DEADLINE_S = float(os.environ.get("HORNFLOW_CI_WATCH_TIMEOUT", "900"))


def _gh_json(*args: str):
    done = subprocess.run(["gh", *args], capture_output=True, text=True)
    if done.returncode != 0:
        return None
    try:
        return json.loads(done.stdout or "null")
    except ValueError:
        return None


def _write(text: str) -> None:
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    STATUS.write_text(text + "\n", encoding="utf-8")


def _failed_jobs(pr: str) -> list[str]:
    rows = _gh_json("pr", "checks", pr, "--json", "name,state") or []
    bad = {"FAILURE", "CANCELLED", "TIMED_OUT"}
    return [str(row.get("name")) for row in rows
            if str(row.get("state") or "").upper() in bad]


def main(pr: str) -> int:
    _write("pending")
    started = time.time()
    while time.time() - started < DEADLINE_S:
        info = _gh_json("pr", "view", pr, "--json", "headRefName") or {}
        branch = str(info.get("headRefName") or "")
        runs = _gh_json("run", "list", "--limit", "40", "--json",
                        "databaseId,status,conclusion,workflowName,headBranch") or []
        mine = [run for run in runs
                if run.get("workflowName") == "checks"
                and (not branch or run.get("headBranch") == branch)]
        if mine:
            run = mine[0]
            if str(run.get("status") or "") == "completed":
                if str(run.get("conclusion") or "") == "success":
                    _write("success")
                    return 0
                failed = _failed_jobs(pr)
                _write("failure: " + (", ".join(failed) or "checks"))
                return 1
        time.sleep(SLEEP_S)
    _write("failure: no checks run")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
