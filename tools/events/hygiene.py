"""Weekly hygiene, on request too: say what drifted, fix only what is safe.

`report(data)` is pure markdown from what `gh` and Jira returned: open pull requests
over the cap, branches whose PR is merged and still exist, pull requests open over
seven days, and Jira issues whose PR is merged while the issue is not Done.
`plan(data)` says what the weekly job may fix: delete merged branches and move those
issues.  Neither ever closes, merges, rebases or edits a pull request; those are
listed for the owner and the command exits 1 while any remain.

Run:  python3 -m pytest tests/test_hygiene.py -q
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CAP = 4
OLD_DAYS = 7
ISSUE_TITLE = "Process hygiene"
DONE = "Done"


def _age_days(created: str, now: datetime | None = None) -> float:
    now = now or datetime.now(timezone.utc)
    try:
        start = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    return (now - start) / timedelta(days=1)


def report(data: dict, *, now: datetime | None = None) -> str:
    """The markdown: what drifted, in four short lists."""
    prs = list(data.get("prs") or [])
    branches = list(data.get("branches") or [])
    issues = dict(data.get("issues") or {})
    open_prs = [pr for pr in prs if str(pr.get("state") or "OPEN") == "OPEN"]
    merged = [pr for pr in prs if pr.get("merged") or pr.get("mergedAt") or pr.get("state") == "MERGED"]
    old = [pr for pr in open_prs if _age_days(pr.get("createdAt"), now) > OLD_DAYS]
    stale = [b for b in branches
             if any(pr.get("headRefName") == b.get("name") for pr in merged)]
    moved = [key for key, status in issues.items()
             if str(status).lower() != DONE.lower()]
    lines = ["# Process hygiene", ""]
    if len(open_prs) > CAP:
        lines.append(f"- {len(open_prs)} open pull requests against a cap of {CAP}.")
    if stale:
        lines.append("- merged branches still on the remote: "
                     + ", ".join(f"`{b.get('name')}`" for b in stale) + ".")
    if old:
        lines.append(f"- open longer than {OLD_DAYS} days: "
                     + ", ".join(f"#{pr.get('number')}" for pr in old) + ".")
    if moved:
        lines.append("- merged but not Done in Jira: " + ", ".join(moved) + ".")
    if len(lines) == 2:
        lines.append("Nothing drifted: no open PR over the cap, no merged branch left, "
                     "no old PR, every merged issue Done.")
    return "\n".join(lines) + "\n"


def plan(data: dict, *, now: datetime | None = None) -> dict:
    """What may be fixed without a human: merged branches and their issues."""
    prs = list(data.get("prs") or [])
    branches = list(data.get("branches") or [])
    issues = dict(data.get("issues") or {})
    merged = [pr for pr in prs if pr.get("merged") or pr.get("mergedAt") or pr.get("state") == "MERGED"]
    stale = [b.get("name") for b in branches
             if any(pr.get("headRefName") == b.get("name") for pr in merged)]
    move = set()
    for pr in merged:
        text = f"{pr.get('title') or ''} {pr.get('headRefName') or ''}"
        found = re.search(r"HORN-\d+", text)
        status = issues.get(found.group(0)) if found else None
        # no Jira data (a missing secret) is not "not Done": it moves nothing
        if found and status and str(status).lower() != DONE.lower():
            move.add(found.group(0))
    open_prs = [pr for pr in prs if str(pr.get("state") or "OPEN") == "OPEN"]
    old = [pr.get("number") for pr in open_prs
           if _age_days(pr.get("createdAt"), now) > OLD_DAYS]
    over_cap = len(open_prs) > CAP
    return {"delete_branches": [name for name in stale if name],
            "move_issues": sorted(move),
            "leave_for_the_owner": {"old_prs": old, "over_cap": over_cap},
            "nothing_left": not stale and not move and not old and not over_cap}

class Actions:
    """The side effects the weekly job may make; nothing else is allowed."""

    def __init__(self, gh=None, jira=None):
        self.gh = gh or _gh_cli
        self.jira = jira or _jira_move

    def delete_branch(self, name: str) -> None:
        self.gh(["api", "-X", "DELETE", f"repos/{_repo()}/git/refs/heads/{name}"])

    def move_issue(self, key: str, status: str) -> None:
        self.jira(key, status)

    def update_issue(self, title: str, body: str, *, close: bool) -> None:
        gh = self.gh
        code, out, _err = gh(["issue", "list", "--label", "hygiene",
                              "--json", "number,title", "--state", "all"])
        number = None
        if code == 0 and out.strip():
            try:
                for item in json.loads(out):
                    if item.get("title") == title:
                        number = item.get("number")
                        break
            except ValueError:
                number = None
        if number is None:
            gh(["issue", "create", "--title", title, "--body", body,
                "--label", "hygiene"])
            return
        gh(["issue", "comment", str(number), "--body", body])
        if close:
            gh(["issue", "close", str(number)])


def _repo() -> str:
    return str(os.environ.get("GITHUB_REPOSITORY") or "AlleeCabral/horn-workflow")


def _gh_cli(args: list[str]):
    import subprocess

    done = subprocess.run(["gh", *args], capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


def _jira_move(key: str, status: str) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import urllib.request

    import jira_sync

    missing = next((name for name in jira_sync.SECRETS
                    if not str(os.environ.get(name) or "").strip()), None)
    if missing:
        print(f"skipped: secret {missing} not set")
        return
    jira_sync.move(urllib.request.urlopen, os.environ, key, status)


def main(data: dict, *, fix: bool = False, actions=None, out=None,
         now: datetime | None = None) -> str:
    """Report what drifted; with ``fix``, delete merged branches and move issues.

    ``now`` is the clock ``report`` and ``plan`` age a pull request against; the CLI
    leaves it out, and a test passes its own, so no test reads the wall clock
    (HORN-211).
    """
    out = out or print
    text = report(data, now=now)
    todo = plan(data, now=now)
    out(text)
    if fix and actions is not None:
        for name in todo["delete_branches"]:
            actions.delete_branch(name)
        for key in todo["move_issues"]:
            actions.move_issue(key, DONE)
        actions.update_issue(ISSUE_TITLE, text, close=todo["nothing_left"])
    return text


def exit_code(data: dict, *, now: datetime | None = None) -> int:
    """1 while anything is left for the owner; 0 when the board is clean."""
    todo = plan(data, now=now)
    left = todo["leave_for_the_owner"]
    return 1 if (left["old_prs"] or left["over_cap"]) else 0


def jira_statuses(keys, *, http=None, env=None) -> dict:
    """The current status of each key; empty when a Jira secret is missing."""
    env = dict(os.environ if env is None else env)
    missing = next((name for name in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN")
                    if not str(env.get(name) or "").strip()), None)
    if missing:
        print(f"skipped: secret {missing} not set")
        return {}
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import urllib.request

    import jira_sync

    http = http or urllib.request.urlopen
    base = str(env["JIRA_BASE_URL"]).rstrip("/")
    headers = jira_sync._jira_headers(env)
    out = {}
    for key in keys:
        data = jira_sync._call(http, "GET", f"{base}/rest/api/3/issue/{key}?fields=status",
                               headers)
        out[key] = str(((data.get("fields") or {}).get("status") or {}).get("name") or "")
    return out


def main_from_file(path: Path, *, fix: bool, env=None) -> int:
    """The CLI entry: read what gh wrote, add the Jira statuses, report and maybe fix."""
    data = json.loads(Path(path).read_text(encoding="utf-8")) if path else {
        "prs": [], "branches": []}
    keys = set()
    for pr in data.get("prs") or []:
        if pr.get("merged") or pr.get("mergedAt") or pr.get("state") == "MERGED":
            found = re.search(r"HORN-\d+", f"{pr.get('title') or ''} "
                              f"{pr.get('headRefName') or ''}")
            if found:
                keys.add(found.group(0))
    data["issues"] = jira_statuses(sorted(keys), env=env)
    actions = Actions() if fix else None
    main(data, fix=fix, actions=actions)
    return exit_code(data)


if __name__ == "__main__":
    argv = sys.argv[1:]
    wanted = next((a for a in argv if not a.startswith("--")), "")
    raise SystemExit(main_from_file(Path(wanted) if wanted else None,
                                   fix="--fix" in argv, env=os.environ))
