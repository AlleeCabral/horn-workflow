"""The Sound tab: the four cards, in the mockup's order, with their empty sentences."""

from __future__ import annotations


def _mouth_3d(tables: dict) -> bool:
    """True when the Build mouth card carries the three 3-D mouth records.

    Sound's ground card asks the same question, so it reads the same flag rather
    than deciding on its own (T16).
    """
    return bool(((tables.get("portable") or {}).get("mouth_decision") or {})
                .get("has_three_d"))


def sound_view(acoustics, ground, field, event, mouth_3d: bool = False,
               check: dict | None = None) -> dict:
    """The Sound tab's cards, in the mockup's order, with the empty sentences (T6).

    A region the run does not carry is not a blank: it says what it is and what
    produces it, in the model's words, so the page never invents a number.  The
    two 3-D buttons arrive as ``check``: their plans, and the time each one really
    took the last time it was measured, never a promise of how long it will take.
    """
    def region(key, title, available, empty, what):
        return {"key": key, "title": title, "available": bool(available),
                "empty": empty, "produces": what}
    return {"regions": [
        region("acoustics", "The 1-D label", (acoustics or {}).get("label"),
               "Not run yet: the label comes from the 1-D model.",
               "Run the fold stage."),
        region("ground", "Ground against free-standing",
               (ground or {}).get("available") or mouth_3d,
               ((ground or {}).get("reason") or
                ("The three mouths have a 3-D ground record in Build, Mouth size; "
                "this run has no ground case of its own."
                if mouth_3d else
                "Not run yet: the 3-D ground comparison is written by the 3-D check.")),
               "Run the 3-D check."),
        region("field", "The field from above", (field or {}).get("available"),
               (field or {}).get("reason") or
               "Not run yet: the field map is written by the 3-D check.",
               "Run the 3-D check."),
        region("event", "At the event", (event or {}).get("available"),
               (event or {}).get("reason") or
               "Not run yet: the event figures read the 3-D field map.",
               "Run the 3-D check."),
    ], "check": dict(check or {})}
