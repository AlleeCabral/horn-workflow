"""The Diary tab: the run on screen and its top line."""

from __future__ import annotations

from pathlib import Path

from .common import _as_dict
from .viewer import annotations_for


def _diary_top(state, questions, next_action) -> dict:
    """The Diary's top line: the design, the open question, the next step (T5).

    Every word is the model's: the design from the run's own annotations, the
    question from the first incomplete group, the step from next_action.
    """
    s = _as_dict(state)
    note = annotations_for(s)
    design = []
    name = (s.get("project") or {}).get("name")
    if name:
        design.append(name)
    if note.get("mouth_width_mm") and note.get("mouth_height_mm"):
        design.append("mouth %.0f x %.0f mm" % (note["mouth_width_mm"],
                                                note["mouth_height_mm"]))
    if note.get("path_length_m"):
        design.append("path %.0f mm" % (note["path_length_m"] * 1e3))
    open_question = None
    for group in questions or []:
        if group.get("required_answered", 0) < group.get("required_total", 0):
            open_question = group.get("prompt")
            break
    return {"current_design": ", ".join(design) or "this run",
            "open_question": open_question or "No required answer is open.",
            "next_step": (next_action or {}).get("label") or "nothing to do"}


def _diary_block(run_dir, run_rec) -> dict:
    """The Diary tab's read-only form: the run on screen, and its own history.

    A file:// page has no host to ask for the other runs, so it shows the one run
    it was written for - its label, its evidence badges and its note - and says
    that comparing runs needs the host (Phase 1 Task 8).  The previous completed
    run of the same brief, its input diff and the overlay of the two level curves
    are computed here, by the same readers the host's endpoints use, so the two
    screens (mockups 04 and 08) print one model's numbers (HORN-247).
    """
    from .. import diary as _diary

    empty = {"timeline": [], "current": None, "top": None, "previous": None,
             "what_changed": None, "overlay": None}
    if run_dir is None or not (run_rec or {}).get("run_id"):
        return empty
    root = Path(run_dir).parent
    want = run_rec["run_id"]
    # One row for one run, and the card only when this run is the newest
    # completed one (HORN-72: a view reads one run's state, not every run's).
    rows = [_diary.row(run_dir)]
    card = _diary.current_card(root, only_run_id=want)
    from .common import drive_conditions

    state = _diary._state(Path(run_dir)) or {}
    previous = _previous_run(state, run_dir, want)
    block = {"timeline": rows,
             # The level curve's own conditions, so the Diary says its drive the way
             # the Bench does (HORN-224).
             "drive": drive_conditions(state),
             "previous": None, "what_changed": None, "overlay": None,
             "current": card if (card or {}).get("run_id") == want else None}
    if previous is not None:
        previous_id, label = previous
        block["previous"] = {"run_id": previous_id, "label": label}
        try:
            block["what_changed"] = _diary.diff(root, previous_id, want)
            block["what_changed"]["heading"] = (
                f"What changed: {label} to {_diary._label(state)}")
            block["what_changed"]["label_a"] = label
            block["what_changed"]["label_b"] = _diary._label(state)
        except Exception:                           # noqa: BLE001 - a bad sibling
            block["what_changed"] = None
        try:
            block["overlay"] = _diary.overlay(root, [previous_id, want])
        except Exception:                           # noqa: BLE001 - a bad sibling
            block["overlay"] = None
    return block


def _previous_run(state, run_dir, want) -> tuple | None:
    """The newest completed run of the same brief before this one: its id and label."""
    from .. import diary as _diary

    from .bench import brief_id

    mine = brief_id(state)
    here = Path(run_dir)
    for other in _diary._dirs(here.parent):
        if other.name in (here.name, want):
            continue
        other_state = _diary._state(other)
        if other_state is None:
            continue
        if str((other_state.get("run") or {}).get("status") or "") != "completed":
            continue
        if brief_id(other_state) != mine:
            continue
        return (str((other_state.get("run") or {}).get("run_id") or other.name),
                _diary._label(other_state))
    return None
