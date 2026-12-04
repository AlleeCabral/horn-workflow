"""The 3-D check button: the owner's own gh login, no token, and a way out.

The app starts a GitHub run through the `gh` the owner is already logged in with,
so these tests put a fake `gh` on PATH: no credential is read, no network is
touched, and what is asserted is the exact argv and the exact sentence a reader
sees (owner decision, T16).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.app.actions import ApiError, AppActions          # noqa: E402
from hornflow.app.server import _Handler                       # noqa: E402

FAKE = r"""#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_GH_CALLS"
case "$1 $2" in
    "auth status") exit "${FAKE_GH_AUTH:-0}" ;;
    "run list"*)
        if [ -f "$FAKE_GH_DISPATCHED" ]; then printf '%s\n' "$FAKE_GH_RUNS"
        else printf '[]\n'; fi ;;
    "workflow run")
        if [ "${FAKE_GH_DISPATCH:-0}" != "0" ]; then exit 1; fi
        : > "$FAKE_GH_DISPATCHED"
        exit 0 ;;
esac
exit 0
"""

RUN = {"databaseId": 12345, "status": "queued", "conclusion": None,
       "url": "https://github.com/AlleeCabral/horn-workflow/actions/runs/12345"}


def _actions(tmp_path, monkeypatch, *, auth=0, runs=None, dispatch=0, running=False):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    gh = bindir / "gh"
    gh.write_text(FAKE, encoding="utf-8")
    gh.chmod(0o755)
    calls = tmp_path / "calls.txt"
    calls.write_text("", encoding="utf-8")
    dispatched = tmp_path / "dispatched"
    if running:
        dispatched.write_text("", encoding="utf-8")
    monkeypatch.setenv("PATH", os.pathsep.join([str(bindir), os.environ["PATH"]]))
    monkeypatch.setenv("FAKE_GH_CALLS", str(calls))
    monkeypatch.setenv("FAKE_GH_AUTH", str(auth))
    monkeypatch.setenv("FAKE_GH_RUNS", json.dumps(runs if runs is not None else [RUN]))
    monkeypatch.setenv("FAKE_GH_DISPATCH", str(dispatch))
    monkeypatch.setenv("FAKE_GH_DISPATCHED", str(dispatched))
    params = tmp_path / "params"
    params.mkdir()
    shutil.copy(ROOT / "params" / "horn_jbl_1200b.yaml", params / "horn_jbl_1200b.yaml")
    return AppActions(project_root=tmp_path,
                      base_definition=params / "horn_jbl_1200b.yaml"), calls


def test_it_starts_the_check_with_the_owners_own_gh_login(tmp_path, monkeypatch):
    actions, calls = _actions(tmp_path, monkeypatch)

    out = actions.start_check3d()

    assert out["started"] is True
    assert out["state"] == "queued"
    assert out["run"]["url"].endswith("12345")
    used = calls.read_text(encoding="utf-8")
    assert "workflow run bem.yml -f case=mouth-ground --ref main" in used
    assert "auth status" in used


def test_a_logged_out_gh_shows_the_exact_command_and_starts_nothing(tmp_path, monkeypatch):
    actions, calls = _actions(tmp_path, monkeypatch, auth=1)

    out = actions.start_check3d()

    assert out["started"] is False
    assert out["state"] == "login_required"
    assert out["command"] == "tools/task remote mouth-ground"
    assert "workflow run" not in calls.read_text(encoding="utf-8")


def test_a_running_check_is_not_started_twice(tmp_path, monkeypatch):
    actions, calls = _actions(tmp_path, monkeypatch, runs=[dict(RUN, status="in_progress")],
                              running=True)

    out = actions.start_check3d()

    assert out["started"] is False
    assert out["state"] == "busy"
    assert "workflow run" not in calls.read_text(encoding="utf-8")


def test_a_failed_dispatch_is_a_structured_error(tmp_path, monkeypatch):
    actions, _calls = _actions(tmp_path, monkeypatch, dispatch=1)

    with pytest.raises(ApiError) as caught:
        actions.start_check3d()

    assert caught.value.status == 502
    assert caught.value.code == "dispatch_failed"


def test_an_unknown_case_is_refused_before_anything_runs(tmp_path, monkeypatch):
    actions, calls = _actions(tmp_path, monkeypatch)

    with pytest.raises(ApiError) as caught:
        actions.start_check3d(case="pipe-20x32")

    assert caught.value.code == "unknown_case"
    assert calls.read_text(encoding="utf-8") == ""


def test_the_check_starts_only_from_this_machine():
    class Local:
        client_address = ("127.0.0.1", 50000)

    class Remote:
        client_address = ("10.0.0.5", 50000)

    assert _Handler._is_loopback(Local()) is True
    assert _Handler._is_loopback(Remote()) is False
