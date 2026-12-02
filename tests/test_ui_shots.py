"""The UI screenshot job: every tab at both widths, one comment, honest failures.

`tools/events/ui_shots.py` is exercised with every side effect injected: the design
run, the app, the browser and `gh` are stand-ins, so no test starts a process or a
browser.  What is asserted is the contract: the index lists every tab and width, a
failure to start reports the log tail and no gallery, and the pull request comment is
updated rather than duplicated.

Run:  python3 -m pytest tests/test_ui_shots.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "events"))

import ui_shots                                                          # noqa: E402


class _App:
    def __init__(self, text: str = "serving 127.0.0.1:8765"):
        self.text = text
        self.stopped = False

    def log_text(self) -> str:
        return self.text

    def stop(self) -> None:
        self.stopped = True


def _run(directory):
    return directory


def _start(run_dir, port):
    return _App()


def _ready(port):
    return True


def _shooter(written):
    def shoot(url, png, width, height=None):
        png.parent.mkdir(parents=True, exist_ok=True)
        png.write_bytes(b"png")
        written.append({"url": url, "png": png, "width": width})
        return True

    return shoot


def test_the_index_lists_every_tab_and_every_width(tmp_path):
    written = []
    out = tmp_path / "shots"
    code = ui_shots.main(out, widths=(1280, 1440), run=_run, start=_start,
                         ready=_ready, shoot=_shooter(written), env={})
    assert code == 0
    assert len(written) == len(ui_shots.TABS) * 2
    index = (out / "index.md").read_text(encoding="utf-8")
    for tab in ui_shots.TABS:
        for width in (1280, 1440):
            assert f"| {tab} | {width} | {tab}-{width}px.png |" in index
    assert all(w["url"].startswith("http://127.0.0.1:") for w in written)
    assert all(f"?tab=" in w["url"] for w in written)


def test_a_failed_start_reports_the_log_tail_and_no_gallery(tmp_path):
    log = "\n".join(f"log line {i}" for i in range(1, 41))
    written = []
    out = tmp_path / "shots"
    code = ui_shots.main(out, run=_run, start=lambda run_dir, port: _App(log),
                         ready=lambda port: False, shoot=_shooter(written), env={})
    assert code == 1
    assert written == []
    index = (out / "index.md").read_text(encoding="utf-8")
    assert "did not start" in index
    assert "log line 40" in index and "log line 21" in index
    assert "log line 20" not in index
    assert ".png" not in index


def test_an_image_list_is_written_when_the_browser_writes_nothing(tmp_path):
    """A browser that fails silently still shows up as a failed row, not a gallery."""
    out = tmp_path / "shots"
    code = ui_shots.main(out, widths=(1280,), run=_run, start=_start, ready=_ready,
                         shoot=lambda url, png, width, height=None: False, env={})
    assert code == 1
    index = (out / "index.md").read_text(encoding="utf-8")
    assert "missing" in index


def _gh(comments):
    calls = []

    def gh(args):
        calls.append(list(args))
        if args[:2] == ["api", "repos/owner/repo/issues/9/comments"]:
            return 0, json.dumps(comments), ""
        return 0, "", ""

    return gh, calls


def test_the_comment_is_updated_not_duplicated():
    gh, calls = _gh([{"id": 77, "body": f"{ui_shots.MARKER}\nold gallery"}])
    code = ui_shots.comment(gh, "owner/repo", 9, "the new body", env={})
    assert code == 0
    patched = [call for call in calls if "--method" in call and "PATCH" in call]
    assert len(patched) == 1
    assert "repos/owner/repo/issues/comments/77" in patched[0]
    assert not [call for call in calls if "POST" in call]


def test_the_first_comment_is_posted_once():
    gh, calls = _gh([])
    code = ui_shots.comment(gh, "owner/repo", 9, "the new body", env={})
    assert code == 0
    posted = [call for call in calls if "POST" in call]
    assert len(posted) == 1
    assert "repos/owner/repo/issues/9/comments" in posted[0]


def test_the_comment_names_the_marker_and_the_mockups():
    print_me = ui_shots.comment_body()
    assert print_me.startswith(ui_shots.MARKER)
    for tab in ui_shots.TABS:
        assert tab in print_me


def test_a_fork_without_a_token_is_a_green_skip(tmp_path):
    """No token means no comment, and the job still succeeds with the artifact."""
    written = []
    out = tmp_path / "shots"
    code = ui_shots.main(out, widths=(1280,), run=_run, start=_start, ready=_ready,
                         shoot=_shooter(written), gh=lambda args: (1, "", "no token"),
                         env={})
    assert code == 0
    assert (out / "index.md").is_file()


def test_the_workflow_shoots_ui_paths_and_uploads_one_artifact():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "ui-shots.yml")
                        .read_text(encoding="utf-8"))
    triggers = wf.get("on") or wf.get(True)
    paths = triggers["pull_request"]["paths"]
    for path in ("hornflow/viz/**", "hornflow/app/view.py", "hornflow/app/bend.py"):
        assert path in paths, path
    assert wf["permissions"] == {"contents": "read", "pull-requests": "write"}
    text = json.dumps(wf["jobs"])
    assert "upload-artifact" in text
    assert "tools/events/ui_shots.py" in text
    assert "secrets.GITHUB_TOKEN" in text
