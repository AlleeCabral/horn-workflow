"""The Bench tab: the sliders, the run's own values, and what changed since the last run."""

from __future__ import annotations

from pathlib import Path


def bench_view(state, run_dir, first_run: bool) -> dict:
    """The slider table, the run's own values, and the design it grew out of (Task 4).

    A value the run does not carry is not blank on screen: the gate's own
    recommendation fills the high-pass sliders and says it is a recommendation
    (T16 follow-up).  A slider the owner moves drops the mark in the page, and a
    run whose definition cannot be read has no values at all rather than two.

    The level card names its drive, and "what changed" compares this run with the
    previous completed run of the same brief, using the Diary's own two-run table
    (HORN-224): a second comparison written here would be a second opinion.
    """
    from .common import drive_conditions

    from ..preview import (HIGH_PASS_KEYS as _HIGH_PASS_KEYS, SLIDERS as _SLIDERS,
                           current_values as _current_values,
                           recommended_values as _recommended_values)

    bench_values = {} if first_run else _current_values(run_dir, state)
    gate = ({} if (first_run or not bench_values)
            else (_recommended_values(state) or {}))
    recommended = [key for key in _HIGH_PASS_KEYS
                   if bench_values.get(key) is None and key in gate]
    bench_values.update({key: gate[key] for key in recommended})
    drive = drive_conditions(state)
    power_w = _power_w(state)
    return {"sliders": _SLIDERS,
            "values": bench_values,
            "recommended": recommended,
            "drive": drive,
            # The two chart cards' own headings: the distance the level was taken
            # at, and the power the cone gate reads (mockup 01, HORN-247).  A run
            # that stores no power says so in words and prints no watt figure.
            "level": {"title": "Level at " + _metres(drive.get("distance_m")),
                      "conditions": drive["conditions"]},
            "travel": {"title": ("Cone travel at %g W" % power_w
                                 if power_w is not None else "Cone travel"),
                       "power_w": power_w,
                       "conditions": drive["conditions"]},
            "what_changed": what_changed(state, run_dir),
            # POST /api/variant exists from Task 7 (HORN-56) on, so the page can
            # offer saving a variant as a new run (HORN-55, HORN-56).
            "can_save_variant": True}


def _metres(distance) -> str:
    """A distance as the heading reads it: ``1 m``, ``2.5 m``, or ``this run's distance``."""
    if distance is None:
        return "this run's distance"
    return "%g m" % float(distance)


def _power_w(state) -> float | None:
    """The power the cone gate is run at, as the run stored it [W], or None."""
    from .common import _as_dict

    s = state if isinstance(state, dict) else _as_dict(state)
    analysis = ((s.get("validation") or {}).get("excursion") or {})
    power = analysis.get("power_w")
    return None if power is None else float(power)



def what_changed(state, run_dir, previous=None) -> dict:
    """This run against the previous completed run of the same brief, the Diary's table.

    No earlier run is a sentence, not an empty comparison: the card says there is
    nothing to compare yet.  The rows are `build.comparison`'s own, one row per
    metric with both values and the signed difference, so the Bench and the Diary
    cannot describe the same pair of runs differently (HORN-224).
    """
    from .common import _as_dict

    state = state if isinstance(state, dict) else _as_dict(state)
    if previous is None:
        previous = previous_run(state, run_dir)
    early = {"rows": [], "reason": None,
             "note": "No earlier run of this brief to compare yet.",
             "label": None, "heading": "What changed"}
    if previous is None:
        return early
    prev_state, label = previous
    if prev_state is None:
        return early
    from .build import comparison

    return {"rows": comparison(prev_state, state), "reason": None,
            "note": f"Against the previous run of this brief, {label}.",
            "label": label, "heading": f"What changed: against {label}"}


def previous_run(state, run_dir):
    """The newest completed run of the same brief before this one, and its label."""
    if run_dir is None:
        return None
    from .. import diary as _diary

    here = Path(run_dir)
    mine = brief_id(state)
    for other in _diary._dirs(here.parent):
        if other.name == here.name:
            continue
        other_state = _diary._state(other)
        if other_state is None:
            continue
        if str((other_state.get("run") or {}).get("status") or "") != "completed":
            continue
        if brief_id(other_state) != mine:
            continue
        return other_state, _diary._label(other_state)
    return None


def brief_id(state) -> tuple:
    """What makes two runs the same brief: the project, and its band and depth."""
    from .common import _as_dict

    s = state if isinstance(state, dict) else _as_dict(state)
    target = s.get("target") or {}
    horn = s.get("horn") or {}
    return (str((s.get("meta") or {}).get("project") or ""),
            float(target.get("f_low") or 0.0), float(target.get("f_high") or 0.0),
            float(horn.get("length") or 0.0))
