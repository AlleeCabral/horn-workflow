"""The one decision model: which verdicts are legal, and which one was taken.

Deriving the verdict strip in the browser from its own copy of the rules, and
building the buttons by hand, lets two code paths disagree about what a run's BEM
state allows (audit S8, S9).  The allowed set, the wording and the
"already decided" question are answered here, in the model, and the view carries
the answers (S10).
"""

from __future__ import annotations

# the closed set of decisions a run may record
DECISION_KINDS = ("accept_unvalidated", "accept_validated", "reject_design")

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
    (``decisions``): reading the second with a second copy of this loop would let
    the two disagree (#22).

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
