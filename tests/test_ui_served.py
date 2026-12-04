"""The app serves the current UI for every run (Phase UI T1b, HORN-190).

A run folder is data: ``app_view.json`` and ``scene.glb``.  The shell, ``ui/`` and
``vendor/`` come from the package, so a run made weeks ago opens in today's app
instead of the frozen copy of the shell from the day it was written.  The model
embedded in the page is rebuilt from ``state.json`` when the stored
``app_view.json`` is older than the view model's own source, and the run picker
names each run by date, brief and mouth size.

Run:  python3 -m pytest tests/test_ui_served.py -q
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from dom_support import (dump, skip_unless_available as _skip_without_browser)  # noqa: E402

PACKAGE = ROOT / "hornflow" / "viz" / "viewer"


def _actions(project, **kw):
    from conftest import _actions as build

    return build(project, **kw)


def _raw(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read()


# ---------------------------------------------------------------------------
#  the shell and its assets come from the package
# ---------------------------------------------------------------------------
def test_a_run_with_an_old_frozen_page_opens_in_the_current_shell(
        project, live_server_factory):
    actions = _actions(project)
    frozen = actions.run_dir / "deliverables" / "viewer"
    (frozen / "viewer.html").write_text(
        "<!DOCTYPE html><html><body>old frozen shell</body></html>", encoding="utf-8")
    (frozen / "ui" / "app.js").write_text("/* an old app */\n", encoding="utf-8")

    server = live_server_factory(actions)

    status, page = server.get_text("/viewer/viewer.html?tab=build")
    assert status == 200
    assert "old frozen shell" not in page
    for marker in ('role="tablist"', 'data-pane="build"', 'id="run-picker"'):
        assert marker in page, marker
    # the model is the run's, rebuilt from its state, not the stale file's
    embedded = re.search(r'<script id="app_view" type="application/json">(.*?)</script>',
                         page, re.S)
    assert embedded
    assert json.loads(embedded.group(1).replace("<\\/", "</"))["run"]["run_id"] == \
        actions.run_dir.name

    status, js = server.get_text("/viewer/ui/app.js")
    assert status == 200
    assert js == (PACKAGE / "ui" / "app.js").read_text(encoding="utf-8")
    assert "buildRunPicker" in js
    assert "an old app" not in js


def test_the_scene_comes_from_the_run_and_the_shell_does_not(project, live_server_factory):
    actions = _actions(project)
    scene = actions.run_dir / "deliverables" / "viewer" / "scene.glb"
    assert scene.is_file()
    server = live_server_factory(actions)

    assert _raw(server.base + "/viewer/scene.glb") == scene.read_bytes()
    status, css = server.get_text("/viewer/ui/app.css")
    assert status == 200
    assert css == (PACKAGE / "ui" / "app.css").read_text(encoding="utf-8")


def test_the_served_page_carries_no_scene_and_fetches_the_runs(
        project, live_server_factory):
    server = live_server_factory(_actions(project))

    status, page = server.get_text("/viewer/viewer.html")

    assert status == 200
    blob = re.search(r'<script id="glb" type="application/octet-stream">(.*?)</script>',
                     page, re.S)
    assert blob is not None and blob.group(1).strip() == ""
    assert "window.HornflowScene.reload(window.HornflowScene.runId)" in page


# ---------------------------------------------------------------------------
#  the model is rebuilt when it is older than the code
# ---------------------------------------------------------------------------
def test_a_stale_app_view_json_is_rebuilt_from_the_state(project):
    actions = _actions(project)
    path = actions.run_dir / "deliverables" / "viewer" / "app_view.json"

    first = actions.view_snapshot()
    assert path.is_file()
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["view_schema"] == first["view_schema"]
    assert stored["run"]["run_id"] == first["run"]["run_id"]

    # a fresh copy is left alone
    stamp = path.stat().st_mtime
    actions.view_snapshot()
    assert path.stat().st_mtime == stamp

    # an old copy is replaced, from state.json
    path.write_text('{"view_schema": "an old schema"}', encoding="utf-8")
    old = time.time() - 86400
    os.utime(path, (old, old))
    again = actions.view_snapshot()
    rewritten = json.loads(path.read_text(encoding="utf-8"))
    assert rewritten["view_schema"] == again["view_schema"] != "an old schema"
    assert path.stat().st_mtime > old


# ---------------------------------------------------------------------------
#  the run picker names a run, it does not print its id
# ---------------------------------------------------------------------------
def test_the_run_picker_labels_a_run_by_date_brief_and_mouth(project):
    actions = _actions(project)

    runs = actions.runs()

    assert runs and runs[0]["run_id"] == actions.run_dir.name
    row = runs[0]
    assert row["date"], row
    assert row["brief"], row
    assert "mouth" in row["label"], row
    assert row["run_id"] not in row["label"], row
    assert row["mouth_m2"] is None or row["mouth_m2"] > 0


def test_the_served_picker_shows_the_label_and_keeps_the_id_as_the_value(
        project, live_server_factory):
    _skip_without_browser()
    actions = _actions(project)
    server = live_server_factory(actions)

    dom = dump(server.base + "/viewer/viewer.html?tab=bench", budget=8000,
               width=1280)

    select = re.search(r'<select[^>]*id="run-picker"[^>]*>(.*?)</select>', dom, re.S)
    assert select is not None, "no run picker on the page"
    options = re.findall(r'<option[^>]*value="([^"]+)"[^>]*>([^<]*)</option>',
                         select.group(1))
    assert options, select.group(1)[:300]
    run_id = actions.run_dir.name
    assert [value for value, _ in options] == [run_id]
    text = options[0][1].strip()
    assert run_id not in text, text
    assert "mouth" in text, text


def test_the_served_page_embeds_the_same_model_the_api_answers(
        project, live_server_factory):
    """The page is generated per request, so its first paint is the live model.

    Before T1b the page was the run's frozen file: its embedded model could be
    days old while /api/view answered today's (HORN-190).
    """
    server = live_server_factory(_actions(project))

    status, page = server.get_text("/viewer/viewer.html")
    status_api, api = server.get_text("/api/view")

    assert status == 200 and status_api == 200
    embedded = re.search(r'<script id="app_view" type="application/json">(.*?)</script>',
                         page, re.S)
    assert embedded
    served = json.loads(embedded.group(1).replace("<\\/", "</"))
    live = json.loads(api)
    assert served["run"]["run_id"] == live["run"]["run_id"]
    assert served["project"] == live["project"]
    assert served["headline"] == live["headline"]
