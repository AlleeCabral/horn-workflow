"""The Build tab: the architecture and sensitivity tables, and the portable block."""

from __future__ import annotations


# The sensitivity levers' plain names.  The stored `limit` is a model key, and
# it reached the Diary table as "passband_bottom (Hz)" (T1, HORN-182).
SENSITIVITY_LABELS = {
    "passband_bottom": "Lowest frequency",
    "depth_budget": "Path length",
    "mouth_area": "Mouth area",
    "rear_chamber": "Rear chamber",
    "drive_voltage": "Drive voltage",
}
def _winner_note(scored: list, winner: str | None) -> str:
    """The one sentence the Results tab prints about the winner (or the absence).

    A tie and "nothing feasible" are different findings, and the report already
    words them differently, so the page reads this instead of hard-coding the
    tie sentence for both (review of HORN-54).
    """
    from ...architecture import registry as _registry

    feasible = [row for row in scored if row.get("feasible")]
    if winner:
        name = next((row.get("display_name") or row.get("architecture_id")
                     for row in scored
                     if row.get("architecture_id") == winner), winner)
        return f"Decisive winner: {name}"
    if not scored:
        return "No architecture was scored yet."
    if not feasible:
        return (f"No feasible candidate: all {len(scored)} scored "
                f"architecture{'s' if len(scored) != 1 else ''} were infeasible.")

    def raw(row):
        value = row.get("raw_score", row.get("score"))
        try:
            number = float(value)
        except (TypeError, ValueError):
            return 0.0
        return number if number == number else 0.0

    top = sorted(feasible, key=lambda row: -raw(row))[:2]
    names = [row.get("display_name") or row.get("architecture_id") for row in top]
    first, second = names[0], (names[1] if len(names) > 1 else names[0])
    return (f"No acoustic winner: {first} and {second} score within "
            f"{_registry.TIE_TOLERANCE_POINTS:g} points; the order shown is "
            "preference only.")

def _sensitivity_label(key) -> str:
    """What a sensitivity lever is called on screen (T1, HORN-182).

    The stored `limit` is a model key; "passband_bottom (Hz)" reached the Diary
    table.  An unknown key still reads as words, so a new lever cannot put an
    underscore on screen.
    """
    text = str(key or "").strip()
    if text in SENSITIVITY_LABELS:
        return SENSITIVITY_LABELS[text]
    return text.replace("_", " ").strip().capitalize()


SENSITIVITY_DIGITS = {"m2": 2, "Hz": 0, "V": 2, "mm": 0, "cm^3": 0}
OVERRIDE_LABELS = {"target.fc": "Flare cutoff", "target.f_low": "Lowest frequency",
                   "path.length_m": "Path length", "target.drive_vrms": "Drive voltage"}


def _digits_for(unit, values) -> int:
    """As many decimals as the stored numbers carry, and no more."""
    if unit == "Hz":
        return 0 if all(float(v).is_integer() for v in values if v is not None) else 1
    return SENSITIVITY_DIGITS.get(str(unit or ""), 2)


def _sensitivity_values(run) -> dict:
    """The numbers the row prints: the observed quantity, as stored.

    The row is named by the quantity its numbers belong to (the override), and a
    geometry lever carries the area that follows beside it, both read from the
    stored run and never recomputed in the page (owner ruling, T16).
    """
    override = run.get("override")
    stricter = run.get("stricter") or {}
    relaxed = run.get("relaxed") or {}
    follows = None
    if str(run.get("limit") or "") == "mouth_area":
        base_cm2 = (run.get("base") or {}).get("mouth_area_cm2")

        def area(side):
            changed = ((run.get(side) or {}).get("geometry_changed") or {})
            delta = changed.get("mouth_area_cm2")
            if base_cm2 is None or delta is None:
                return None
            return (float(base_cm2) + float(delta)) / 1e4

        follows = {"label": "Mouth area", "unit": "m2", "digits": 2,
                   "base": None if base_cm2 is None else float(base_cm2) / 1e4,
                   "stricter": area("stricter"), "relaxed": area("relaxed")}
    return {"label": OVERRIDE_LABELS.get(override) or _sensitivity_label(run.get("limit")),
            "unit": run.get("unit"),
            "stricter": stricter.get(override) if override else None,
            "relaxed": relaxed.get(override) if override else None,
            "follows": follows}


def _sensitivity_row(run) -> dict:
    values = _sensitivity_values(run)
    stricter = run.get("stricter") or {}
    relaxed = run.get("relaxed") or {}
    no_effect = bool(relaxed.get("no_effect") or stricter.get("no_effect"))
    return {"limit": run.get("limit"),
            "label": values["label"],
            "unit": values["unit"],
            "digits": _digits_for(values["unit"],
                                  (values["stricter"], values["relaxed"])),
            "stricter": values["stricter"],
            "relaxed": values["relaxed"],
            "follows": values["follows"],
            "delta_relaxed": run.get("delta_relaxed") or {},
            "no_effect": no_effect,
            "note": ("the lever had no effect" if no_effect else None)}


def _tables(state: dict) -> dict:
    """The tables the Diary and Build tabs render, computed by the model (Task 5).

    The architecture rows are scored by the same `registry.score` the pipeline
    uses, so the table cannot disagree with the report; the decisive winner comes
    from `registry.decisive_winner`, and the report's "No acoustic winner" is the
    absence of that name, not a second opinion.
    """
    from ...architecture import registry as _registry

    scored = _registry.score(state.get("architecture_candidates") or [])
    stored = state.get("final_recommendations") or {}
    # The pipeline stores its own call with the report and the CLI; only a run
    # written before that field existed re-derives it here (HORN-69).
    winner = (stored["decisive_winner"] if "decisive_winner" in stored
              else _registry.decisive_winner(scored))
    rows = [{"architecture_id": row.get("architecture_id"),
             "display_name": row.get("display_name"),
             "feasible": bool(row.get("feasible")),
             "raw_score": row.get("raw_score"),
             "score": row.get("score"),
             "decisive": row.get("architecture_id") == winner}
            for row in scored]

    sensitivity = []
    for run in state.get("sensitivity_runs") or []:
        sensitivity.append(_sensitivity_row(run))
    tables = {"architecture": rows, "decisive_winner": winner,
              "winner_note": _winner_note(scored, winner),
              "sensitivity": sensitivity}
    if state.get("portable"):
        tables["portable"] = _portable_for_view(state["portable"], state)
        # The skeleton horn's parts are their own block: Build reads them as stored,
        # with no number recomputed in the page (HORN-222).
        if tables["portable"].get("skeleton"):
            tables["skeleton"] = tables["portable"]["skeleton"]
    return tables


# One row per number a design owns, with the direction that number wants.  A metric
# whose direction is a choice (a bigger mouth, a longer path) carries no direction, so
# its row names no better side: the owner picks (HORN-230).
COMPARISON_METRICS = (
    ("spl_mean_db", "Mean level", "dB", 1, "higher", "ONE_DIMENSIONAL_SIMULATION"),
    ("spl_variation_db", "Variation in the band", "dB", 1, "lower",
     "ONE_DIMENSIONAL_SIMULATION"),
    ("mass_kg", "Estimated mass", "kg", 1, "lower", "ANALYTICAL_ESTIMATE"),
    ("panel_count", "Panels to cut", "panels", 0, "lower", "ANALYTICAL_ESTIMATE"),
    ("outside_mm", "Outside size", "mm", 0, "lower", "ANALYTICAL_ESTIMATE"),
    ("area_law_percent", "Area law error", "%", 2, "lower", "ANALYTICAL_ESTIMATE"),
    ("mouth_area_m2", "Mouth area", "m2", 2, None, "ANALYTICAL_ESTIMATE"),
    ("path_length_m", "Path length", "m", 2, None, "ANALYTICAL_ESTIMATE"),
)


def design_values(state: dict) -> dict:
    """The comparison's numbers from one run's state, as stored, never recomputed.

    The design is the run's own record (ADR-0019): its fold candidate carries the mass,
    the panels and the box, the master carries the mouth the design was built with, and
    the recommendation carries the level.  A run stored before one of those blocks
    existed has no value, not a zero.
    """
    from ..bend import design_fold

    best = (state.get("final_recommendations") or {}).get("best_overall") or {}
    candidates = state.get("architecture_candidates") or []
    master = ((candidates[0] or {}).get("master") or {}) if candidates else {}
    fold = design_fold(state)
    packaging = fold.get("packaging") or {}
    dims = [float(value) for value in
            (packaging.get("bbox_w_m"), packaging.get("bbox_h_m"),
             packaging.get("bbox_d_m")) if value]
    area_law = (fold.get("area_report") or {}).get("rms")
    return {
        "spl_mean_db": best.get("spl_mean_db"),
        "spl_variation_db": best.get("spl_variation_db"),
        "mass_kg": packaging.get("mass_kg"),
        "panel_count": packaging.get("unique_panel_count"),
        "outside_mm": int(round(max(dims) * 1e3)) if dims else None,
        "area_law_percent": None if area_law is None else float(area_law) * 100.0,
        "mouth_area_m2": master.get("mouth_area_m2"),
        "path_length_m": fold.get("centreline_length_m"),
    }


def comparison(a_state: dict, b_state: dict) -> list:
    """One row per metric both runs carry: both values, the signed delta, the better side.

    A metric only one run carries is left out rather than filled with a zero, and the
    level row prints the drive and the distance it was taken at: two levels at two
    drives are shown, never ranked (the app's level rule).
    """
    from ...domain.evidence import known_label, short_label

    values_a, values_b = design_values(a_state), design_values(b_state)
    level_a, level_b = _level_text(a_state), _level_text(b_state)
    rows = []
    for key, label, unit, digits, direction, evidence in COMPARISON_METRICS:
        left, right = values_a.get(key), values_b.get(key)
        if left is None or right is None:
            continue
        left, right = float(left), float(right)
        note = None
        ranked = True
        if key == "spl_mean_db":
            if level_a == level_b:
                note = level_a
            else:
                note = f"taken {level_a} and {level_b}: the levels are shown, not ranked"
                ranked = False
        better = _better(left, right, direction) if ranked else None
        # A difference the reader cannot see at the row's own precision is no
        # difference: naming a winner on it would be noise (HORN-231).
        equal = round(left, digits) == round(right, digits)
        if equal:
            better = None
        if better:
            text = better.upper()
        elif not ranked:
            text = "not ranked"
        elif equal:
            text = "even"
        else:
            text = "a choice"
        rows.append({"key": key, "label": label, "unit": unit, "digits": digits,
                     "a": left, "b": right, "delta": round(right - left, digits),
                     "better": better, "better_text": text, "note": note,
                     "evidence": known_label(evidence),
                     "badge": short_label(evidence)})
    return rows


def _better(a: float, b: float, direction) -> str | None:
    """Which side the number wants, or None when the two are equal or it wants neither."""
    if direction is None or a == b:
        return None
    if direction == "lower":
        return "a" if a < b else "b"
    return "a" if a > b else "b"


def _level_text(state: dict) -> str:
    """The drive and the distance a run's level was taken at, in words."""
    runs = state.get("simulation_runs") or []
    volts = (runs[0] or {}).get("drive_voltage_v") if runs else None
    analysis = (state.get("validation") or {}).get("excursion") or {}
    distance = float(analysis.get("observation_distance_m") or 1.0)
    level = "the simulation level" if volts is None else f"{float(volts):g} V"
    return f"at {level}, {distance:g} m"


def _portable_for_view(portable, state) -> dict:
    """The portable block with the fields a run made earlier can still fill (T4).

    A run written before the mouth card or the 05b regions existed carries the
    pieces, the mouth sizes and the mouth-ground record; the card fills those from
    the stored block and names only what a new run would add. The words live here,
    not in the page.
    """
    from ...manufacturing.portable import report as _report

    filled = dict(portable)
    if filled.get("skeleton"):
        # The L pieces are the portable build.  The skeleton horn replaces them on the
        # default view, and the data stays for a reader that asks for it (HORN-222).
        filled["pieces"] = []
        filled["superseded_note"] = (
            "The portable L pieces are replaced by the skeleton horn: its parts are the "
            "printed throat rings and the plywood tiles, listed by section and ring.")
    rows = portable.get("mouth_options") or []
    if "mouth_decision" not in filled and rows:
        filled["mouth_decision"] = _report.mouth_decision_from_rows(rows)
    if "build" not in filled:
        filled["build"] = _report.build_from_rows(portable,
                                                  state.get("constraints") or {})
    return filled
