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
    "GUI_REQUIRED", "MANUAL_SOLVE_PENDING", "MANUAL_SOLVE_COMPLETED",
    "VIPS_IMPORTED", "INPUTS_GENERATED", "BEM_VALIDATED",
    "BEM_ACCEPTED_WITH_TOLERANCE", "BEM_REJECTED", "pending_external",
    "needs_input", "in_progress", "closed_rejected", "first_run",
    "state_error", "not_applicable", "n/a dB", "headless",
)

# The eight manual-solve states, in order (the authoritative definition lives in
# hornflow.physics.solvers.manual; repeated here only as a display order).
BEM_STATES = (
    "GUI_REQUIRED", "MANUAL_SOLVE_PENDING", "VIPS_IMPORTED",
    "BEM_COMPARISON_COMPLETED", "BEM_VALIDATED", "BEM_REJECTED",
    "BEM_ACCEPTED_WITH_TOLERANCE",
)
BEM_OPEN = ("GUI_REQUIRED", "MANUAL_SOLVE_PENDING")


def _bem_state(bem) -> str:
    """The stored manual-solve state, migrated from the two retired names."""
    from ...physics.solvers.manual import migrate

    return migrate((bem or {}).get("state") or "GUI_REQUIRED")


def _chain(bem) -> list:
    """The display order of the states: the stored one, migrated, retired names dropped.

    A run written before 2026-12-02 may carry a chain with the two retired states in
    it; the page shows the machine it is running under, not the one it was written by.
    """
    from ...physics.solvers.manual import migrate

    stored = [migrate(name) for name in ((bem or {}).get("chain") or BEM_STATES)]
    seen: list = []
    for name in stored:
        if name in BEM_STATES and name not in seen:
            seen.append(name)
    return seen

# The chip class the page gives each BEM state (HORN-67).  The class is a model
# decision: special-casing one state in the page would render every other state
# unstyled, so a state with no entry is a bug, not a blank chip.
CHIP_CLASS = {
    "GUI_REQUIRED": "warn",
    "MANUAL_SOLVE_PENDING": "warn",
    "VIPS_IMPORTED": "warn",
    "BEM_COMPARISON_COMPLETED": "warn",
    "BEM_VALIDATED": "ok",
    "BEM_ACCEPTED_WITH_TOLERANCE": "warn",
    "BEM_REJECTED": "bad",
}

# What unlocks the Workflow tab's W7 band, in the model's words (HORN-67).
W7_LOCKED_TEXT = ("Unlocks at BEM_COMPARISON_COMPLETED, i.e. after a validated "
                  "import.")

# A run that still says "running" but has written no stage for this long is
# reported as stalled, not as live progress (HORN-64).
STALE_AFTER_S = 900

EXPORT_EXTS = (".vips", ".txt", ".csv", ".dat", ".tsv", ".asc")

# deliverables we fingerprint for the artifact list (relative to the run dir)
ARTIFACT_PATHS = (
    "state.json", "logs.jsonl", "deliverables/report.md",
    "deliverables/printed.stl", "deliverables/viewer/viewer.html",
    "deliverables/viewer/scene.glb", "deliverables/bem/bem.msh",
    "deliverables/bem/driver_le.txt", "deliverables/bem/bem_manifest.json",
    "deliverables/bem/akabak_recipe.md", "deliverables/bem/bem_manual_report.md",
    "deliverables/bem/compare.md", "deliverables/bem/compare.png",
    "deliverables/bem/curves_stage2.csv",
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
    brief = (s.get("project") or {}).get("name") or ""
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
BEM_STATE_LABELS = {
    "INPUTS_GENERATED": "inputs ready",
    "GUI_REQUIRED": "waiting for the manual solve",
    "MANUAL_SOLVE_PENDING": "solve done, import pending",
    "VIPS_IMPORTED": "imported, not compared yet",
    "BEM_COMPARISON_COMPLETED": "compared with the 1-D model",
    "BEM_VALIDATED": "validated",
    "BEM_REJECTED": "rejected",
    "BEM_ACCEPTED_WITH_TOLERANCE": "accepted above the tolerance",
}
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
