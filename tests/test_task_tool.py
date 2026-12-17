"""`tools/task`: the doctor, the cap, the ship refusals, and the bottom-up land.

The tool is exercised the way the shell runs it: a throwaway repository, a fake `gh`
and a fake `jira` at the front of PATH, each recording every call. The tests assert
the order the tool works in, not only what it prints. The board is not the tool's
business any more: start, ship and land make no Jira call, because the branch, the
pull request and the merge drive `.github/workflows/jira.yml` (Task 2 of the
automation plan).

Run standalone:   python3 tests/test_task_tool.py
Run under pytest: python3 -m pytest tests/test_task_tool.py -q
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "task"

GIT = ["git", "-c", "user.email=tool@example.com", "-c", "user.name=tool",
       "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false"]

GH = r'''#!/usr/bin/env python3
"""A fake gh: every call is logged, and the state file is the answer."""
import json, os, sys

STATE = os.environ["GH_STATE"]
with open(os.environ["GH_LOG"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\n")
state = json.load(open(STATE, encoding="utf-8"))

def save():
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump(state, fh)

def out(value):
    print(json.dumps(value))
    sys.exit(0)

def stop(text, code=1):
    sys.stderr.write(text + "\n")
    sys.exit(code)

args = sys.argv[1:]
if not args:
    stop("fake gh: no arguments")

if args[0] == "pr":
    verb = args[1]
    if verb == "list":
        rows = [p for p in state["prs"].values() if p["state"] == "OPEN"]
        fields = args[args.index("--json") + 1].split(",")
        out([{name: p.get(name) for name in fields} for p in rows])
    if verb == "create":
        head = args[args.index("--head") + 1] if "--head" in args else "head"
        number = str(max([int(n) for n in state["prs"]] + [0]) + 1)
        state["prs"][number] = {"number": int(number), "state": "OPEN",
                                "baseRefName": "main", "headRefName": head,
                                "auto": False, "polls": 0}
        save()
        print("https://github.com/example/horn-workflow/pull/" + number)
        sys.exit(0)
    number = args[2]
    pr = state["prs"][number]
    if verb == "view":
        if pr.get("auto"):
            pr["polls"] = pr.get("polls", 0) + 1
            limit = pr.get("until_merge", state.get("polls_until_merge", 1))
            if pr["polls"] >= limit:
                pr["state"] = "MERGED"
            save()
        fields = args[args.index("--json") + 1].split(",")
        values = {name: pr.get(name) for name in fields}
        values["autoMergeRequest"] = {"enabled": True} if pr.get("auto") else None
        out(values)
    if verb == "checks":
        table = pr.get("checks") or state.get("checks") or {"test": "SUCCESS",
                                                            "proof": "SUCCESS"}
        out([{"name": name, "state": value} for name, value in table.items()])
    if verb == "merge":
        pr["auto"] = True
        pr["polls"] = 0
        save()
        sys.exit(0)
    if verb == "edit":
        if "--base" in args:
            pr["baseRefName"] = args[args.index("--base") + 1]
        save()
        sys.exit(0)
    stop("fake gh: pr " + verb)

if args[0] == "run":
    verb = args[1]
    if verb == "list":
        runs = state.get("runs") or []
        for run in runs:
            if run.get("complete_after") is not None:
                run["polls"] = run.get("polls", 0) + 1
                if run["polls"] >= run["complete_after"]:
                    run["status"] = "completed"
                    run["conclusion"] = run.get("final", "success")
                else:
                    run["status"] = "in_progress"
                    run["conclusion"] = ""
        save()
        out(runs)
    if verb == "view":
        sys.stdout.write(state.get("failed_log", ""))
        sys.exit(0)
    stop("fake gh: run " + verb)

if args[0] == "api":
    rest = args[1:]
    method = "GET"
    if rest and rest[0] == "-X":
        method = rest[1]
        rest = rest[2:]
    path = rest[0]
    if state.get("api_status"):
        stop("HTTP " + str(state["api_status"]) + ": Resource not accessible (fake)")
    if path.endswith("/rulesets"):
        if method == "POST":
            body = json.load(open(rest[rest.index("--input") + 1], encoding="utf-8"))
            body["id"] = len(state["rulesets"]) + 1
            state["rulesets"].append(body)
            save()
            out(body)
        out([{name: r.get(name) for name in ("id", "name", "enforcement")}
             for r in state["rulesets"]])
    if "/rulesets/" in path:
        wanted = int(path.rsplit("/", 1)[1])
        for ruleset in state["rulesets"]:
            if ruleset["id"] == wanted:
                if method == "PUT":
                    ruleset.update(json.load(open(rest[rest.index("--input") + 1],
                                                  encoding="utf-8")))
                    save()
                out(ruleset)
        stop("HTTP 404: Not Found (fake)")
    if method == "PATCH":
        for index, token in enumerate(rest):
            if token == "-F":
                name, _, value = rest[index + 1].partition("=")
                state["repo"][name] = value == "true"
        save()
    out(state["repo"])

stop("fake gh: unsupported " + " ".join(args))
'''

JIRA = r'''#!/usr/bin/env python3
"""A fake jira helper: `show` reports the status, `move` records Done."""
import json, os, sys

STATE = os.environ["JIRA_STATE"]
with open(os.environ["JIRA_LOG"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\n")
state = json.load(open(STATE, encoding="utf-8"))

args = sys.argv[1:]
if args and args[0] == "show":
    status = "Done" if args[1] in state["done"] else "To Do"
    print(args[1] + " | " + status + " | fake issue")
    sys.exit(0)
if args and args[0] == "move":
    if args[2] == "Done" and args[1] not in state["done"]:
        state["done"].append(args[1])
        with open(STATE, "w", encoding="utf-8") as fh:
            json.dump(state, fh)
    print(args[1] + " | " + args[2] + " | fake issue")
    sys.exit(0)
print("fake jira: unsupported " + " ".join(args), file=sys.stderr)
sys.exit(2)
'''


PYTHON_STUB = r'''#!/usr/bin/env python3
"""The project interpreter: logs every call, and `-m pytest` can be made red."""
import os, sys

with open(os.environ["CHECK_LOG"], "a", encoding="utf-8") as fh:
    fh.write(" ".join([sys.argv[0], *sys.argv[1:]]) + "\n")
if sys.argv[1:2] == ["-m"]:
    if os.environ.get("PYTEST_FAIL"):
        print("1 failed in 0.01s")
        sys.exit(1)
    print("1 passed in 0.01s")
    sys.exit(0)
print("preflight: ok (9 rules, 3 tracked files)")
'''


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(0o755)
    return path


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(GIT + list(args), cwd=repo, capture_output=True,
                          text=True, check=True)


def _commit(repo: Path, message: str) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "-m", message)


def _repo(tmp_path: Path, ledger: bool = True) -> Path:
    """A repository whose `origin` is a bare directory, so push and fetch are real."""
    bare = tmp_path / "origin.git"
    subprocess.run(GIT + ["init", "-q", "--bare", str(bare)], capture_output=True,
                   text=True, check=True)
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(GIT + ["init", "-q", "."], cwd=repo, capture_output=True,
                   text=True, check=True)
    (repo / "README.md").write_text("repo\n", encoding="utf-8")
    (repo / ".gitignore").write_text(".superpowers/\n", encoding="utf-8")
    if ledger:
        path = repo / ".superpowers" / "sdd" / "phase3" / "ledger.md"
        path.parent.mkdir(parents=True)
        path.write_text("## 2026-12-02: batch A self-review\n- nothing to fix\n",
                        encoding="utf-8")
    _commit(repo, "HORN-1 chore: seed")
    (repo / "docs").mkdir()
    (repo / "docs" / "github-ruleset.json").write_text(
        (ROOT / "docs" / "github-ruleset.json").read_text(encoding="utf-8"),
        encoding="utf-8")
    (repo / ".github").mkdir()
    (repo / ".github" / "pull_request_template.md").write_text(
        "## What this changes\n\n"
        "<!-- one paragraph: what the change does and why it is needed -->\n"
        "\n## Jira\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--amend", "--no-edit")
    _git(repo, "remote", "add", "origin", str(bare))
    _git(repo, "push", "-q", "origin", "main")
    _git(repo, "config", "core.hooksPath", ".githooks")
    # A rebase run by the tool uses this identity, not the machine's global one.
    _git(repo, "config", "user.email", "tool@example.com")
    _git(repo, "config", "user.name", "tool")
    _git(repo, "config", "commit.gpgsign", "false")
    return repo


def _checks(repo: Path) -> Path:
    """Green stand-ins for the two checks the tool runs; both record the call."""
    _write(repo / "tools" / "check.sh",
           "#!/usr/bin/env bash\n"
           'echo "check.sh ${*:-none} ${HORNFLOW_PYTHON:-none}" >> "$CHECK_LOG"\n'
           "echo 'check: green'\n")
    _write(repo / "tools" / "revert_proof.py",
           "#!/usr/bin/env python3\n"
           "import os\n"
           "open(os.environ['CHECK_LOG'], 'a').write('revert_proof\\n')\n"
           "print('revert_proof: 1 new test, all failed without the change')\n")
    return repo


def _stubs(tmp_path: Path) -> Path:
    stubs = tmp_path / "stubs"
    _write(stubs / "gh", GH)
    _write(stubs / "jira", JIRA)
    _write(stubs / "google-chrome", "#!/usr/bin/env python3\n")
    # The project interpreter: every call is logged, and `-m pytest` is the one
    # command a test can make fail (PYTEST_FAIL=1).
    _write(stubs / "stub-python", PYTHON_STUB)
    return stubs


def _state(tmp_path: Path, prs: dict | None = None, polls: int = 1,
           checks: dict | None = None, **extra) -> Path:
    state = {"repo": {"allow_auto_merge": False, "delete_branch_on_merge": False},
             "rulesets": [], "prs": prs or {}, "polls_until_merge": polls,
             "checks": checks or {"test": "SUCCESS", "proof": "SUCCESS"}}
    state.update(extra)
    path = tmp_path / "gh_state.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    return path


def _settings(tmp_path: Path) -> Path:
    path = tmp_path / "cline_mcp_settings.json"
    path.write_text(json.dumps({"mcpServers": {"atlassian": {"env": {
        "JIRA_URL": "https://example.atlassian.net",
        "JIRA_USERNAME": "owner@example.com",
        "JIRA_API_TOKEN": "not-a-real-token"}}}}), encoding="utf-8")
    return path


def _mcp_settings(tmp_path: Path, servers: dict) -> Path:
    path = tmp_path / "mcp_servers.json"
    path.write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")
    return path


def _env(tmp_path: Path, stubs: Path, state: Path) -> dict[str, str]:
    jira_state = tmp_path / "jira_state.json"
    jira_state.write_text(json.dumps({"done": []}), encoding="utf-8")
    env = dict(os.environ)
    env.update({
        "PATH": f"{stubs}{os.pathsep}{env['PATH']}",
        "GH_STATE": str(state),
        "GH_LOG": str(tmp_path / "gh.log"),
        "JIRA_STATE": str(jira_state),
        "JIRA_LOG": str(tmp_path / "jira.log"),
        "CHECK_LOG": str(tmp_path / "checks.log"),
        "HORNFLOW_CLINE_SETTINGS": str(_settings(tmp_path)),
        "HORNFLOW_MCP_SETTINGS": str(_settings(tmp_path)),
        "HORNFLOW_PYTHON": str(stubs / "stub-python"),
        "HORNFLOW_TASK_POLL_DELAY": "0",
    })
    return env


def _run(where: Path, args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), *args], cwd=where,
                          capture_output=True, text=True, env=env)


def _calls(path: Path) -> list[list[str]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def _open_prs(count: int) -> dict:
    return {str(n): {"number": n, "state": "OPEN", "baseRefName": "main",
                     "headRefName": f"feat/HORN-{n}-x", "auto": False, "polls": 0}
            for n in range(1, count + 1)}


def test_start_refuses_above_the_open_pr_cap(tmp_path):
    repo = _repo(tmp_path)
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path, prs=_open_prs(5)))

    result = _run(repo, ["start", "HORN-131", "feat", "example"], env)

    assert result.returncode != 0
    assert "limit 4" in result.stdout + result.stderr
    assert not (tmp_path / "horn-HORN-131").exists()
    assert _git(repo, "branch", "--list", "feat/HORN-131-example").stdout.strip() == ""


def _task_worktree(tmp_path: Path, key: str, subject: str,
                   files: dict[str, str] | None = None) -> tuple[Path, Path]:
    repo = _checks(_repo(tmp_path))
    _commit(repo, "HORN-1 chore: the check scripts")
    branch = f"feat/{key}-example"
    _git(repo, "branch", branch, "main")
    worktree = tmp_path / f"horn-{key}"
    _git(repo, "worktree", "add", "-q", str(worktree), branch)
    for name, text in (files or {"change.txt": "change\n"}).items():
        path = worktree / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _commit(worktree, subject)
    return repo, worktree


def test_ship_refuses_a_subject_for_another_task(tmp_path):
    repo, worktree = _task_worktree(tmp_path, "HORN-131", "HORN-999 feat: another task")
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))

    result = _run(worktree, ["ship"], env)

    assert result.returncode != 0
    output = result.stdout + result.stderr
    assert "HORN-131" in output and "HORN-999" in output
    assert not (tmp_path / "checks.log").exists(), "the check ran before the refusal"


def test_ship_refuses_a_dirty_tree(tmp_path):
    repo, worktree = _task_worktree(tmp_path, "HORN-131", "HORN-131 feat: the change")
    (worktree / "change.txt").write_text("uncommitted\n", encoding="utf-8")
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))

    result = _run(worktree, ["ship"], env)

    assert result.returncode != 0
    assert "clean" in (result.stdout + result.stderr)
    assert not (tmp_path / "checks.log").exists(), "the check ran before the refusal"


def test_ship_preflights_and_runs_only_the_changed_test_files(tmp_path):
    """The push runs what this branch changed, and no full local check."""
    repo, worktree = _task_worktree(
        tmp_path, "HORN-131", "HORN-131 feat: the change",
        {"tests/test_example.py": "def test_x():\n    assert True\n",
         "tests/test_other.py": "def test_y():\n    assert True\n",
         "hornflow/thing.py": "VALUE = 1\n"})
    # only one of the two test files is this branch's change
    (worktree / "tests" / "test_other.py").unlink()
    _commit(worktree, "HORN-131 feat: the change")
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))

    result = _run(worktree, ["ship"], env)

    assert result.returncode == 0, result.stdout + result.stderr
    calls = (tmp_path / "checks.log").read_text(encoding="utf-8").splitlines()
    assert calls[0].endswith("tools/preflight.py"), calls
    assert calls[1].endswith("-m pytest tests/test_example.py -x -q"), calls
    assert not [call for call in calls if "check.sh" in call], calls


def test_ship_preflights_only_when_no_test_file_changed(tmp_path):
    repo, worktree = _task_worktree(tmp_path, "HORN-131", "HORN-131 docs: the note")
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))

    result = _run(worktree, ["ship"], env)

    assert result.returncode == 0, result.stdout + result.stderr
    calls = (tmp_path / "checks.log").read_text(encoding="utf-8").splitlines()
    assert [call.endswith("tools/preflight.py") for call in calls] == [True], calls
    assert "no test file changed" in result.stdout
    created = [call for call in _calls(tmp_path / "gh.log") if call[:2] == ["pr", "create"]]
    assert len(created) == 1, "the pull request was not opened"


def test_ship_refuses_when_a_changed_test_fails(tmp_path):
    repo, worktree = _task_worktree(
        tmp_path, "HORN-131", "HORN-131 feat: the change",
        {"tests/test_example.py": "def test_x():\n    assert False\n"})
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))
    env["PYTEST_FAIL"] = "1"

    result = _run(worktree, ["ship"], env)

    assert result.returncode != 0
    assert not [call for call in _calls(tmp_path / "gh.log")
                if call[:2] == ["pr", "create"]], "the PR opened after a red test"


def test_ship_checks_with_the_primary_interpreter(tmp_path):
    """A task worktree has no venv; the checks need the primary one."""
    repo, worktree = _task_worktree(tmp_path, "HORN-131", "HORN-131 feat: the change")
    venv = repo / ".venv" / "bin" / "python3"
    venv.parent.mkdir(parents=True)
    _write(venv, PYTHON_STUB)
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))
    env.pop("HORNFLOW_PYTHON")

    result = _run(worktree, ["ship"], env)

    assert result.returncode == 0, result.stdout + result.stderr
    logged = (tmp_path / "checks.log").read_text(encoding="utf-8").splitlines()
    assert logged[0].split()[0] == str(venv), "the checks did not get the primary interpreter"
    created = [call for call in _calls(tmp_path / "gh.log") if call[:2] == ["pr", "create"]]
    assert len(created) == 1, "the pull request was not opened"
    assert _calls(tmp_path / "jira.log") == [], "ship still moves the board itself"


def test_ship_updates_the_open_pull_request_instead_of_failing(tmp_path):
    """A second ship after a fix must update the PR, not open a second one."""
    repo, worktree = _task_worktree(tmp_path, "HORN-131", "HORN-131 feat: the change")
    prs = {"7": {"number": 7, "state": "OPEN", "baseRefName": "main",
                 "headRefName": "feat/HORN-131-example", "auto": False, "polls": 0,
                 "url": "https://github.com/example/horn-workflow/pull/7"}}
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path, prs=prs))

    result = _run(worktree, ["ship"], env)

    assert result.returncode == 0, result.stdout + result.stderr
    calls = _calls(tmp_path / "gh.log")
    assert not [call for call in calls if call[:2] == ["pr", "create"]]
    edited = [call for call in calls if call[:2] == ["pr", "edit"]]
    assert edited and edited[0][2] == "7"
    assert "pull/7" in result.stdout


def test_ship_returns_before_the_run_ends(tmp_path):
    """Ship starts one watcher and returns; the watcher owns the status file."""
    repo, worktree = _task_worktree(
        tmp_path, "HORN-131", "HORN-131 feat: the change")
    runs = [{"databaseId": 77, "workflowName": "checks",
             "headBranch": "feat/HORN-131-example", "status": "in_progress",
             "conclusion": "", "complete_after": 3, "final": "success"}]
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path, runs=runs))
    env["HORNFLOW_CI_WATCH_SLEEP"] = "0.2"

    started = time.time()
    result = _run(worktree, ["ship"], env)
    elapsed = time.time() - started

    assert result.returncode == 0, result.stdout + result.stderr
    status = repo / ".superpowers" / "ci" / "1.status"
    assert status.is_file(), "ship did not leave a status file"
    assert status.read_text(encoding="utf-8").strip() in ("pending", "success")
    assert elapsed < 5, "ship waited for the run"
    deadline = time.time() + 5
    while time.time() < deadline and status.read_text(encoding="utf-8").strip() != "success":
        time.sleep(0.1)
    assert status.read_text(encoding="utf-8").strip() == "success"


def test_status_prints_each_open_pr(tmp_path):
    repo = _repo(tmp_path)
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path, prs=_open_prs(3)))
    ci = repo / ".superpowers" / "ci"
    ci.mkdir(parents=True)
    (ci / "1.status").write_text("success\n", encoding="utf-8")
    (ci / "2.status").write_text("failure: test, proof\n", encoding="utf-8")

    result = _run(repo, ["status"], env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "#1 success" in result.stdout
    assert "#2 failure: test, proof" in result.stdout
    assert "#3 pending (no watcher)" in result.stdout


def test_start_ship_and_land_never_call_jira(tmp_path):
    """The workflow owns the four transitions; the tool needs no Jira helper."""
    repo, worktree = _task_worktree(tmp_path, "HORN-131", "HORN-131 feat: the change")
    stubs = _stubs(tmp_path)
    env = _env(tmp_path, stubs, _state(tmp_path))
    (stubs / "jira").unlink()

    started = _run(repo, ["doctor", "--fix"], env)
    assert started.returncode == 0, started.stdout + started.stderr
    started = _run(repo, ["start", "HORN-132", "feat", "example"], env)
    assert started.returncode == 0, started.stdout + started.stderr
    assert _calls(tmp_path / "jira.log") == []


def test_start_does_not_require_cline_jira_credentials(tmp_path):
    repo = _repo(tmp_path)
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))
    env["HORNFLOW_CLINE_SETTINGS"] = str(tmp_path / "missing-settings.json")

    fixed = _run(repo, ["doctor", "--fix"], env)
    assert fixed.returncode == 0, fixed.stdout + fixed.stderr
    assert "WARN jira:" in fixed.stdout
    started = _run(repo, ["start", "HORN-132", "feat", "example"], env)
    assert started.returncode == 0, started.stdout + started.stderr
    assert _calls(tmp_path / "jira.log") == []


def _stack(tmp_path: Path, *, ledger: bool = True) -> tuple[Path, Path, Path]:
    """Two tasks, the second built on the first: a two-deep stack."""
    repo = _checks(_repo(tmp_path, ledger=ledger))
    _commit(repo, "HORN-1 chore: the check scripts")
    _git(repo, "branch", "feat/HORN-131-a", "main")
    first = tmp_path / "horn-HORN-131"
    _git(repo, "worktree", "add", "-q", str(first), "feat/HORN-131-a")
    (first / "a.txt").write_text("a\n", encoding="utf-8")
    _commit(first, "HORN-131 feat: a")
    _git(first, "push", "-q", "origin", "feat/HORN-131-a")
    _git(repo, "branch", "feat/HORN-132-b", "feat/HORN-131-a")
    second = tmp_path / "horn-HORN-132"
    _git(repo, "worktree", "add", "-q", str(second), "feat/HORN-132-b")
    (second / "b.txt").write_text("b\n", encoding="utf-8")
    _commit(second, "HORN-132 feat: b")
    _git(second, "push", "-q", "origin", "feat/HORN-132-b")
    return repo, first, second


def _stack_state(tmp_path: Path, until_merge: dict) -> Path:
    prs = {
        "131": {"number": 131, "state": "OPEN", "baseRefName": "main",
                "headRefName": "feat/HORN-131-a", "auto": False, "polls": 0,
                "until_merge": until_merge["131"]},
        "132": {"number": 132, "state": "OPEN", "baseRefName": "feat/HORN-131-a",
                "headRefName": "feat/HORN-132-b", "auto": False, "polls": 0,
                "until_merge": until_merge["132"]},
    }
    return _state(tmp_path, prs=prs)


def test_land_orders_a_two_deep_stack_bottom_up_and_resumes(tmp_path):
    repo, first, second = _stack(tmp_path)
    env = _env(tmp_path, _stubs(tmp_path), _stack_state(tmp_path, {"131": 1, "132": 99}))

    interrupted = _run(repo, ["land", "--batch", "132", "131"], env)

    assert interrupted.returncode != 0
    assert "re-run" in (interrupted.stdout + interrupted.stderr)
    first_calls = _calls(tmp_path / "gh.log")
    merges = [call[2] for call in first_calls if call[:2] == ["pr", "merge"]]
    assert merges == ["131", "132"], "the batch did not merge bottom-up"
    edits = [call[2] for call in first_calls if call[:2] == ["pr", "edit"]]
    assert edits == ["132"], "only the stacked PR changes its base"
    assert first_calls.index(["pr", "edit", "132", "--base", "main"]) < \
        first_calls.index(["pr", "merge", "132", "--auto", "--squash"]), \
        "132 was merged before its base changed"
    assert not first.exists(), "the merged worktree survived"
    assert second.exists(), "the worktree of an unmerged PR was removed"
    done = json.loads((tmp_path / "jira_state.json").read_text(encoding="utf-8"))["done"]
    assert done == [], "land still moves the board itself"
    assert not (tmp_path / "checks.log").exists(), \
        "land still runs the local full check or the proof"

    state = json.loads((tmp_path / "gh_state.json").read_text(encoding="utf-8"))
    state["prs"]["132"]["until_merge"] = 2       # one view in the resume, one poll
    state["prs"]["132"]["polls"] = 0
    (tmp_path / "gh_state.json").write_text(json.dumps(state), encoding="utf-8")
    (tmp_path / "gh.log").unlink()

    finished = _run(repo, ["land", "--batch", "132", "131"], env)

    assert finished.returncode == 0, finished.stdout + finished.stderr
    calls = _calls(tmp_path / "gh.log")
    merges = [call[2] for call in calls if call[:2] == ["pr", "merge"]]
    assert merges == ["132"], "the resumed run re-armed a merged PR"
    assert not second.exists(), "a merged worktree survived the resume"
    parent = _git(repo, "rev-parse", "origin/feat/HORN-132-b~1").stdout.strip()
    main_tip = _git(repo, "rev-parse", "origin/main").stdout.strip()
    assert parent == main_tip, "132 was not rebased onto main before it merged"
    done = json.loads((tmp_path / "jira_state.json").read_text(encoding="utf-8"))["done"]
    assert done == [], "the resumed land moved the board itself"
    assert not (tmp_path / "checks.log").exists(), "the resumed run repeated the checks"
    handoff = (repo / "HANDOFF.md").read_text(encoding="utf-8")
    assert "Open pull requests" in handoff and "Next task" in handoff


def test_land_refuses_a_pr_whose_proof_failed(tmp_path):
    """CI is the gate: a failed proof check is refused before anything is armed."""
    repo, first, second = _stack(tmp_path)
    prs = {"131": {"number": 131, "state": "OPEN", "baseRefName": "main",
                   "headRefName": "feat/HORN-131-a", "auto": False, "polls": 0},
           "132": {"number": 132, "state": "OPEN", "baseRefName": "feat/HORN-131-a",
                   "headRefName": "feat/HORN-132-b", "auto": False, "polls": 0}}
    env = _env(tmp_path, _stubs(tmp_path),
               _state(tmp_path, prs=prs,
                      checks={"test": "SUCCESS", "proof": "FAILURE"}))

    result = _run(repo, ["land", "--batch", "131", "132"], env)

    assert result.returncode != 0
    assert "proof failed" in result.stdout + result.stderr
    calls = _calls(tmp_path / "gh.log")
    assert not [call for call in calls if call[:2] == ["pr", "merge"]]


def test_land_refuses_without_a_batch_self_review(tmp_path):
    """The ledger is the memory of the batch; land will not run without it."""
    repo, first, second = _stack(tmp_path, ledger=False)
    env = _env(tmp_path, _stubs(tmp_path), _stack_state(tmp_path, {"131": 1, "132": 1}))

    result = _run(repo, ["land", "--batch", "131", "132"], env)

    assert result.returncode != 0
    assert "self-review" in result.stdout + result.stderr
    assert not [call for call in _calls(tmp_path / "gh.log")
                if call[:2] == ["pr", "merge"]]


def test_land_can_remove_the_worktree_it_runs_in(tmp_path):
    """The batch tip is where the checks run, so land often runs beside its own PR."""
    repo, first, second = _stack(tmp_path)
    env = _env(tmp_path, _stubs(tmp_path), _stack_state(tmp_path, {"131": 1, "132": 1}))

    finished = _run(second, ["land", "--batch", "132", "131"], env)

    assert finished.returncode == 0, finished.stdout + finished.stderr
    assert not first.exists() and not second.exists()
    assert (repo / "HANDOFF.md").exists(), "the handoff was written in a removed tree"


def test_ci_log_prints_the_failing_test_ids_and_the_log_tail(tmp_path):
    """The failing run is on GitHub; ci-log brings the ids and the last lines."""
    repo = _repo(tmp_path)
    log = "\n".join([
        "2026-12-02T10:00:00.0Z ##[group]Run python3 -m pytest tests/ -q",
        "2026-12-02T10:00:01.0Z FAILED tests/test_ship.py::test_a - assert 1 == 2",
        "2026-12-02T10:00:02.0Z FAILED tests/test_ship.py::test_b[case-1] - KeyError: 'x'",
        "2026-12-02T10:00:03.0Z 2 failed, 24 passed in 3.10s",
    ])
    prs = {"117": {"number": 117, "state": "OPEN", "baseRefName": "main",
                   "headRefName": "feat/HORN-131-example", "headRefOid": "aaa111",
                   "auto": False, "polls": 0}}
    env = _env(tmp_path, _stubs(tmp_path),
               _state(tmp_path, prs=prs,
                      runs=[{"databaseId": 42, "conclusion": "failure",
                             "workflowName": "checks", "headBranch": "feat/HORN-131-example",
                             "headSha": "aaa111", "createdAt": "2026-12-02T10:00:00Z"}],
                      failed_log=log))

    result = _run(repo, ["ci-log", "117"], env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "tests/test_ship.py::test_a" in result.stdout
    assert "tests/test_ship.py::test_b[case-1]" in result.stdout
    assert "2 failed, 24 passed" in result.stdout
    calls = _calls(tmp_path / "gh.log")
    assert ["run", "view", "42", "--log-failed"] in calls, calls
    listing = [call for call in calls if call[:2] == ["run", "list"]]
    assert listing and "--branch" not in listing[0], \
        f"the run list is filtered by branch, which answered nothing: {listing}"


def test_ci_log_ignores_a_red_run_of_another_commit(tmp_path):
    """Another branch's red run is not this pull request's answer; the head's is."""
    repo = _repo(tmp_path)
    prs = {"120": {"number": 120, "state": "OPEN", "baseRefName": "main",
                   "headRefName": "feat/HORN-131-example", "headRefOid": "aaa111",
                   "auto": False, "polls": 0}}
    env = _env(tmp_path, _stubs(tmp_path),
               _state(tmp_path, prs=prs,
                      runs=[{"databaseId": 41, "conclusion": "failure",
                             "headBranch": "feat/HORN-999-other", "headSha": "ccc333"},
                            {"databaseId": 50, "conclusion": "success",
                             "headBranch": "feat/HORN-131-example", "headSha": "aaa111"}],
                      failed_log="FAILED tests/test_x.py::test_y - boom\n"))

    result = _run(repo, ["ci-log", "120"], env)

    assert result.returncode == 0, result.stdout + result.stderr
    calls = _calls(tmp_path / "gh.log")
    assert ["run", "view", "50", "--log-failed"] in calls, calls
    assert not [call for call in calls if call == ["run", "view", "41", "--log-failed"]]


def test_ci_log_says_so_when_the_branch_has_no_run(tmp_path):
    repo = _repo(tmp_path)
    prs = {"118": {"number": 118, "state": "OPEN", "baseRefName": "main",
                   "headRefName": "feat/HORN-132-example", "headRefOid": "bbb222",
                   "auto": False, "polls": 0}}
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path, prs=prs, runs=[]))

    result = _run(repo, ["ci-log", "118"], env)

    assert result.returncode != 0
    assert "no run" in result.stdout + result.stderr


def test_doctor_reports_what_is_missing_without_fix(tmp_path):
    repo = _repo(tmp_path)
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))

    result = _run(repo, ["doctor"], env)

    assert result.returncode == 1
    output = result.stdout
    assert "FAIL github: allow_auto_merge" in output
    assert "FAIL ruleset" in output
    assert "OK   hooks: core.hooksPath=.githooks" in output
    assert "not-a-real-token" not in output + result.stderr


def test_doctor_warns_for_each_enabled_server(tmp_path):
    repo = _repo(tmp_path)
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))
    env["HORNFLOW_MCP_SETTINGS"] = str(_mcp_settings(tmp_path, {
        "github": {"env": {"GITHUB_TOKEN": "SECRET123"}},
        "atlassian": {"disabled": False},
        "browser": {"disabled": True},
    }))

    result = _run(repo, ["doctor"], env)

    output = result.stdout
    assert "WARN mcp: github is on (its tools load into every request; off unless needed)" \
        in output
    assert "WARN mcp: atlassian is on" in output
    assert "WARN mcp: browser" not in output


def test_doctor_is_quiet_for_disabled_servers(tmp_path):
    repo = _repo(tmp_path)
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))
    env["HORNFLOW_MCP_SETTINGS"] = str(_mcp_settings(tmp_path, {
        "github": {"disabled": True},
        "atlassian": {"disabled": True},
    }))

    result = _run(repo, ["doctor"], env)

    assert "mcp:" not in result.stdout


def test_doctor_never_prints_server_env_values(tmp_path):
    repo = _repo(tmp_path)
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))
    env["HORNFLOW_MCP_SETTINGS"] = str(_mcp_settings(tmp_path, {
        "github": {"env": {"GITHUB_TOKEN": "SECRET123", "OTHER": "SECRET123"}},
    }))

    result = _run(repo, ["doctor"], env)

    assert "SECRET123" not in result.stdout + result.stderr


def test_doctor_survives_a_missing_settings_file(tmp_path):
    repo = _repo(tmp_path)
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))
    env["HORNFLOW_MCP_SETTINGS"] = str(tmp_path / "no_such_settings.json")

    result = _run(repo, ["doctor"], env)

    assert "OK   mcp: no settings found" in result.stdout
    assert "Traceback" not in result.stderr


def test_doctor_fix_patches_the_repo_and_creates_the_ruleset_once(tmp_path):
    repo = _repo(tmp_path)
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path))

    first = _run(repo, ["doctor", "--fix"], env)

    assert first.returncode == 0, first.stdout + first.stderr
    assert "FAIL" not in first.stdout
    calls = _calls(tmp_path / "gh.log")
    patches = [call for call in calls if "-X" in call and "PATCH" in call]
    posts = [call for call in calls if "-X" in call and "POST" in call]
    assert len(patches) == 1
    assert "allow_auto_merge=true" in patches[0]
    assert "delete_branch_on_merge=true" in patches[0]
    assert len(posts) == 1
    assert posts[0][-1].endswith("docs/github-ruleset.json")

    second = _run(repo, ["doctor", "--fix"], env)

    assert second.returncode == 0, second.stdout + second.stderr
    again = _calls(tmp_path / "gh.log")
    assert len([call for call in again if "-X" in call and "PATCH" in call]) == 1
    assert len([call for call in again if "-X" in call and "POST" in call]) == 1


def test_a_github_refusal_is_shown_and_not_swallowed(tmp_path):
    repo = _repo(tmp_path)
    state = _state(tmp_path)
    data = json.loads(state.read_text(encoding="utf-8"))
    data["api_status"] = 403
    state.write_text(json.dumps(data), encoding="utf-8")
    env = _env(tmp_path, _stubs(tmp_path), state)

    result = _run(repo, ["doctor", "--fix"], env)

    assert result.returncode != 0
    assert "HTTP 403" in result.stdout + result.stderr
    assert "admin" in (result.stdout + result.stderr)


def test_doctor_fix_adds_a_new_required_check_to_the_live_ruleset(tmp_path):
    """The file gained `proof`: the live ruleset must follow, not stay at `test`."""
    repo = _repo(tmp_path)
    state = _state(tmp_path)
    data = json.loads(state.read_text(encoding="utf-8"))
    data["rulesets"] = [{"id": 1, "name": "main: CI must pass", "target": "branch",
                         "enforcement": "active",
                         "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"],
                                                     "exclude": []}},
                         "rules": [{"type": "required_status_checks",
                                    "parameters": {"strict_required_status_checks_policy": False,
                                                   "required_status_checks": [
                                                       {"context": "test"}]}}]}]
    state.write_text(json.dumps(data), encoding="utf-8")
    env = _env(tmp_path, _stubs(tmp_path), state)

    stale = _run(repo, ["doctor"], env)
    assert stale.returncode == 1
    assert "is missing proof" in stale.stdout

    fixed = _run(repo, ["doctor", "--fix"], env)

    assert fixed.returncode == 0, fixed.stdout + fixed.stderr
    calls = _calls(tmp_path / "gh.log")
    puts = [call for call in calls if "-X" in call and "PUT" in call]
    assert len(puts) == 1, "the live ruleset was not updated"
    after = json.loads(state.read_text(encoding="utf-8"))["rulesets"][0]
    contexts = {check["context"] for rule in after["rules"]
                for check in rule["parameters"]["required_status_checks"]}
    assert contexts == {"test", "proof"}

    second = _run(repo, ["doctor", "--fix"], env)
    assert second.returncode == 0
    assert len([call for call in _calls(tmp_path / "gh.log")
                if "-X" in call and "PUT" in call]) == 1, "a second fix pushed again"


def test_the_ruleset_file_records_the_owner_choices():
    body = json.loads((ROOT / "docs" / "github-ruleset.json").read_text(encoding="utf-8"))

    assert body["name"] == "main: CI must pass"
    assert body["target"] == "branch" and body["enforcement"] == "active"
    assert body["conditions"]["ref_name"]["include"] == ["~DEFAULT_BRANCH"]
    rule = body["rules"][0]
    assert rule["type"] == "required_status_checks"
    assert rule["parameters"]["strict_required_status_checks_policy"] is False
    assert rule["parameters"]["required_status_checks"] == [{"context": "test"},
                                                            {"context": "proof"}]
    assert body["bypass_actors"] == [{"actor_id": 5, "actor_type": "RepositoryRole",
                                      "bypass_mode": "always"}]


if __name__ == "__main__":  # pragma: no cover - manual run helper
    sys.exit(subprocess.call([sys.executable, "-m", "pytest", __file__, "-q"]))


def test_ship_gives_the_changed_tests_300_seconds():
    """The UI branches change several slow test files; 60 s refused every one.

    The message is formatted from the constant, so the number a refusal prints is
    the number the run used.
    """
    text = (ROOT / "tools" / "task").read_text(encoding="utf-8")
    assert "SHIP_TESTS_TIMEOUT = 300" in text
    assert "took longer than {SHIP_TESTS_TIMEOUT} s" in text


def _stack_with_tips(tmp_path: Path, until_merge: dict) -> tuple[Path, Path, Path, str]:
    """The two-deep stack, with both pull requests reporting their head commits."""
    repo, first, second = _stack(tmp_path)
    tip_131 = _git(second, "rev-parse", "HEAD~1").stdout.strip()
    prs = {
        "131": {"number": 131, "state": "OPEN", "baseRefName": "main",
                "headRefName": "feat/HORN-131-a", "auto": False, "polls": 0,
                "headRefOid": tip_131, "until_merge": until_merge["131"]},
        "132": {"number": 132, "state": "OPEN", "baseRefName": "feat/HORN-131-a",
                "headRefName": "feat/HORN-132-b", "auto": False, "polls": 0,
                "headRefOid": _git(second, "rev-parse", "HEAD").stdout.strip(),
                "until_merge": until_merge["132"]},
    }
    return repo, first, second, str(_state(tmp_path, prs=prs))


def test_land_rebases_a_stacked_pr_after_its_base_branch_is_gone(tmp_path):
    """T15: the squash merge takes the base branch with it, and the stack still lands.

    GitHub arms auto-merge on both, merges the bottom, and the branch named by the
    top's base is deleted by the merge.  `rebase --onto` needs the cut point, so the
    tip the pull request reported before the merge is the fallback.
    """
    repo, first, second, state = _stack_with_tips(tmp_path, {"131": 1, "132": 99})
    env = _env(tmp_path, _stubs(tmp_path), Path(state))

    stopped = _run(repo, ["land", "--batch", "131", "132"], env)
    assert stopped.returncode != 0 and "re-run" in (stopped.stdout + stopped.stderr)

    # The merge removed the base branch, locally and remotely: nothing names it now.
    _git(repo, "push", "-q", "origin", "--delete", "feat/HORN-131-a")
    gone = subprocess.run(GIT + ["rev-parse", "--verify", "--quiet",
                                 "origin/feat/HORN-131-a"],
                          cwd=repo, capture_output=True, text=True)
    assert gone.returncode != 0, "the base branch is still there"

    data = json.loads(Path(state).read_text(encoding="utf-8"))
    data["prs"]["131"]["state"] = "MERGED"
    data["prs"]["132"]["until_merge"] = 1
    Path(state).write_text(json.dumps(data), encoding="utf-8")

    finished = _run(repo, ["land", "--batch", "131", "132"], env)

    assert finished.returncode == 0, finished.stdout + finished.stderr
    parent = _git(repo, "rev-parse", "origin/feat/HORN-132-b~1").stdout.strip()
    main_tip = _git(repo, "rev-parse", "origin/main").stdout.strip()
    assert parent == main_tip, "the stacked branch did not replay onto main alone"
    files = _git(repo, "diff", "--name-only", f"{main_tip}..origin/feat/HORN-132-b").stdout
    assert files.split() == ["b.txt"], f"the rebase replayed commits of the base: {files}"


def test_land_stops_on_a_conflict_and_names_the_file(tmp_path):
    """T15: a stacked rebase that cannot apply stops with the file names, aborted."""
    repo = _checks(_repo(tmp_path))
    _commit(repo, "HORN-1 chore: the check scripts")
    _git(repo, "branch", "feat/HORN-141-a", "main")
    first = tmp_path / "horn-HORN-141"
    _git(repo, "worktree", "add", "-q", str(first), "feat/HORN-141-a")
    (first / "a.txt").write_text("one\n", encoding="utf-8")
    _commit(first, "HORN-141 feat: the first cut")
    _git(first, "push", "-q", "origin", "feat/HORN-141-a")
    tip = _git(first, "rev-parse", "HEAD").stdout.strip()

    _git(repo, "branch", "feat/HORN-142-b", "feat/HORN-141-a")
    second = tmp_path / "horn-HORN-142"
    _git(repo, "worktree", "add", "-q", str(second), "feat/HORN-142-b")
    (second / "a.txt").write_text("two, from the stack\n", encoding="utf-8")
    _commit(second, "HORN-142 feat: the stacked cut")
    _git(second, "push", "-q", "origin", "feat/HORN-142-b")

    # Main moves the same file while the stack waits: the replay cannot apply.
    (repo / "a.txt").write_text("two, from main\n", encoding="utf-8")
    _commit(repo, "HORN-100 chore: main moves a.txt")
    _git(repo, "push", "-q", "origin", "main")

    prs = {
        "141": {"number": 141, "state": "OPEN", "baseRefName": "main",
                "headRefName": "feat/HORN-141-a", "auto": False, "polls": 0,
                "headRefOid": tip, "until_merge": 1},
        "142": {"number": 142, "state": "OPEN", "baseRefName": "feat/HORN-141-a",
                "headRefName": "feat/HORN-142-b", "auto": False, "polls": 0,
                "headRefOid": _git(second, "rev-parse", "HEAD").stdout.strip(),
                "until_merge": 1},
    }
    env = _env(tmp_path, _stubs(tmp_path), _state(tmp_path, prs=prs))

    stopped = _run(repo, ["land", "--batch", "141", "142"], env)

    said = stopped.stdout + stopped.stderr
    assert stopped.returncode != 0
    assert "conflicts in" in said and "a.txt" in said, said
    status = _git(second, "status", "--porcelain").stdout.strip()
    assert status == "", f"the failed rebase was left in the worktree: {status}"


def test_every_case_the_bem_workflow_offers_is_dispatchable_from_the_tool():
    """A case CI can run and the laptop cannot ask for is a case nobody runs."""
    import ast
    import re

    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    cases = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "BEM_CASES":
            cases = set(ast.literal_eval(node.value))
    assert cases, "tools/task names no BEM_CASES tuple"

    workflow = (ROOT / ".github" / "workflows" / "bem.yml").read_text(encoding="utf-8")
    options = re.search(r"options:\n((?:          - [a-z0-9.-]+\n)+)", workflow)
    assert options, "bem.yml lists no case options"
    offered = set(re.findall(r"          - ([a-z0-9.-]+)", options.group(1)))

    assert offered - cases == set(), (
        "bem.yml offers cases `tools/task remote` refuses: "
        + ", ".join(sorted(offered - cases)))
