"""Screenshots on every UI pull request: six tabs at two widths, one comment.

Called by ``.github/workflows/ui-shots.yml``.  The app is the live local host on one
fresh run (a static page has no sliders and no live tiles), every tab is shot with
headless Chromium, and the PNGs go into the artifact while one pull request comment
(marker ``<!-- ui-shots -->``) links it.  If the app does not start, the index says
so with the last 20 log lines and no gallery is posted.

Run standalone (the workflow does this):
    python3 tools/events/ui_shots.py [out_dir]
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# The mockup order (01-bench, 02-viewer, workflow, 04-diary, 05b-build,
# 03-sound-at-event): the comment lists every tab beside its target.
TABS = ("bench", "viewer", "workflow", "diary", "build", "sound")
WIDTHS = (1280, 1440)
HEIGHT = 1000
MARKER = "<!-- ui-shots -->"
MEASUREMENT_FIXTURE = ROOT / "tests" / "fixtures" / "measure" / "rew_spl.txt"
MOCKUPS = {
    "bench": "01-bench",
    "viewer": "02-viewer-bend",
    "workflow": "no mockup (the nine-stage accordion)",
    "diary": "04-diary",
    "build": "05b-build-portable",
    "sound": "03-sound-at-event",
}


class _Process:
    """The app process and its log file, so a failure can be explained."""

    def __init__(self, proc, log_path: Path):
        self.proc = proc
        self.log_path = log_path

    def log_text(self) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def stop(self) -> None:
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def run_design(root: Path) -> Path:
    """One fresh design, the shipped example, into ``root`` (inside the checkout)."""
    from hornflow.workflow import run_pipeline

    root.mkdir(parents=True, exist_ok=True)
    summary = run_pipeline(str(ROOT / "params" / "horn_jbl_1200b.yaml"),
                           out_root=str(root))
    return Path(summary["run_dir"])


def start_app(run_dir: Path, port: int) -> _Process:
    """The live local host on 127.0.0.1, its output in a log file."""
    handle = tempfile.NamedTemporaryFile("w+b", prefix="ui-shots-", suffix=".log",
                                         delete=False)
    proc = subprocess.Popen(
        [sys.executable, "-m", "hornflow.app", "--project", str(ROOT),
         "--run-dir", str(run_dir), "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT), stdout=handle, stderr=subprocess.STDOUT)
    handle.close()
    return _Process(proc, Path(handle.name))


def wait_ready(port: int, timeout: float = 90.0) -> bool:
    """Wait for the host to answer, following the 302 that ``/`` gives."""
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{int(port)}/"
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.status in (200, 302):
                    return True
        except urllib.error.HTTPError as exc:
            if exc.code in (200, 302):
                return True
        except OSError:
            pass
        time.sleep(0.5)
    return False


def shoot_image(url: str, png: Path, width: int, height: int = HEIGHT) -> bool:
    """One headless screenshot; the browser's exit code and a non-empty file."""
    chrome = (os.environ.get("CHROME") or shutil.which("google-chrome")
              or shutil.which("chromium"))
    if not chrome:
        return False
    png.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(
        [chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
         "--hide-scrollbars", "--force-device-scale-factor=1",
         "--virtual-time-budget=8000", f"--window-size={int(width)},{int(height)}",
         f"--screenshot={png}", url], capture_output=True, text=True)
    return done.returncode == 0 and png.is_file() and png.stat().st_size > 0


def gh_cli(args: list[str]) -> tuple:
    done = subprocess.run(["gh", *args], capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


def url_for(port: int, tab: str) -> str:
    return f"http://127.0.0.1:{int(port)}/viewer/viewer.html?tab={tab}"

def comment_body() -> str:
    """The one comment: the marker, where the images are, and what each tab matches."""
    lines = [MARKER, "", "Screenshots of every tab at 1280 and 1440 px are in the",
             "`ui-shots` artifact of this run.", "",
             "| tab | should match |", "| --- | --- |"]
    for tab in TABS:
        lines.append(f"| {tab} | {MOCKUPS.get(tab, 'no mockup')} |")
    return "\n".join(lines) + "\n"


def comment(gh, repo: str, pr: int, body: str, *, env=None) -> int:
    """Post the marker comment once, or update the one that is already there."""
    code, out, _err = gh(["api", f"repos/{repo}/issues/{int(pr)}/comments"])
    existing = None
    if code == 0 and out.strip():
        try:
            for item in json.loads(out):
                if MARKER in str(item.get("body") or ""):
                    existing = item
                    break
        except ValueError:
            existing = None
    if existing is not None:
        code, _out, _err = gh(["api", "--method", "PATCH",
                               f"repos/{repo}/issues/comments/{existing.get('id')}",
                               "-f", f"body={body}"])
    else:
        code, _out, _err = gh(["api", "--method", "POST",
                               f"repos/{repo}/issues/{int(pr)}/comments",
                               "-f", f"body={body}"])
    return code


def _index_ok(out: Path, rows: list) -> None:
    lines = ["# UI screenshots", "",
             f"{len(rows)} shots, {len(TABS)} tabs x {len({r['width'] for r in rows})} "
             "widths, from the live app on one fresh run.", "",
             "| tab | width | file | should match |", "| --- | --- | --- | --- |"]
    for row in rows:
        state = row["png"] if row["ok"] else "missing: the browser wrote no image"
        lines.append(f"| {row['tab']} | {row['width']} | {state} | "
                     f"{MOCKUPS.get(row['tab'], 'no mockup')} |")
    (out / "index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _index_failed(out: Path, log: str) -> None:
    tail = "\n".join(log.splitlines()[-20:]) or "(the app wrote no output)"
    text = ("# UI screenshots\n\nThe app did not start, so there are no screenshots. "
            "The last 20 log lines:\n\n```\n" + tail + "\n```\n")
    (out / "index.md").write_text(text, encoding="utf-8")


def _import_measurement(port: int, run_dir: Path) -> bool:
    """Load the fixture REW file through the app, so Bench shows the comparison."""
    body = json.dumps({
        "run_id": Path(run_dir).name,
        "text": MEASUREMENT_FIXTURE.read_text(encoding="utf-8"),
        "source_name": MEASUREMENT_FIXTURE.name,
        "distance_m": 2.0, "drive_vrms": 2.83, "on_ground": True,
    }).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{int(port)}/api/measure", data=body, method="POST",
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status == 200
    except (urllib.error.HTTPError, OSError) as exc:
        print(f"ui_shots: the measurement import failed: {exc}")
        return False


def main(out_dir, *, widths=WIDTHS, port: int = 8765, run=None, start=None,
         ready=None, shoot=None, gh=None, env=None, repo=None, pr=None,
         import_measurement=None) -> int:
    """Shoot every tab at every width; 0 when all of them landed, 1 otherwise."""
    env = dict(os.environ if env is None else env)
    run = run or run_design
    start = start or start_app
    ready = ready or wait_ready
    shoot = shoot or shoot_image
    gh = gh or gh_cli
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    work = out / "run"
    app = None
    try:
        run_dir = run(work)
        app = start(run_dir, int(port))
        if not ready(int(port)):
            _index_failed(out, app.log_text())
            print("ui_shots: the app did not start; see index.md")
            return 1
        if import_measurement is not None and not import_measurement(int(port), run_dir):
            _index_failed(out, "the measurement import failed; see the job log")
            print("ui_shots: the measurement import failed; see index.md")
            return 1
        rows = []
        for tab in TABS:
            for width in widths:
                png = out / f"{tab}-{width}px.png"
                ok = shoot(url_for(port, tab), png, int(width))
                rows.append({"tab": tab, "width": int(width), "png": png.name,
                             "ok": bool(ok)})
                print(f"ui_shots: {tab} {width}px {'ok' if ok else 'missing'}")
        _index_ok(out, rows)
        missing = [row for row in rows if not row["ok"]]
        if missing:
            print(f"ui_shots: {len(missing)} shot(s) missing; no comment posted")
            return 1
        body = comment_body()
        if not str(env.get("GITHUB_TOKEN") or "").strip():
            print("skipped: no GITHUB_TOKEN, the artifact carries the screenshots")
            return 0
        if repo and pr:
            code = comment(gh, str(repo), int(pr), body, env=env)
            print(f"ui_shots: comment {'updated' if code == 0 else 'failed'}")
        return 0
    finally:
        if app is not None:
            app.stop()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "ui-shots"
    repo = os.environ.get("GITHUB_REPOSITORY")
    pr = os.environ.get("PR_NUMBER")
    raise SystemExit(main(target, env=os.environ, repo=repo,
                          import_measurement=_import_measurement,
                          pr=int(pr) if str(pr or "").isdigit() else None))

