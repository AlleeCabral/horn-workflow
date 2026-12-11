"""Visualization export: GLB scene + a self-contained offline Three.js viewer."""

from __future__ import annotations

import base64
import json
import shutil
from pathlib import Path

from ..manufacturing import meshbuild
from . import gltf, skeleton_scene

_VIEWER_DIR = Path(__file__).resolve().parent / "viewer"


def build_scene_parts(candidate, field=None, skeleton=None) -> list:
    """Parts for one folded candidate: duct, centreline, stations, throat, mouth.

    ``field`` (task 3.10) adds the coloured mouth plane: the 3-D field's level at
    a grid of points, as a mesh with per-vertex colours (COLOR_0).

    ``skeleton`` (HORN-221) replaces the one-colour duct with the skeleton horn
    the run is built from: one part per section in mockup 11's colour, then the
    frames.  A reader that does not pass it gets the duct the Viewer has always
    drawn, so no old caller changes.

    The scene is drawn in the fold's playing pose (``domain.orientation``), the
    same pose the solver and the field map use, so the coloured mouth plane lands
    on the mouth it was solved for.
    """
    from ..domain import orientation

    if skeleton and skeleton.get("side"):
        # The skeleton is the straight horn the run makes; the field plane, when
        # the run has a 3-D result, still belongs on its mouth.
        parts = skeleton_scene.scene_parts(skeleton)
        coloured = field_part(candidate, field) if candidate is not None else None
        if coloured is not None:
            parts.append(coloured)
        return parts

    candidate = orientation.playing_candidate(candidate)
    parts = []
    cavity = meshbuild.cavity_mesh(candidate, k=4)
    parts.append(gltf.part_mesh(cavity, color=(0.72, 0.76, 0.84, 1.0), name="duct"))
    parts.append(gltf.part_polyline(candidate.centreline.points,
                                    color=(1.0, 0.35, 0.10, 1.0), name="centreline"))
    stations = candidate.centreline.resample(11).points
    parts.append(gltf.part_points(stations, color=(0.15, 0.7, 1.0, 1.0), name="area_stations"))
    parts.append(gltf.part_points([candidate.centreline.points[0]],
                                  color=(0.2, 1.0, 0.35, 1.0), name="throat"))
    parts.append(gltf.part_points([candidate.centreline.points[-1]],
                                  color=(1.0, 0.25, 0.25, 1.0), name="mouth"))
    coloured = field_part(candidate, field)
    if coloured is not None:
        parts.append(coloured)
    return parts


def field_part(candidate, field):
    """The mouth plane coloured by the 3-D level, or ``None`` without a field.

    The colours are the same amber ramp the Results tab's key uses, normalised by
    the model's own minimum and maximum, so the scene and the key agree.
    """
    import numpy as np

    from ..mesh import SurfaceMesh
    from ..physics import field_map

    field = field or {}
    mouth = field.get("mouth") or {}
    shape = mouth.get("shape") or [0, 0]
    rows, cols = int(shape[0]), int(shape[1])
    values_rows = mouth.get("spl_db") or []
    freqs = field.get("frequencies_hz") or []
    if rows < 2 or cols < 2 or not values_rows or not freqs:
        return None
    want = float(field.get("frequency_hz") or freqs[len(freqs) // 2])
    index = min(range(len(freqs)), key=lambda i: abs(float(freqs[i]) - want))
    values = np.asarray(values_rows[index], dtype=float)
    if values.size != rows * cols:
        return None
    # One scale for the key and the scene: the model's own scale for the
    # frequency this map shows (should-fix 4), never a second one computed here.
    scale = field.get("scale") or {}
    lo, hi = scale.get("min_db"), scale.get("max_db")
    if lo is None or hi is None:
        lo, hi = float(np.min(values)), float(np.max(values))
    if not np.isfinite(values).all():
        values = np.nan_to_num(values, nan=float(lo))
    t = np.clip((values - float(lo)) / max(float(hi) - float(lo), 1e-9), 0.0, 1.0)
    hot = np.array([0.95, 0.64, 0.23, 1.0])
    cold = np.array([0.11, 0.16, 0.22, 1.0])
    colours = cold + (hot - cold) * t[:, None]
    points = field_map.mouth_points(candidate, (rows, cols))
    tris = []
    for r in range(rows - 1):
        for c in range(cols - 1):
            a = r * cols + c
            tris.append((a, a + 1, a + cols + 1, 1))
            tris.append((a, a + cols + 1, a + cols, 1))
    m = SurfaceMesh(nodes=[tuple(p) for p in points], tris=tris, physical={1: "field"})
    return gltf.part_mesh(m, color=(1.0, 1.0, 1.0, 1.0), name="mouth_field",
                          colors=colours)


def export_glb(candidate, path) -> Path:
    return gltf.write_glb(build_scene_parts(candidate), path)


def render_shell(title: str = "folded horn", *, app_view=None, annotations=None,
                 glb_b64: str = "") -> str:
    """The packaged viewer template with the scene and the view model filled in.

    One implementation serves a finished run (``write_viewer``) and the app's
    first-run page, which has no scene yet (audit U2).  An empty ``glb_b64`` and
    an empty ``app_view`` mean "nothing to show": the shell hides every tab except
    Viewer, exactly as before.
    """
    tpl = (_VIEWER_DIR / "index.html").read_text(encoding="utf-8")
    return (tpl.replace("__GLB_B64__", glb_b64)
               .replace("__TITLE__", title)
               .replace("__APP_VIEW__", _embedded_json(app_view, annotations)))


def viewer_dir() -> Path:
    """The packaged viewer folder (shell, ``ui/`` and ``vendor/``)."""
    return _VIEWER_DIR


def write_viewer(candidate, out_dir, title: str = "folded horn", app_view=None,
                 annotations=None, glb_source=None, field=None, skeleton=None) -> dict:
    """Write scene.glb, the self-contained viewer shell and the vendored assets.

    ``app_view`` (the HornFlow-emitted view model) and ``annotations`` (the
    dimension figures) are optional and feature-detected: when ``app_view`` is
    absent or empty the page renders **only** the Viewer tab and behaves exactly
    like the original viewer.

    ``skeleton`` (HORN-221) is the run's stored skeleton block: passed, the scene
    is the skeleton horn, one coloured part per section, instead of the duct.

    ``glb_source`` reuses an existing ``scene.glb`` instead of building one from
    ``candidate`` - that is what lets ``--emit-ui`` refresh the shell of an
    already-finished run without re-deriving the fold.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    glb_path = out / "scene.glb"
    if glb_source is not None and Path(glb_source).is_file():
        if Path(glb_source).resolve() != glb_path.resolve():
            shutil.copyfile(glb_source, glb_path)
    else:
        parts = build_scene_parts(candidate, field, skeleton)
        glb_path = gltf.write_glb(parts, glb_path)

    b64 = base64.b64encode(glb_path.read_bytes()).decode("ascii")
    html = render_shell(title, app_view=app_view, annotations=annotations,
                        glb_b64=b64)
    viewer = out / "viewer.html"
    viewer.write_text(html, encoding="utf-8")

    for name in ("vendor", "ui"):
        dest = out / name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(_VIEWER_DIR / name, dest)
    return {"glb": glb_path, "viewer": viewer, "vendor": out / "vendor",
            "ui": out / "ui"}


def _embedded_json(app_view, annotations) -> str:
    """Serialise the embedded view model; merge the annotations into it.

    A ``</`` sequence would close the surrounding ``<script>`` element, so it is
    escaped.  An empty string means "no app view" - the shell then hides every
    tab except Viewer.
    """
    if not app_view:
        return ""
    payload = dict(app_view)
    if annotations is None:
        annotations = payload.get("annotations")
    if annotations is not None:
        payload["annotations"] = annotations
    text = json.dumps(payload, sort_keys=True)
    return text.replace("</", "<\\/")

