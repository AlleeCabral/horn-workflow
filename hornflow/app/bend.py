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


def saved_path(params):
    """The bend path a definition carries, or ``None``.

    ``fold.path_spec`` is a strict config key, so a definition that carries one
    has already been validated by the loader; this only turns it into a spec.
    """
    from ..fold import PathSpec

    raw = (getattr(params, "raw", None) or {}).get("fold") or {}
    spec = raw.get("path_spec")
    if spec is None:
        return None
    return PathSpec.from_dict(spec)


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


def bend_preview(run_dir, state, path_spec) -> dict:
    """The live checks and a GLB for one path, from the run's own definition.

    Nothing is written and nothing is started: the geometry is measured and the
    scene is built in a temporary folder (plan Design call 3).  A path that cannot
    fit the run's own length is a ``bad_path`` with the reason, not a traceback.
    """
    from ..architecture.front_loaded import build_master
    from ..fold import build_fold_candidate, report_from_candidate
    from ..io.state_store import run_params
    from ..viz import export as viz_export
    from ..viz import gltf
    from .actions import ApiError

    start = time.perf_counter()
    spec = parse_path(path_spec)
    params = run_params(run_dir, state)
    _, master = build_master(params, "folded_horn")
    limits = ((state.run or {}).get("inputs") or {}).get("limits") or {}
    try:
        centreline = spec.to_centreline(master.length)
    except ValueError as exc:
        raise ApiError("bad_path", str(exc), field="path_spec") from None
    candidate = build_fold_candidate("path", master, centreline, limits)
    report = report_from_candidate(candidate, limits)
    with tempfile.TemporaryDirectory(prefix="hornflow-bend-preview-") as tmp:
        glb = gltf.write_glb(viz_export.build_scene_parts(candidate),
                             Path(tmp) / "preview.glb")
        scene = base64.b64encode(glb.read_bytes()).decode("ascii")
    return {"report": report, "glb_base64": scene,
            "path_spec": spec.to_dict(),
            "elapsed_ms": round((time.perf_counter() - start) * 1e3, 1)}
