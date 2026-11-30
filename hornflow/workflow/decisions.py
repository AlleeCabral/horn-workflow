"""The one decision model: which verdicts are legal, and which one was taken.

The browser used to derive the verdict strip from its own copy of the rules and
to build the buttons by hand, so two code paths could disagree about what a run's
BEM state allows (audit S8, S9).  The allowed set, the wording and the
"already decided" question are answered here, in the model, and the view carries
the answers (S10).
"""

from __future__ import annotations

# the closed set of decisions a run may record
DECISION_KINDS = ("accept_unvalidated", "accept_validated", "reject_design")

# BEM states whose evidence is enough for the validated acceptance (decision D1)
VALIDATED_STATES = ("BEM_VALIDATED", "BEM_ACCEPTED_WITH_TOLERANCE")
TOLERANCE_STATE = "BEM_ACCEPTED_WITH_TOLERANCE"
REJECTED_STATE = "BEM_REJECTED"
OPEN_STATES = ("GUI_REQUIRED", "MANUAL_SOLVE_PENDING", "MANUAL_SOLVE_COMPLETED")


def allowed_decisions(bem_state) -> set:
    """The decisions this BEM state permits; the UI offers only these."""
    state = str(bem_state or "")
    if state in VALIDATED_STATES:
        return {"accept_validated", "reject_design"}
    return {"accept_unvalidated", "reject_design"}


def is_decided(state) -> bool:
    """True when the last recorded decision has not been superseded.

    ``decision_log`` is append-only, so a later BEM import that changes the
    verification state appends ``decision_superseded`` and marks the decision it
    supersedes.  Counting every event whose name starts with "decision" read that
    entry as a new decision and kept a superseded one alive (audit S8).
    """
    return last_decision(state) is not None


def last_decision(container):
    """The decision in force, or ``None``.

    ``container`` may be a whole state (``decision_log``) or a validation block
    (``decisions``): the report used to read the second with its own copy of this
    loop, so the two could disagree (review of #22).

    Two shapes count as a decision.  Task 14 writes ``event: "decision"`` with a
    ``kind``; the runs decided under `main` wrote the kind itself as the event
    (``event: "accept_unvalidated"``).  Both are one decision, and a run decided
    before Task 14 must keep refusing a second one.
    """
    found = None
    for entry in _decision_entries(container):
        event = str(entry.get("event") or "")
        if event == "decision_superseded":
            found = None
        elif event == "decision" or event in DECISION_KINDS:
            # the pre-Task-14 entry carries no ``kind``; its event is the kind
            found = entry if entry.get("kind") else {**entry, "kind": event}
    if found is not None and found.get("superseded"):
        return None
    return found


def _decision_entries(container) -> list:
    """Every decision entry, from a state dict or from a validation block."""
    if not isinstance(container, dict):
        return []
    return list(container.get("decision_log") or container.get("decisions") or [])



def import_notice(stored_state, *, attempt_passed: bool = True) -> dict:
    """The wording and tone of the import toast, owned by the model (HORN-67).

    The page used to compose this sentence from the raw state, so the same
    outcome could be worded two ways.  One table, one wording.
    """
    state = str(stored_state or "")
    if not attempt_passed:
        return {"text": f"Imported: this attempt failed; the run is still {state}",
                "tone": "bad"}
    if state == "BEM_VALIDATED":
        return {"text": "Imported: BEM validated", "tone": "ok"}
    if state == TOLERANCE_STATE:
        return {"text": "Imported: accepted with a relaxed tolerance "
                        "(not validated)", "tone": "warn"}
    if state == REJECTED_STATE:
        return {"text": "Imported: the comparison rejected this result",
                "tone": "bad"}
    return {"text": f"Imported: {state or 'no state change'}", "tone": "warn"}


def outcome_label(bem_state, *, decided: bool = False, tolerance_db=None) -> tuple:
    """``(label, tone)`` for the outcome strip; the model owns this wording (S9)."""
    state = str(bem_state or "")
    if decided:
        return "Decision recorded", "ok"
    if state == "BEM_VALIDATED":
        return "BEM validated", "ok"
    if state == TOLERANCE_STATE:
        granted = f" ({float(tolerance_db):g} dB)" if tolerance_db is not None else ""
        return f"BEM accepted with a tolerance{granted}", "warn"
    if state == REJECTED_STATE:
        return "BEM rejected", "bad"
    if state in OPEN_STATES:
        return "BEM not solved yet", "warn"
    return "No BEM verification", "warn"
