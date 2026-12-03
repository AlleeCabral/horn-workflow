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
import datetime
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


def _field_ids(http, env) -> dict:
    """Jira's field names to ids, or an empty map when the list is unavailable."""
    base = str(env["JIRA_BASE_URL"]).rstrip("/")
    try:
        data = _call(http, "GET", f"{base}/rest/api/3/field", _jira_headers(env))
    except (SystemExit, OSError):
        return {}
    if not isinstance(data, list):
        return {}
    return {str(field.get("name") or "").strip().lower(): str(field.get("id"))
            for field in data if isinstance(field, dict) and field.get("id")}


def _field_value(http, env, key: str, field_id: str):
    base = str(env["JIRA_BASE_URL"]).rstrip("/")
    data = _call(http, "GET", f"{base}/rest/api/3/issue/{key}?fields={field_id}",
                 _jira_headers(env))
    return (data.get("fields") or {}).get(field_id)


def _put_fields(http, env, key: str, fields: dict) -> None:
    base = str(env["JIRA_BASE_URL"]).rstrip("/")
    _call(http, "PUT", f"{base}/rest/api/3/issue/{key}", _jira_headers(env),
          {"fields": fields})


def _today() -> str:
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def _merge_date(payload: dict) -> str:
    stamp = str(((payload.get("pull_request") or {}).get("merged_at") or ""))
    return stamp.split("T")[0] if "T" in stamp else _today()


def _ensure_dates(http, env, key: str, wanted: str, payload: dict) -> None:
    """Start on the first move to In Progress; Due on the move to Done."""
    fields = _field_ids(http, env)
    if wanted == "In Progress":
        field_id = fields.get("start date")
        if not field_id:
            _summary(f"jira_sync: {key} start date field not found; skipped")
            return
        if _field_value(http, env, key, field_id):
            return
        _put_fields(http, env, key, {field_id: _today()})
        _summary(f"jira_sync: {key} start date set")
    elif wanted == "Done":
        field_id = fields.get("due date")
        if not field_id:
            _summary(f"jira_sync: {key} due date field not found; skipped")
            return
        date = _merge_date(payload)
        if str(_field_value(http, env, key, field_id) or "") == date:
            return
        _put_fields(http, env, key, {field_id: date})
        _summary(f"jira_sync: {key} due date set to {date}")


def move(http, env, key: str, wanted: str, payload: dict | None = None) -> str:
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
            body = {"transition": {"id": str(transition.get("id"))}}
            if wanted == "Done" and "resolution" in (transition.get("fields") or {}):
                body["fields"] = {"resolution": {"name": "Done"}}
            _call(http, "POST", f"{base}/rest/api/3/issue/{key}/transitions",
                  headers, body)
            _ensure_dates(http, env, key, wanted, payload or {})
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
    result = move(http, env, key, wanted, payload)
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
