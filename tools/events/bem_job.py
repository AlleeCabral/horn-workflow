"""Heavy BEM solves on demand, off the laptop: one command, one summary, one artifact.

Called by ``.github/workflows/bem.yml`` (``workflow_dispatch``) and by the laptop
through ``tools/task remote``.  The five commands map to the measurement functions the
3-D work already exposes; nothing here guesses a number and nothing merges.

Run standalone (the workflow does this):
    python3 tools/events/bem_job.py <command> [out_dir]
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

COMMANDS = ("validate", "convergence", "irregular", "jbl-default")


def _validate() -> dict:
    """The D1 solver check, the Stage A cross-check and the wall sensitivity.

    Three measurements ride one job because each one is the same solve tree: the
    3-D body against ``Rad1_23Sept26`` on its 24 frequencies (the gate), the
    driver-free Stage A table (a cross-check only) and the 80 against 120 and 160
    mm acoustic wall (the modelling assumption).
    """
    import numpy as np

    from hornflow import bem_validate as bv

    out = bv.solver_check()
    stage = bv.stage_a()
    sensitivity = {
        "80_against_120": bv.wall_sensitivity(bv.STAGE_A_FREQUENCIES[:2],
                                              walls=(80.0, 120.0)),
        "80_against_160": bv.wall_sensitivity(bv.STAGE_A_FREQUENCIES[:2],
                                              walls=(80.0, 160.0)),
    }
    return {"elements": [int(e) for e in out.get("elements") or []],
            "frequencies": [round(float(f), 2)
                            for f in np.asarray(out.get("frequency", [])).ravel()],
            "result": {"verdict": out.get("verdict"),
                       "worst": {k: round(float(v), 2)
                                 for k, v in (out.get("worst") or {}).items()},
                       "controls": {k: (v.get("verdict") if isinstance(v, dict) else v)
                                    for k, v in (out.get("controls") or {}).items()},
                       "stage_a": {"rows": stage["rows"], "worst": stage["worst"],
                                   "verdict": stage["verdict"]},
                       "wall_sensitivity": sensitivity}}


def _convergence() -> dict:
    """Graded meshes at one frequency: elements, seconds and the ratio to the 1-D."""
    from hornflow import bem_validate as bv

    rows = bv.convergence(60.0, [4, 8, 16])
    return {"elements": [int(row["elements"]) for row in rows],
            "frequencies": [60.0],
            "result": {"rows": rows, "verdict": bv.verdict(rows)}}


def _irregular() -> dict:
    """The uniform-pipe oracle at 20 x 32 and 32 x 64 (HORN-142, HORN-124 next)."""
    from hornflow import bem_validate as bv

    out = bv.pipe_oracle()
    return {"elements": [int(row["elements"]) for row in out["levels"]],
            "frequencies": [],
            "result": {"expected_hz": out["expected_hz"], "levels": out["levels"],
                       "pass": out["pass"]}}


def _jbl_default() -> dict:
    """The shipped example with the whole 3-D stage: the run the owner usually asks for."""
    import tempfile

    from hornflow.workflow import run_pipeline

    root = Path(tempfile.mkdtemp(prefix="bem-job-", dir=str(ROOT)))
    summary = run_pipeline(str(ROOT / "params" / "horn_jbl_1200b.yaml"),
                           out_root=str(root), limits={"run_3d": True})
    state = json.loads((Path(summary["run_dir"]) / "state.json")
                       .read_text(encoding="utf-8"))
    three_d = (state.get("validation") or {}).get("three_d") or {}
    comparison = three_d.get("comparison") or {}
    return {"elements": [int(three_d.get("n_elements") or 0)],
            "frequencies": [round(float(f), 2)
                            for f in comparison.get("frequencies") or []],
            "result": {"status": three_d.get("status"),
                       "badge": three_d.get("badge"),
                       "mean_spl_diff_db": comparison.get("mean_spl_diff_db"),
                       "worst_spl_diff_db": comparison.get("worst_spl_diff_db"),
                       "mean_z_diff_db": comparison.get("mean_z_diff_db"),
                       "worst_z_diff_db": comparison.get("worst_z_diff_db"),
                       "band_hz": comparison.get("band_hz"),
                       # the 1-D against 3-D offset the badge reports
                       "offset": comparison.get("offset")}}


TABLE = {"validate": _validate, "convergence": _convergence,
         "irregular": _irregular, "jbl-default": _jbl_default}


def _step_summary(summary: dict, env) -> None:
    path = str(env.get("GITHUB_STEP_SUMMARY") or "")
    if not path:
        return
    lines = ["| field | value |", "| --- | --- |",
             f"| command | {summary['command']} |",
             f"| ref | {summary['ref']} |",
             f"| elements | {', '.join(str(e) for e in summary['elements']) or 'n/a'} |",
             f"| frequencies | {len(summary['frequencies'])} |",
             f"| wall_s | {summary['wall_s']} |",
             f"| result | {json.dumps(summary['result'], default=str)} |"]
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError:
        pass


def _measured_sha() -> str:
    """The commit this job checked out: the code its numbers belong to.

    ``GITHUB_SHA`` is the ref the workflow was dispatched from, which is ``main``
    even when the job then checks out a branch; only the checkout knows what it
    measured.  A number without this is a number nobody can place.
    """
    done = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                          capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


def main(command: str, out: Path, *, table=None, env=None) -> int:
    """Run one command, write ``summary.json`` and the job summary. 0 or non-zero."""
    env = dict(os.environ if env is None else env)
    if command not in COMMANDS:
        print(f"bem_job: unknown command {command!r}; choose one of "
              + ", ".join(COMMANDS), file=sys.stderr)
        return 2
    table = TABLE if table is None else table
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.time()
    status = 0
    try:
        data = table[command]()
    except Exception as exc:                       # noqa: BLE001 - recorded, not hidden
        data = {"elements": [], "frequencies": [], "result": {"error": str(exc)}}
        status = 1
        print(f"bem_job: {command} failed: {exc}", file=sys.stderr)
    summary = {"command": command,
               "ref": str(env.get("GITHUB_SHA") or env.get("GITHUB_REF_NAME") or ""),
               "measured_sha": _measured_sha(),
               "elements": list(data.get("elements") or []),
               "frequencies": list(data.get("frequencies") or []),
               "wall_s": round(time.time() - started, 1),
               "result": data.get("result")}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str),
                                      encoding="utf-8")
    _step_summary(summary, env)
    print(f"bem_job: {command} {summary['wall_s']} s, "
          f"{len(summary['frequencies'])} frequencies, measured on "
          f"{summary['measured_sha'][:9] or '(unknown commit)'}")
    return status



def _running(gh) -> dict:
    """The ``bem.yml`` run that is still going, if any: one measurement at a time.

    ``gh workflow run`` does not return the id of the run it created, so two
    dispatches in flight leave the poll guessing which run is whose; the first
    version followed whichever finished first and printed another job's numbers.
    """
    code, out, _err = gh(["run", "list", "--workflow", "bem.yml", "--limit", "5",
                          "--json", "databaseId,status,conclusion"])
    if code != 0 or not (out or "").strip():
        return {}
    try:
        rows = json.loads(out)
    except ValueError:
        return {}
    for row in rows:
        if str(row.get("status")) != "completed":
            return row
    return {}


def remote(command: str, *, ref: str | None = None, gh=None, env=None,
           out_dir: Path | None = None, sleep=time.sleep) -> int:
    """Ask GitHub for one job, poll it with numbered polls, download the artifact."""
    env = dict(os.environ if env is None else env)
    if command not in COMMANDS:
        print(f"remote: unknown command {command!r}; choose one of "
              + ", ".join(COMMANDS), file=sys.stderr)
        return 2
    gh = gh or _gh_cli
    # The run is dispatched FROM the ref under measure, so its head branch names the
    # code the numbers belong to; the input makes the job check that ref out too.
    args = ["workflow", "run", "bem.yml", "--ref", ref or "main",
            "-f", f"command={command}"]
    if ref:
        args += ["-f", f"ref={ref}"]
    busy = _running(gh)
    if busy:
        print(f"remote: run {busy.get('databaseId')} is still {busy.get('status')}; "
              "one measurement at a time", file=sys.stderr)
        return 1
    code, _out, err = gh(args)
    if code != 0:
        print(f"remote: gh workflow run failed: {(err or '').strip()[:300]}",
              file=sys.stderr)
        return 1
    for poll in range(1, 121):
        code, out, _err = gh(["run", "list", "--workflow", "bem.yml", "--limit", "1",
                              "--json", "databaseId,status,conclusion"])
        runs = []
        if code == 0 and (out or "").strip():
            try:
                runs = json.loads(out)
            except ValueError:
                runs = []
        if not runs:
            print(f"poll {poll}: no run listed yet")
            sleep(10)
            continue
        run = runs[0]
        state = str(run.get("status") or "")
        conclusion = str(run.get("conclusion") or "")
        print(f"poll {poll}: run {run.get('databaseId')} {state} {conclusion}".rstrip())
        if state != "completed":
            sleep(10)
            continue
        if conclusion != "success":
            return 1
        target = Path(out_dir or (ROOT / ".superpowers" / "remote")) / str(run["databaseId"])
        target.mkdir(parents=True, exist_ok=True)
        code, _out, err = gh(["run", "download", str(run.get("databaseId")),
                              "-D", str(target)])
        if code != 0:
            print(f"remote: download failed: {(err or '').strip()[:300]}",
                  file=sys.stderr)
            return 1
        summary = next(iter(target.rglob("summary.json")), None)
        print(summary.read_text(encoding="utf-8") if summary else
              f"remote: the artifact has no summary.json; see {target}")
        return 0
    print("remote: the run did not finish in time", file=sys.stderr)
    return 1


def _gh_cli(args: list[str]):
    import subprocess

    done = subprocess.run(["gh", *args], capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--remote":
        rest = sys.argv[2:]
        want_ref = rest[rest.index("--ref") + 1] if "--ref" in rest[:-1] else None
        raise SystemExit(remote(rest[0], ref=want_ref, env=os.environ))
    if len(sys.argv) < 2:
        raise SystemExit("usage: python3 tools/events/bem_job.py <command> [out_dir]")
    out_root = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "bem-out"
    raise SystemExit(main(sys.argv[1], out_root, env=os.environ))
