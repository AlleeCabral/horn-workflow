"""The 3-D evidence blocks for the app: the ground answer, the field map, the event.

One module, because these three read the same three records
(``validation["three_d"]``, ``validation["field"]``, ``validation["event"]``) and
share the badge and the key; ``view.py`` assembles, it does not own the words.

Every number here is the model's (the solver's pressure at a point or a grid) and
every sentence is the model's, so the page prints and computes nothing (ADR-0013).
The badge is the oracle record's (``physics.oracles``): "3-D BEM" once every exact
oracle passes on a commit behind this checkout, "3-D BEM, not validated" until then.
"""

from __future__ import annotations

from ..domain.evidence import EvidenceLabel
from ..physics import oracles
from ..physics.field_map import LEGEND_STOPS
from .views.common import three_d_matches_design


UNVERIFIED = ("The stored 3-D result cannot be matched to the displayed design; "
              "start a new design run and check it again.")


def ground_view(state: dict) -> dict:
    """The 3.8 ground comparison in the model's words (decision D7).

    The two solves are the run's own and share one body mesh, so the page only
    prints them: the difference, the band, the verdict on the -8.6 dB question,
    and the badge the oracle record gives every 3-D number.  No number here is
    derived in the browser.
    """
    three_d = ((state.get("validation") or {}).get("three_d") or {})
    comparison = three_d.get("comparison") or {}
    if not comparison or not three_d_matches_design(state.get("validation")):
        return {"available": False, "label": None, "badge": None,
                "badge_class": None, "difference": None, "verdict": None,
                "cases": [], "reason": UNVERIFIED if comparison else None}
    band = comparison.get("band_hz") or [0.0, 0.0]
    offset = comparison.get("offset") or {}
    drive = three_d.get("drive_v")
    distance = three_d.get("distance_m")
    conditions = ", ".join(
        [part for part in (
            f"{float(drive):.2f} V drive" if drive else None,
            f"{float(distance):.2f} m on the mouth axis" if distance else None,
            "ground and free-standing") if part])
    difference = (
        f"Ground reads {comparison['mean_spl_diff_db']:+.1f} dB at the mic against "
        f"free-standing over {band[0]:.0f} to {band[1]:.0f} Hz (worst "
        f"{comparison['worst_spl_diff_db']:.1f} dB), and the throat impedance moves "
        f"{comparison['mean_z_diff_db']:+.1f} dB. Both cases share one mesh.")
    # The question stays open whatever the badge says: the numbers above are evidence,
    # and this line is the only conclusion.
    verdict = ("Not decided: " + (offset.get("reason")
                                  or "the offset against the 1-D model is recorded "
                                     "with no tolerance set on it") + ".")
    cases = []
    for name, what in (("ground", "stands on the ground"),
                       ("free", "free-standing")):
        run = (three_d.get("cases") or {}).get(name)
        if run:
            ratio = run.get("max_edge_over_lambda")
            mesh = (f"{int(run.get('n_elements') or 0)} elements" if run.get("n_elements")
                    else "mesh n/a")
            if ratio:
                mesh += f", longest edge lambda/{1.0 / float(ratio):.1f}"
            cases.append({"key": name, "what": what, "mesh": mesh,
                          "radiation_condition": run.get("radiation_condition")})
    return {"available": True,
            "label": "Ground against free-standing (3-D BEM)",
            "badge": comparison.get("badge") or three_d.get("badge"),
            "badge_class": "attention",
            "evidence": EvidenceLabel.BEM_SIMULATION.value,
            "conditions": conditions,
            "difference": difference,
            "verdict": {"question": "-8.6 dB offset",
                        "state": "not decided", "text": verdict},
            "cases": cases}


def _named(*parts) -> str:
    """Join the condition parts that exist: a missing one is absent, never 0."""
    return ", ".join(str(p) for p in parts if p)


def _volts(record: dict) -> str:
    drive = record.get("drive_v")
    return f"{float(drive):.2f} V" if drive else ""


def _arcs(record: dict) -> str:
    radius = record.get("radius_m")
    return f"at {float(radius):.0f} m" if radius else ""


def field_view(state: dict) -> dict:
    """The 3.10 field map: the mouth-plane scale, its legend and the two polars.

    Every number is the model's own (the solver's pressure at the grid points);
    the page draws the map it was given and prints the key, so a colour and its
    label cannot drift apart.  The badge is on all of it until HORN-142 closes.
    """
    field = (state.get("validation") or {}).get("field") or {}
    if not field.get("available") or not three_d_matches_design(state.get("validation")):
        return {"available": False, "label": None, "badge": None,
                "frequency_hz": None, "legend": [], "polar": None, "note": None,
                "key": None, "conditions": None,
                "reason": UNVERIFIED if field.get("available") else None}
    mouth = field.get("mouth") or {}
    scale = field.get("scale") or {}
    lo = float(scale.get("min_db") if scale.get("min_db") is not None
               else (mouth.get("min_db") or 0.0))
    hi = float(scale.get("max_db") if scale.get("max_db") is not None
               else (mouth.get("max_db") or 0.0))
    stops = []
    for i in range(LEGEND_STOPS):
        db = hi - (hi - lo) * i / float(LEGEND_STOPS - 1)
        stops.append({"db": round(db, 1),
                      "label": (f"{hi:.0f}+ dB" if i == 0 else f"{db:.0f}"),
                      "class": f"heat-{i}"})
    labels = [f"{float(v):.0f} Hz" for v in field.get("frequencies_hz") or []]
    angles = field.get("angles_deg") or []
    conditions = field.get("conditions") or ""

    def _polar_series(rows):
        """The plot's curves, each with the tone its legend swatch paints."""
        return [{"label": label, "db": row, "tone": f"polar-{(i % 6) + 1}"}
                for i, (label, row) in enumerate(zip(labels, rows))]

    horizontal = _polar_series(field.get("horizontal") or [])
    vertical = _polar_series(field.get("vertical") or [])
    polar = {"angles_deg": angles,
             "legend": f"{labels[0]} to {labels[-1]}, {len(labels)} curves" if labels else "",
             "legend_rows": [{"label": row["label"], "tone": row["tone"]}
                             for row in horizontal],
             "condition": conditions,
             "horizontal": {"title": "Horizontal", "series": horizontal},
             "vertical": {"title": "Vertical", "series": vertical}}
    bands = [v for key in ("horizontal", "vertical") for row in field.get(key) or []
             for v in row if v is not None]
    polar["min_db"] = round(min(bands), 1) if bands else 0.0
    polar["max_db"] = round(max(bands), 1) if bands else 0.0
    return {"available": True,
            "label": _named(f"The mouth plane at {float(field.get('frequency_hz') or 0):.0f} Hz",
                            _volts(field), "on the ground"),
            "badge": field.get("badge") or oracles.badge(),
            "badge_class": "attention",
            "frequency_hz": field.get("frequency_hz"),
            "shape": mouth.get("shape"),
            "legend": stops,
            "key": field.get("key") or "",
            "conditions": conditions,
            "polar": polar,
            "note": ("The mouth grid is the mouth plane itself, and the two arcs are "
                     f"{_arcs(field) or 'at the model radius'} from the mouth; the grid "
                     "is inset from the lip, where one element length is too coarse to "
                     f"read. {field.get('badge') or oracles.badge()}.")}


def event_view(state: dict) -> dict:
    """The 3.11 sub-view: the map from above, the floor, the two distance curves.

    Every cell, the floor's rectangle and the key figures are the model's
    (`physics.field_map.event`); the page draws them and computes nothing.
    """
    event = (state.get("validation") or {}).get("event") or {}
    if not event.get("available") or not three_d_matches_design(state.get("validation")):
        return {"available": False, "label": None, "badge": None, "legend": [],
                "map": None, "distance": None, "figures": [], "polar": None,
                "reason": UNVERIFIED if event.get("available") else None}
    distance = event.get("distance") or {}
    freq = float(event.get("frequency_hz") or 0.0)
    ear = event.get("ear_height_m")
    conditions = event.get("conditions") or ""
    # Mockup 03: the ground line is solid accent, free-standing is dashed ghost.
    series = [{"label": "on the ground", "name": "on the ground",
               "y": distance.get("ground_db") or [],
               "style": "solid", "tone": "accent"},
              {"label": "free-standing", "name": "free-standing",
               "y": distance.get("free_db") or [],
               "style": "ghost", "tone": "ghost"}]
    field = field_view(state)
    polar = field.get("polar")
    if polar is not None:
        polar = dict(polar, condition=conditions)
    volts = _volts(event)
    heard = f"ear height {float(ear):.1f} m" if ear else ""
    return {
        "available": True,
        "label": _named("From above", heard, f"{freq:.0f} Hz", volts,
                        "standing on the ground"),
        "badge": event.get("badge") or oracles.badge(),
        "badge_class": "attention",
        "legend": event.get("legend") or [],
        "key": event.get("key") or "",
        "conditions": conditions,
        "map": {"cells": (event.get("map") or {}).get("cells") or [],
                "shape": event.get("shape"),
                "floor": event.get("floor"),
                "extent_m": event.get("extent_m"),
                "label": _named("Bass level around the horn", volts,
                                f"{freq:.0f} Hz", heard, "on the ground",
                                "the horn is at the bottom centre and the map runs "
                                "to the top")},
        "distance": {"x": distance.get("distances_m") or [],
                     "series": series,
                     "min_db": distance.get("min_db"),
                     "max_db": distance.get("max_db"),
                     "title": "Level over distance, straight ahead",
                     "x_label": distance.get("x_label") or "m ahead of the mouth",
                     "y_label": distance.get("y_label") or ""},
        "figures": event.get("figures") or [],
        "polar": polar,
        "note": _named("Both cases are 3-D BEM", volts, heard,
                       "the map and the key share one scale")}
