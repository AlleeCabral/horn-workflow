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
                   "stricter": area("stricter"), "relaxed": area("relaxed"),
                   # The area factor the geometry produced, from the record itself:
                   # the row's fc factors are not area factors (HORN-208).
                   "stricter_factor": ((run.get("stricter") or {}).get("area_factor")),
                   "relaxed_factor": ((run.get("relaxed") or {}).get("area_factor"))}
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


def _ground_record(state: dict) -> dict | None:
    """The fixed JBL mouth diagnostic dispatched while this run was open."""
    record = (state.get("validation") or {}).get("ground") or {}
    if not record.get("available"):
        return None
    github = record.get("github") or {}
    sizes = record.get("sizes") or {}
    parts = []
    for area in sorted(sizes, key=lambda key: float(key), reverse=True):
        mean = (sizes.get(area) or {}).get("mean_db")
        if mean is not None:
            parts.append(f"{area} m2 {float(mean):.1f} dB")
    when = str(github.get("finished_utc") or "")[:10]
    text = ("JBL 3-D mouth example, not the current design: computed "
            + (when or "today") + " on run "
            + str(github.get("run_id")) + " at "
            + str(github.get("commit") or "")[:9])
    if parts:
        text += ", mean levels " + ", ".join(parts)
    return {"run_id": github.get("run_id"), "commit": github.get("commit"),
            "date": when, "text": text + "."}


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
        record = _ground_record(state)
        if record and tables["portable"].get("mouth_decision"):
            tables["portable"]["mouth_decision"]["three_d_record"] = record
        # The skeleton horn's parts are their own block: Build reads them as stored,
        # with no number recomputed in the page (HORN-222).
        if tables["portable"].get("skeleton"):
            tables["skeleton"] = tables["portable"]["skeleton"]
            # The joint page's own block: the drawing's sizes and one seal row per
            # joint, read from the same block the side view comes from (HORN-223).
            if tables["skeleton"].get("joint_detail"):
                tables["joint_detail"] = tables["skeleton"]["joint_detail"]
        # The test corner is its own card: the joint measured before the horn is made
        # (HORN-228, HORN-234).
        if tables["portable"].get("test_lap"):
            tables["test_lap"] = tables["portable"]["test_lap"]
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

# The two rows the 1-D model produces.  They are ranked only when the comparison can
# bear it: one drive and one stored distance, and the same mouth on both designs
# (HORN-233).
LEVEL_METRICS = ("spl_mean_db", "spl_variation_db")


def design_values(state: dict) -> dict:
    """The comparison's numbers from one run's state, as stored, never recomputed.

    The design is the run's own record (ADR-0019): its fold candidate carries the mass,
    the panels and the box, the master carries the mouth the design was built with, and
    the run's own 1-D simulation carries the level.  The level is the horn's, not the
    best-overall recommendation's: that one is the sealed box screen, and ranking two
    horns on it showed the same 90.3 dB for both (the architecture the simulation
    belongs to never matched it).  A run stored before the simulation metrics existed
    falls back to the recommendation, and ``_level_comparison_problem`` then refuses to
    rank it.  A run stored before one of those blocks existed has no value, not a zero.
    """
    from ..bend import design_fold

    best = (state.get("final_recommendations") or {}).get("best_overall") or {}
    sim = (state.get("simulation_runs") or [{}])[0] or {}
    metrics = sim.get("metrics") or {}
    candidates = state.get("architecture_candidates") or []
    master = ((candidates[0] or {}).get("master") or {}) if candidates else {}
    fold = design_fold(state)
    packaging = fold.get("packaging") or {}
    dims = [float(value) for value in
            (packaging.get("bbox_w_m"), packaging.get("bbox_h_m"),
             packaging.get("bbox_d_m")) if value]
    area_law = (fold.get("area_report") or {}).get("rms")
    return {
        "spl_mean_db": (metrics["spl_mean_db"] if metrics.get("spl_mean_db") is not None
                        else best.get("spl_mean_db")),
        "spl_variation_db": (metrics["spl_variation_db"]
                             if metrics.get("spl_variation_db") is not None
                             else best.get("spl_variation_db")),
        "mass_kg": packaging.get("mass_kg"),
        "panel_count": packaging.get("unique_panel_count"),
        "outside_mm": int(round(max(dims) * 1e3)) if dims else None,
        "area_law_percent": None if area_law is None else float(area_law) * 100.0,
        "mouth_area_m2": master.get("mouth_area_m2"),
        "path_length_m": fold.get("centreline_length_m"),
    }


# Two mouths closer than this are the same mouth for a comparison: the difference is
# inside the rounding of the stored area (HORN-233).
MOUTH_EQUAL_M2 = 0.01


def _db(value: float) -> str:
    """A dB difference as a reader reads it: two decimals, no sign."""
    return f"{abs(float(value)):.2f}"


def _three_d_sentence(a_db, b_db, a_ripple, b_ripple) -> str:
    """The 3-D difference as one plain sentence, or an empty string (round 3)."""
    if None in (a_db, b_db, a_ripple, b_ripple):
        return ""
    louder = "B" if float(b_db) > float(a_db) else "A"
    quieter = "A" if louder == "B" else "B"
    ripple_up = "B" if float(b_ripple) > float(a_ripple) else "A"
    return (f" In the 3-D check, {louder} is {_db(float(b_db) - float(a_db))} dB louder "
            f"than {quieter}, and {ripple_up}'s ripple is "
            f"{_db(float(b_ripple) - float(a_ripple))} dB larger.")


def mouth_sentence(a_state: dict, b_state: dict) -> str | None:
    """The one sentence for two horns whose mouths differ, or None (HORN-233).

    It is shown once, above the table, and never on a row (round 3).  The 1-D
    model cannot judge a mouth size, so the sentence names the 3-D difference the
    record carries; with no 3-D record it says only that the mouths differ.
    """
    values_a, values_b = design_values(a_state), design_values(b_state)
    mouth_a, mouth_b = values_a.get("mouth_area_m2"), values_b.get("mouth_area_m2")
    if mouth_a is None or mouth_b is None:
        return None
    if abs(float(mouth_a) - float(mouth_b)) <= MOUTH_EQUAL_M2:
        return None
    small, large = min(float(mouth_a), float(mouth_b)), max(float(mouth_a), float(mouth_b))
    text = (f"These two horns have different mouths, {small:.2f} and {large:.2f} m2, "
            "so the quick 1-D model cannot compare them.")
    three_a, three_b = _three_d(mouth_a), _three_d(mouth_b)
    return text + _three_d_sentence(three_a["mean_db"], three_b["mean_db"],
                                    three_a["ripple_db"], three_b["ripple_db"])


def _three_d(area) -> dict:
    """Area alone cannot identify the geometry or conditions of a 3-D solve."""
    return {"mean_db": None, "ripple_db": None, "text": "no 3-D result yet"}


# The three blocks a comparison of two different mouths is read in (round 3).
GROUP_3D = "3-D check"
GROUP_1D = "Quick 1-D model only"
GROUP_DIFF = "What differs"


def _three_d_rows(three_a: dict, three_b: dict, mouths_differ: bool) -> list:
    """The two 3-D ground rows: the difference in dB and which side it favours."""
    from ...domain.evidence import known_label, short_label

    out = []
    for key, label, direction in (("mean_3d_db", "3-D mean level", "higher"),
                                  ("ripple_3d_db", "3-D ripple in the band", "lower")):
        left = three_a["mean_db"] if key == "mean_3d_db" else three_a["ripple_db"]
        right = three_b["mean_db"] if key == "mean_3d_db" else three_b["ripple_db"]
        if left is None and right is None and not mouths_differ:
            continue
        if left is None or right is None:
            delta, better, text = None, None, "no matched 3-D mouth result"
        else:
            delta = round(float(right) - float(left), 2)
            better = _better(float(left), float(right), direction)
            if better is None:
                text = "even"
            elif key == "mean_3d_db":
                text = better.upper() + " is louder"
            else:
                text = better.upper() + " is smoother"
        out.append({"key": key, "label": label, "unit": "dB", "digits": 2,
                    "a": left, "b": right, "delta": delta, "better": better,
                    "better_text": text, "a_text": three_a["text"],
                    "b_text": three_b["text"],
                    "note": "on the ground, from the 3-D mouth check",
                    "evidence": known_label("BEM_SIMULATION"),
                    "badge": short_label("BEM_SIMULATION")})
    return out


def _level_comparison_problem(a_state: dict, b_state: dict) -> str | None:
    """Require matching stored model, radiation and frequency conditions."""
    import math

    runs = [(state.get("simulation_runs") or [None])[0]
            for state in (a_state, b_state)]
    if not all(runs):
        return "simulation provenance is not stored for both runs"
    for key, label in (("solver", "solver"), ("solver_version", "solver version"),
                       ("fidelity", "model fidelity"), ("boundary", "boundary"),
                       ("radiation_angle_sr", "radiation condition")):
        left, right = runs[0].get(key), runs[1].get(key)
        if left in (None, "") or right in (None, ""):
            return f"{label} is not stored for both runs"
        if left != right:
            return f"the runs have different {label}"
    for run in runs:
        # The level compared is the one this simulation measured.  A run stored
        # before the metrics were written falls back to the best-overall
        # recommendation, which is another architecture; it is not ranked.
        if (run.get("metrics") or {}).get("spl_mean_db") is None:
            return "the reported level cannot be matched to the simulation"
    bands = [((state.get("constraints") or {}).get("acoustic") or {})
             for state in (a_state, b_state)]
    bands = [(band.get("f_low_hz"), band.get("f_high_hz")) for band in bands]
    if any(low is None or high is None for low, high in bands):
        return "the level metric frequency band is not stored for both runs"
    if bands[0] != bands[1]:
        return "the runs use different frequency bands"
    grids = [run.get("frequency_hz") or [] for run in runs]
    if not all(grids):
        return "the frequency grid is not stored for both runs"
    if (len(grids[0]) != len(grids[1]) or
            any(not math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=0.0)
                for a, b in zip(*grids))):
        return "the runs use different frequency grids"
    return None


def comparison(a_state: dict, b_state: dict) -> list:
    """One row per metric both runs carry: both values, the signed delta, the better side.

    A metric only one run carries is left out rather than filled with a zero.  The two
    1-D level rows are ranked only when the comparison can bear it: the two levels were
    taken at one drive and one stored distance, and the two designs have the same mouth.
    Two mouths that differ are a question the 1-D model cannot answer, so the 3-D rows
    come first, carry their own difference, and the 1-D rows say "model only" (HORN-233).
    """
    import math

    from ...domain.evidence import known_label, short_label

    values_a, values_b = design_values(a_state), design_values(b_state)
    level_a, level_b = _level_text(a_state), _level_text(b_state)
    mouth_a, mouth_b = values_a.get("mouth_area_m2"), values_b.get("mouth_area_m2")
    mouths_differ = (mouth_a is not None and mouth_b is not None
                     and abs(float(mouth_a) - float(mouth_b)) > MOUTH_EQUAL_M2)
    three_a, three_b = _three_d(mouth_a), _three_d(mouth_b)
    reasons = []
    missing = [side for side, head in (("A", level_a), ("B", level_b))
               if head["distance_m"] is None or head["voltage_v"] is None]
    if missing:
        reasons.append(f"the simulation voltage or distance is not stored in run "
                       f"{' and '.join(missing)}: the levels are shown, not ranked")
    elif any(not math.isclose(float(level_a[key]), float(level_b[key]),
                              rel_tol=1e-9, abs_tol=0.0)
             for key in ("voltage_v", "distance_m")):
        reasons.append(f"taken {level_a['text']} and {level_b['text']}: the levels are "
                       "shown, not ranked")
    problem = _level_comparison_problem(a_state, b_state)
    if problem:
        reasons.append(problem + ": the levels are shown, not ranked")
    if mouth_a is None or mouth_b is None:
        reasons.append("the mouth area is not stored for both runs: the levels are "
                       "shown, not ranked")
    rows = []
    for key, label, unit, digits, direction, evidence in COMPARISON_METRICS:
        left, right = values_a.get(key), values_b.get(key)
        if left is None or right is None:
            continue
        left, right = float(left), float(right)
        note = None
        ranked = True
        if key in LEVEL_METRICS:
            if mouths_differ:
                # The sentence for the two mouths is shown once above the table, and
                # the 1-D rows carry no verdict at all (round 3).
                ranked = False
            elif reasons:
                note = "; ".join(reasons)
                ranked = False
            else:
                note = level_a["text"]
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
    three_rows = _three_d_rows(three_a, three_b, mouths_differ)
    if not mouths_differ:
        # One table: the 1-D numbers first, the 3-D record after them as a reference.
        return rows + three_rows
    level_rows = [row for row in rows if row["key"] in LEVEL_METRICS]
    other_rows = [row for row in rows if row["key"] not in LEVEL_METRICS]
    for row in level_rows:
        row["group"] = GROUP_1D
        row["note"] = None
        row["better"] = None
        row["better_text"] = "model only, not compared"
    for row in three_rows:
        row["group"] = GROUP_3D
    for row in other_rows:
        row["group"] = GROUP_DIFF
    return three_rows + level_rows + other_rows


def _better(a: float, b: float, direction) -> str | None:
    """Which side the number wants, or None when the two are equal or it wants neither."""
    if direction is None or a == b:
        return None
    if direction == "lower":
        return "a" if a < b else "b"
    return "a" if a > b else "b"


def _level_text(state: dict) -> dict:
    """The drive and the distance a run's level was taken at, in words, or the lack.

    A run written before the distance was stored is not assumed to be at 1 m: the
    text says the distance is not stored and the caller ranks no level (HORN-233).
    """
    runs = state.get("simulation_runs") or []
    analysis = (state.get("validation") or {}).get("excursion") or {}
    # The comparison uses the stored simulation metric, not the gate-scaled curve.
    volts = (runs[0] or {}).get("drive_voltage_v") if runs else None
    distance = analysis.get("observation_distance_m")
    level = "the simulation level" if volts is None else f"{float(volts):g} V rms"
    if distance is None:
        return {"text": f"at {level}, the distance is not stored",
                "distance_m": None, "voltage_v": volts}
    return {"text": f"at {level}, {float(distance):g} m",
            "distance_m": float(distance), "voltage_v": volts}


def _portable_for_view(portable, state) -> dict:
    """The portable block with the fields a run made earlier can still fill (T4).

    A run written before the mouth card or the 05b regions existed carries the
    pieces, the mouth sizes and the mouth-ground record; the card fills those from
    the stored block and names only what a new run would add. The words live here,
    not in the page.
    """
    from ...manufacturing.portable import report as _report

    filled = dict(portable)
    from ...domain.evidence import manufacturing_geometry_note

    filled["manufacturing_geometry_note"] = manufacturing_geometry_note(
        state.get("validation"))
    if filled.get("skeleton"):
        # The L pieces are the portable build.  The skeleton horn replaces them on the
        # default view, and the data stays for a reader that asks for it (HORN-222).
        filled["pieces"] = []
        filled["superseded_note"] = (
            "The portable L pieces are replaced by the skeleton horn: its parts are the "
            "printed throat rings and the plywood tiles, listed by section and ring.")
    rows = portable.get("mouth_options") or []
    if rows:
        filled["mouth_decision"] = _report.mouth_decision_from_rows(
            rows, conditions=_level_text(state)["text"])
    if "build" not in filled:
        filled["build"] = _report.build_from_rows(portable,
                                                  state.get("constraints") or {})
    files = (portable.get("skeleton") or {}).get("files")
    if files:
        # The skeleton's own files, as the run wrote them: one DXF per board, the
        # CSV and one STL per printed piece.  Build offers what the block names and
        # nothing else (HORN-243).
        build = dict(filled.get("build") or {})
        downloads = dict(build.get("downloads") or {})
        downloads["skeleton"] = {
            "folder": files["folder"],
            "boards": files["boards"],
            "printed": files["printed"],
            "dxf": [{"name": path.rsplit("/", 1)[-1], "href": "/" + path}
                    for path in files["dxf"]],
            "csv": {"name": files["csv"].rsplit("/", 1)[-1], "href": "/" + files["csv"]},
            "stl": [{"name": path.rsplit("/", 1)[-1], "href": "/" + path}
                    for path in files["stl"]],
        }
        build["downloads"] = downloads
        filled["build"] = build
    return filled
