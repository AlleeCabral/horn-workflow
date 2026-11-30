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
from pathlib import Path

import yaml

from ..domain.evidence import short_label
from ..io.state_store import load_state_file
from ..workflow import decisions
from . import curves as _curves

NOTE_MAX = 2000


def _dirs(run_root) -> list:
    """Run folders with a state file, newest first (the run id starts with its time)."""
    root = Path(run_root)
    if not root.is_dir():
        return []
    return sorted([p for p in root.iterdir()
                   if p.is_dir() and (p / "state.json").is_file()],
                  key=lambda p: p.name, reverse=True)


def _state(run_dir):
    """The run's state as a dict, or ``None`` when it cannot be read.

    A corrupt state is data here, not an exception: the diary lists it as
    unreadable and carries on with the other runs.
    """
    try:
        return load_state_file(Path(run_dir) / "state.json").to_dict()
    except Exception:                       # noqa: BLE001 - any read failure
        return None


def _label(state: dict) -> str:
    """The design in one line: fold family and the band it was built for."""
    best = (state.get("final_recommendations") or {}).get("best_folded_horn") or {}
    family = best.get("family")
    band = ((state.get("validation") or {}).get("excursion") or {}).get("band_hz")
    if family and band:
        return f"{family} fold, {float(band[0]):g}-{float(band[1]):g} Hz"
    if family:
        return f"{family} fold"
    band = (state.get("validation") or {}).get("excursion") or {}
    if band.get("band_hz"):
        return f"unfolded run, {float(band['band_hz'][0]):g}-{float(band['band_hz'][1]):g} Hz"
    return "unlabelled run"


def _headline(state: dict) -> dict:
    """Two numbers for the timeline: the mean level, and how big the box is."""
    best = (state.get("final_recommendations") or {}).get("best_overall") or {}
    spl = best.get("spl_mean_db")
    if spl is None:
        runs = state.get("simulation_runs") or []
        spl = ((runs[0] or {}).get("metrics") or {}).get("spl_mean_db")
    outside_mm = None
    folds = state.get("fold_candidates") or []
    if folds:
        packaging = (folds[0] or {}).get("packaging") or {}
        dims = [packaging.get(key) for key in ("bbox_w_m", "bbox_h_m", "bbox_d_m")]
        dims = [float(d) for d in dims if d]
        if dims:
            outside_mm = int(round(max(dims) * 1e3))
    return {"spl_mean_db": None if spl is None else round(float(spl), 2),
            "outside_mm": outside_mm}


def _badges(state: dict) -> list:
    """What the run's numbers rest on: evidence, BEM state, and any decision."""
    out = []
    best = (state.get("final_recommendations") or {}).get("best_overall") or {}
    evidence = best.get("fidelity")
    if evidence is None:
        runs = state.get("simulation_runs") or []
        evidence = (runs[0] or {}).get("fidelity") if runs else None
    if evidence:
        out.append({"kind": "evidence", "text": short_label(evidence),
                    "evidence": evidence})
    bem_state = str(((state.get("validation") or {}).get("bem_manual") or {})
                    .get("state") or "")
    if bem_state:
        out.append({"kind": "bem", "text": bem_state, "state": bem_state})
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


def timeline(run_root) -> list:
    """Every run, newest first, with what it produced and what it rests on."""
    rows = []
    for run_dir in _dirs(run_root):
        state = _state(run_dir)
        if state is None:
            rows.append({"run_id": run_dir.name, "status": "unreadable"})
            continue
        run = state.get("run") or {}
        rows.append({
            "run_id": run_dir.name,
            "created_utc": run.get("created_utc"),
            "status": str(run.get("status") or "completed"),
            "label": _label(state),
            "headline": _headline(state),
            "badges": _badges(state),
            "note": _last_note(state),
        })
    return rows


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
    rows = [{"key": key, "a": flat_a.get(key), "b": flat_b.get(key)}
            for key in sorted(set(flat_a) | set(flat_b))
            if flat_a.get(key) != flat_b.get(key)]
    return {"a": a, "b": b, "rows": rows, "code_version": versions, "reason": None}


def overlay(run_root, ids: list) -> dict:
    """One SPL series per run, or a refusal when the grids do not match.

    Comparing curves on different frequency grids would draw a difference that is
    an artefact of the grid, so the overlay refuses and says why (plan Review
    Focus item 3).
    """
    from .actions import safe_under

    root = Path(run_root)
    series: list = []
    grid: list = []
    for run_id in ids:
        run_dir = safe_under(root, run_id)
        state = _state(run_dir)
        if state is None:
            return {"series": [], "refused": f"run {run_id} has no readable state"}
        runs = state.get("simulation_runs") or []
        if not runs:
            return {"series": [], "refused": f"run {run_id} has no simulation run"}
        analysis = (state.get("validation") or {}).get("excursion") or {}
        curve = _curves.curves_from_run(runs[0], None, analysis=analysis)
        if not grid:
            grid = curve["f_hz"]
        elif len(curve["f_hz"]) != len(grid) or any(
                not math.isclose(x, y, rel_tol=1e-9, abs_tol=0.0)
                for x, y in zip(curve["f_hz"], grid)):
            return {"series": [],
                    "refused": (f"run {run_id} is on a different frequency grid; "
                                "the curves cannot be shown together")}
        series.append({"run_id": run_id, "f_hz": curve["f_hz"],
                       "spl_db": curve["spl_db"], "evidence": curve["evidence"]})
    return {"series": series, "refused": None}


def current_card(run_root) -> dict:
    """The newest completed run, its open question and its next step."""
    from . import view as _view

    for run_dir in _dirs(run_root):
        state = _state(run_dir)
        if state is None:
            continue
        if str((state.get("run") or {}).get("status") or "") != "completed":
            continue
        view = _view.build_view(state, run_dir=run_dir)
        question = next((q for q in view.get("questions") or [] if q.get("blocking")),
                        None)
        return {
            "run_id": run_dir.name,
            "label": _label(state),
            "open_question": (question.get("first_unanswered") or question.get("id"))
            if question else None,
            "next_step": (view.get("next_action") or {}).get("label"),
        }
    return {"run_id": None, "label": None, "open_question": None, "next_step": None}

    return str(notes[-1].get("text") or "") if notes else ""
