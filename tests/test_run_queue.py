"""tools/run_queue.sh: one cline run per open item, until the queue says stop.

The loop is what keeps a phase moving while the owner is away, so it is tested like
code: a fake `cline` on PATH ticks the item, blocks it or leaves it alone, and the
four stops the owner named are what these tests assert (HORN-181).
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "run_queue.sh"

FAKE = r"""#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_CALLS"
printf 'fake cline output\n'
queue=$FAKE_QUEUE
case "${FAKE_MODE:-tick}" in
    tick)
        awk '!done && index($0, "- [ ] ") == 1 { sub(/^- \[ \] /, "- [x] "); done=1 }
             { print }' "$queue" > "$queue.new" && mv "$queue.new" "$queue"
        ;;
    block)
        awk -v ins="- [ ] BLOCKED: no browser" \
            '!done && index($0, "- [ ] ") == 1 { print ins; done=1 } { print }' \
            "$queue" > "$queue.new" && mv "$queue.new" "$queue"
        ;;
    leave) : ;;
esac
exit 0
"""


def _workspace(tmp_path: Path, queue: str) -> tuple[Path, Path, Path]:
    """A repository root with the script, a queue, and a fake `cline` beside it."""
    repo = tmp_path / "repo"
    (repo / "tools").mkdir(parents=True)
    (repo / ".superpowers").mkdir()
    (repo / ".superpowers" / "queue.md").write_text(queue, encoding="utf-8")
    script = repo / "tools" / "run_queue.sh"
    script.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    script.chmod(0o755)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "cline"
    fake.write_text(FAKE, encoding="utf-8")
    fake.chmod(0o755)
    calls = tmp_path / "calls.txt"
    calls.write_text("", encoding="utf-8")
    return repo, bin_dir, calls


def _run(repo: Path, bin_dir: Path, calls: Path, mode: str = "tick",
         max_runs: str | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join([str(bin_dir), env["PATH"]])
    env["FAKE_QUEUE"] = str(repo / ".superpowers" / "queue.md")
    env["FAKE_CALLS"] = str(calls)
    env["FAKE_MODE"] = mode
    if max_runs is not None:
        env["MAX_RUNS"] = max_runs
    return subprocess.run(["bash", str(repo / "tools" / "run_queue.sh")],
                          capture_output=True, text=True, timeout=120, env=env)


def _calls(calls: Path) -> list[str]:
    return [row for row in calls.read_text(encoding="utf-8").splitlines() if row]


def _log(repo: Path) -> str:
    return (repo / ".superpowers" / "run_queue.log").read_text(encoding="utf-8")


def test_the_loop_ends_at_a_stop_item(tmp_path):
    """One run on the open item, then STOP is the first open item and it ends."""
    repo, bin_dir, calls = _workspace(
        tmp_path, "# Queue: phase work only\n\n- [ ] #1: one\n- [ ] STOP: owner decides\n")

    done = _run(repo, bin_dir, calls)

    assert done.returncode == 0, done.stdout + done.stderr
    calls_made = _calls(calls)
    assert len(calls_made) == 1, calls_made
    assert "Work .superpowers/queue.md. Next item: #1: one." in calls_made[0]
    assert "--retries 3 --timeout 3600" in calls_made[0]
    assert "stop" in done.stdout and "STOP: owner decides" in done.stdout


def test_the_loop_ends_at_a_blocked_item(tmp_path):
    """A run that cannot finish inserts BLOCKED at the top of the open items."""
    repo, bin_dir, calls = _workspace(tmp_path, "# Queue\n\n- [ ] #1: one\n")

    done = _run(repo, bin_dir, calls, mode="block")

    assert done.returncode == 0, done.stdout + done.stderr
    assert len(_calls(calls)) == 1
    assert "BLOCKED: no browser" in done.stdout


def test_an_empty_queue_starts_no_run(tmp_path):
    repo, bin_dir, calls = _workspace(tmp_path, "# Queue\n\n- [x] #1: landed\n")

    done = _run(repo, bin_dir, calls)

    assert done.returncode == 0, done.stdout + done.stderr
    assert _calls(calls) == []
    assert "no open item" in done.stdout


def test_three_runs_on_the_same_item_end_the_loop(tmp_path):
    """A run that changes nothing stops the loop: the fourth is not launched."""
    repo, bin_dir, calls = _workspace(tmp_path, "# Queue\n\n- [ ] #1: one\n")

    done = _run(repo, bin_dir, calls, mode="leave")

    assert done.returncode == 1
    assert len(_calls(calls)) == 3, _calls(calls)
    assert "three runs in a row" in done.stdout
    log = _log(repo)
    assert "=== run 3 at" in log
    assert "=== run 4 at" not in log


def test_every_run_is_logged_with_its_number_item_and_time(tmp_path):
    repo, bin_dir, calls = _workspace(
        tmp_path, "# Queue\n\n- [ ] #1: one\n- [ ] STOP: owner decides\n")

    _run(repo, bin_dir, calls)

    log = _log(repo)
    assert "=== run 1 at " in log
    assert "=== item: #1: one" in log
    assert "fake cline output" in log


def test_max_runs_bounds_the_loop(tmp_path):
    """MAX_RUNS is the backstop when every run keeps naming a new item."""
    repo, bin_dir, calls = _workspace(tmp_path, "# Queue\n\n- [ ] #1: one\n")

    done = _run(repo, bin_dir, calls, mode="leave", max_runs="2")

    assert done.returncode == 1
    assert len(_calls(calls)) == 2, _calls(calls)
    assert "MAX_RUNS" in done.stdout
