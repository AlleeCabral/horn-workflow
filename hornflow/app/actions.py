"""The app's mutating actions - pure Python, no HTTP.

Every action here is a thin, typed call into an existing HornFlow function:
`run_pipeline()`, `bem_import.import_into_run()`, the brief store, and the state
store.  The HTTP layer only routes and serialises, so the whole action surface is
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
import shutil
import subprocess
import threading
from pathlib import Path

from ..io.state_store import load_state_file, run_input_path, update_state
from . import view as _view
from .brief import BriefStore

# what the run-progress panel may show from logs.jsonl
LOG_TAIL = 40

# One import at a time per run directory (HORN-63): the comparison writes a
# figure and several artifacts, and the app is a ThreadingHTTPServer, so two
# requests for the same run must not interleave.  The lock is per run, so two
# different runs still import in parallel.
_IMPORT_LOCKS: dict[str, threading.Lock] = {}
_IMPORT_LOCKS_GUARD = threading.Lock()


def _import_lock(run_dir: Path) -> threading.Lock:
    key = str(Path(run_dir).resolve())
    with _IMPORT_LOCKS_GUARD:
        return _IMPORT_LOCKS.setdefault(key, threading.Lock())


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


CHECK3D_CASE = "mouth-ground"
CHECK3D_CASES = ("mouth-ground",)
CHECK3D_WORKFLOW = "bem.yml"


def import_export(run_dir, folder, *, tolerance_db=None) -> dict:
    """Validate and import one ``.vips`` export folder into one run.

    The single implementation behind the app's Import and validate button and the
    CLI's ``import`` command: the folder must sit inside the run's
    ``deliverables/bem``, the tolerance is bounded here, the import is serialised
    per run, and the two artifacts that project the state are refreshed once.
    """
    from ..physics.solvers import bem_manual
    from ..workflow import bem_import, decisions

    run_dir = Path(run_dir)
    if tolerance_db is not None:
        try:
            tolerance_db = bem_manual.check_tolerance(tolerance_db)
        except (TypeError, ValueError) as exc:
            raise ApiError("tolerance_out_of_range", str(exc), status=400) from None
    bem_dir = run_dir / "deliverables" / "bem"
    cand = Path(folder).resolve()
    try:
        cand.relative_to(bem_dir.resolve())
    except ValueError:
        raise ApiError("path_rejected",
                       f"{folder} is not inside the run's deliverables/bem",
                       status=400) from None
    if not cand.is_dir():
        raise ApiError(
            "no_export_folder",
            "the export folder does not exist yet. Do the GUI solve, export "
            "the .vips spectra into deliverables/bem/export, then import",
            status=409)
    from . import emit

    with _import_lock(run_dir):
        result = bem_import.import_into_run(run_dir, cand, tolerance_db=tolerance_db)
        # The import changed the authoritative state; rebuild the page and the
        # report here, in the app layer, instead of the workflow importing the app
        # back (review of #22).  Each artifact is refreshed on its own.
        emit.refresh_run(run_dir)
    return {"ok": bool((result.get("validation") or {}).get("passed")),
            "notice": decisions.import_notice(
                result.get("stored_state"),
                attempt_passed=result.get("attempt_passed") is not False),
            "state": result.get("state"),
            "stored_state": result.get("stored_state"),
            "attempt_passed": result.get("attempt_passed"),
            "validation": result.get("validation"),
            "report": result.get("report"),
            "tolerance_db": (result.get("validation") or {}).get("tolerance_db"),
            # The CLI's `import` command prints this line beside the checks; the
            # action computes it either way, so both surfaces say the same thing.
            "metrics": result.get("metrics")}


def _gh(*args: str):
    """The owner's own gh; a failure is a result, and no credential lives here."""
    return subprocess.run(["gh", *args], capture_output=True, text=True,
                          timeout=120, check=False)


def check3d_command(case: str = CHECK3D_CASE) -> str:
    """The exact command a reader runs by hand when gh is not usable here."""
    return "tools/task remote " + case


def _recent_check3d():
    """The last 3-D check run, from gh itself: no state is kept here."""
    done = _gh("run", "list", "--workflow", CHECK3D_WORKFLOW, "--limit", "1",
               "--json", "databaseId,status,conclusion,url")
    if done.returncode != 0:
        return None
    try:
        rows = json.loads(done.stdout or "[]")
    except ValueError:
        return None
    return rows[0] if rows else None


def check3d_state() -> dict:
    """The last 3-D check: its link and its state, or the command to run."""
    command = check3d_command()
    if shutil.which("gh") is None:
        return {"state": "unavailable", "run": None, "command": command}
    run = _recent_check3d()
    if not run:
        return {"state": "none", "run": None, "command": command}
    return {"state": str(run.get("status") or "unknown"), "run": run,
            "command": command}


def start_check3d(case=None) -> dict:
    """Start the 3-D check on GitHub with the owner's own gh login.

    The app holds no credential.  It uses the `gh` the owner is already logged in
    with; when that is missing or logged out, it starts nothing and returns the
    exact command instead (owner decision, T16).  The CLI's ``mouth-ground``
    command calls this same function.
    """
    case = str(case or CHECK3D_CASE)
    if case not in CHECK3D_CASES:
        raise ApiError("unknown_case", "no such 3-D case: " + case)
    command = check3d_command(case)
    if shutil.which("gh") is None:
        return {"started": False, "state": "unavailable", "run": None,
                "command": command,
                "message": "gh is not installed here, so run this by hand:"}
    if _gh("auth", "status").returncode != 0:
        return {"started": False, "state": "login_required", "run": None,
                "command": command,
                "message": "gh is not logged in here, so run this by hand:"}
    busy = _recent_check3d()
    if busy and str(busy.get("status")) != "completed":
        return {"started": False, "state": "busy", "run": busy,
                "command": command,
                "message": "another 3-D check is still running."}
    done = _gh("workflow", "run", CHECK3D_WORKFLOW, "-f", "case=" + case,
               "--ref", "main")
    if done.returncode != 0:
        raise ApiError("dispatch_failed",
                       (done.stderr or done.stdout).strip()[:300], status=502)
    run = _recent_check3d()
    return {"started": True, "state": str((run or {}).get("status") or "queued"),
            "run": run, "command": command, "case": case,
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

    def freeze(self, values: dict) -> dict:
        """Freeze only when the model says every hard-required answer is present."""
        check = _view.build_view(self._state() or {}, run_dir=self.run_dir,
                                brief=values or {}, host="local")
        completion = check["completion"]
        if not completion["complete"]:
            return {"ok": False, "field_errors": {
                "_completion": f"{completion['blocker_count']} required answer(s) "
                               f"still missing"},
                "warnings": [], "view": self.view()}
        out = self.brief.freeze(values or {}, author=self.author)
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
                with self._lock:
                    self._run.update({"state": "done", "run_id": summary.get("run_id"),
                                      "finished_utc": _now()})
                self._adopt_run(summary.get("run_id"))
            except Exception as exc:               # noqa: BLE001 - reported, not raised
                with self._lock:
                    self._run.update({"state": "failed", "error": str(exc),
                                      "finished_utc": _now()})
                # A run that died still left a state behind: point at it, so
                # /api/progress cannot show the previous run next to "failed".
                newest = self._newest_run()
                if newest is not None:
                    self._adopt_run(newest.name)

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
        was selected before it (audit S6); ``stages_passed`` counts a stage that
        is deliberately ``skipped`` as done, so a healthy run reaches 100%.
        """
        with self._lock:
            live = dict(self._run)
        messages = list(live.pop("messages", None) or [])
        run_dir = self._progress_run_dir(live)
        stages = []
        total = done = 0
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
                done = sum(1 for s in stages if s["status"] in ("passed", "skipped"))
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
            "stages_passed": done,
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
    def import_vips(self, *, run_id, subdir=None, tolerance_db=None) -> dict:
        """Validate + compare a ``.vips`` export.  The folder is never a path.

        ``tolerance_db=None`` means the manifest's tolerance, then the default;
        anything outside ``bem_manual.TOLERANCE_RANGE_DB`` is refused in
        ``import_export``, which the CLI's ``import`` command calls too, so a typo
        never reaches the comparison and the two surfaces cannot drift (D1).
        """
        run_dir = self._require_run(run_id)
        folder = safe_under(run_dir / "deliverables" / "bem", subdir or "export")
        res = import_export(run_dir, folder, tolerance_db=tolerance_db)
        res["view"] = self.view()
        return res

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
    def save_variant(self, *, run_id, overrides, mouth_area_m2=None) -> dict:
        """Save the bench overrides as a new definition and start a run with it.

        The definition is written by the brief store (self-contained, proved
        loadable with the strict loader), then started through the one
        allow-listed path, so a variant is an ordinary run: it mints a new id and
        overwrites nothing (Phase 1 Task 7).
        """
        from .preview import check_overrides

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
            out = self._save_definition(run_dir, state, applied, drop=("target.fc",))
        else:
            out = self._save_definition(run_dir, state, applied)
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
        """The Design Diary: every run, and the newest completed run's card."""
        from . import diary as _diary

        return {"timeline": _diary.timeline(self.run_root),
                "current": _diary.current_card(self.run_root)}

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

    # ------------------------------------------------------------- decision
    def decision(self, *, run_id, kind, reason=None, note="", actor=None,
                 now=None) -> dict:
        """Record a structured decision.  Never changes a measured BEM result."""
        from ..workflow import decisions

        run_dir = self._require_run(run_id)
        if kind not in decisions.DECISION_KINDS:
            raise ApiError("unknown_decision", f"unknown decision {kind!r}")
        if kind == "accept_unvalidated":
            if reason not in ACCEPT_REASONS:
                raise ApiError("reason_required", "choose one of the listed reasons",
                               allowed=list(ACCEPT_REASONS))
            if reason == "Other" and not str(note or "").strip():
                raise ApiError("note_required", "'Other' needs a note")

        effects = {
            "accept_unvalidated": "the acoustic result stays unvalidated",
            "accept_validated": "the BEM-validated result is accepted",
            "reject_design": "the design is rejected; a new candidate is needed",
        }

        def apply(st):
            bem = (st.validation or {}).get("bem_manual") or {}
            if decisions.last_decision({"decision_log": st.decision_log}) is not None:
                raise ApiError("already_decided",
                               "this run already holds a decision; a later BEM "
                               "import supersedes it, nothing else does", status=409)
            allowed = decisions.allowed_decisions(bem.get("state"))
            if kind not in allowed:
                if kind == "accept_unvalidated" and bem.get("state") == "BEM_VALIDATED":
                    raise ApiError("already_validated",
                                   "this candidate is BEM_VALIDATED; acceptance is "
                                   "not needed", status=409)
                raise ApiError("decision_not_allowed",
                               f"{kind} is not allowed while the BEM state is "
                               f"{bem.get('state')}", status=409,
                               allowed=sorted(allowed))
            entry = {
                "utc": now or _now(), "stage": "FINAL_DECISION",
                "event": "decision", "kind": kind, "reason": reason or "",
                "note": str(note or "").strip(), "actor": actor or self.author or "",
                "bem_state": bem.get("state"),
                "bem_status": (st.validation or {}).get("bem_status"),
                "tolerance_db": bem.get("tolerance_db"),
                "result_hash": _hash_json({"checks": bem.get("checks"),
                                           "metrics": bem.get("metrics")}),
                "effect": effects[kind],
                "superseded": False,
            }
            st.decision_log.append(entry)
            st.validation.setdefault("decisions", []).append(entry)
            if kind == "accept_unvalidated":
                st.validation["accepted_unvalidated"] = True
            return entry

        entry = update_state(run_dir / "state.json", apply)
        self._refresh_outputs(run_dir)
        return {"ok": True, "decision": entry, "view": self.view()}

    # --------------------------------------------------- the 3-D check on GitHub
    def check3d_command(self, case: str = CHECK3D_CASE) -> str:
        """The exact command a reader runs by hand when gh is not usable here."""
        return check3d_command(case)

    def check3d_state(self) -> dict:
        """The last 3-D check: its link and its state, or the command to run."""
        return check3d_state()

    def start_check3d(self, case=None) -> dict:
        """Start the 3-D check with the owner's own gh login (module function)."""
        return start_check3d(case)

    def _refresh_outputs(self, run_dir) -> dict:
        """Rebuild the view and the report after a write that changed state (S10, S12).

        Both artifacts are projections of ``state.json``, so a decision or an
        import must refresh them now rather than leave them stale until the next
        pipeline run.  ``emit.refresh_run`` refreshes each on its own: a run with
        no scene yet keeps whatever it has.
        """
        from . import emit

        return emit.refresh_run(run_dir)


# --------------------------------------------------------------------------- #
#  helpers
# --------------------------------------------------------------------------- #
ACCEPT_REASONS = _view.ACCEPT_REASONS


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



