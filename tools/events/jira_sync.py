"""Jira follows GitHub events: the branch, the pull request and the merge move the issue.

One function, ``main(event, env, http=urlopen)``, called by
``.github/workflows/jira.yml``.  It is idempotent: the issue's current status is read
first, so a second delivery of the same event posts nothing.  A missing secret skips
with a summary line and exit 0, so a fork or an unset secret never turns CI red.  The
token and the email are never printed.

Run standalone (the workflow does this):
    python3 tools/events/jira_sync.py
"""

from __future__ import annotations

import base64
import json
import os
import re
import urllib.request

SECRETS = ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN")
KEY = re.compile(r"HORN-\d+")
BRANCH = re.compile(r"(?:^|/)(HORN-\d+)(?:-|$)")
NO_KEY_NOTE = (
    "This pull request names no HORN key in its title or its head branch, so Jira "
    "was not touched. Rename the branch to `<type>/HORN-<n>-<slug>` (and the title "
    "to start with the same key) and reopen it, or open the PR from a task branch.")


def issue_key(event: str, payload: dict) -> str | None:
    """The HORN key the event names: the PR title first, then the head branch."""
    if event == "pull_request":
        pr = payload.get("pull_request") or {}
        found = KEY.match(str(pr.get("title") or "").strip())
        if found:
            return found.group(0)
        found = BRANCH.search(str((pr.get("head") or {}).get("ref") or ""))
        return found.group(1) if found else None
    if event == "create" and payload.get("ref_type") == "branch":
        found = BRANCH.search(str(payload.get("ref") or ""))
        return found.group(1) if found else None
    return None


def target_status(event: str, payload: dict) -> str | None:
    """Where the issue belongs after this event, or ``None`` for a no-op."""
    if event == "create":
        return "In Progress"
    if event != "pull_request":
        return None
    action = payload.get("action")
    if action in ("opened", "reopened"):
        return "In Review"
    if action == "closed":
        merged = bool((payload.get("pull_request") or {}).get("merged"))
        return "Done" if merged else "In Progress"
    return None


def _summary(text: str) -> None:
    """One line on stdout, and on the job summary when GitHub gives us one."""
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        try:
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(text + "\n")
        except OSError:
            pass



def _call(http, method: str, url: str, headers: dict, body: dict | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    with http(request) as response:
        raw = response.read()
    return json.loads(raw) if raw else {}


def _jira_headers(env) -> dict:
    pair = f"{env['JIRA_EMAIL']}:{env['JIRA_API_TOKEN']}".encode("utf-8")
    return {"Authorization": "Basic " + base64.b64encode(pair).decode("ascii"),
            "Accept": "application/json", "Content-Type": "application/json"}


def _github_headers(env) -> dict:
    token = str(env.get("GITHUB_TOKEN") or "")
    return {"Authorization": f"Bearer {token}" if token else "",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json"}


def comment_no_key(http, env, number: int) -> None:
    """One comment on a pull request that names no key, and nothing else."""
    api = str(env.get("GITHUB_API_URL") or "https://api.github.com").rstrip("/")
    repo = str(env.get("GITHUB_REPOSITORY") or "")
    if not repo or number is None:
        return
    _call(http, "POST", f"{api}/repos/{repo}/issues/{int(number)}/comments",
          _github_headers(env), {"body": NO_KEY_NOTE})


def move(http, env, key: str, wanted: str) -> str:
    """Move the issue to ``wanted`` unless it is there already; name what happened."""
    base = str(env["JIRA_BASE_URL"]).rstrip("/")
    headers = _jira_headers(env)
    current = _call(http, "GET", f"{base}/rest/api/3/issue/{key}?fields=status",
                    headers)
    status = str(((current.get("fields") or {}).get("status") or {}).get("name") or "")
    if status.lower() == wanted.lower():
        return f"already {wanted}"
    data = _call(http, "GET", f"{base}/rest/api/3/issue/{key}/transitions", headers)
    for transition in data.get("transitions") or []:
        name = str((transition.get("to") or {}).get("name") or "")
        if name.lower() == wanted.lower():
            _call(http, "POST", f"{base}/rest/api/3/issue/{key}/transitions",
                  headers, {"transition": {"id": str(transition.get("id"))}})
            return f"-> {wanted}"
    return f"no transition to {wanted}"


def main(event: dict, env, http=urllib.request.urlopen) -> int:
    """Apply one GitHub event to Jira. Always 0 unless the event is malformed."""
    name = str(event.get("name") or "")
    payload = event.get("payload") or {}
    key = issue_key(name, payload)
    if key is None:
        if name == "pull_request" and payload.get("action") in ("opened", "reopened"):
            comment_no_key(http, env, payload.get("number"))
            _summary("jira_sync: the pull request names no HORN key; commented once")
        return 0
    wanted = target_status(name, payload)
    if wanted is None:
        return 0
    missing = next((s for s in SECRETS if not str(env.get(s) or "").strip()), None)
    if missing:
        _summary(f"skipped: secret {missing} not set")
        return 0
    result = move(http, env, key, wanted)
    _summary(f"jira_sync: {key} {result}")
    return 0


if __name__ == "__main__":
    event_name = os.environ.get("GITHUB_EVENT_NAME", "")
    path = os.environ.get("GITHUB_EVENT_PATH", "")
    payload = {}
    if path:
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
    raise SystemExit(main({"name": event_name, "payload": payload}, os.environ))
