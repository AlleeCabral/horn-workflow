"""Jira follows GitHub events: one tested function, called by `.github/workflows/jira.yml`.

The function is pure over its inputs: an event dict, the environment (secrets and
the repository slug) and an injected `http` callable.  No GitHub or Jira is touched
in these tests, and the token never reaches the output.

Run:  python3 -m pytest tests/test_jira_sync.py -q
"""

from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "events"))

import jira_sync                                                          # noqa: E402

BASE = "https://example.atlassian.net"
TOKEN = "s3cr3t-token-never-printed"
ENV = {
    "JIRA_BASE_URL": BASE,
    "JIRA_EMAIL": "owner@example.com",
    "JIRA_API_TOKEN": TOKEN,
    "GITHUB_REPOSITORY": "owner/repo",
    "GITHUB_API_URL": "https://api.github.com",
}


class _Response:
    def __init__(self, body, status=200):
        self._body = json.dumps(body).encode("utf-8") if body is not None else b""
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeHttp:
    """Records every request and answers from a routing table."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, request):
        method = request.get_method()
        url = request.full_url
        body = json.loads(request.data.decode("utf-8")) if request.data else None
        self.calls.append({"method": method, "url": url, "body": body,
                           "path": urlsplit(url).path})
        for (want_method, want_path), answer in self.routes.items():
            if want_method == method and urlsplit(want_path).path == urlsplit(url).path:
                return answer if isinstance(answer, _Response) else _Response(*answer)
        raise AssertionError(f"unexpected request {method} {url}")

    def paths(self, method=None):
        return [call["path"] for call in self.calls
                if method is None or call["method"] == method]


def _issue(status):
    return _Response({"fields": {"status": {"name": status}, "summary": "an issue"}})


def _issue_fields(status, **fields):
    return _Response({"fields": {"status": {"name": status},
                                 "summary": "an issue", **fields}})


def _fields(*pairs):
    return _Response([{"id": field_id, "name": name} for name, field_id in pairs])


def _transitions(*names):
    return _Response({"transitions": [{"id": str(10 + i), "to": {"name": name}}
                                      for i, name in enumerate(names)]})


def _pr_event(action, *, merged=False, merged_at=None,
              title="HORN-130 feat: the change",
              branch="feat/HORN-130-the-change", number=5):
    pull = {"number": number, "title": title, "merged": merged,
            "head": {"ref": branch}}
    if merged_at is not None:
        pull["merged_at"] = merged_at
    return {"name": "pull_request", "payload": {
        "action": action, "number": number, "pull_request": pull}}


def test_merged_pr_moves_its_issue_to_done():
    http = FakeHttp({
        ("GET", "/rest/api/3/field"): _Response([]),
        ("GET", "/rest/api/3/issue/HORN-130"): _issue("In Review"),
        ("GET", "/rest/api/3/issue/HORN-130/transitions"):
            _transitions("In Progress", "In Review", "Done"),
        ("POST", "/rest/api/3/issue/HORN-130/transitions"): (None, 204),
    })
    code = jira_sync.main(_pr_event("closed", merged=True), ENV, http=http)
    assert code == 0
    posts = [call for call in http.calls if call["method"] == "POST"]
    assert len(posts) == 1
    assert posts[0]["body"] == {"transition": {"id": "12"}}


def test_second_delivery_is_a_no_op():
    http = FakeHttp({
        ("GET", "/rest/api/3/issue/HORN-130"): _issue("Done"),
    })
    code = jira_sync.main(_pr_event("closed", merged=True), ENV, http=http)
    assert code == 0
    assert not [call for call in http.calls if call["method"] == "POST"]

def test_title_without_key_comments_once_and_touches_no_issue():
    http = FakeHttp({
        ("POST", "/repos/owner/repo/issues/5/comments"): ({"id": 1}, 201),
    })
    code = jira_sync.main(_pr_event("opened", title="no key here",
                                    branch="topic/cleanup"), ENV, http=http)
    assert code == 0
    comments = [call for call in http.calls if call["method"] == "POST"]
    assert len(comments) == 1
    assert "/issues/5/comments" in comments[0]["path"]
    assert all("/rest/api/3/issue/" not in call["path"] for call in http.calls)
    assert "no HORN key" in comments[0]["body"]["body"]


def test_missing_secret_skips_green(capsys):
    env = {k: v for k, v in ENV.items() if k != "JIRA_API_TOKEN"}
    code = jira_sync.main(_pr_event("opened"), env, http=None)
    assert code == 0
    out = capsys.readouterr()
    assert "skipped: secret JIRA_API_TOKEN not set" in (out.out + out.err)


def test_token_never_printed(capsys):
    http = FakeHttp({
        ("GET", "/rest/api/3/field"): _Response([]),
        ("GET", "/rest/api/3/issue/HORN-130"): _issue("In Review"),
        ("GET", "/rest/api/3/issue/HORN-130/transitions"): _transitions("Done"),
        ("POST", "/rest/api/3/issue/HORN-130/transitions"): (None, 204),
    })
    jira_sync.main(_pr_event("closed", merged=True), ENV, http=http)
    out = capsys.readouterr()
    assert TOKEN not in out.out + out.err
    assert "owner@example.com" not in out.out + out.err


def test_a_push_to_a_task_branch_moves_the_issue_to_in_progress():
    event = {"name": "create", "payload": {"ref_type": "branch",
                                           "ref": "feat/HORN-130-the-change"}}
    http = FakeHttp({
        ("GET", "/rest/api/3/field"): _Response([]),
        ("GET", "/rest/api/3/issue/HORN-130"): _issue("To Do"),
        ("GET", "/rest/api/3/issue/HORN-130/transitions"):
            _transitions("In Progress", "In Review", "Done"),
        ("POST", "/rest/api/3/issue/HORN-130/transitions"): (None, 204),
    })
    assert jira_sync.main(event, ENV, http=http) == 0
    posts = [call for call in http.calls if call["method"] == "POST"]
    assert posts[0]["body"] == {"transition": {"id": "10"}}


def test_a_tag_or_a_branch_without_a_key_does_nothing():
    for event in ({"name": "create", "payload": {"ref_type": "tag", "ref": "v1"}},
                  {"name": "create", "payload": {"ref_type": "branch",
                                                 "ref": "topic/cleanup"}}):
        http = FakeHttp({})
        assert jira_sync.main(event, ENV, http=http) == 0
        assert http.calls == []


def test_in_progress_sets_the_start_date_once():
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    http = FakeHttp({
        ("GET", "/rest/api/3/field"): _fields(("Start date", "customfield_10015"),
                                              ("Due date", "duedate")),
        ("GET", "/rest/api/3/issue/HORN-130"):
            _issue_fields("To Do", customfield_10015=None),
        ("GET", "/rest/api/3/issue/HORN-130/transitions"):
            _transitions("In Progress", "Done"),
        ("POST", "/rest/api/3/issue/HORN-130/transitions"): (None, 204),
        ("PUT", "/rest/api/3/issue/HORN-130"): (None, 204),
    })
    event = {"name": "create", "payload": {"ref_type": "branch",
                                           "ref": "feat/HORN-130-the-change"}}

    assert jira_sync.main(event, ENV, http=http) == 0
    puts = [call for call in http.calls if call["method"] == "PUT"]
    assert len(puts) == 1
    assert puts[0]["body"] == {"fields": {"customfield_10015": today}}

    http.routes[("GET", "/rest/api/3/issue/HORN-130")] = _issue_fields(
        "In Progress", customfield_10015=today)
    http.calls.clear()
    assert jira_sync.main(event, ENV, http=http) == 0
    assert not [call for call in http.calls if call["method"] == "PUT"]


def test_done_sets_the_finish_date():
    transitions = _Response({"transitions": [
        {"id": "12", "to": {"name": "Done"}, "fields": {"resolution": {}}}]})
    http = FakeHttp({
        ("GET", "/rest/api/3/field"): _fields(("Due date", "duedate")),
        ("GET", "/rest/api/3/issue/HORN-130"): _issue_fields("In Review", duedate=None),
        ("GET", "/rest/api/3/issue/HORN-130/transitions"): transitions,
        ("POST", "/rest/api/3/issue/HORN-130/transitions"): (None, 204),
        ("PUT", "/rest/api/3/issue/HORN-130"): (None, 204),
    })

    code = jira_sync.main(
        _pr_event("closed", merged=True, merged_at="2026-12-04T10:00:00Z"),
        ENV, http=http)

    assert code == 0
    posts = [call for call in http.calls if call["method"] == "POST"]
    assert posts[0]["body"] == {"transition": {"id": "12"},
                                "fields": {"resolution": {"name": "Done"}}}
    puts = [call for call in http.calls if call["method"] == "PUT"]
    assert puts[0]["body"] == {"fields": {"duedate": "2026-12-04"}}


def test_missing_field_is_a_skip(capsys):
    http = FakeHttp({
        ("GET", "/rest/api/3/field"): _Response([]),
        ("GET", "/rest/api/3/issue/HORN-130"): _issue("To Do"),
        ("GET", "/rest/api/3/issue/HORN-130/transitions"): _transitions("In Progress"),
        ("POST", "/rest/api/3/issue/HORN-130/transitions"): (None, 204),
    })
    event = {"name": "create", "payload": {"ref_type": "branch",
                                           "ref": "feat/HORN-130-the-change"}}

    assert jira_sync.main(event, ENV, http=http) == 0
    out = capsys.readouterr()
    assert "start date field not found" in (out.out + out.err)
    assert "skipped" in (out.out + out.err)
    assert not [call for call in http.calls if call["method"] == "PUT"]


def test_the_workflow_wires_the_events_and_the_three_secrets():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "jira.yml")
                        .read_text(encoding="utf-8"))
    # PyYAML reads the `on:` key as True; both spellings are accepted here.
    triggers = wf.get("on") or wf.get(True)
    assert "create" in triggers
    assert set(triggers["pull_request"]["types"]) == {"opened", "reopened", "closed"}
    assert wf["permissions"] == {"contents": "read", "pull-requests": "write"}
    job = wf["jobs"]["sync"]
    text = json.dumps(job)
    for secret in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"):
        assert f"secrets.{secret}" in text, secret
    assert "tools/events/jira_sync.py" in text
