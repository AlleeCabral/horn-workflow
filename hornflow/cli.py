#!/usr/bin/env python3
"""hornflow pipeline CLI - the gated, state-driven workflow.

    python3 -m hornflow.cli params/horn_jbl_1200b.yaml
    python3 -m hornflow.cli params/horn_jbl_1200b.yaml --out runs \\
        --wall-mm 18 --min-bend-radius-m 0.15 --max-fold-count 2

This is additive: the legacy ``run_workflow.py`` command is untouched and keeps
producing the same Stage-1/2 outputs.
"""

from __future__ import annotations

import argparse
import sys

import yaml

from .config_schema import ConfigError, error_lines
from .workflow import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hornflow.cli",
        description="Run the gated folded-horn design pipeline (deterministic, "
                    "state-driven, artifact-producing).")
    p.add_argument("definition", nargs="?",
                   help="path to the YAML definition file (not needed with "
                        "--bem-import: the run is found from the export folder)")
    p.add_argument("--out", default="runs", help="run root directory (default: runs)")
    p.add_argument("--wall-mm", type=float, default=18.0, help="wall thickness [mm]")
    p.add_argument("--min-bend-radius-m", type=float, default=0.0,
                   help="minimum permitted bend radius [m]")
    p.add_argument("--max-fold-count", type=int, default=99,
                   help="maximum number of bends allowed")
    p.add_argument("--area-rms-tol", type=float, default=0.15,
                   help="area-law RMS tolerance for a fold to be valid")
    p.add_argument("--min-safe-impedance-ohm", type=float, default=None,
                   help="amplifier minimum safe load (hard gate)")
    p.add_argument("--max-external-volume-m3", type=float, default=None,
                   help="maximum external enclosure volume (hard gate)")
    p.add_argument("--bem-import", default=None, metavar="FOLDER",
                   help="validate + import AKABAK .vips spectra from FOLDER, compare with "
                        "the 1-D reference and advance the manual-solve state machine")
    p.add_argument("--bem-tolerance-db", type=float, default=None, metavar="dB",
                   help="max |difference| between the BEM on-axis curve and the 1-D "
                        "reference for the candidate to be BEM_VALIDATED "
                        "(0.5 to 20 dB; default: the manifest's value, then 6 dB. "
                        "Above 6 dB the result can only be BEM_ACCEPTED_WITH_TOLERANCE)")
    p.add_argument("--quiet", action="store_true", help="print only the summary")
    p.add_argument("--run-3d", dest="run_3d", action="store_true",
                   help="also solve the 3-D stage (headless BEM, ground and "
                        "free-standing, 24 frequencies, 48 solves): about 5 minutes "
                        "on the JBL U fold, and the field map and the event are read "
                        "off the same solves")
    p.add_argument("--emit-ui", nargs="?", const="", default=None, metavar="RUN_DIR",
                   help="re-render the UI shell (Viewer/Workflow/Results tabs) for a run "
                        "without re-running the pipeline; with no value, the newest run "
                        "under --out")
    return p


def overall_line(summary: dict) -> str:
    """The CLI line for the best overall result, from the stored note (HORN-70).

    A tie is not a win: when the pipeline stored "no acoustic winner", the line
    says "preference pick", not "best overall".
    """
    overall = summary.get("best_overall")
    note = summary.get("best_overall_note")
    if note and str(note).lower().startswith("no acoustic winner"):
        return f"preference pick:{overall} ({note})"
    if note:
        return f"best overall:{overall} ({note})"
    return f"best overall:{overall}"


def main(argv=None) -> int:

    parser = build_parser()
    args = parser.parse_args(argv)
    limits = {
        "wall_mm": args.wall_mm,
        "min_bend_radius_m": args.min_bend_radius_m,
        "max_fold_count": args.max_fold_count,
        "area_rms_tol": args.area_rms_tol,
    }
    if args.min_safe_impedance_ohm is not None:
        limits["min_safe_impedance_ohm"] = args.min_safe_impedance_ohm
    if args.max_external_volume_m3 is not None:
        limits["max_external_volume_m3"] = args.max_external_volume_m3
    if args.run_3d:
        limits["run_3d"] = True

    progress = (lambda m: None) if args.quiet else (lambda m: print(m, flush=True))

    if args.emit_ui is not None:
        from pathlib import Path
        from .app import emit as emit_mod
        if args.emit_ui:
            newest = Path(args.emit_ui)
        else:
            root = Path(args.out)
            runs = sorted(p for p in root.iterdir()
                          if p.is_dir() and (p / "state.json").is_file()) \
                if root.is_dir() else []
            if not runs:
                print(f"no run with a state.json under {root}", file=sys.stderr)
                return 1
            newest = runs[-1]
        res = emit_mod.emit_ui_for_run(newest)
        print(f"run:      {newest.name}")
        print(f"mode:     {res['view']['mode']}")
        print(f"viewer:   {res['files']['viewer']}")
        print(f"view:     {res['files']['app_view']}")
        print("open the UI with:")
        print(f"  firefox '{res['files']['viewer'].resolve()}'")
        print(f"  # or, over http (recommended): "
              f"python3 -m http.server 8765 --directory {(newest / 'deliverables').resolve()}")
        return 0

    if args.bem_import:
        from .workflow import bem_import
        run_dir = bem_import.find_run_dir(args.bem_import)
        if run_dir is None:
            print(f"error: {args.bem_import} is not inside a run directory (no state.json "
                  "above it); an import never starts a new run", file=sys.stderr)
            return 2
        if not args.quiet:
            print(f"resuming run: {run_dir}")
        if not args.quiet:
            print(f"manual BEM import: {args.bem_import}")
        try:
            res = bem_import.import_into_run(run_dir, args.bem_import,
                                             tolerance_db=args.bem_tolerance_db)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        # The import changed state.json; refresh the two artifacts that project it
        # (the workflow no longer imports the app to do this).
        from .app import emit

        emit.refresh_run(run_dir)
        v = res["validation"]
        stored_state = res.get("stored_state")
        for c in v["checks"]:
            print(f"  [{'pass' if c['passed'] else 'FAIL'}] {c['name']}: {c['detail']}")
        for w in v["warnings"]:
            print(f"  warning: {w}")
        m = res.get("metrics")
        if m:
            print(f"  vs 1-D reference: mean {m['mean_diff_db']:+.2f} dB, "
                  f"worst {m['worst_diff_db']:.2f} dB "
                  f"(tolerance {m['tolerance_db']:.1f} dB, {m['n_points']} points)")
        print(f"  manual-solve state: {stored_state}  (what state.json holds)")
        if res.get("attempt_passed"):
            print(f"  attempt: passed ({res['state']})")
        else:
            print("  attempt: failed")
        print(f"  report: {res['report']}")
        return 0 if v["passed"] else 1

    if not args.definition:
        parser.error("a definition path is required unless --bem-import is given")
    try:
        summary = run_pipeline(args.definition, out_root=args.out, limits=limits,
                               progress=progress)
    except (ConfigError, yaml.YAMLError, FileNotFoundError) as exc:
        # one line per problem, exit 2, and no run directory (audit P12)
        for line in error_lines(exc):
            print(line, file=sys.stderr)
        return 2

    print("")
    print(f"run:        {summary['run_id']}")
    print(f"best folded:{summary['best_folded']}")
    print(overall_line(summary))
    print(f"folds:      {summary['n_fold_candidates']} candidates")
    print(f"report:     {summary['report']}")
    print(f"viewer:     {summary['viewer']}")
    if not args.quiet:
        for name, info in summary["stages"].items():
            print(f"{str(info.get('status', '?')):<8} {name}")
    failed = [k for k, v in summary["stages"].items()
              if v.get("status") in ("failed", "blocked")]
    if failed:
        print(f"stages not passed: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
