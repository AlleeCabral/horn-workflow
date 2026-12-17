"""The words and the readers every tab shares.

The view model's vocabulary (the schema, the enum labels, the plain-word
helpers) and the readers that turn a run directory into what the tabs render.
Nothing here builds a tab: a builder lives beside the tab it serves.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ...io.artifacts import sha256_file


VIEW_SCHEMA = "1.3"

# The words the model must never print: enum values, stage ids and question ids are
# addresses, and the screen reads the model's plain words instead (T1).  The model
# publishes the list (``internal_names``) so a tab's guard reads it from the view
# rather than carrying its own copy, which could drift from the state's ids.
INTERNAL_WORDS = (
    "pending_external", "needs_input", "in_progress", "closed_rejected",
    "first_run", "state_error", "not_applicable", "n/a dB", "headless",
)

# The headless 3-D record's own words (HORN-217: the headless solve is the only
# 3-D evidence).  `validation.three_d` carries the oracles' state and badge; a run
# with no record, or one whose solver was skipped, has not run the check.
THREE_D_STATE_LABELS = {"BEM_VALIDATED": "validated",
                        "BEM_UNVALIDATED": "not validated"}


def three_d_matches_design(validation: dict) -> bool:
    validation = validation or {}
    expected = (validation.get("design") or {}).get("geometry_sha256")
    actual = (validation.get("three_d") or {}).get("geometry_sha256")
    return bool(expected and actual and expected == actual)


def manufacturing_geometry_note(validation: dict) -> str | None:
    validation = validation or {}
    ranked = validation.get("fold_id")
    shown = (validation.get("design") or {}).get("fold_id")
    if ranked and shown and ranked != shown:
        return ("The 3-D-print and plywood variants use the ranked fold, which differs "
                "from the design shown in Viewer. Check their geometry before building.")
    return None


def three_d_check(validation: dict) -> dict:
    """The run's headless 3-D record, in the words the screens print.

    An unperformed check is an unknown, never a pass (decision D3).  The solver's
    own skip reason travels beside the state, so "not run yet" can say why.
    """
    record = dict((validation or {}).get("three_d") or {})
    ran = (str(record.get("status") or "") == "passed"
           or bool(record.get("cases")))
    if ran and not three_d_matches_design(validation):
        return {"record": {}, "ran": False, "state": "",
                "label": "design not verified", "badge": None,
                "solver": None, "solver_version": None, "status": None,
                "reason": ("The stored 3-D result cannot be matched to the displayed "
                           "design; start a new design run and check it again.")}
    state = str(record.get("state") or "")
    return {
        "record": record,
        "ran": ran,
        "state": state,
        "label": ("not run yet" if not ran else
                  THREE_D_STATE_LABELS.get(state, "run, not validated")),
        "badge": record.get("badge"),
        "solver": record.get("solver"),
        "solver_version": record.get("solver_version"),
        "status": record.get("status"),
        "reason": record.get("reason"),
    }

# A run that still says "running" but has written no stage for this long is
# reported as stalled, not as live progress (HORN-64).
STALE_AFTER_S = 900

# --------------------------------------------------------------------------- #
#  the 3-D check's two buttons
# --------------------------------------------------------------------------- #
CHECK3D_STAGE = "stage"
CHECK3D_MOUTHS = "mouths"
CHECK3D_KINDS = (CHECK3D_STAGE, CHECK3D_MOUTHS)
STAGE_CASE = "jbl-stage"
MOUTH_CASE = "mouth-ground"
# The stage's band: the mouth comparison's own 32-point grid, 50 to 200 Hz.  One
# CI solve job per point, and the plan, the field map and the event all read it.
CHECK3D_POINTS = 32
MOUTH_POINTS = 32
MOUTH_COUNT = 3

# What each button asks CI for.  The screens print these numbers and the job
# enforces them, so a page cannot promise a run the workflow would refuse.
CHECK3D_PLANS = {
    CHECK3D_STAGE: {"kind": CHECK3D_STAGE, "case": STAGE_CASE,
                    "points": CHECK3D_POINTS, "mouths": 1,
                    "label": "Run the 3-D check"},
    CHECK3D_MOUTHS: {"kind": CHECK3D_MOUTHS, "case": MOUTH_CASE,
                     "points": MOUTH_POINTS, "mouths": MOUTH_COUNT,
                     "label": "Run the JBL mouth example"},
}


def check3d_plan(kind: str = CHECK3D_STAGE) -> dict:
    """What one button asks CI for: the case, its band points, how many designs."""
    return dict(CHECK3D_PLANS[str(kind)])


def duration_words(seconds) -> str:
    """How long a measured run took, in words a reader can compare."""
    try:
        value = float(seconds)
    except (TypeError, ValueError):
        return "an unknown time"
    if value < 60.0:
        return f"{value:.0f} s"
    minutes, rest = divmod(int(round(value)), 60)
    return f"{minutes} min {rest:02d} s" if rest else f"{minutes} min"


def _last_run(record: dict) -> dict | None:
    """The last measured run a record carries, or None when it has none."""
    github = (record or {}).get("github") or {}
    if not github.get("run_id"):
        return None
    return {"run_id": github.get("run_id"), "commit": github.get("commit"),
            "url": github.get("url"), "finished_utc": github.get("finished_utc"),
            "seconds": github.get("seconds"), "points": github.get("points")}


def check3d_view(validation: dict) -> dict:
    """The two buttons, their last measured run and its own time, for the card.

    No dispatch state is read here: a page load asks GitHub nothing.  The live
    state of a dispatch comes from `/api/check3d` while a run is in flight, and the
    page redraws when that call has merged a finished one.
    """
    validation = validation or {}
    out = {}
    for kind, key in ((CHECK3D_STAGE, "three_d"), (CHECK3D_MOUTHS, "ground")):
        record = validation.get(key) or {}
        last = _last_run(record)
        when = str((last or {}).get("finished_utc") or "")[:10]
        out[kind] = {
            **check3d_plan(kind), "last": last,
            "pending": bool(record.get("pending")),
            "error": ((record.get("error") or {}).get("text") or None),
            "last_text": (
                f"last measured {duration_words(last.get('seconds'))}"
                + (f" on {when}" if when else "")
                + f" (run {last.get('run_id')})" if last else
                "not run from the app for this design yet."),
        }
    return out


# deliverables we fingerprint for the artifact list (relative to the run dir)
ARTIFACT_PATHS = (
    "state.json", "logs.jsonl", "deliverables/report.md",
    "deliverables/printed.stl", "deliverables/viewer/viewer.html",
    "deliverables/viewer/scene.glb",
    "stages/LIMIT_IMPACT_ANALYSIS/limit_impact.md",
)

def _as_dict(state) -> dict:
    """Accept a DesignState or an already-serialised dict."""
    if state is None:
        return {}
    if hasattr(state, "to_dict"):
        return state.to_dict()
    return dict(state)


def _lookup(ctx, dotted):
    """Resolve a dotted path against nested dicts; ``None`` when absent."""
    if not dotted:
        return None
    cur = ctx
    for key in str(dotted).split("."):
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def _read_logs(run_dir) -> dict:
    """``{stage: {duration_s, cache, severity, artifacts}}`` from logs.jsonl."""
    if not run_dir:
        return {}
    path = Path(run_dir) / "logs.jsonl"
    if not path.is_file():
        return {}
    out: dict = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        stage = rec.get("stage")
        if not stage:
            continue
        rec_clean = {k: rec.get(k) for k in
                     ("duration_s", "cache", "severity", "artifacts", "event")}
        # keep the last event that carries a duration (stage_done), else the first
        prev = out.get(stage)
        if prev is None or rec_clean.get("duration_s") is not None:
            out[stage] = rec_clean
    return out


def _scan_exports(export_dir) -> dict:
    """Presence-only view of the `.vips` export folder (never parses content)."""
    if not export_dir:
        return {"count": 0, "newest_utc": None, "names": []}
    d = Path(export_dir)
    if not d.is_dir():
        return {"count": 0, "newest_utc": None, "names": []}
    files = sorted(p for p in d.rglob("*")
                   if p.is_file() and p.suffix.lower() in EXPORT_EXTS)
    newest = None
    if files:
        import datetime as _dt
        newest = _dt.datetime.fromtimestamp(
            max(p.stat().st_mtime for p in files), tz=_dt.timezone.utc
        ).isoformat(timespec="seconds")
    return {"count": len(files), "newest_utc": newest,
            "names": [p.name for p in files]}


def _artifacts(run_dir) -> list:
    if not run_dir:
        return []
    run_dir = Path(run_dir)
    out = []
    for rel in ARTIFACT_PATHS:
        p = run_dir / rel
        if not p.is_file():
            continue
        out.append({"name": Path(rel).name, "path": rel,
                    "bytes": p.stat().st_size, "sha256": sha256_file(p)})
    return out


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep",
          "Oct", "Nov", "Dec")


def run_date(run_id) -> str:
    """The day a run id names, as "4 Dec", in the reader's own zone.

    The id carries a UTC stamp.  Printing its date alone showed the previous day
    for a run made after midnight east of UTC (T16), so the stamp is converted.
    """
    match = re.match(r"run_(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})",
                     str(run_id or ""))
    if not match:
        return run_date_only(run_id)
    import datetime as _dt
    year, month, day, hour, minute, second = (int(group) for group in match.groups())
    try:
        moment = _dt.datetime(year, month, day, hour, minute, second,
                              tzinfo=_dt.timezone.utc).astimezone()
    except ValueError:
        return ""
    return f"{moment.day} {MONTHS[moment.month - 1]}"


def run_date_only(run_id) -> str:
    """The date in an id that carries no time: nothing to convert."""
    match = re.match(r"run_(\d{4})(\d{2})(\d{2})", str(run_id or ""))
    if not match:
        return ""
    month = int(match.group(2))
    if not 1 <= month <= 12:
        return ""
    return f"{int(match.group(3))} {MONTHS[month - 1]}"


def run_label_parts(run_id, state) -> dict:
    """What the run picker shows: the day, the brief and the mouth, never the id.

    The id is an address, not a sentence: a reader picks "3 Dec, jbl_1200b, mouth
    1.60 m2" and the page sends the id behind it (T1b, HORN-190).
    """
    s = _as_dict(state)
    brief = ((s.get("run") or {}).get("variant_name")
             or (s.get("project") or {}).get("name") or "")
    ref = (s.get("reference_profiles") or [{}])[0] or {}
    mouth = ref.get("mouth_area_m2")
    date = run_date(run_id)
    mouth_text = ("mouth %.2f m2" % float(mouth)) if mouth else "mouth not set"
    words = [word for word in (date, brief) if word]
    words.append(mouth_text)
    return {"date": date or None, "brief": brief or None,
            "mouth_m2": float(mouth) if mouth else None,
            "label": ", ".join(words)}


def _list_runs(run_dir):
    """Sibling run ids, newest last (deterministic, filesystem-derived)."""
    if not run_dir:
        return []
    parent = Path(run_dir).parent
    if not parent.is_dir():
        return []
    return sorted(p.name for p in parent.iterdir()
                  if p.is_dir() and (p / "state.json").is_file())
GATE_STATUS_LABELS = {"passed": "done", "failed": "failed", "blocked": "blocked",
                      "running": "running", "skipped": "skipped",
                      "pending": "not started"}
PROVENANCE_LABELS = {"USER_INPUT": "from you", "USER": "from you",
                     "DERIVED": "derived", "DEFAULT": "a default",
                     "ASSUMPTION": "an assumption"}


def bem_label(state) -> str:
    """A BEM state as words: the enum is an address, not a sentence (T7)."""
    return BEM_STATE_LABELS.get(str(state or ""), "not run yet")


FOLD_WORDS = {"u_fold": "U-fold", "j_fold": "J-fold", "straight": "straight path"}


def fold_words(name) -> str:
    """A fold family as a reader's words: the enum's underscore never shows."""
    text = str(name or "")
    if text in FOLD_WORDS:
        return FOLD_WORDS[text]
    return text.replace("_", " ").strip().capitalize()


def plain_stage(name) -> str:
    """A pipeline stage id as words."""
    return str(name or "").replace("_", " ").strip().capitalize()


# The drive and the distance a run's level was taken at, in the run's own words.
# The drive is the one the joint check reads, `validation.excursion.drive_vrms`,
# which the gate takes from the amplifier's maximum output; a run written before
# that block fell back to the simulation's own voltage, and a run with neither
# says so rather than borrowing this run's (HORN-224).
DRIVE_KEY = "drive_vrms"


def drive_conditions(state) -> dict:
    """The level's own conditions: the drive, and the distance it was taken at."""
    s = _as_dict(state) if not isinstance(state, dict) else (state or {})
    analysis = (s.get("validation") or {}).get("excursion") or {}
    runs = s.get("simulation_runs") or []
    volts = analysis.get(DRIVE_KEY)
    if volts is None and runs:
        volts = (runs[0] or {}).get("drive_voltage_v")
    distance = analysis.get("observation_distance_m")
    text = "this run's voltage" if volts is None else f"{float(volts):.1f} V rms"
    conditions = "at " + text + ("" if distance is None else f", {float(distance):g} m")
    return {"v_rms": None if volts is None else float(volts), "text": text,
            "distance_m": None if distance is None else float(distance),
            "conditions": conditions}
