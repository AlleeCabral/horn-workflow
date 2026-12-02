"""The bend preview and the saved path: the model side of the editor (HORN-96).

The editor sends a path and gets the live checks plus a GLB to draw; nothing is
written.  "Save as fold candidate" writes the path into a variant definition
through the brief store, and the next run treats it as one more fold candidate -
it competes under decision D3 like the presets (plan Design calls 1 and 3).
"""

from __future__ import annotations

import base64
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


def acoustics_view(state: dict) -> dict:
    """What a bent design's curve is worth, in the model's words (HORN-98).

    The 1-D model cannot see a bend, so its curve is unchanged by one; saying so,
    and saying when only a 3-D check can price the bend, is the honest label.
    ``needs_3d`` stays true until the run has a measured 3-D difference.  It moved
    here from ``view.py`` so the bend block and this label live together (task 0.6).
    """
    from ..fold.bends import RISK_ORDER

    chosen = chosen_fold(state)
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
        first = bends[0]
        why = next((r.get("text") for r in (first.get("risk_reasons") or [])
                    if r.get("band") == worst), None)
        reason = (f"bend 1 is {worst} risk ({why}); only a 3-D check can say what "
                  "it costs" if why else
                  f"bend 1 is {worst} risk; only a 3-D check can say what it costs")
    return {"bent": bent,
            "label": "unchanged by bending (1-D model)" if bent else None,
            "needs_3d": needs_3d,
            "reason": reason,
            "evidence": "ANALYTICAL_ESTIMATE"}


def ground_view(state: dict) -> dict:
    """The 3.8 ground comparison in the model's words (decision D7).

    The two solves are the run's own and share one body mesh, so the page only
    prints them: the difference, the band, the D1 model-check verdict on the
    -8.6 dB question, and the badge every 3-D number carries until HORN-142
    closes.  No number here is derived in the browser.
    """
    from ..domain.evidence import EvidenceLabel

    three_d = ((state.get("validation") or {}).get("three_d") or {})
    comparison = three_d.get("comparison") or {}
    if not comparison:
        return {"available": False, "label": None, "badge": None,
                "badge_class": None, "difference": None, "verdict": None,
                "cases": []}
    band = comparison.get("band_hz") or [0.0, 0.0]
    check = comparison.get("model_check") or {}
    difference = (
        f"Ground reads {comparison['mean_spl_diff_db']:+.1f} dB at the mic against "
        f"free-standing over {band[0]:.0f} to {band[1]:.0f} Hz (worst "
        f"{comparison['worst_spl_diff_db']:.1f} dB), and the throat impedance moves "
        f"{comparison['mean_z_diff_db']:+.1f} dB. Both cases share one mesh.")
    if check.get("verdict") == "closed":
        verdict = (f"Closed: the -8.6 dB offset was the free-standing comparison. The "
                   f"ground case is within {check['tolerance_db']:.0f} dB of the 1-D "
                   f"half-space model on all {comparison['n_frequencies']} frequencies "
                   f"(worst {check['worst_db']:.1f} dB).")
    elif check.get("verdict") == "kept":
        verdict = (f"Open: the image moves the mic level by only "
                   f"{comparison['mean_spl_diff_db']:+.1f} dB mean, so the offset is not "
                   f"a placement effect; the ground case is still up to "
                   f"{check['worst_db']:.1f} dB from the 1-D half-space model "
                   f"(mean {check['mean_db']:+.1f} dB).")
    else:
        verdict = "Not checked: this run has no 1-D fold result to compare against."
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
            "difference": difference,
            "verdict": {"question": "-8.6 dB offset",
                        "state": check.get("verdict"), "text": verdict},
            "cases": cases}


def bend_view(state: dict, *, host: str = "static") -> dict:
    """The bend editor's starting point: the run's path, and the limits it is judged by.

    Every candidate carries the spec it was built from, so the editor opens on
    that path (plan task 0.3); a candidate saved from the editor is the one the
    run built, and the block says so.  The four preset specs are built here too,
    so the browser never does bend arithmetic.
    """
    from ..fold import PathSpec
    from ..fold.path_spec import editor_bends, spec_from_bends

    chosen = chosen_fold(state)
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
            "side_view": metadata.get("side_view") or {},
            "saved": metadata.get("source") == "saved path",
            "saved_note": _saved_note(state, chosen, metadata),
            "fold_id": chosen.get("fold_id"),
            "family": chosen.get("family"),
            "limits": dict(limits),
            "can_preview": spec is not None and host != "static"}


def _saved_note(state: dict, chosen: dict, metadata: dict) -> dict | None:
    """The sentence about the owner's saved path, or ``None`` (task 0.4).

    The run records what happened to the saved path; the Viewer prints this
    sentence, which is the same fact in the same words.
    """
    record = (((state.get("validation") or {}).get("fold_selection") or {})
              .get("saved_path") or {})
    if not record.get("present"):
        return None
    if record.get("used"):
        return {"used": True, "text": "Your saved bend was built.", "reason": ""}
    check = record.get("check") or "a check"
    used = chosen.get("family") or metadata.get("family") or "another fold"
    return {"used": False,
            "text": f"Your saved bend failed {check}: the run used {used}.",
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
            "side_view": _side_view(candidate),
            "elapsed_ms": round((time.perf_counter() - start) * 1e3, 1)}
