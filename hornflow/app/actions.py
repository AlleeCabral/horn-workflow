"""The app's mutating actions - pure Python, no HTTP.

Every action here is a thin, typed call into an existing HornFlow function:
`run_pipeline()`, the brief store, and the state store.  The HTTP layer only routes and serialises, so the whole action surface is
unit-testable without a socket.

Two invariants:

* an API request may name a *definition*, a *run id* or an export *sub-directory*
  - never a filesystem path.  Every name is resolved through `_safe_under()`,
  which refuses anything that escapes its root;
* the brief never writes `state.json`.  Only the pipeline and an explicit decision
  (`decision_log`) write run state, and both do it through the state store.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import shutil
import subprocess
import threading
from math import isclose, isfinite
from pathlib import Path

from ..io.state_store import load_state_file, run_input_path, update_state
from . import view as _view
from .brief import BriefStore
from .views.common import (CHECK3D_KINDS, CHECK3D_MOUTHS, CHECK3D_STAGE,
                           MOUTH_CASE, STAGE_CASE, duration_words)
from .views.common import check3d_plan as _plan

# what the run-progress panel may show from logs.jsonl
LOG_TAIL = 40


class ApiError(Exception):
    """A structured failure the HTTP layer turns into a JSON error, never a 500."""

    def __init__(self, code: str, message: str, *, status: int = 400, **extra):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.extra = extra

    def to_dict(self) -> dict:
        return {"error": {"code": self.code, "message": self.message,
                          **self.extra}}


def safe_under(root: Path, *parts) -> Path:
    """Resolve ``parts`` under ``root``, refusing traversal and absolute names."""
    root = Path(root).resolve()
    for part in parts:
        if part in (None, ""):
            continue
        if "\x00" in str(part):
            # A NUL byte is not a name; passing it to the filesystem raises a
            # ValueError, and must surface as a 400, not a 500 (batch A verdict, #29).
            raise ApiError("path_rejected",
                           f"{part!r} is not an allowed relative name", status=400)
        p = Path(str(part))
        if p.is_absolute() or ".." in p.parts or "~" in str(part):
            raise ApiError("path_rejected",
                           f"{part!r} is not an allowed relative name", status=400)
    cand = (root.joinpath(*[str(p) for p in parts if p not in (None, "")])
            .resolve())
    if cand != root and root not in cand.parents:
        raise ApiError("path_rejected", "the resolved path escapes its root")
    return cand


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


class _StateUnreadable(Exception):
    """``state.json`` exists but cannot be loaded.

    Absent means a first run; unreadable means a broken run.  Treating the two
    the same is how a corrupted run silently looked brand new (audit S2).
    """


CHECK3D_WORKFLOW = "bem.yml"
ARTIFACT_STAGE = "bem-stage-{}"
ARTIFACT_MOUTHS = "bem-summary-mouth-ground-{}"


def _gh(*args: str):
    """The owner's own gh; a failure is a result, and no credential lives here."""
    return subprocess.run(["gh", *args], capture_output=True, text=True,
                          timeout=120, check=False)


def check3d_plan(kind: str = CHECK3D_STAGE) -> dict:
    """What one button asks CI for, or a structured refusal for an unknown kind."""
    try:
        return _plan(kind)
    except KeyError:
        raise ApiError("unknown_case",
                       f"no such 3-D check: {kind!r}; choose one of "
                       + ", ".join(CHECK3D_KINDS)) from None


def check3d_kind(value=None) -> str:
    """A kind, or the older case name for it ("mouth-ground" is the mouths)."""
    name = str(value or CHECK3D_STAGE)
    if name in CHECK3D_KINDS:
        return name
    for kind in CHECK3D_KINDS:
        if name == _plan(kind)["case"]:
            return kind
    raise ApiError("unknown_case",
                   f"no such 3-D case: {name}; choose one of "
                   + ", ".join(_plan(kind)["case"] for kind in CHECK3D_KINDS))


def check3d_command(kind: str = CHECK3D_STAGE) -> str:
    """The exact command a reader runs by hand when gh is not usable here."""
    return "tools/task remote " + check3d_plan(kind)["case"]


def _gh_json(*args):
    """`gh ... --json` as data, or ``None`` when gh said no."""
    done = _gh(*args)
    if done.returncode != 0:
        return None
    try:
        return json.loads(done.stdout or "null")
    except ValueError:
        return None


def _recent_check3d():
    """The last 3-D check run, from gh itself: no state is kept here."""
    rows = _gh_json("run", "list", "--workflow", CHECK3D_WORKFLOW, "--limit", "1",
                    "--json", "databaseId,status,conclusion,url")
    return rows[0] if rows else None


# The split stage's matrix jobs; `gh run view --json jobs` names them
# `solve (60.0)`, one per band point, beside one `plan` and one `collect` job.
_SOLVE_JOB = re.compile(r"^solve\s*(\(|$)")


def _check3d_progress(pending: dict, run: dict) -> dict:
    """How far a dispatched run is, counted from its own jobs (gh run view).

    One stage run solves 32 band points as a matrix; "in_progress" says nothing
    about whether it is 2 points in or 30, so the card counts the solved points
    and names the phase the run is in.
    """
    jobs = [job for job in (run.get("jobs") or []) if isinstance(job, dict)]
    points = [job for job in jobs
              if _SOLVE_JOB.match(str(job.get("name") or "").strip())]
    planned = int(pending.get("points") or 0)
    total = max(planned, len(points)) if points else planned

    def state(job):
        return str(job.get("status") or "")

    def conclusion(job):
        return str(job.get("conclusion") or "")

    solved = sum(1 for job in points
                 if state(job) == "completed" and conclusion(job) == "success")
    failed = sum(1 for job in points
                 if state(job) == "completed"
                 and conclusion(job) not in ("success", "skipped", ""))
    running = sum(1 for job in points if state(job) == "in_progress")
    named = {str(job.get("name") or ""): job for job in jobs}
    plan, collect = named.get("plan"), named.get("collect")
    if str(run.get("status") or "") == "queued" or not jobs:
        phase = "queued"
    elif plan is not None and state(plan) != "completed":
        phase = "planning"
    elif ((collect is not None and state(collect) in ("in_progress", "completed"))
          or (points and solved + failed >= len(points))):
        phase = "collecting"
    else:
        phase = "solving"
    return {"phase": phase, "points_total": total, "points_solved": solved,
            "points_running": running, "points_failed": failed,
            "points_waiting": max(0, total - solved - failed - running)}


def _check3d_progress_text(run_id, progress: dict) -> str:
    """One sentence a person reads at a glance while the solve is running."""
    phase = progress.get("phase")
    total = int(progress.get("points_total") or 0)
    solved = int(progress.get("points_solved") or 0)
    running = int(progress.get("points_running") or 0)
    failed = int(progress.get("points_failed") or 0)
    if phase == "queued":
        return f"run {run_id} is queued; it has not started yet."
    if phase == "planning":
        return f"run {run_id}: planning the {total} band points."
    if phase == "collecting":
        return (f"run {run_id}: {solved} of {total} points solved; the result "
                "is being collected.")
    text = f"run {run_id}: {solved} of {total} points solved"
    if running:
        text += f", {running} solving now"
    if failed:
        text += f", {failed} failed"
    return text + "."


def check3d_state(kind: str = CHECK3D_MOUTHS) -> dict:
    """The last run gh reports for one check, its link and its command.

    The local host has its own, run-aware version (`AppActions.check3d_state`),
    which downloads and merges a finished run; this one is what a CLI caller
    reads, where there is no run on screen to merge into.
    """
    kind = check3d_kind(kind)
    out = {**check3d_plan(kind), "command": check3d_command(kind), "state": "none",
           "run": None, "last": None, "message": ""}
    if shutil.which("gh") is None:
        return {**out, "state": "unavailable"}
    run = _recent_check3d()
    if run is None:
        return out
    return {**out, "state": str(run.get("status") or "unknown"), "run": run}


def _dispatch_check3d(case: str, *, definition=None, points=None) -> dict:
    """One `gh workflow run`: the case, and the design the stage has to build."""
    args = ["workflow", "run", CHECK3D_WORKFLOW, "-f", "case=" + str(case)]
    if definition:
        args += ["-f", "definition=" + str(definition)]
    if points:
        args += ["-f", "points=" + str(int(points))]
    args += ["--ref", "main"]
    done = _gh(*args)
    if done.returncode != 0:
        raise ApiError("dispatch_failed",
                       (done.stderr or done.stdout).strip()[:300], status=502)
    return _recent_check3d() or {}


def start_check3d(kind=None, *, definition=None, points=None) -> dict:
    """Start one 3-D measurement on GitHub with the owner's own gh login.

    The app holds no credential.  It uses the `gh` the owner is already logged in
    with; when that is missing or logged out, it starts nothing and returns the
    exact command instead (owner decision, T16).
    """
    kind = check3d_kind(kind)
    plan = check3d_plan(kind)
    command = check3d_command(kind)
    if shutil.which("gh") is None:
        return {"started": False, "state": "unavailable", "run": None,
                "command": command, "case": plan["case"], "plan": plan,
                "message": "gh is not installed here, so run this by hand:"}
    if _gh("auth", "status").returncode != 0:
        return {"started": False, "state": "login_required", "run": None,
                "command": command, "case": plan["case"], "plan": plan,
                "message": "gh is not logged in here, so run this by hand:"}
    busy = _recent_check3d()
    if busy and str(busy.get("status")) != "completed":
        return {"started": False, "state": "busy", "run": busy, "command": command,
                "case": plan["case"], "plan": plan,
                "message": "another 3-D check is still running."}
    run = _dispatch_check3d(plan["case"], definition=definition,
                            points=points if points is not None else plan["points"])
    return {"started": True, "state": str(run.get("status") or "queued"), "run": run,
            "command": command, "case": plan["case"], "plan": plan,
            "message": "the 3-D check is running in CI."}


class AppActions:
    """The action surface behind the local host."""

    def __init__(self, project_root=".", *, run_root="runs", base_definition=None,
                 definitions_dir=None, run_dir=None, author=None, runner=None):
        self.root = Path(project_root).resolve()
        self.run_root = (Path(run_root) if Path(run_root).is_absolute()
                         else self.root / run_root).resolve()
        self.run_root.mkdir(parents=True, exist_ok=True)
        self.brief = BriefStore(self.root, base_definition, definitions_dir)
        self.author = author
        self.run_dir = Path(run_dir).resolve() if run_dir else None
        self._runner = runner or _run_pipeline
        self._lock = threading.Lock()
        self._run: dict = {"state": "idle", "run_id": None, "stage": None,
                           "started_utc": None, "finished_utc": None,
                           "error": None, "definition": None, "messages": []}
        if self.run_dir is None:
            self.run_dir = self._newest_run()
        # An explicit --base wins at startup; the run on screen decides otherwise,
        # and every later selection or adoption moves the base with it (audit U1).
        if self.run_dir is not None and base_definition is None:
            self._base_follows_run(self.run_dir)

    # ------------------------------------------------------------------ runs
    def _project_rel(self, path) -> str | None:
        """The path under the project, or ``None`` when it is outside it (HORN-88)."""
        try:
            return Path(path).resolve().relative_to(self.root).as_posix()
        except ValueError:
            return None

    def _outside_project(self) -> str | None:
        """Why this app cannot answer a view, or ``None`` when everything is inside.

        `relative_to` raises for a run root or definitions folder outside the
        project; that must not reach the page as a 500, so a named refusal says
        what to pass instead (HORN-88).
        """
        if self.run_dir is not None and self._project_rel(self.run_dir) is None:
            return (f"the run folder {self.run_dir.name!r} is outside the project "
                    f"{self.root}; start the app with --run-root or --run-dir inside it")
        if self._project_rel(self.brief.definitions_dir) is None:
            return (f"the definitions folder {self.brief.definitions_dir.name!r} is "
                    "outside the project; pass --definitions-dir inside it")
        return None

    def _newest_run(self):
        cands = [p for p in self.run_root.iterdir()
                 if p.is_dir() and (p / "state.json").is_file()]
        return max(cands, key=lambda p: p.name) if cands else None

    def runs(self) -> list:
        """Every run folder that has a state, newest first, with how it ended.

        ``state.json`` is written at run start and after every stage (audit S6),
        so an interrupted or failed run is listed here instead of being an
        invisible directory; ``status`` says which it was.
        """
        out = []
        for p in sorted(self.run_root.iterdir(), key=lambda q: q.name, reverse=True):
            if p.is_dir() and (p / "state.json").is_file():
                try:
                    state = self._state_of(p)
                except _StateUnreadable:
                    state = None
                row = {"run_id": p.name, "path": self._project_rel(p),
                       "status": (((state.run or {}).get("status"))
                                  if state is not None else None)}
                # The picker names a run by its day, brief and mouth; the id stays
                # the value it posts (T1b, HORN-190).
                row.update(_view.run_label_parts(p.name, state))
                out.append(row)
        return out

    def view_snapshot(self) -> dict:
        """The model to embed in the served page, refreshed when it is stale.

        The run folder keeps the model as data; the shell always comes from the
        package.  A stored ``app_view.json`` older than the view model's source
        was written by an older app, so it is rebuilt from ``state.json`` here
        instead of being served as the truth (T1b, HORN-190).
        """
        model = self.view()
        path = self.run_dir / "deliverables" / "viewer" / "app_view.json"
        source = Path(_view.__file__).stat().st_mtime
        if path.is_file() and path.stat().st_mtime >= source:
            return model
        path.parent.mkdir(parents=True, exist_ok=True)
        _view.emit_view(model, path)
        return model

    def select_run(self, run_id) -> dict:
        d = safe_under(self.run_root, run_id)
        if not (d / "state.json").is_file():
            raise ApiError("no_such_run", f"no run {run_id!r}", status=404)
        self.run_dir = d
        self._base_follows_run(d)
        return {"run_id": d.name}

    def _base_follows_run(self, run_dir: Path) -> None:
        """Make the run on screen the brief's base definition (audit U1).

        A 1.2 run carries its own definition snapshot; without this the brief kept
        starting from whatever ``params/`` file came first, so the page showed one
        horn and the questions built another.  A run with no snapshot is not
        followed at all: its recorded path is outside the run and may be gone or
        belong to another project (review of #21).  A state that cannot be read is
        reported by the view as ``state_error`` instead of stopping the app here.
        """
        try:
            state = self._state_of(run_dir)
        except _StateUnreadable:
            return
        if state is None:
            return
        inputs = (state.run or {}).get("inputs") or {}
        if not inputs.get("definition"):
            return
        try:
            cand = run_input_path(run_dir, state).resolve()
        except (ValueError, OSError):
            return
        if cand.is_file():
            self.brief.base_definition = cand

    def _state(self):
        if self.run_dir is None:
            return None
        return self._state_of(self.run_dir)

    def _state_of(self, run_dir: Path):
        """Load ``run_dir/state.json``: absent means a first run, unreadable does not."""
        path = Path(run_dir) / "state.json"
        if not path.is_file():
            return None
        try:
            return load_state_file(path)
        except Exception as exc:              # noqa: BLE001 - it must be visible
            raise _StateUnreadable(
                f"{path.name} in run {Path(run_dir).name!r} cannot be read: "
                f"{exc}") from exc

    def _run_status(self, run_dir: Path):
        """``state.run.status`` for the run list, or None when it cannot be read."""
        try:
            st = self._state_of(run_dir)
        except _StateUnreadable:
            return None
        return ((st.run or {}).get("status") if st is not None else None)

    def _require_run(self, run_id) -> Path:
        """The run this mutating call is for, or a structured refusal.

        A tab can be showing run X while the server has moved to Y.  Every
        mutating call names its run so that write can never land in Y (audit S1).
        A run that is still being written is refused as well: the pipeline saves
        the whole state after every stage, so a decision written into it now
        would be replaced by the next save without a trace (review of #13).
        """
        if run_id in (None, ""):
            raise ApiError("run_id_required",
                           "name the run this call is for; the host may have "
                           "switched to another one", status=400)
        if self.run_dir is None:
            raise ApiError("no_run", "there is no run to act on", status=409)
        got = str(run_id)
        if got != self.run_dir.name:
            raise ApiError("run_mismatch",
                           f"this call names run {got!r} but the host is on "
                           f"{self.run_dir.name!r}; reload the page",
                           status=409, expected=self.run_dir.name, got=got)
        with self._lock:
            in_flight = (self._run.get("state") == "running"
                         and self._run.get("run_id") == self.run_dir.name)
        if in_flight or self._run_status(self.run_dir) == "running":
            raise ApiError("run_in_progress",
                           f"run {self.run_dir.name!r} is still being written; "
                           "wait for the pipeline to finish", status=409)
        return self.run_dir

    # ------------------------------------------------------------------ view
    def view(self) -> dict:
        outside = self._outside_project()
        if outside:
            raise ApiError("outside_project", outside, status=400)
        draft = self.brief.draft()
        unreadable = None
        try:
            state = self._state()
        except _StateUnreadable as exc:
            # Keep going: the page needs the whole shell, not only an error.
            state, unreadable = None, str(exc)
        logs = self._logs()
        v = _view.build_view(state if state is not None else {},
                             run_dir=self.run_dir, brief=draft["values"],
                             host="local", logs=logs)
        v["live"] = self.progress()
        v["definitions"] = self.brief.definitions()
        v["runs"] = self.runs()
        v["brief_draft"] = draft
        # The frozen brief is the authority for the revision and its hash.  The
        # pipeline does not write them into state.json, so without this the
        # summary would always show a blank revision.
        if draft["revision"] is not None:
            v["current_state"]["brief_revision"] = draft["revision"]
            v["current_state"]["input_hash"] = draft["input_hash"]
        # the frozen brief's own warnings stay on the page (their count is the
        # summary band's warning count too), beside the run's own warnings
        v["current_state"]["warnings"] = (len(draft.get("warnings") or [])
                                          + len(v["current_state"].get("run_warnings")
                                                or []))
        v["brief_actions"] = _view.brief_actions_for(
            v["completion"], editable=True,
            changed=bool(draft["values"]) and not self._frozen_matches(draft))
        if state is not None:
            v["project"]["name"] = ((state.project or {}).get("name")
                                    or v["project"]["name"])
        if unreadable is not None:
            v = self._state_error_view(v, unreadable)
        return v

    def _state_error_view(self, v: dict, message: str) -> dict:
        """Turn a normal view into the "state cannot be read" view.

        The shape is the one ``build_view`` produced, never a hand-built dict:
        the page draws its shell only from a view that carries ``view_schema``
        and the keys the view model always has, so a missing key made app.js
        fall back to ``viewerOnly()``, which removes the tabs and never renders
        the message (review of HORN-17).

        It keeps the shell (tabs, definitions, run list), never falls back to
        the first-run view, and never offers to act on the run.
        """
        v["mode"] = "state_error"
        v["error"] = {"code": "state_unreadable", "message": message}
        v["next_action"] = None
        v["outcome"] = {}
        v["current_state"] = {}
        v["completion"] = {}
        v["brief_actions"] = {}
        v["run"] = {"run_id": (self.run_dir.name if self.run_dir else None)}
        return v

    def _frozen_matches(self, draft: dict) -> bool:
        frozen = self.brief._read_yaml(self.brief.dir / "brief.yaml")  # noqa: SLF001
        if not frozen:
            return False
        return (frozen.get("input_hash") or "") == _values_hash(draft["values"])

    def _logs(self) -> dict:
        if self.run_dir is None:
            return {}
        path = self.run_dir / "logs.jsonl"
        if not path.is_file():
            return {}
        return _view._read_logs(self.run_dir)          # noqa: SLF001 - same module family

    # ------------------------------------------------------------- the brief
    def save_draft(self, values: dict) -> dict:
        out = self.brief.save_draft(values)
        out["view"] = self.view()
        return out

    def freeze(self, values: dict, *, base=None) -> dict:
        """Freeze only when the model says every hard-required answer is present.

        ``base`` is the starting definition's file name, chosen in the page when
        a fresh project holds more than one; the brief store resolves it.
        """
        check = _view.build_view(self._state() or {}, run_dir=self.run_dir,
                                brief=values or {}, host="local")
        completion = check["completion"]
        if not completion["complete"]:
            return {"ok": False, "field_errors": {
                "_completion": f"{completion['blocker_count']} required answer(s) "
                               f"still missing"},
                "warnings": [], "view": self.view()}
        out = self.brief.freeze(values or {}, author=self.author, base=base)
        out["view"] = self.view()
        return out

    # --------------------------------------------------------------- the run
    def start_run(self, definition=None, *, wait=False, run_3d: bool = False) -> dict:
        """Start one run under the lock; ``run_3d`` adds the 3-D stage.

        The Viewer's Run 3-D check button sets it for that run; a frozen brief
        with ``run_3d: yes`` sets it for every run started from that brief.  The
        lock is unchanged: a second click while one is in flight is refused here.
        """
        if not self._lock.acquire(blocking=False):
            raise ApiError("run_in_progress",
                           "a run is already in flight", status=409)
        try:
            if self._run.get("state") == "running":
                raise ApiError("run_in_progress", "a run is already in flight",
                               status=409)
            path = self._definition_path(definition)
            limits = self._limits_for(path)
            if run_3d:
                limits["run_3d"] = True
            self._run.update({"state": "running", "run_id": None, "stage": None,
                              "started_utc": _now(), "finished_utc": None,
                              "error": None, "definition": str(path.relative_to(self.root)),
                              "messages": [], "limits": limits})
        finally:
            self._lock.release()

        def work():
            try:
                summary = self._runner(path, self.run_root, limits,
                                       self._note_progress)
                self._adopt_run(summary.get("run_id"))
                with self._lock:
                    self._run.update({"state": "done", "run_id": summary.get("run_id"),
                                      "finished_utc": _now()})
            except Exception as exc:               # noqa: BLE001 - reported, not raised
                # A run that died still left a state behind: point at it, so
                # /api/progress cannot show the previous run next to "failed".
                newest = self._newest_run()
                if newest is not None:
                    self._adopt_run(newest.name)
                with self._lock:
                    self._run.update({"state": "failed", "error": str(exc),
                                      "finished_utc": _now()})

        if wait:
            work()
        else:
            threading.Thread(target=work, name="hornflow-run", daemon=True).start()
        return self.progress()

    def _note_progress(self, message: str) -> None:
        with self._lock:
            self._run["stage"] = str(message).strip("[]")
            self._run["messages"] = (self._run["messages"] + [str(message)])[-LOG_TAIL:]

    def _adopt_run(self, run_id) -> None:
        """Point at the new run only if it really exists.

        A runner that fails early (or a fake one) leaves no state.json; adopting
        it anyway would send every later request to a directory that is not there.
        """
        if not run_id:
            return
        try:
            cand = safe_under(self.run_root, run_id)
        except ApiError:
            return
        if (cand / "state.json").is_file():
            self.run_dir = cand
            self._base_follows_run(cand)

    def _definition_path(self, definition) -> Path:
        """A run may use a frozen definition or any definition in the allow-list."""
        allowed = {d["name"]: d for d in self.brief.definitions()}
        if definition in (None, "", "frozen"):
            frozen = self.brief._read_yaml(self.brief.dir / "brief.yaml")  # noqa: SLF001
            if not frozen.get("definition"):
                raise ApiError("no_frozen_brief",
                               "no frozen brief yet: freeze one first", status=409)
            return safe_under(self.root, frozen["definition"])
        if definition not in allowed:
            raise ApiError("unknown_definition",
                           f"{definition!r} is not one of the available definitions")
        return safe_under(self.root, allowed[definition]["path"])

    def _limits_for(self, path: Path) -> dict:
        try:
            import yaml

            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            limits = dict((raw.get("brief") or {}).get("limits") or {})
        except Exception:                          # noqa: BLE001
            limits = {}
        limits.setdefault("wall_mm", 18.0)
        return limits

    # ------------------------------------------------------------- progress
    def progress(self) -> dict:
        """Structured progress: the run lock plus the authoritative stage state.

        The browser never parses ``logs.jsonl``; everything it shows is assembled
        here from the pipeline's own callback and from ``state.json``.  While a
        run is in flight the counts come from that run, not from whichever run
        was selected before it (audit S6). Skipped stages count towards completion,
        but not towards the number passed.
        """
        with self._lock:
            live = dict(self._run)
        messages = list(live.pop("messages", None) or [])
        run_dir = self._progress_run_dir(live)
        stages = []
        total = done = passed = skipped = 0
        if run_dir is not None:
            try:
                st = self._state_of(run_dir)
            except _StateUnreadable:
                st = None
            if st is not None:
                for name, rec in (st.stages or {}).items():
                    status = str((rec or {}).get("status", "pending"))
                    stages.append({"stage": name, "status": status,
                                   "detail": str((rec or {}).get("detail", "") or "")})
                total = len(stages)
                passed = sum(1 for s in stages if s["status"] == "passed")
                skipped = sum(1 for s in stages if s["status"] == "skipped")
                done = passed + skipped
        return {
            "state": live.get("state"),
            "run_id": live.get("run_id"),
            "stage": live.get("stage"),
            "definition": live.get("definition"),
            "limits": live.get("limits") or {},
            "started_utc": live.get("started_utc"),
            "finished_utc": live.get("finished_utc"),
            "error": live.get("error"),
            "messages": messages,
            "stages": stages,
            "stages_total": total,
            "stages_passed": passed,
            "stages_skipped": skipped,
            "stages_done": done,
            "percent": (round(100.0 * done / total) if total else 0),
            "run_dir": self._project_rel(run_dir) if run_dir else None,
        }

    def _progress_run_dir(self, live: dict) -> Path | None:
        """The run ``progress()`` describes: the one in flight, else the selection.

        A runner reports its run id only when it returns, but its run folder is
        the newest one on disk, because run ids sort by UTC timestamp.  Reading
        it is what keeps the bar on this run instead of the previous one (S6).
        """
        if live.get("state") == "running":
            newest = self._newest_run()
            if newest is not None:
                return newest
        if self.run_dir is not None:
            return self.run_dir
        run_id = live.get("run_id")
        if not run_id:
            return None
        try:
            return safe_under(self.run_root, run_id)
        except ApiError:
            return None

    # --------------------------------------------------------------- import
    def _finished_state(self, run_id, *, what: str) -> tuple[Path, object]:
        """The run folder and its finished state, or a refusal naming ``what``.

        Four endpoints opened a run the same way; one copy is one place where an
        unreadable state or a run still being written is worded (plan task 0.6).
        """
        run_dir = self._require_run(run_id)
        try:
            state = load_state_file(run_dir / "state.json")
        except (OSError, ValueError) as exc:
            raise ApiError("state_unreadable",
                           f"this run's state.json cannot be read: {exc}",
                           status=409) from None
        if str((state.run or {}).get("status") or "") == "running":
            raise ApiError("run_in_progress",
                           f"this run is still being written; {what}",
                           status=409)
        return run_dir, state

    def _save_definition(self, run_dir: Path, state, overrides: dict,
                         drop=(), stamps=None) -> dict:
        """Write a variant definition and start it; a refusal leaves nothing behind.

        Both "save the bench" and "save the bend" go through here, so a variant is
        written and started the same way however it was asked for (plan task 0.6).
        """
        from ..io.state_store import run_input_path

        with self._lock:
            if self._run.get("state") == "running":
                raise ApiError("run_in_progress",
                               "a run is already in flight", status=409)
        path = self.brief.write_variant(run_input_path(run_dir, state), overrides,
                                        parent_run_id=run_dir.name, drop=drop,
                                        stamps=stamps)
        try:
            started = self.start_run(definition=path.name)
        except ApiError:
            # start_run re-checks under the lock, so it can still refuse; the
            # definition must not survive a refusal.
            self._remove_variant(path)
            raise
        return {"definition": str(path.relative_to(self.root)), "run": started}

    def preview(self, *, run_id, overrides) -> dict:
        """Simulate the run's snapshot with slider overrides; write nothing."""
        from .preview import preview as _preview

        run_dir, state = self._finished_state(
            run_id, what="the preview waits for it to end")
        return _preview(run_dir, state, overrides or {})

    # ---------------------------------------------------------------- variant
    def save_variant(self, *, run_id, overrides, mouth_area_m2=None, name=None) -> dict:
        """Save the bench overrides as a new definition and start a run with it.

        The definition is written by the brief store (self-contained, proved
        loadable with the strict loader), then started through the one
        allow-listed path, so a variant is an ordinary run: it mints a new id and
        overwrites nothing (Phase 1 Task 7).
        """
        from .preview import check_overrides

        if name is not None and (not isinstance(name, str) or len(name.strip()) > 100):
            raise ApiError("bad_name", "the variant name must be text of at most 100 characters",
                           field="name")
        name = name.strip() if name else ""
        stamps = {"name": name} if name else None
        run_dir, state = self._finished_state(run_id, what="save the variant when it ends")
        applied = check_overrides(overrides)
        words = "the settings you changed"
        if mouth_area_m2 not in (None, ""):
            # The Build card's mouth decision: the sizes it may pick are the ones
            # this run measured, never a free number (T3a, HORN-184).
            portable = _view._as_dict(state).get("portable") or {}
            known = [float(row.get("area_m2"))
                     for row in (portable.get("mouth_options") or [])]
            try:
                area = float(mouth_area_m2)
            except (TypeError, ValueError):
                area = None
            if area is None or not any(abs(area - value) < 1e-6 for value in known):
                raise ApiError("bad_mouth",
                               f"{mouth_area_m2!r} is not one of the mouth sizes this "
                               "run measured", field="mouth_area_m2")
            # A definition writes the mouth area in cm2; the loader reads m2.
            applied["horn.mouth_area"] = area * 1e4
            words = f"the {area:.2f} m2 mouth"
            # The flare follows from the mouth, the throat and the length the
            # definition already carries, so the frozen fc is dropped
            # (mouth_size.mouth_options sets fc=None for the same reason).
            out = self._save_definition(run_dir, state, applied, drop=("target.fc",),
                                        stamps=stamps)
        else:
            out = self._save_definition(run_dir, state, applied, stamps=stamps)
        # One sentence the page prints as it stands, so the person sees what just
        # happened without reading an id (HORN-237).
        out["notice"] = {"text": (f"Started a new design with {words}. It is running "
                                  "now; the diary shows it until it finishes."),
                         "tone": "ok"}
        return out

    def _remove_variant(self, path: Path) -> None:
        """Delete a variant definition and the driver copy written beside it."""
        stem = path.with_suffix("")
        for candidate in [path, *sorted(path.parent.glob(stem.name + ".driver.*"))]:
            try:
                candidate.unlink()
            except FileNotFoundError:
                pass

    # ------------------------------------------------------------------ bend
    def bend_preview(self, *, run_id, path_spec) -> dict:
        """The live checks for a drawn path; write nothing, start nothing."""
        from .bend import bend_preview as _bend_preview

        run_dir, state = self._finished_state(
            run_id, what="the preview waits for it to end")
        return _bend_preview(run_dir, state, path_spec)

    def save_bend(self, *, run_id, path_spec) -> dict:
        """Save a drawn path as a fold candidate definition and start a run.

        The path goes into a variant through the brief store, so it is an ordinary
        definition with a `fold` block: proved loadable, self-contained, and it
        overwrites nothing (plan Design call 3).  The moment of the save travels
        with the definition, because the fold becomes the design from then on
        (ADR-0019) and the header prints the day.
        """
        from ..domain.evidence import now_utc
        from .bend import parse_path

        run_dir, state = self._finished_state(run_id, what="save the bend when it ends")
        spec = parse_path(path_spec)
        return self._save_definition(run_dir, state,
                                     {"fold.path_spec": spec.to_dict()},
                                     stamps={"saved_utc": now_utc()})

    # ------------------------------------------------------------ measurement
    def measurement_import(self, *, run_id=None, text=None, source_name=None,
                           distance_m=None, drive_vrms=None,
                           on_ground=None) -> dict:
        """Read one REW export, align it and store it against the run."""
        import math
        from dataclasses import replace

        import numpy as np

        from .. import response, theory
        from ..io.state_store import run_params
        from ..measure import align, compare, rew

        run_dir = self._require_run(
            run_id or (self.run_dir.name if self.run_dir else None))
        if text is None or not str(text).strip():
            raise ApiError("measurement_required", "choose a REW text export",
                           status=400)
        if distance_m is None:
            raise ApiError("distance_required",
                           "give the measurement distance in metres",
                           status=400, field="distance_m")
        if drive_vrms is None:
            raise ApiError("drive_required",
                           "give the measurement drive in V rms",
                           status=400, field="drive_vrms")
        if on_ground is None:
            raise ApiError("ground_required",
                           "say whether the measurement was on the ground",
                           status=400, field="on_ground")
        name = Path(str(source_name or "measurement.txt")).name or "measurement.txt"
        folder = Path(run_dir) / "measurements"
        folder.mkdir(parents=True, exist_ok=True)
        path = safe_under(folder, name)
        path.write_text(str(text), encoding="utf-8")
        measurement = rew.read_rew_txt(path, distance_m=float(distance_m),
                                       drive_vrms=float(drive_vrms),
                                       on_ground=bool(on_ground))
        state = load_state_file(Path(run_dir) / "state.json")
        params = run_params(Path(run_dir), state)
        design = theory.solve_design(params.horn, params.target,
                                     c=params.simulation.c,
                                     rho=params.simulation.rho)
        diagonal = math.hypot(design.mouth_width, design.mouth_height)
        curves = self.view().get("curves") or {}
        # The model curve is the brief's own level; the chart may be at the gate
        # voltage.  Compare at the model level, then draw the measured curve at
        # the chart's level so it sits on the chart, and name both.
        model_vrms = float(params.simulation.voltage)
        chart_vrms = float(curves.get("drive_vrms") or model_vrms)
        model_distance = float(curves.get("distance_m")
                               or params.simulation.observation_distance)
        free = response.simulate(replace(
            params, simulation=replace(params.simulation, half_space=False)))
        ground = response.simulate(replace(
            params, simulation=replace(params.simulation, half_space=True)))
        model_curves = {
            "free": {"f_hz": free.f, "spl_db": free.spl},
            "ground": {"f_hz": ground.f, "spl_db": ground.spl},
        }
        aligned = align.align(measurement, model_distance, model_vrms, diagonal)
        comparison = compare.compare(aligned, model_curves)
        model_f = np.asarray(curves.get("f_hz") or free.f, dtype=float)
        overlay = np.interp(np.log10(model_f), np.log10(aligned.freq_hz),
                            aligned.spl_db)
        if chart_vrms != model_vrms:
            overlay = overlay + 20.0 * math.log10(chart_vrms / model_vrms)
        block = {
            "source_name": measurement.source_name,
            "on_ground": bool(on_ground),
            "distance_m": float(distance_m), "drive_vrms": float(drive_vrms),
            "model_distance_m": model_distance, "model_vrms": model_vrms,
            "chart_vrms": chart_vrms,
            "drive_note": (f"compared at {model_vrms:g} V; drawn at the "
                           f"chart's {chart_vrms:g} V" if chart_vrms != model_vrms
                           else f"compared and drawn at {model_vrms:g} V"),
            "label": comparison.label,
            "f_hz": [float(value) for value in model_f],
            "spl_db": [float(value) for value in overlay],
            "deviation_db": [float(value) for value in comparison.deviation_db],
            "third_octave": comparison.third_octave,
            "worst_db": comparison.worst_db, "worst_hz": comparison.worst_hz,
            "rules": comparison.rules, "warnings": comparison.warnings,
            "three_d": comparison.three_d,
        }
        entry = compare.store_comparison(Path(run_dir), comparison)

        def apply(st):
            st.extra["measurement"] = block
            return block

        update_state(Path(run_dir) / "state.json", apply)
        return {"ok": True, "measurement": block, "diary": entry}

    # ----------------------------------------------------------------- diary
    def diary(self) -> dict:
        """The Design Diary: every run, and the newest completed run's card.

        The run on screen is asked for by name, so ``--run-dir runs/g3/run_x``
        lists it too even though it sits outside the run root: without that the
        timeline showed only the root's older runs while the page showed this one.
        """
        from . import diary as _diary

        extra = [self.run_dir] if self.run_dir is not None else []
        return {"timeline": _diary.timeline(self.run_root, extra=extra),
                "current": _diary.current_card(self.run_root, extra=extra)}

    def diary_diff(self, a, b) -> dict:
        """The input keys that differ between two runs."""
        from . import diary as _diary

        if a in (None, "") or b in (None, ""):
            raise ApiError("run_id_required", "name both runs to compare",
                           status=400)
        for run_id in (a, b):
            self._require_existing(run_id)
        return _diary.diff(self.run_root, a, b)

    def diary_compare(self, a, b) -> dict:
        """Two designs side by side: every number both runs carry, and the difference."""
        from . import diary as _diary

        if a in (None, "") or b in (None, ""):
            raise ApiError("run_id_required", "name both runs to compare", status=400)
        for run_id in (a, b):
            self._require_existing(run_id)
        return _diary.compare(self.run_root, a, b)

    def diary_overlay(self, ids) -> dict:
        """The SPL series of several runs, or the reason they cannot be shown together."""
        from . import diary as _diary

        ids = [str(run_id) for run_id in (ids or []) if str(run_id or "").strip()]
        if not ids:
            raise ApiError("run_id_required", "name at least one run to overlay",
                           status=400)
        if len(ids) > 8:
            raise ApiError("too_many_runs", "at most 8 runs can be overlaid",
                           status=400)
        for run_id in ids:
            self._require_existing(run_id)
        return _diary.overlay(self.run_root, ids)

    def _require_existing(self, run_id) -> Path:
        """A run folder that exists, or a clear refusal.

        A run id carries its own timestamp and a ``+`` offset; a client that
        forgets to percent-encode it arrives with a space instead, and that must
        read as "no such run", never as an empty curve.
        """
        run_dir = safe_under(self.run_root, run_id)
        if not (run_dir / "state.json").is_file():
            raise ApiError("no_such_run", f"no run {run_id!r}", status=404)
        return run_dir

    def diary_note(self, *, run_id, text) -> dict:
        """Append a note to the run's log.  A note is never a decision.

        The write goes through the locked state writer, and a run that is still
        being written is refused: the next stage save would replace the note
        without a trace (Phase 1 Task 3).
        """
        from . import diary as _diary

        run_dir = self._require_run(run_id)
        if text is not None and not isinstance(text, str):
            raise ApiError("note_not_text", "a note is text", status=400)
        text = str(text or "").strip()
        if not text:
            raise ApiError("note_required", "write something in the note")
        if len(text) > _diary.NOTE_MAX:
            raise ApiError("note_too_long",
                           f"a note may not be longer than {_diary.NOTE_MAX} "
                           "characters")
        entry = {"utc": _now(), "stage": "DIARY", "event": "note",
                 "text": text, "actor": self.author or ""}

        def apply(st):
            if str((st.run or {}).get("status") or "") == "running":
                raise ApiError("run_in_progress",
                               "this run is still being written; add the note "
                               "when it ends", status=409)
            st.decision_log.append(dict(entry))
            return dict(entry)

        try:
            written = update_state(run_dir / "state.json", apply)
        except (OSError, ValueError) as exc:
            # An unreadable state is reported, never a 500 (batch A verdict, #29).
            raise ApiError("state_unreadable",
                           f"this run's state.json cannot be read: {exc}",
                           status=409) from None
        return {"ok": True, "note": written}

    # --------------------------------------------------- the 3-D check on GitHub
    def check3d_command(self, kind: str = CHECK3D_STAGE) -> str:
        """The exact command a reader runs by hand when gh is not usable here."""
        return check3d_command(check3d_kind(kind))

    def check3d_state(self) -> dict:
        """Both buttons' state, settling any dispatch that has finished.

        The host owns the download: an artifact is useless where it lands, so a
        finished run is fetched with `gh run download` into this run's folder and
        merged into its state.json once, and the page redraws the tabs from the
        run it already has open.
        """
        out = {kind: self._check3d_state(kind) for kind in CHECK3D_KINDS}
        merged = any(bool(entry.pop("_merged", False)) for entry in out.values())
        out["view"] = self.view() if merged else None
        return out

    def start_check3d(self, kind=None) -> dict:
        """Start one 3-D measurement for the run on screen, and record the dispatch.

        The stage solves this run's own design, so the definition it was started
        from has to be a file in the repository: CI checks out the repository and
        nothing else, and a design that is not there would be a different horn.
        """
        kind = check3d_kind(kind)
        plan = check3d_plan(kind)
        if self.run_dir is None:
            raise ApiError("no_run", "there is no run to check yet", status=409)
        definition = self._definition_for_ci() if kind == CHECK3D_STAGE else None
        started = start_check3d(kind, definition=definition, points=plan["points"])
        if not started.get("started"):
            return started
        run = started.get("run") or {}
        plan = {**plan, "definition": definition or ""}
        self._check3d_record_dispatch(kind, plan, run)
        return {**started, "case": plan["case"], "plan": plan,
                "state": str(run.get("status") or "queued"),
                "message": ("the 3-D check is running in CI; the Sound tab fills "
                            "when it lands." if kind == CHECK3D_STAGE else
                            "the fixed JBL mouth example is running in CI; it does "
                            "not calculate the current design.")}

    def _check3d_record(self, kind: str) -> dict:
        """This run's record for one check: the stage's 3-D block, or the mouths'."""
        state = self._state()
        validation = (_view._as_dict(state).get("validation") or {}) if state else {}
        key = "three_d" if kind == CHECK3D_STAGE else "ground"
        return dict(validation.get(key) or {})

    def _check3d_update(self, kind: str, change) -> None:
        """Change one record in this run's state, through the locked writer."""
        key = "three_d" if kind == CHECK3D_STAGE else "ground"

        def one(st):
            record = dict(st.validation.get(key) or {})
            change(record)
            st.validation[key] = record

        update_state(self.run_dir / "state.json", one)

    def _check3d_last(self, kind: str) -> dict | None:
        """The last measured run: its id, its commit and how long it took."""
        record = self._check3d_record(kind)
        github = record.get("github") or {}
        if not github.get("run_id"):
            return None
        return {"run_id": github.get("run_id"), "commit": github.get("commit"),
                "url": github.get("url"), "finished_utc": github.get("finished_utc"),
                "seconds": github.get("seconds"),
                "points": github.get("points") or record.get("band_points")}

    def _check3d_state(self, kind: str) -> dict:
        """One button's state: idle, running, failed, or merged just now."""
        record = self._check3d_record(kind)
        out = {**check3d_plan(kind), "command": check3d_command(kind),
               "state": "idle", "run": None, "last": self._check3d_last(kind),
               "message": "", "_merged": False}
        if self.run_dir is None:
            return {**out, "state": "no_run",
                    "message": "there is no run to check yet."}
        pending = record.get("pending") or {}
        if not pending:
            error = (record.get("error") or {}).get("text")
            return {**out, "state": ("failed" if error else
                                     ("done" if out["last"] else "idle")),
                    "message": error or "", "last": self._check3d_last(kind)}
        run_id = pending.get("run_id")
        run = _gh_json("run", "view", str(run_id), "--json",
                       "databaseId,status,conclusion,url,jobs")
        if run is None:
            return {**out, "state": "unknown",
                    "message": f"gh could not read run {run_id}."}
        out["run"] = run
        status = str(run.get("status") or "")
        if status != "completed":
            progress = _check3d_progress(pending, run)
            return {**out, "state": status or "queued", "progress": progress,
                    "message": _check3d_progress_text(run_id, progress)}
        conclusion = str(run.get("conclusion") or "no conclusion")
        if conclusion != "success":
            self._check3d_failed(kind, run, f"the CI run ended {conclusion}")
            return {**out, "state": "failed",
                    "message": f"the CI run ended {conclusion}."}
        try:
            message = self._check3d_merge(kind, run)
        except ApiError as exc:
            self._check3d_failed(kind, run, exc.message)
            return {**out, "state": "failed", "message": exc.message}
        return {**out, "state": "merged", "message": message, "_merged": True,
                "last": self._check3d_last(kind)}

    def _check3d_failed(self, kind: str, run: dict, text: str) -> None:
        """Clear the pending marker and keep what went wrong on the record."""
        def change(record):
            record.pop("pending", None)
            record["error"] = {"text": text, "run_id": run.get("databaseId"),
                               "url": run.get("url"), "utc": _now()}
        self._check3d_update(kind, change)

    def _check3d_record_dispatch(self, kind: str, plan: dict, run: dict) -> None:
        """Write the dispatch into the run's state, so a reload resumes it."""
        pending = {"run_id": run.get("databaseId"), "url": run.get("url"),
                   "case": plan["case"], "points": int(plan["points"]),
                   "definition": plan.get("definition") or None,
                   "dispatched_utc": _now()}

        def change(record):
            record["pending"] = pending
            record.pop("error", None)

        self._check3d_update(kind, change)

    def _definition_for_ci(self) -> str:
        """The definition CI can build: this run's own, when the repository holds it."""
        state = self._state()
        run = ((_view._as_dict(state).get("run") or {}) if state else {})
        raw = str(run.get("input_path") or "")
        if not raw:
            raise ApiError("no_definition",
                           "this run did not record the definition it was started "
                           "from, so CI cannot rebuild its design", status=409)
        path = Path(raw) if Path(raw).is_absolute() else self.root / raw
        try:
            relative = path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            raise ApiError("definition_outside",
                           f"the design {raw!r} lives outside the repository, so CI "
                           "cannot build it; start a run from a definition in params/, "
                           "or run the pipeline here with --run-3d",
                           status=409) from None
        inside = subprocess.run(["git", "-C", str(self.root), "rev-parse",
                                 "--is-inside-work-tree"],
                                capture_output=True, text=True)
        if inside.returncode == 0:
            tracked = subprocess.run(["git", "-C", str(self.root), "ls-files",
                                      "--error-unmatch", relative],
                                     capture_output=True, text=True)
            if tracked.returncode != 0:
                raise ApiError("definition_untracked",
                               f"the design {relative!r} is not committed, so CI "
                               "cannot build it; freeze it from a definition in "
                               "params/, or run the pipeline here with --run-3d",
                               status=409)
        return relative

    def _check3d_merge(self, kind: str, run: dict) -> str:
        """Fetch the finished run's artifact into this run and merge its blocks."""
        run_id = int(run.get("databaseId"))
        folder = self.run_dir / "deliverables" / "three_d"
        if kind == CHECK3D_STAGE:
            payload = self._check3d_download(run_id, ARTIFACT_STAGE.format(run_id),
                                             folder, "three_d.json")
            return self._check3d_merge_stage(payload, run)
        mouths = folder / "mouths"
        summary = self._check3d_download(run_id, ARTIFACT_MOUTHS.format(run_id),
                                         mouths, "summary.json")
        return self._check3d_merge_mouths(summary,
                                          self._check3d_file(mouths, "mouths.json"),
                                          run)

    def _check3d_download(self, run_id: int, name: str, folder: Path,
                          filename: str) -> dict:
        """`gh run download` one artifact here, and read the file it has to hold."""
        done = _gh("run", "download", str(run_id), "--name", name, "--dir", str(folder))
        if done.returncode != 0:
            raise ApiError("download_failed",
                           (done.stderr or done.stdout).strip()[:300], status=502)
        payload = self._check3d_file(folder, filename)
        if not payload:
            raise ApiError("artifact_empty",
                           f"the run's artifact carries no {filename}", status=502)
        return payload

    def _check3d_file(self, folder: Path, filename: str) -> dict:
        """One file an artifact wrote, wherever the archive put it, as JSON."""
        found = sorted(Path(folder).rglob(filename))
        if not found:
            return {}
        try:
            return json.loads(found[-1].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _check3d_merge_stage(self, payload: dict, run: dict) -> str:
        """The stage's 3-D blocks into this run, guarded by the design's own sha."""
        three_d = dict(payload.get("three_d") or {})
        if str(three_d.get("status") or "") != "passed":
            raise ApiError("no_record",
                           "the CI stage recorded no 3-D pass, so nothing is merged",
                           status=502)
        state = self._state()
        raw = _view._as_dict(state)
        inputs = (raw.get("run") or {}).get("inputs") or {}
        mine = inputs.get("definition_sha256")
        theirs = str(payload.get("design_sha256") or "")
        if not mine or not theirs:
            raise ApiError("design_unverified",
                           "the run or CI artifact lacks the definition fingerprint, "
                           "so the 3-D result cannot be attributed to this design",
                           status=409)
        if str(mine) != theirs:
            raise ApiError("design_moved",
                           "CI built a different design than this run: "
                           f"{str(mine)[:9]} against {theirs[:9]}", status=409)
        other_inputs = payload.get("inputs") or {}
        if (not inputs.get("driver_sha256") or not other_inputs.get("driver_sha256")
                or inputs["driver_sha256"] != other_inputs["driver_sha256"]):
            raise ApiError("design_unverified",
                           "the driver fingerprint is missing or does not match; "
                           "the 3-D result cannot be attributed to this design",
                           status=409)
        geometry = ((raw.get("validation") or {}).get("design") or {}).get(
            "geometry_sha256")
        if not geometry or geometry != three_d.get("geometry_sha256"):
            raise ApiError("design_unverified",
                           "the displayed geometry fingerprint is missing or does "
                           "not match the 3-D result", status=409)
        runs = raw.get("simulation_runs") or []
        analysis = ((raw.get("validation") or {}).get("excursion") or {})
        expected = {"drive_v": (runs[0] or {}).get("drive_voltage_v") if runs else None,
                    "distance_m": analysis.get("observation_distance_m")}
        for key, value in expected.items():
            try:
                recorded = float(three_d[key])
                actual = float(value)
                matches = (isfinite(recorded) and isfinite(actual)
                           and recorded > 0 and actual > 0
                           and isclose(recorded, actual, rel_tol=1e-9))
            except (KeyError, TypeError, ValueError):
                matches = False
            if not matches:
                raise ApiError("design_unverified",
                               f"the 3-D {key} is missing or does not match the run",
                               status=409)
        github = dict(payload.get("github") or {})
        github.update({"finished_utc": payload.get("finished_utc"),
                       "seconds": payload.get("seconds"),
                       "points": payload.get("points"),
                       "definition": payload.get("definition")})
        three_d["github"] = github
        field = dict(payload.get("field") or {})
        event = dict(payload.get("event") or {})

        def one(st):
            st.validation["three_d"] = three_d
            st.validation["field"] = field
            st.validation["event"] = event

        update_state(self.run_dir / "state.json", one)
        return (f"the 3-D check landed: run {github.get('run_id')} on "
                f"{str(github.get('commit') or '')[:9]}, "
                f"{duration_words(github.get('seconds'))} in CI, "
                f"{github.get('points') or 0} band points.")

    def _check3d_merge_mouths(self, summary: dict, curves: dict, run: dict) -> str:
        """Record the fixed JBL mouth example with its commit and date."""
        sizes = {}
        for row in (summary.get("result") or {}).get("sizes") or []:
            sizes[f"{float(row.get('area_m2')):.2f}"] = {
                "mean_db": (row.get("mean_db_60_200") or {}).get("value"),
                "ripple_db": (row.get("ripple_db_60_200") or {}).get("value")}
        if not sizes:
            raise ApiError("no_record",
                           "the mouth comparison recorded no mouth, so nothing is "
                           "merged", status=502)
        github = dict(curves.get("github") or {})
        github.update({"run_id": run.get("databaseId"), "url": run.get("url"),
                       "finished_utc": _now(), "seconds": summary.get("wall_s"),
                       "points": int(summary.get("points") or 0),
                       "commit": str(curves.get("measured_sha")
                                     or github.get("commit") or "")})
        record = {"available": True, "source": MOUTH_CASE, "github": github,
                  "band_hz": list(curves.get("band_hz") or []),
                  "points": int(summary.get("points") or 0), "sizes": sizes,
                  "curves": {key: value for key, value in curves.items()
                             if key != "github"}}

        def one(st):
            st.validation["ground"] = record

        update_state(self.run_dir / "state.json", one)
        return (f"the JBL mouth example landed, not the current design: "
                f"{len(sizes)} mouths, run "
                f"{github.get('run_id')} on {str(github.get('commit') or '')[:9]}, "
                f"{duration_words(github.get('seconds'))} in CI.")


# --------------------------------------------------------------------------- #
#  helpers
# --------------------------------------------------------------------------- #


def _hash_json(obj) -> str:
    from ..domain.ids import canonical_json

    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def _values_hash(values) -> str:
    return _hash_json({k: v for k, v in sorted((values or {}).items())})


def _run_pipeline(path, out_root, limits, progress):
    """The real runner: the existing pipeline entry point, in-process."""
    from ..workflow import run_pipeline

    return run_pipeline(path, out_root=str(out_root), limits=limits,
                        progress=progress)



