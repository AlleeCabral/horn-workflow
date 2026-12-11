"""The bend preview and the saved path: the model side of the editor (HORN-96).

The editor sends a path and gets the live checks plus a GLB to draw; nothing is
written.  "Save as fold candidate" writes the path into a variant definition
through the brief store, and the next run treats it as one more fold candidate -
it competes under decision D3 like the presets (plan Design calls 1 and 3).
"""

from __future__ import annotations

import base64
import math
import tempfile
import time
from pathlib import Path


def parse_path(path_spec):
    """The posted mapping as a spec, or a ``bad_path`` refusal naming the field."""
    from ..fold import PathSpec
    from .actions import ApiError

    if path_spec is None:
        raise ApiError("bad_path", "a path is needed: {'parts': [...]}",
                       field="path_spec")
    try:
        spec = PathSpec.from_dict(path_spec)
    except (TypeError, ValueError) as exc:
        raise ApiError("bad_path", str(exc), field="path_spec") from None
    if not spec.parts:
        raise ApiError("bad_path", "a path needs at least one part",
                       field="path_spec")
    return spec


def editor_state(spec, total_length_m) -> dict:
    """The rows the editor holds: one per bend, plus the tail leg (task 0.3)."""
    from ..fold.path_spec import editor_bends

    bends, tail = editor_bends(spec)
    return {"bends": bends, "tail_m": float(tail),
            "length_m": float(total_length_m)}


def presets(total_length_m) -> dict:
    """The four starting points the editor offers, built by the model.

    Doing this arithmetic in the editor would make the browser a second place a
    bend's radius could come from (plan task 0.3).
    """
    from ..fold import PathSpec

    total = float(total_length_m)
    radius = min(0.33, max(0.05, total / 6.0))
    specs = {"straight": PathSpec.straight(total),
             "j": PathSpec.j_fold(total, radius),
             "u": PathSpec.u_fold(total, radius),
             "s": PathSpec.serpentine(total, radius)}
    return {name: {"path_spec": spec.to_dict(), **editor_state(spec, total)}
            for name, spec in specs.items()}


def chosen_fold(state: dict) -> dict:
    """The fold the run chose, or the first valid one, from the state alone."""
    folds = state.get("fold_candidates") or []
    fold_id = (state.get("validation") or {}).get("fold_id")
    chosen = next((f for f in folds if f.get("fold_id") == fold_id), None)
    if chosen is None and folds:
        chosen = next((f for f in folds if f.get("valid")), folds[0])
    return chosen or {}


def design_record(state: dict) -> dict:
    """The design the run recorded, or straight for a run stored before it did.

    ADR-0019: the app shows straight rings and sections until the owner saves a
    fold, so a run whose state predates the record is read as straight rather
    than as the fold D3 happened to rank first.
    """
    record = (state.get("validation") or {}).get("design") or {}
    if record:
        return record
    return {"kind": "straight", "fold_id": None, "family": "straight",
            "saved_utc": None}


def design_fold(state: dict) -> dict:
    """The candidate the design names, found in the run's own candidate list.

    The pipeline records the design's fold id, so the app never re-decides which
    fold is the design: it reads the id and looks the candidate up.
    """
    record = design_record(state)
    folds = state.get("fold_candidates") or []
    fold = next((f for f in folds if f.get("fold_id") == record.get("fold_id")), None)
    if fold is not None:
        return fold
    straight = next((f for f in folds if f.get("family") == "straight"), None)
    return straight if straight is not None else chosen_fold(state)


def design_view(state: dict) -> dict:
    """The design, in the words the header prints: straight, or the saved fold.

    ``label`` is the whole sentence (``Design: straight``, or
    ``Design: your saved path, saved 10 Dec 2026``), so the page places the
    model's words and composes nothing (ADR-0019).
    """
    record = design_record(state)
    if record.get("kind") != "fold":
        label = "Design: straight"
        return {"kind": "straight", "fold_id": record.get("fold_id"),
                "name": "straight", "saved": None, "label": label,
                "build_note": _build_note(state, label, folded=False)}
    fold = design_fold(state)
    name = _design_name(record.get("family") or fold.get("family"))
    day = _saved_day(record.get("saved_utc"))
    label = f"Design: {name}, saved {day}" if day else f"Design: {name}"
    return {"kind": "fold", "fold_id": record.get("fold_id"), "name": name,
            "saved": day or None, "label": label,
            "build_note": _build_note(state, label, folded=True)}


def _build_note(state: dict, label: str, *, folded: bool) -> str:
    """The one sentence Build prints above the parts (HORN-222, round 2).

    The sentence is built from the skeleton block the run stores, so it names the
    printed throat, the plywood sections and the mouth this design is made of.
    """
    block = (state.get("portable") or {}).get("skeleton") or {}
    if not block:
        return label + ". These parts are this design's build."
    mouth = block.get("mouth") or {}
    end = ", on your saved path." if folded else "."
    return (f"{label}. Printed throat to {block.get('printed_to_m', 0.0):.2f} m, then "
            f"{block.get('sections', 0)} plywood sections to a "
            f"{mouth.get('width_m', 0.0):.3f} by {mouth.get('height_m', 0.0):.3f} m "
            f"mouth{end}")


def _design_name(family) -> str:
    """A fold family as the header names it, saved paths included."""
    from .view import fold_words

    text = str(family or "").strip()
    if text in ("", "path", "saved path"):
        return "your saved path"
    return fold_words(text)


def _saved_day(stamp) -> str:
    """The day a path was saved, as "10 Dec 2026", in the reader's own zone."""
    import datetime as _dt

    from .view import MONTHS

    try:
        moment = _dt.datetime.fromisoformat(str(stamp)).astimezone()
    except (TypeError, ValueError):
        return ""
    return f"{moment.day} {MONTHS[moment.month - 1]} {moment.year}"


def acoustics_view(state: dict) -> dict:
    """What a bent design's curve is worth, in the model's words (HORN-98).

    The 1-D model cannot see a bend, so its curve is unchanged by one; saying so,
    and saying when only a 3-D check can price the bend, is the honest label.
    ``needs_3d`` stays true until the run has a measured 3-D difference.  It moved
    here from ``view.py`` so the bend block and this label live together (task 0.6).
    """
    from ..fold.bends import RISK_ORDER

    chosen = design_fold(state)
    bends = chosen.get("bends") or []
    bent = bool(bends)
    # One word per bend, and the view reads that word and nothing else: the
    # radius ratio, the phase skew and the transverse mode are already merged
    # into it by the model (plan task 0.1).
    worst = None
    for bend in bends:
        name = bend.get("risk")
        if name not in RISK_ORDER:
            # A stored bend from before the model carried one word is treated as
            # medium, never as low: the run cannot show a risk it never measured.
            worst = "medium"
            break
        if worst is None or RISK_ORDER[name] > RISK_ORDER[worst]:
            worst = name
    measured = ((((state.get("validation") or {}).get("bem_manual") or {})
                 .get("metrics") or {}).get("worst_diff_db"))
    needs_3d = bool(bent and RISK_ORDER.get(worst, 2) >= 1 and measured is None)
    reason = None
    if needs_3d:
        reason = _bend_sentence(bends[0], worst, _band_top(state))
    return {"bent": bent,
            # The Sound tab's 1-D label speaks about the design: a bent curve is
            # unchanged by the bend, and a straight design has no bend at all.  A
            # run with no 1-D result has no label, and the tab says "not run yet".
            "label": ("unchanged by bending (1-D model)" if bent
                      else "the straight horn" if state.get("simulation_runs")
                      else None),
            "needs_3d": needs_3d,
            "reason": reason,
            "evidence": "ANALYTICAL_ESTIMATE"}


# What each risk driver means, as a reader's sentence: the bend's own numbers,
# its own band, and no bracket inside a bracket (T16 follow-up).
_WHY_SENTENCES = {
    "phase_skew": ("The sound arrives up to {value:.0f} deg out of step across the "
                   "bend at {f_max:g} Hz"),
    "radius_ratio": ("The bend radius is {value:.2f} times the duct's hydraulic "
                     "radius"),
    "transverse_mode": ("The duct's first transverse mode is at {value:.0f} Hz, "
                        "against the {f_max:g} Hz band top"),
}


def _band_top(state: dict) -> float:
    """The band top a bend was screened at, for runs stored before it travelled.

    A reason written since the band's frequency rides with it (``f_max``); a run
    stored without it still has the gate's band, and that is the same number.
    """
    analysis = (((state or {}).get("validation") or {}).get("excursion") or {})
    band = analysis.get("band_hz") or []
    if len(band) == 2:
        return float(band[1])
    limits = (((state or {}).get("run") or {}).get("inputs") or {}).get("limits") or {}
    return float(limits.get("f_passband_max") or 0.0)


def _bend_sentence(bend: dict, worst: str, fallback_f_max: float = 0.0) -> str:
    """Bend 1's risk in plain words: the band, the number, and what is missing.

    The old line nested the model's own band text in brackets inside brackets
    ("high (phase skew 290 deg at 200 Hz is high (medium above 30 deg, high above
    90))").  The reason's number and the band's own reference frequency are what a
    reader needs; the band words stay on the checks row (T16 follow-up).
    """
    for reason in bend.get("risk_reasons") or []:
        if reason.get("band") != worst:
            continue
        template = _WHY_SENTENCES.get(str(reason.get("kind")))
        value = reason.get("value")
        if template is None or value is None:
            break
        f_max = float(reason.get("f_max") or fallback_f_max)
        return (f"Bend 1: {worst} risk. "
                + template.format(value=float(value), f_max=f_max)
                + "; only the 3-D check can say what it costs.")
    return (f"Bend 1: {worst} risk; only the 3-D check can say what it costs.")


def bend_view(state: dict, *, host: str = "static") -> dict:
    """The bend editor's starting point: the run's path, and the limits it is judged by.

    Every candidate carries the spec it was built from, so the editor opens on
    that path (plan task 0.3); a candidate saved from the editor is the one the
    run built, and the block says so.  The four preset specs are built here too,
    so the browser never does bend arithmetic.
    """
    from ..fold import PathSpec
    from ..fold.path_spec import editor_bends, spec_from_bends

    # The editor opens on the design (ADR-0019): straight by default, the saved
    # path once the owner saved one.  D3's ranking stays in the fold selection
    # record; it is not what the app shows.
    chosen = design_fold(state)
    metadata = chosen.get("metadata") or {}
    limits = ((state.get("run") or {}).get("inputs") or {}).get("limits") or {}
    spec = metadata.get("path_spec")
    if spec is None and chosen:
        bends = [_BendShim(b) for b in chosen.get("bends") or []]
        spec = spec_from_bends(bends, float(chosen.get("length_m") or 0.0)).to_dict()
    length = float(chosen.get("length_m") or 0.0)
    rows, tail = ([], length)
    if spec is not None and length > 0.0:
        rows, tail = editor_bends(PathSpec.from_dict(spec))
    return {"path_spec": spec,
            "bends": rows,
            "tail_m": tail,
            "length_m": length,
            "presets": presets(length) if length > 0.0 else {},
            "side_view": _drawing_for(state, chosen, metadata, rows),
            "saved": metadata.get("source") == "saved path",
            "saved_note": _saved_note(state),
            "fold_id": chosen.get("fold_id"),
            "family": chosen.get("family"),
            "limits": dict(limits),
            "run_3d": _run_3d_action(state, host),
            "can_preview": spec is not None and host != "static"}


def _editor_labels(drawing: dict, rows) -> dict:
    """Write each bend's label from the editor's own row (HORN-188).

    The label and the slider are the same numbers by construction: the row is what
    the editor holds and what its slider prints.  The bend the model measures covers
    a little less of the arc than the row asks for (the detection window), so a label
    built from the measurement printed "175 deg" beside a slider reading 180; the
    drawing's picture stays the measured geometry, its label is the editor's row.
    """
    from ..fold.side_view import bend_label

    for bend, editor in zip(drawing.get("bends") or [], rows or []):
        bend["label"] = bend_label(bend["index"],
                                   float(editor.get("angle_deg") or 0.0),
                                   float(editor.get("radius_m") or 0.0))
    return drawing


def _add_drawing_labels(drawing: dict) -> dict:
    """Give a stored drawing the three strings the page places (HORN-188).

    ``with_drawing`` completes a run stored before the picture existed.  A run stored
    since then carries the picture and its sizes but not the labels, and they are
    written here rather than in the browser, so one module formats every size.
    """
    from ..fold.side_view import drawing_labels

    size = drawing.get("size")
    if size and not size.get("labels"):
        box = list(size.get("drawing") or [0.0, 0.0])
        drawing["size"] = dict(size, labels=drawing_labels(box[0], box[1]))
    return drawing


def _drawing_for(state: dict, chosen: dict, metadata: dict, rows=None) -> dict:
    """The side view the Viewer draws, completed for a run stored before it.

    A new run stores the whole picture with its fold candidate.  An older run
    stored the outline, the centreline and the handle, and the drawing is rebuilt
    from those plus the bend rows and the packaging the state does carry, never
    from a new solve (HORN-188).

    ``rows`` are the editor's own bend rows, the values its sliders show; each bend
    label is written from them, so the label and the slider cannot disagree.
    """
    from ..fold.side_view import with_drawing

    stored = metadata.get("side_view") or {}
    if not stored:
        return {}
    section = chosen.get("sections")[-1] if chosen.get("sections") else None
    mouth_size = None
    if isinstance(section, dict):
        width, height = section.get("width"), section.get("height")
        if width is not None and height is not None:
            mouth_size = (float(width), float(height))
    if mouth_size is None:
        # A run stored before the sections travelled still names its mouth: the
        # reference profile's area and aspect are the numbers the run was built to.
        reference = (state.get("reference_profiles") or [{}])[0] or {}
        area = reference.get("mouth_area_m2")
        aspect = float(reference.get("aspect") or 0.0)
        if area and aspect > 0.0:
            height = math.sqrt(float(area) / aspect)
            mouth_size = (float(area) / height, height)
    drawing = with_drawing(stored, chosen.get("bends") or [],
                           chosen.get("packaging") or {}, mouth_size)
    _add_drawing_labels(drawing)
    return _editor_labels(drawing, rows)


# The 3-D check's price, measured rather than guessed: the JBL U fold on
# 2026-12-02 ran the whole pipeline in 296.9 s with the 3-D stage (48 solves: 24
# frequencies x ground and free-standing, carrying the field-map and event
# points in the same solves) at 295.4 s of it.  The button prints this first.
THREE_D_CHECK_MINUTES = 5


def _run_3d_action(state: dict, host: str) -> dict:
    """The Viewer's 3-D check button: the model owns the words and the state.

    It starts a run with ``limits.run_3d`` through the same route and the same
    run lock as every other run, so a second click while one is in flight is
    refused by the lock rather than by the page.  The label is the one wording
    the whole app uses for this action (T16 follow-up).
    """
    run_id = (state.get("run") or {}).get("run_id")
    live = host != "static"
    reason = ("" if run_id and live else
              "a 3-D check belongs to a run: open one first" if live
              else "this is a static copy: open it through the app to run one")
    return {"label": "Run the 3-D check",
            "action": "act.run3d",
            "expected": (f"about {THREE_D_CHECK_MINUTES} minutes: 48 solves at 24 "
                         "frequencies, ground and free-standing, and the field map "
                         "and the event read off the same solves"),
            "why": ("measured on the JBL U fold on 2026-12-02: 295.4 s of the whole "
                    "pipeline's 296.9 s, 48 solves"),
            "enabled": bool(run_id) and live,
            "reason": reason}


def _saved_note(state: dict) -> dict | None:
    """The sentence about the owner's saved path, or ``None`` (task 0.4).

    The run records what happened to the saved path; the Viewer prints this
    sentence, which is the same fact in the same words.  A saved path that failed
    leaves the design straight (ADR-0019), so that is what the sentence says.
    """
    record = (((state.get("validation") or {}).get("fold_selection") or {})
              .get("saved_path") or {})
    if not record.get("present"):
        return None
    if record.get("used"):
        return {"used": True, "text": "Your saved bend was built.", "reason": ""}
    check = record.get("check") or "a check"
    return {"used": False,
            "text": f"Your saved bend failed {check}. The design stays straight.",
            "reason": record.get("reason") or ""}


class _BendShim:
    """A stored bend dict with the four attributes a path spec needs."""

    def __init__(self, bend: dict) -> None:
        bend = bend or {}
        self.s0 = bend.get("s0")
        self.s1 = bend.get("s1")
        self.radius_m = bend.get("radius_m")
        self.angle_rad = bend.get("angle_rad")


def bend_preview(run_dir, state, path_spec) -> dict:
    """The live checks and a GLB for one path, from the run's own definition.

    Nothing is written and nothing is started: the geometry is measured and the
    scene is built in a temporary folder (plan Design call 3).  A path that cannot
    fit the run's own length is a failed check with the reason and no scene, not a
    refusal: the editor keeps the last geometry it could draw (plan task 0.3).
    """
    from ..architecture.front_loaded import build_master
    from ..fold import report_from_candidate
    from ..io.state_store import run_params
    from ..viz import export as viz_export
    from ..viz import gltf

    start = time.perf_counter()
    spec = parse_path(path_spec)
    params = run_params(run_dir, state)
    _, master = build_master(params, "folded_horn")
    limits = ((state.run or {}).get("inputs") or {}).get("limits") or {}
    editor = editor_state(spec, master.length)
    from ..fold.live import evaluate_path, impossible_report

    try:
        candidate = evaluate_path(spec, master, limits)
    except ValueError as exc:
        return {"report": impossible_report(str(exc)), "glb_base64": "",
                "path_spec": spec.to_dict(), **editor,
                "elapsed_ms": round((time.perf_counter() - start) * 1e3, 1)}
    report = report_from_candidate(candidate, limits)
    with tempfile.TemporaryDirectory(prefix="hornflow-bend-preview-") as tmp:
        glb = gltf.write_glb(viz_export.build_scene_parts(candidate),
                             Path(tmp) / "preview.glb")
        scene = base64.b64encode(glb.read_bytes()).decode("ascii")
    from ..fold.side_view import side_view as _side_view

    return {"report": report, "glb_base64": scene,
            "path_spec": spec.to_dict(), **editor,
            # the drawing comes from the built bend, its labels from the editor's
            # rows, so the label and the slider print one number (HORN-188)
            "side_view": _editor_labels(_side_view(candidate), editor["bends"]),
            "elapsed_ms": round((time.perf_counter() - start) * 1e3, 1)}
