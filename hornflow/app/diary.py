"""The design diary (Phase 1 Task 3): what was tried, how the runs differ, how they overlay.

Everything here is read-only over the run folders, with one exception: a note,
which `AppActions.diary_note` writes through the locked state writer.  A note is
not a decision - `workflow.decisions.last_decision` ignores it - so the diary can
never decide a design by accident.

The model owns every number and every verdict in this module; the Diary tab only
renders it (ADR-0013).
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import yaml

from ..domain.evidence import known_label, short_label
from ..io.state_store import load_state_file
from ..workflow import decisions
from . import curves as _curves

NOTE_MAX = 2000


def _dirs(run_root, extra=()) -> list:
    """Run folders with a state file, newest first (the run id starts with its time).

    ``extra`` names run folders that need not sit under the root: the app passes
    the run it has on screen, and ``--run-dir`` may point at one from anywhere
    below the project (`runs/g3/run_x`), so the timeline lists it beside the
    root's own runs instead of showing only the older ones.
    """
    root = Path(run_root)
    found = ([p for p in root.iterdir()
              if p.is_dir() and (p / "state.json").is_file()]
             if root.is_dir() else [])
    for path in extra or ():
        folder = Path(path)
        if folder.is_dir() and (folder / "state.json").is_file():
            found.append(folder)
    unique: dict = {}
    for folder in found:
        unique.setdefault(folder.resolve(), folder)
    return sorted(unique.values(), key=lambda p: p.name, reverse=True)


def _state(run_dir):
    """The run's state as a dict, or ``None`` when it cannot be read.

    A corrupt state is data here, not an exception: the diary lists it as
    unreadable and carries on with the other runs.
    """
    try:
        return load_state_file(Path(run_dir) / "state.json").to_dict()
    except Exception:                       # noqa: BLE001 - any read failure
        return None


def _family_words(name) -> str:
    """A fold family as a reader's words: the enum's underscore never shows."""
    from .view import fold_words

    return fold_words(name)


def _label(state: dict) -> str:
    """The design in one line: what it is, and the mouth it was built for.

    The label comes from the design the run records (ADR-0019) and from its own
    mouth area, never from a fold it only considered: "Straight horn, mouth
    1.60 m2", or "Your saved path, mouth 0.90 m2".
    """
    design = (state.get("validation") or {}).get("design") or {}
    candidates = state.get("architecture_candidates") or []
    master = ((candidates[0] or {}).get("master") or {}) if candidates else {}
    area = master.get("mouth_area_m2")
    if design.get("kind") == "fold":
        words = "Your saved path"
    else:
        words = "Straight horn"
    if area is None:
        return words
    return f"{words}, mouth {float(area):.2f} m2"


def _headline(state: dict) -> dict:
    """Two numbers for the timeline: the mean level, and how big the box is.

    The level names how it was taken.  Results reports the same run at the gate
    voltage, so a bare "104.5 dB" here against "123.1 dB" there reads as a
    contradiction rather than two different drives (whole-phase review, item 4).
    """
    runs = state.get("simulation_runs") or []
    first = (runs[0] or {}) if runs else {}
    best = (state.get("final_recommendations") or {}).get("best_overall") or {}
    spl = best.get("spl_mean_db")
    if spl is None:
        # A run in flight has no simulation run yet: the diary lists it as a row
        # with no numbers instead of failing the whole tab (HORN-237).
        spl = (first.get("metrics") or {}).get("spl_mean_db")
    analysis = (state.get("validation") or {}).get("excursion") or {}
    distance = analysis.get("observation_distance_m")
    # The drive the Diary's chart is drawn at, so one run does not read two drives
    # on one screen (round 2).
    volts = analysis.get("drive_vrms")
    if volts is None:
        # A run in flight has no simulation run yet: the diary lists it as a row
        # with no numbers instead of failing the whole tab (HORN-237).
        volts = first.get("drive_voltage_v")
    if volts is None:
        label = "at the simulation level"
    elif distance is None:
        label = f"at {float(volts):g} V rms"
    else:
        label = f"at {float(volts):g} V rms, {float(distance):g} m"
    outside_mm = None
    folds = state.get("fold_candidates") or []
    if folds:
        packaging = (folds[0] or {}).get("packaging") or {}
        dims = [packaging.get(key) for key in ("bbox_w_m", "bbox_h_m", "bbox_d_m")]
        dims = [float(d) for d in dims if d]
        if dims:
            outside_mm = int(round(max(dims) * 1e3))
    return {"spl_mean_db": None if spl is None else round(float(spl), 2),
            "spl_mean_label": label,
            "outside_mm": outside_mm}


def _badges(state: dict) -> list:
    """What the run's numbers rest on: evidence, BEM state, and any decision.

    The evidence is the simulation run's own fidelity.  ``best_overall.fidelity``
    is the architecture enum (``ONE_DIMENSIONAL``), which the evidence ranking
    does not know, so reading it badged every 1-D run as an estimate (batch A
    verdict, #29).
    """
    out = []
    runs = state.get("simulation_runs") or []
    evidence = (runs[0] or {}).get("fidelity") if runs else None
    if evidence is None:
        evidence = ((state.get("final_recommendations") or {}).get("best_overall")
                    or {}).get("fidelity")
    if evidence:
        out.append({"kind": "evidence", "text": short_label(evidence),
                    "evidence": known_label(evidence)})
    # The headless 3-D check's own badge (HORN-217): the record in validation
    # carries the oracles' state, and a run without one has not run the check.
    from .views.common import three_d_check
    check = three_d_check(state.get("validation") or {})
    out.append({"kind": "bem", "text": "3-D check: " + check["label"],
                "state": check["state"]})
    decision = decisions.last_decision(state)
    if decision:
        out.append({"kind": "decision", "text": str(decision.get("kind") or "decision"),
                    "decision": decision.get("kind")})
    return out


def _last_note(state: dict) -> str:
    """The newest note on this run as text, or an empty string when it has none.

    A note is an event ``note`` in the decision log.  The newest one with text
    wins, so a textless note written by older code cannot blank the row, and the
    timeline can always render the field without checking for ``None`` (batch A
    verdict: this returned ``None`` for every run).
    """
    notes = [entry for entry in (state.get("decision_log") or [])
             if str(entry.get("event") or "") == "note"]
    for entry in reversed(notes):
        text = str(entry.get("text") or "").strip()
        if text:
            return text
    return ""


def _created_utc(state: dict, run_id: str) -> str | None:
    """When the run started: the state's own stamp, else the stamp in the run id."""
    value = (state.get("run") or {}).get("created_utc")
    if value:
        return str(value)
    match = re.match(r"run_(\d{8}T\d{6})([+-]\d{4})_", str(run_id))
    if not match:
        return None
    stamp, offset = match.group(1), match.group(2)
    return (f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}T"
            f"{stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}"
            f"{offset[:3]}:{offset[3:]}")


def row(run_dir) -> dict:
    """One timeline row: what this run produced, and what it rests on.

    A view of one run needs one row, not every run's state (HORN-72).
    """
    run_dir = Path(run_dir)
    state = _state(run_dir)
    if state is None:
        return {"run_id": run_dir.name, "status": "unreadable"}
    run = state.get("run") or {}
    status = str(run.get("status") or "completed")
    return {
        "run_id": run_dir.name,
        "created_utc": _created_utc(state, run_dir.name),
        "status": status,
        # A run the variant just started has no numbers until it finishes, so the
        # timeline says that instead of "unlabelled run" (HORN-237).
        "label": ("this design is still running" if status == "running"
                  else _label(state)),
        "headline": _headline(state),
        "badges": _badges(state),
        "note": _last_note(state),
        "measurements": list(state.get("measurements") or []),
    }


def measurements(run_dir) -> list:
    """The measurement comparisons stored with this run, newest last."""
    state = _state(run_dir)
    if state is None:
        return []
    return list(state.get("measurements") or [])


def timeline(run_root, extra=()) -> list:
    """Every run, newest first, with what it produced and what it rests on."""
    return [row(run_dir) for run_dir in _dirs(run_root, extra)]


def _flatten(node, prefix: str = "") -> dict:
    """A definition as dotted keys, so two runs compare key by key."""
    out: dict = {}
    if isinstance(node, dict):
        for key, value in node.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            out.update(_flatten(value, name))
    elif isinstance(node, list):
        out[prefix] = json.dumps(node, sort_keys=True, default=str)
    else:
        out[prefix] = node
    return out


def _snapshot(run_dir):
    """``(definition dict, state, reason)`` - the snapshot a run was started from.

    A run made before schema 1.2 has no snapshot; the diff says so instead of
    comparing the files on disk, which may have been edited since (audit S7).
    """
    state = _state(run_dir)
    if state is None:
        return None, None, "the run's state could not be read"
    inputs = (state.get("run") or {}).get("inputs") or {}
    stored = inputs.get("definition")
    if not stored:
        return None, state, "run has no input snapshot (made before schema 1.2)"
    path = Path(run_dir) / stored
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")), state, None
    except (OSError, yaml.YAMLError):
        return None, state, f"the snapshot at {stored} could not be read"


def _code_version(state) -> str | None:
    if not state:
        return None
    return ((state.get("run") or {}).get("inputs") or {}).get("code_version")


def diff(run_root, a: str, b: str) -> dict:
    """The input keys that differ between two runs, and the code that made each.

    Only the run's own snapshot is read, so an edited definition on disk cannot
    make two runs look the same or different when they are not.
    """
    from .actions import safe_under

    root = Path(run_root)
    raw_a, state_a, why_a = _snapshot(safe_under(root, a))
    raw_b, state_b, why_b = _snapshot(safe_under(root, b))
    versions = {"a": _code_version(state_a), "b": _code_version(state_b)}
    reason = why_a or why_b
    if raw_a is None or raw_b is None:
        return {"a": a, "b": b, "rows": None, "code_version": versions,
                "reason": reason}
    flat_a, flat_b = _flatten(raw_a), _flatten(raw_b)
    rows = []
    for key in sorted(set(flat_a) | set(flat_b)):
        if flat_a.get(key) == flat_b.get(key):
            continue
        if key in DIFF_SKIP or key.startswith(DIFF_SKIP_PREFIXES):
            continue
        label, left, right = _diff_words(key, flat_a.get(key), flat_b.get(key))
        rows.append({"key": key, "label": label, "a": left, "b": right})
    return {"a": a, "b": b, "rows": rows, "code_version": versions, "reason": None}


# A person reads what the two designs differ in, not the definition's key names: the
# run and file bookkeeping never reaches the table (round 2).
DIFF_SKIP = {"variant.parent_run_id", "meta.created", "meta.created_utc"}
DIFF_SKIP_PREFIXES = ("meta.driver", "meta.input", "run.", "variant.driver")
DIFF_LABELS = {
    "horn.mouth_area": ("Mouth area", lambda v: f"{float(v) / 1e4:.2f} m2"),
    "horn.length": ("Length", lambda v: "auto" if v in (None, "auto")
                    else f"{float(v) / 1e3:.2f} m"),
    "target.fc": ("Flare cutoff", lambda v: f"{float(v):g} Hz"),
    "target.f_low": ("Lowest frequency", lambda v: f"{float(v):g} Hz"),
    "target.f_high": ("Highest frequency", lambda v: f"{float(v):g} Hz"),
    "target.drive_vrms": ("Drive voltage", lambda v: f"{float(v):g} V"),
    "path.length_m": ("Path length", lambda v: f"{float(v):.2f} m"),
}


def _diff_words(key: str, left, right) -> tuple:
    """A dotted key as words, with both values as a person reads them."""
    label, words = DIFF_LABELS.get(key, (key.replace("_", " ").replace(".", ", "), str))
    def show(value):
        if value is None:
            return "not set"
        try:
            return words(value)
        except (TypeError, ValueError):
            return str(value)
    return label, show(left), show(right)


def _raw_schema(run_dir) -> str:
    """The schema version as stored on disk.

    ``load_state_file`` migrates a file forward, so the loaded state always says
    the current version; the comparison needs what the file itself says.
    """
    try:
        return str(json.loads((Path(run_dir) / "state.json")
                              .read_text(encoding="utf-8")).get("schema_version")
                   or "")
    except (OSError, ValueError):
        return ""


def _drive_title(series: list) -> str | None:
    """The drive and distance the overlay's curves are drawn at, in words.

    The timeline rows report each run at its own simulation level (2.83 V).  The
    overlay is drawn at the gate voltage the curves were scaled to, so it has to
    say which one it is, or the two numbers read as a contradiction (HORN-102).
    Two runs at different drives are both named.
    """
    if not series:
        return None
    seen: list = []
    for entry in series:
        volts = entry.get("drive_vrms")
        distance = entry.get("distance_m")
        pair = (None if volts is None else round(float(volts), 4),
                float(distance if distance is not None else 1.0))
        if pair not in seen:
            seen.append(pair)
    parts = [("the simulation level" if volts is None else f"{volts:.4g} V rms")
             + f", {distance:g} m" for volts, distance in seen]
    return "Level at " + " and ".join(parts)


AXIS_LABELS = {"x_label": "Frequency (Hz)", "y_label": "Level (dB)"}


def overlay(run_root, ids: list) -> dict:
    """One SPL series per run, or a refusal when the runs cannot be compared.

    The grids are compared raw, at 1e-9 relative, not as the rounded values the
    chart draws: rounding two different grids to four digits can make them look
    equal.  Two runs of different schema versions are refused as well, because
    their stored numbers are not required to mean the same thing (batch A
    verdict, #29).

    Every series names the run it is, the drive and the distance its curve is
    drawn at, so the chart can label both axes and both curves (HORN-102).
    """
    from .actions import safe_under

    root = Path(run_root)
    series: list = []
    grid: list = []
    schema: str | None = None
    for run_id in ids:
        run_dir = safe_under(root, run_id)
        state = _state(run_dir)
        if state is None:
            return {"series": [], "refused": f"run {run_id} has no readable state",
                    "title": None, **AXIS_LABELS}
        runs = state.get("simulation_runs") or []
        if not runs:
            return {"series": [], "refused": f"run {run_id} has no simulation run",
                    "title": None, **AXIS_LABELS}
        version = _raw_schema(run_dir)
        if schema is None:
            schema = version
        elif version != schema:
            return {"series": [],
                    "refused": (f"run {run_id} uses schema {version or 'unknown'} "
                                f"and the other run uses {schema or 'unknown'}; "
                                "their numbers are not comparable"),
                    "title": None, **AXIS_LABELS}
        raw = [float(value) for value in (runs[0].get("frequency_hz") or [])]
        if not grid:
            grid = raw
        elif len(raw) != len(grid) or any(
                not math.isclose(x, y, rel_tol=1e-9, abs_tol=0.0)
                for x, y in zip(raw, grid)):
            return {"series": [],
                    "refused": (f"run {run_id} is on a different frequency grid; "
                                "the curves cannot be shown together"),
                    "title": None, **AXIS_LABELS}
        analysis = (state.get("validation") or {}).get("excursion") or {}
        curve = _curves.curves_from_run(runs[0], None, analysis=analysis)
        series.append({"run_id": run_id, "label": _label(state),
                       "f_hz": curve["f_hz"], "spl_db": curve["spl_db"],
                       "drive_vrms": curve["drive_vrms"],
                       "distance_m": curve["distance_m"],
                       "evidence": curve["evidence"]})
    return {"series": series, "refused": None, "title": _drive_title(series),
            **AXIS_LABELS}


def compare(run_root, a: str, b: str) -> dict:
    """Two designs, one row per metric: both values, the signed difference, the better side.

    Only numbers both runs store are compared, and two schema versions are refused for
    the reason the overlay refuses them: their stored numbers are not required to mean
    the same thing.  The better side is the metric's own direction, never the page's.
    """
    from .actions import safe_under
    from .views.build import comparison, mouth_sentence

    root = Path(run_root)

    def head(run_id, state=None) -> dict:
        return {"run_id": run_id, "label": _label(state) if state else None}

    read = []
    for run_id in (a, b):
        run_dir = safe_under(root, run_id)
        state = _state(run_dir)
        if state is None:
            return {"a": head(a), "b": head(b), "rows": None,
                    "reason": f"run {run_id} has no readable state"}
        read.append((run_dir, state))
    (dir_a, state_a), (dir_b, state_b) = read
    version_a, version_b = _raw_schema(dir_a), _raw_schema(dir_b)
    if version_a != version_b:
        return {"a": head(a, state_a), "b": head(b, state_b), "rows": None,
                "reason": (f"run {a} uses schema {version_a or 'unknown'} and run {b} "
                           f"uses {version_b or 'unknown'}; their numbers are not "
                           "comparable")}
    rows = comparison(state_a, state_b)
    if not rows:
        return {"a": head(a, state_a), "b": head(b, state_b), "rows": None,
                "reason": "the two runs carry none of the numbers a design is "
                          "compared on"}
    return {"a": head(a, state_a), "b": head(b, state_b), "rows": rows,
            "note": mouth_sentence(state_a, state_b), "reason": None}


def current_card(run_root, only_run_id=None, extra=()) -> dict:
    """The newest completed run, its open question and its next step.

    ``only_run_id`` answers the empty card as soon as the newest completed run is a
    different one, so a view of one run does not read every state to find that out
    (HORN-72).  ``extra`` is the run on screen when it sits outside the run root,
    so the card follows the page rather than the root's newest run.
    """
    from . import view as _view

    empty = {"run_id": None, "label": None, "open_question": None, "next_step": None}
    for run_dir in _dirs(run_root, extra):
        state = _state(run_dir)
        if state is None:
            continue
        if str((state.get("run") or {}).get("status") or "") != "completed":
            continue
        if only_run_id is not None and run_dir.name != only_run_id:
            return empty
        view = _view.build_view(state, run_dir=run_dir, include_diary=False)
        question = next((q for q in view.get("questions") or [] if q.get("blocking")),
                        None)
        return {
            "run_id": run_dir.name,
            "label": _label(state),
            "open_question": (question.get("first_unanswered") or question.get("id"))
            if question else None,
            "next_step": (view.get("next_action") or {}).get("label"),
        }
    return empty

    return str(notes[-1].get("text") or "") if notes else ""
