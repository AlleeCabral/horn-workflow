"""The agent guard: the rules the .clinerules file asks for, enforced where they apply.

`decide(event, payload, state)` is pure: it takes the event name, the tool call or
command payload, and the persisted state (the last commands), and answers
`{"allow": bool, "message": str, "state": dict}`.  The CLI reads that JSON on stdin and
exits 0 when it allows and 2 when it blocks, so the Cline hook adapter is a two-line
translation and the rules are tested here, with no agent and no shell.

Run:  python3 -m pytest tests/test_agent_guard.py -q
"""

from __future__ import annotations

import json
import re
import sys

# Raw commands the tool owns: the guard blocks them wherever they appear outside it.
GUARDED = (
    (re.compile(r"\bgh\s+pr\s+merge\b"), "use tools/task land"),
    (re.compile(r"\bgit\s+worktree\s+(add|remove|prune)\b"), "use tools/task start or land"),
    (re.compile(r"jira\.py\b"), "use the jira workflow, not the helper"),
)
TOOL = re.compile(r"\btools/task\b")
FULL_SUITE = re.compile(r"\b(pytest\s+tests|tools/check\.sh)\b")
BACKGROUNDED = re.compile(r"\b(nohup|timeout\s+[0-9]+|&\s*$)")
LOOP_WINDOW = 2


def _text(payload: dict) -> str:
    """The command or tool input as one string, whatever shape the caller used."""
    for key in ("command", "cmd", "input", "arguments", "params"):
        value = payload.get(key)
        if isinstance(value, str):
            return value
        if isinstance(value, dict):
            for inner in ("command", "cmd", "path", "args"):
                if isinstance(value.get(inner), str):
                    return str(value.get(inner))
    return ""


def decide(event: str, payload: dict, state: dict) -> dict:
    """Allow or block one action; ``state`` carries the last commands seen."""
    state = dict(state or {})
    history = list(state.get("last_commands") or [])
    text = _text(payload or {})
    if event in ("TaskStart", "TaskResume", "beforeRun"):
        return {"allow": True,
                "message": "run tools/task doctor first (it is the first step of a task)",
                "state": state}
    if not text:
        return {"allow": True, "message": "", "state": state}
    if not TOOL.search(text):
        for pattern, hint in GUARDED:
            if pattern.search(text):
                return {"allow": False,
                        "message": f"blocked: {pattern.pattern} is the tool's job; {hint}",
                        "state": state}
    if history and history[-LOOP_WINDOW:] == [text, text]:
        return {"allow": False,
                "message": ("blocked: the same command twice in a row; number the poll "
                            "or use timeout 28 bash -c 'until ...; do sleep 2; done'"),
                "state": state}
    if FULL_SUITE.search(text) and not BACKGROUNDED.search(text):
        return {"allow": False,
                "message": ("blocked: a full suite in the foreground; background it "
                            "(nohup ... > /tmp/x.log &) and poll the log"),
                "state": state}
    state["last_commands"] = (history + [text])[-LOOP_WINDOW:]
    return {"allow": True, "message": "", "state": state}


def main(argv: list[str] | None = None) -> int:
    """Read {"event", "payload", "state"} on stdin; 0 allows, 2 blocks."""
    raw = sys.stdin.read()
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        print(json.dumps({"allow": True, "message": "the guard could not read the event"}))
        return 0
    decision = decide(str(data.get("event") or ""), data.get("payload") or {},
                      data.get("state") or {})
    print(json.dumps(decision))
    return 0 if decision["allow"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
