"""Refresh the UI shell of an already-finished run (`--emit-ui`).

The pipeline writes the view model and the shell in `_finalize()`.  This module
does the same thing on demand for a run that already exists - useful after a
`--bem-import`, which changes the authoritative state without re-running the
pipeline.  It never touches `state.json`; it only re-renders the two artifacts
that are pure projections of it.
"""

from __future__ import annotations

from pathlib import Path

from ..io.state_store import load_state_file
from ..viz import export as viz_export
from . import view as view_mod


def refresh_report_for_run(run_dir, *, now=None) -> Path:
    """Rewrite the part of ``report.md`` that ``state.json`` owns.

    The report is the pipeline's, and after a BEM import or a decision only the
    verification wording can have changed.  That section is rebuilt in place, so
    the report stops claiming "pending" after the solve was imported (audit S10,
    S12), and the rest stays exactly as the run wrote it.
    """
    run_dir = Path(run_dir)
    report = run_dir / "deliverables" / "report.md"
    if not report.is_file():
        raise FileNotFoundError(f"no report.md under {run_dir / 'deliverables'}")
    from ..io.artifacts import atomic_write
    from ..reporting import markdown

    state = load_state_file(run_dir / "state.json")
    text = report.read_text(encoding="utf-8")
    fresh = markdown.replace_uncertainties(text, state.validation or {})
    if fresh != text:
        atomic_write(report, fresh.encode("utf-8"))
    return report


def refresh_run(run_dir, *, now=None) -> dict:
    """Re-emit the viewer and the report, each on its own (review of #22).

    A run without a scene cannot rebuild the viewer, and a run without a report
    cannot rewrite it.  Neither may stop the other, and neither may stop the
    decision or import that asked for the refresh.
    """
    out = {"viewer": None, "report": None, "errors": []}
    for part, fn in (("viewer", emit_ui_for_run), ("report", refresh_report_for_run)):
        try:
            out[part] = str(fn(run_dir, now=now))
        except FileNotFoundError as exc:
            out["errors"].append({"part": part, "error": str(exc)})
    return out


def emit_ui_for_run(run_dir, *, now=None, host: str = "static") -> dict:
    """Re-emit `deliverables/viewer/{viewer.html,app_view.json}` for one run."""
    run_dir = Path(run_dir)
    state_path = run_dir / "state.json"
    if not state_path.is_file():
        raise FileNotFoundError(f"no state.json under {run_dir}")
    state = load_state_file(state_path)

    view = view_mod.build_view(state, run_dir=run_dir, now=now, host=host)
    vdir = run_dir / "deliverables" / "viewer"
    glb = vdir / "scene.glb"
    if not glb.is_file():
        raise FileNotFoundError(
            f"no scene.glb under {vdir}; run the pipeline once to build the geometry")

    title = view["viewer"]["title"] or state.project.get("name", "")
    # The scene is the run's own file, reused as it was written: --emit-ui refreshes
    # the shell and the view model, not the geometry (HORN-190).
    files = viz_export.write_viewer(None, vdir, title=title, app_view=view,
                                    glb_source=glb)
    files["app_view"] = view_mod.emit_view(view, vdir / "app_view.json")
    return {"run_dir": str(run_dir), "view": view, "files": files}
