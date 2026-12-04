"""The queue hook: phase work only, and finishing is refused while items are open.

The owner's rule: a task ends on a STOP item, a BLOCKED: item, or an empty queue.
The hook is what makes that rule real, so it is tested like code (HORN-205).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".clinerules" / "hooks" / "PreToolUse"


def _run(workspace: Path, tool: str = "attempt_completion") -> dict:
    payload = json.dumps({"hookName": "PreToolUse", "workspaceRoots": [str(workspace)],
                          "preToolUse": {"toolName": tool}})
    done = subprocess.run([sys.executable, str(HOOK)], input=payload,
                          capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def test_an_open_item_blocks_finishing(tmp_path):
    queue = tmp_path / ".superpowers" / "queue.md"
    queue.parent.mkdir(parents=True)
    queue.write_text("- [ ] #165: land the pull request\n", encoding="utf-8")

    out = _run(tmp_path)

    assert out["cancel"] is True
    assert "#165: land the pull request" in out["errorMessage"]
    assert "Do not finish" in out["contextModification"]


def test_a_ticked_item_does_not_block(tmp_path):
    queue = tmp_path / ".superpowers" / "queue.md"
    queue.parent.mkdir(parents=True)
    queue.write_text("- [x] #165: landed\n", encoding="utf-8")

    assert _run(tmp_path) == {"cancel": False}


def test_a_stop_item_ends_the_task_and_a_blocked_one_too(tmp_path):
    queue = tmp_path / ".superpowers" / "queue.md"
    queue.parent.mkdir(parents=True)
    for first in ("- [ ] STOP: the owner decides",
                  "- [ ] BLOCKED: the browser is not installed"):
        queue.write_text(first + "\n- [ ] later item\n", encoding="utf-8")
        assert _run(tmp_path) == {"cancel": False}, first


def test_a_missing_queue_or_another_tool_is_left_alone(tmp_path):
    assert _run(tmp_path) == {"cancel": False}
    queue = tmp_path / ".superpowers" / "queue.md"
    queue.parent.mkdir(parents=True)
    queue.write_text("- [ ] #165: land\n", encoding="utf-8")
    assert _run(tmp_path, tool="execute_command") == {"cancel": False}
