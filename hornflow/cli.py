#!/usr/bin/env python3
"""hornflow pipeline CLI - the gated, state-driven workflow.

    python3 -m hornflow.cli params/horn_jbl_1200b.yaml --out runs
    python3 -m hornflow.cli run params/horn_jbl_1200b.yaml --quiet
    python3 -m hornflow.cli view                  # the newest run under --out
    python3 -m hornflow.cli view runs/<run id>
    python3 -m hornflow.cli import runs/<run id>/deliverables/bem/export
    python3 -m hornflow.cli mouth-ground          # start the 3-D check in CI
    python3 -m hornflow.cli mouth-ground --state

The bare definition form still means ``run``, and ``--bem-import`` and
``--emit-ui`` still work, so an old command keeps running.  Each command calls
the same function the local app calls: ``run_pipeline`` for a run,
``emit.emit_ui_for_run`` for the page, ``AppActions.import_vips`` for a ``.vips``
import and ``AppActions.start_check3d`` for the mouth-ground 3-D check.  The
legacy ``run_workflow.py`` command is untouched and keeps producing the same
Stage-1/2 outputs.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from .config_schema import ConfigError, error_lines
from .workflow import run_pipeline

COMMANDS = ("run", "view", "import", "mouth-ground")


def _add_run_arguments(p: argparse.ArgumentParser, *, definition_optional: bool = False) -> None:
    """The run's own options, shared by the bare form and the ``run`` command."""
    p.add_argument("definition", nargs="?" if definition_optional else None,
                   help="path to the YAML definition file"
                        + (" (not needed with --bem-import: the run is found from "
                           "the export folder)" if definition_optional else ""))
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
    p.add_argument("--quiet", action="store_true", help="print only the summary")
    p.add_argument("--run-3d", dest="run_3d", action="store_true",
                   help="also solve the 3-D stage (headless BEM, ground and "
                        "free-standing, 24 frequencies, 48 solves): about 5 minutes "
                        "on the JBL U fold, and the field map and the event are read "
                        "off the same solves")


def build_parser() -> argparse.ArgumentParser:
    """The bare form: a definition (or --bem-import), as before the commands."""
    p = argparse.ArgumentParser(
        prog="hornflow.cli",
        description="Run the gated folded-horn design pipeline (deterministic, "
                    "state-driven, artifact-producing).",
        epilog="commands: run (the default), view, import, mouth-ground. "
               "Run `python3 -m hornflow.cli <command> --help` for one of them.",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    _add_run_arguments(p, definition_optional=True)
    p.add_argument("--bem-import", default=None, metavar="FOLDER",
                   help="validate + import AKABAK .vips spectra from FOLDER, compare with "
                        "the 1-D reference and advance the manual-solve state machine "
                        "(the `import` command does the same through the app's action)")
    p.add_argument("--bem-tolerance-db", type=float, default=None, metavar="dB",
                   help="max |difference| between the BEM on-axis curve and the 1-D "
                        "reference for the candidate to be BEM_VALIDATED "
                        "(0.5 to 20 dB; default: the manifest's value, then 6 dB. "
                        "Above 6 dB the result can only be BEM_ACCEPTED_WITH_TOLERANCE)")
    p.add_argument("--emit-ui", nargs="?", const="", default=None, metavar="RUN_DIR",
                   help="re-render the UI shell for a run without re-running the "
                        "pipeline; with no value, the newest run under --out (the "
                        "`view` command does the same)")
    return p


def build_run_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hornflow.cli run",
        description="Run the gated folded-horn design pipeline for one definition.")
    _add_run_arguments(p)
    return p


def build_view_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hornflow.cli view",
        description="Re-render the UI shell for one run, without re-running the pipeline.")
    p.add_argument("run_dir", nargs="?",
                   help="the run directory; with none, the newest under --out")
    p.add_argument("--out", default="runs", help="run root directory (default: runs)")
    return p


def build_import_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hornflow.cli import",
        description="Validate and import a .vips export through the app's own action "
                    "(the same one the local host's Import and validate button calls).")
    p.add_argument("folder",
                   help="the export folder: inside a run and under its deliverables/bem")
    p.add_argument("--tolerance-db", type=float, default=None, metavar="dB",
                   help="max |difference| for BEM_VALIDATED (0.5 to 20 dB; default: "
                        "the manifest's value, then 6 dB)")
    return p


def build_mouth_ground_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hornflow.cli mouth-ground",
        description="The mouth-ground 3-D check, started in CI through the app's own "
                    "action (the same one the Viewer's Run the 3-D check button calls).")
    p.add_argument("--state", action="store_true",
                   help="print the last check and its link; start nothing")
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


def _limits(args) -> dict:
    """The run's limits, from the definition's own flags (as before the commands)."""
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
    return limits


def _newest_run(root: Path) -> Path | None:
    root = Path(root)
    runs = sorted(p for p in root.iterdir()
                  if p.is_dir() and (p / "state.json").is_file()) \
        if root.is_dir() else []
    return runs[-1] if runs else None


def _print_view(run_dir: Path) -> int:
    """What `--emit-ui` and `view` print: the run, its mode and the three files.

    A run whose pipeline built no geometry is a plain "not yet", not a crash: the
    message `emit_ui_for_run` raises says what to do, so it is printed as one
    `error:` line and the command exits 2 (HORN-192 follow-up).
    """
    from .app import emit as emit_mod
    run_dir = Path(run_dir)
    try:
        res = emit_mod.emit_ui_for_run(run_dir)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run:      {run_dir.name}")
    print(f"mode:     {res['view']['mode']}")
    print(f"viewer:   {res['files']['viewer']}")
    print(f"view:     {res['files']['app_view']}")
    print("open the UI with:")
    print(f"  firefox '{res['files']['viewer'].resolve()}'")
    print(f"  # or, over http (recommended): "
          f"python3 -m http.server 8765 --directory {(run_dir / 'deliverables').resolve()}")
    return 0


def _emit_ui(args) -> int:
    """The old `--emit-ui`: a run dir, or the newest run under --out."""
    if args.emit_ui:
        return _print_view(Path(args.emit_ui))
    newest = _newest_run(Path(args.out))
    if newest is None:
        print(f"no run with a state.json under {args.out}", file=sys.stderr)
        return 1
    return _print_view(newest)


def _bem_import(args) -> int:
    """The old `--bem-import`, unchanged: the workflow import plus a refresh."""
    from .workflow import bem_import
    run_dir = bem_import.find_run_dir(args.bem_import)
    if run_dir is None:
        print(f"error: {args.bem_import} is not inside a run directory (no state.json "
              "above it); an import never starts a new run", file=sys.stderr)
        return 2
    if not args.quiet:
        print(f"resuming run: {run_dir}")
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
    for c in v["checks"]:
        print(f"  [{'pass' if c['passed'] else 'FAIL'}] {c['name']}: {c['detail']}")
    for w in v["warnings"]:
        print(f"  warning: {w}")
    m = res.get("metrics")
    if m:
        print(f"  vs 1-D reference: mean {m['mean_diff_db']:+.2f} dB, "
              f"worst {m['worst_diff_db']:.2f} dB "
              f"(tolerance {m['tolerance_db']:.1f} dB, {m['n_points']} points)")
    print(f"  manual-solve state: {res.get('stored_state')}  (what state.json holds)")
    if res.get("attempt_passed"):
        print(f"  attempt: passed ({res['state']})")
    else:
        print("  attempt: failed")
    print(f"  report: {res['report']}")
    return 0 if v["passed"] else 1


def _run_definition(args) -> int:
    """The run itself: one pipeline call and its summary, as before."""
    progress = (lambda m: None) if args.quiet else (lambda m: print(m, flush=True))
    try:
        summary = run_pipeline(args.definition, out_root=args.out, limits=_limits(args),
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


def _run_cli(rest: list) -> int:
    return _run_definition(build_run_parser().parse_args(rest))


def _view_cli(rest: list) -> int:
    args = build_view_parser().parse_args(rest)
    if args.run_dir:
        run_dir = Path(args.run_dir)
        if not (run_dir / "state.json").is_file():
            print(f"error: {run_dir} has no state.json", file=sys.stderr)
            return 2
        return _print_view(run_dir)
    newest = _newest_run(Path(args.out))
    if newest is None:
        print(f"no run with a state.json under {args.out}", file=sys.stderr)
        return 1
    return _print_view(newest)


def _import_cli(rest: list) -> int:
    """The import through the app's shared function, so the CLI cannot drift."""
    from .app.actions import ApiError, import_export
    from .workflow import bem_import

    args = build_import_parser().parse_args(rest)
    folder = Path(args.folder).resolve()
    run_dir = bem_import.find_run_dir(folder)
    if run_dir is None:
        print(f"error: {args.folder} is not inside a run directory (no state.json "
              "above it); an import never starts a new run", file=sys.stderr)
        return 2
    bem_dir = (Path(run_dir) / "deliverables" / "bem").resolve()
    try:
        folder.relative_to(bem_dir)
    except ValueError:
        print(f"error: {args.folder} is not under {bem_dir}; the app imports from "
              "the run's own bem folder", file=sys.stderr)
        return 2
    print(f"resuming run: {run_dir}")
    print(f"manual BEM import: {args.folder}")
    try:
        res = import_export(Path(run_dir), folder, tolerance_db=args.tolerance_db)
    except (ApiError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    v = res.get("validation") or {}
    for c in v.get("checks") or []:
        print(f"  [{'pass' if c['passed'] else 'FAIL'}] {c['name']}: {c['detail']}")
    for w in v.get("warnings") or []:
        print(f"  warning: {w}")
    m = res.get("metrics")
    if m:
        print(f"  vs 1-D reference: mean {m['mean_diff_db']:+.2f} dB, "
              f"worst {m['worst_diff_db']:.2f} dB "
              f"(tolerance {m['tolerance_db']:.1f} dB, {m['n_points']} points)")
    print(f"  manual-solve state: {res.get('stored_state')}  (what state.json holds)")
    if res.get("attempt_passed"):
        print(f"  attempt: passed ({res.get('state')})")
    else:
        print("  attempt: failed")
    print(f"  report: {res.get('report')}")
    return 0 if res.get("ok") else 1


def _mouth_ground_cli(rest: list) -> int:
    """Start (or read) the mouth-ground check through the app's own function."""
    from .app.actions import ApiError, check3d_state, start_check3d

    args = build_mouth_ground_parser().parse_args(rest)
    try:
        res = (check3d_state() if args.state else start_check3d("mouth-ground"))
    except ApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    run = res.get("run") or {}
    if args.state:
        print(f"last check: {res.get('state')}")
        if run.get("url"):
            print(f"run:        {run['url']}")
        print(f"command:    {res.get('command')}")
        return 0
    print(res.get("message") or "3-D check")
    if run.get("url"):
        print(f"run:        {run['url']}")
    if not res.get("started"):
        print(f"command:    {res.get('command')}")
    return 0 if res.get("started") else 1


def dispatch(command: str, rest: list) -> int:
    """One of the four commands; each calls the app's own function."""
    if command == "run":
        return _run_cli(rest)
    if command == "view":
        return _view_cli(rest)
    if command == "import":
        return _import_cli(rest)
    return _mouth_ground_cli(rest)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in COMMANDS:
        return dispatch(argv[0], argv[1:])

    parser = build_parser()
    args = parser.parse_args(argv)
    if args.emit_ui is not None:
        return _emit_ui(args)
    if args.bem_import:
        return _bem_import(args)
    if not args.definition:
        parser.error("a definition path is required unless --bem-import is given")
    return _run_definition(args)


if __name__ == "__main__":
    sys.exit(main())
