"""Workflow orchestration (Stage gates) - the 16-stage pipeline.

A thin driver: it sequences the stages, enforces prerequisites, records stage
status, and writes artifacts.  All engineering logic lives in the domain /
physics / architecture / fold / manufacturing / report layers.
"""

from __future__ import annotations

import time
from pathlib import Path

from .. import architecture, config, fold
from ..architecture.base import DesignContext
from ..architecture.front_loaded import build_master
from ..critique import critic
from ..domain.evidence import code_version
from ..domain.excursion import normalize_convention
from ..domain.ids import stable_id
from ..domain.state import DesignState, SCHEMA_VERSION
from ..domain.limits import Constraint, InputStatus
from ..io.artifacts import ArtifactStore, new_run_id, sha256_file, atomic_write
from ..io.logs import StageLogger
from ..io.run_paths import project_rel
from ..io.state_store import run_input_path, run_params, save_state
from ..manufacturing.additive import AdditiveTransformer
from ..manufacturing.plywood import PlywoodTransformer
from ..manufacturing.portable import PortableTransformer
from ..manufacturing.portable import report as portable_report
from ..manufacturing import exporters
from ..physics.feasibility import FeasibilityEvaluator
from ..physics.solvers.webster import WebsterSolver
from ..reporting import markdown
from ..reporting.limit_impact import build_limit_impacts
from ..viz import export as viz_export
from ..optimize import run_sensitivity
from . import gates as gate_mod
from .stages import Stage, ready


class Pipeline:
    def __init__(self, param_path, out_root="runs", limits=None, progress=None) -> None:
        self.param_path = Path(param_path)
        self.out_root = Path(out_root)
        self.limits = dict(limits or {})
        self.progress = progress or (lambda m: None)
        self.run_id = new_run_id("run")
        self.run_dir = self.out_root / self.run_id
        self.store = ArtifactStore(self.run_dir, self.run_id)
        self.log = StageLogger(self.run_dir, self.run_id)
        self.state = DesignState()
        self.params = None
        self.master = None
        self.feasibility = None
        self.arch_results = []
        self.scores = []
        self.fold_candidates = []
        self.runs = {}
        self.variants = []
        self.sensitivity = []
        self.gates = []
        self.excursion = {}
        self.findings = []
        self.viz_files = {}
        self.deliverables = self.run_dir / "deliverables"

    # ------------------------------------------------------------------ driver
    def run(self) -> dict:
        seq = [
            (Stage.INPUT_AUDIT, self.stage_input_audit),
            (Stage.LIMIT_IMPACT_ANALYSIS, self.stage_limit_impact),
            (Stage.PHYSICAL_FEASIBILITY, self.stage_feasibility),
            (Stage.ARCHITECTURE_SCREENING, self.stage_architecture),
            (Stage.IDEAL_ACOUSTIC_OPTIMIZATION, self.stage_ideal),
            (Stage.FOLD_TOPOLOGY_GENERATION, self.stage_fold_topology),
            (Stage.FOLD_GEOMETRY_VALIDATION, self.stage_fold_validation),
            (Stage.ONE_DIMENSIONAL_SIMULATION, self.stage_1d),
            (Stage.FOLD_AWARE_SIMULATION, self.stage_fold_aware),
            (Stage.THREE_DIMENSIONAL_VERIFICATION, self.stage_3d),
            (Stage.STRUCTURAL_SCREENING, self.stage_structural),
            (Stage.MANUFACTURING_TRANSFORMATION, self.stage_manufacturing),
            (Stage.CONSTRAINT_SENSITIVITY, self.stage_sensitivity),
            (Stage.INDEPENDENT_CRITIQUE, self.stage_critique),
            (Stage.FINAL_COMPARISON, self.stage_final),
            (Stage.REPORT_AND_EXPORT, self.stage_report),
        ]
        self.state.set_run_status("running")
        self._save()               # the run is visible (and readable) from the start
        for stage, fn in seq:
            if not ready(stage, self.state.stages):
                self.state.set_stage(stage.value, "blocked")
                self.log.log(stage.value, "blocked", severity="warning")
                self._save()
                continue
            t0 = time.time()
            self.progress(f"[{stage.value}]")
            try:
                result = fn()
            except KeyboardInterrupt:
                # Ctrl+C leaves a state behind saying it was interrupted, so the
                # run folder is not an invisible half-written directory (S6).
                self.state.set_run_status("interrupted")
                self.log.log(stage.value, "stage_interrupted", severity="warning")
                self._save()
                self.log.flush()
                raise
            except Exception as exc:                    # noqa: BLE001 - recorded, then raised
                self.state.set_stage(stage.value, "failed",
                                     detail=type(exc).__name__,
                                     failure={"category": "EXCEPTION",
                                              "failed_checks": [repr(exc)]})
                self.state.set_run_status("failed")
                self.log.log(stage.value, "stage_failed", severity="error",
                             detail=repr(exc))
                self._save()
                self.log.flush()
                raise
            status = "passed"
            if isinstance(result, str):
                status = result
            elif result is not None:                       # StageFailure
                status = "failed"
                self.state.set_stage(stage.value, "failed", detail=result.category,
                                     failure=result)
                self.log.log(stage.value, "stage_failed", severity="error",
                             detail=result.category)
                self._save()
                continue
            self.state.set_stage(stage.value, status)
            self.log.log(stage.value, "stage_done", duration_s=round(time.time() - t0, 3))
            self._save()
        return self._finalize()

    def _save(self) -> None:
        """Persist the state after every stage, so a crash is never invisible (S6)."""
        save_state(self.state, self.run_dir / "state.json")

    # ------------------------------------------------------------------ 1
    def stage_input_audit(self):
        # Snapshot first, then read the run's own bytes: a file edited between
        # the copy and the read could otherwise make the run mean something
        # other than what it recorded (review of #14).
        self.state.run.update({
            "run_id": self.run_id,
            # Relative to the project root, never this machine's folder: the field
            # reaches state.json, app_view.json and viewer.html (whole-phase review,
            # item 3).  The project root is the folder above the run root, not the
            # folder the command happened to be typed in (HORN-90).
            "input_path": project_rel(self.param_path, self.run_dir.parent.parent),
            "python": __import__("platform").python_version(),
            "git_commit": None,
            "inputs": self._snapshot_inputs(),
        })
        self.params = run_params(self.run_dir, self.state)
        p = self.params
        variant = (getattr(p, "raw", None) or {}).get("variant") or {}
        if variant.get("name"):
            self.state.run["variant_name"] = str(variant["name"])
        _, self.master = build_master(p, "folded_horn")
        self.feasibility = FeasibilityEvaluator().evaluate(p, self.master)
        self.state.project = {"name": p.project, "author": p.meta.get("author", "")}
        drv = p.driver
        xmax_peak = drv.Xmax_one_way_peak
        self.state.driver = {
            "name": drv.name, "Re_ohm": drv.Re, "Fs_hz": drv.fs,
            "Qts": drv.Qts, "Vas_l": drv.Vas * 1e3,
            "Sd_cm2": drv.Sd * 1e4,
            # unknown is null, never 0: a 0 would count as an answered value (S11)
            "Xmax_mm": None if drv.Xmax is None else drv.Xmax * 1e3,
            "Xmax_convention": normalize_convention(
                getattr(drv, "Xmax_convention", None)),
            "Xmax_one_way_peak_mm": None if xmax_peak is None else xmax_peak * 1e3,
        }
        self.state.constraints = {
            "acoustic": {"f_low_hz": p.target.f_low, "f_high_hz": p.target.f_high},
            # 'auto' stays null here too: it is not an answered dimension (S11)
            "physical": {
                "depth_mm": None if p.horn.length is None else p.horn.length * 1e3,
                "mouth_area_cm2": (None if p.horn.mouth_area is None
                                   else p.horn.mouth_area * 1e4),
            },
            "electrical": {"voltage_vrms": p.simulation.voltage},
            "manufacturing": {"method": "additive+plywood"},
        }
        # an unanswered limit is null with status UNKNOWN: a 0 would read as a
        # value the user gave, and FIXED would claim they fixed it (S11)
        depth_mm = None if p.horn.length is None else p.horn.length * 1e3
        mouth_area_cm2 = None if p.horn.mouth_area is None else p.horn.mouth_area * 1e4
        xmax_mm = None if drv.Xmax is None else drv.Xmax * 1e3
        self._constraint_list = [
            Constraint("passband_low_hz", p.target.f_low, "Hz", InputStatus.FIXED.value),
            Constraint("passband_high_hz", p.target.f_high, "Hz", InputStatus.FIXED.value),
            Constraint("depth_mm", depth_mm, "mm",
                       InputStatus.FIXED.value if depth_mm is not None
                       else InputStatus.UNKNOWN.value),
            Constraint("mouth_area_cm2", mouth_area_cm2, "cm^2",
                       InputStatus.PREFERRED.value if mouth_area_cm2 is not None
                       else InputStatus.UNKNOWN.value),
            Constraint("mouth_aspect", p.horn.mouth_aspect, "", InputStatus.PREFERRED.value),
            Constraint("rear_volume_cm3", p.driver.rear_volume * 1e6, "cm^3",
                       InputStatus.FIXED.value),
            Constraint("drive_voltage_vrms", p.simulation.voltage, "V",
                       InputStatus.PREFERRED.value),
            Constraint("Xmax_mm", xmax_mm, "mm",
                       InputStatus.FIXED.value if xmax_mm is not None
                       else InputStatus.UNKNOWN.value),
        ]
        return "passed"

    def _snapshot_inputs(self) -> dict:
        """Copy the definition and its driver into the run, byte for byte (S7).

        Everything that later reads ``state.run["input_path"]`` must not depend on a
        file outside the run: editing that file would silently change what the run
        means.  The copy lives under ``inputs/`` and is described by its hash, so
        the run directory alone says what was built.
        """
        source = Path(self.param_path)
        dest = self.run_dir / "inputs"
        definition = dest / "definition.yaml"
        dest.mkdir(parents=True, exist_ok=True)
        atomic_write(definition, source.read_bytes())
        inputs = {
            "definition": "inputs/definition.yaml",
            "definition_sha256": sha256_file(definition),
            "driver": None,
            "driver_sha256": None,
            "limits": dict(self.limits),
            "code_version": code_version(),
        }
        reference = config.driver_reference(source)
        if reference is None:
            # An inline driver is part of the definition, so the definition's own
            # hash is its fingerprint.  The 3-D stage records `driver_sha256` on
            # both sides and refuses an empty one, which would bar every run whose
            # driver sits inline (params/horn_80_250Hz.yaml).
            inputs["driver_sha256"] = inputs["definition_sha256"]
        else:
            written = Path(reference)
            if written.is_absolute():
                written = Path(written.name)
            if ".." in written.parts:
                raise ValueError(
                    f"the driver reference {reference!r} leaves the definition's "
                    "folder, so it cannot be snapshotted into the run")
            copied = dest / written
            if copied == definition:
                raise ValueError(
                    "the driver file is named definition.yaml, which is where the "
                    "definition snapshot goes; rename the driver file")
            driver = config.driver_path(source)
            if driver is None or not driver.is_file():
                raise FileNotFoundError(
                    f"the driver file {reference!r} referenced by {source.name} "
                    "was not found")
            # keep the reference as written, so it resolves inside the snapshot
            atomic_write(copied, driver.read_bytes())
            inputs["driver"] = copied.relative_to(self.run_dir).as_posix()
            inputs["driver_sha256"] = sha256_file(copied)
        return inputs

    # ------------------------------------------------------------------ 2
    def stage_limit_impact(self):
        self.limit_impacts = build_limit_impacts(self.params, self.master, self.feasibility)
        self.state.limit_impacts = self.limit_impacts
        from ..reporting.limit_impact import to_markdown
        self.store.put_text(to_markdown(self.limit_impacts), kind="report",
                            name="limit_impact.md", stage=Stage.LIMIT_IMPACT_ANALYSIS.value)
        return "passed"

    # ------------------------------------------------------------------ 3
    def stage_feasibility(self):
        self.state.feasibility = self.feasibility.to_dict()
        return "passed"

    # ------------------------------------------------------------------ 4
    def stage_architecture(self):
        ctx = DesignContext(params=self.params, feasibility=self.feasibility,
                            master=self.master)
        self.arch_results = architecture.registry.screen(ctx)
        self.scores = architecture.registry.score(self.arch_results)
        self.state.architecture_candidates = [r.to_dict() for r in self.arch_results]
        return "passed"

    def _refresh_scores(self):
        """Attach 1-D simulation metrics to horn candidates and re-score."""
        run = self.runs.get(self.master.candidate_id)
        if run is not None:
            for r in self.arch_results:
                if r.master is not None:        # horn-class candidates
                    r.metrics = dict(r.metrics)
                    r.metrics.update({
                        "spl_mean_db": run.metrics.get("spl_mean_db"),
                        "spl_variation_db": run.metrics.get("spl_variation_db"),
                        "ze_min_ohm": run.metrics.get("ze_min_ohm"),
                        "excursion_rms_mm": run.metrics.get("excursion_rms_mm"),
                        "excursion_peak_mm": run.metrics.get("excursion_peak_mm"),
                    })
        self.scores = architecture.registry.score(self.arch_results)
        self.state.architecture_candidates = [r.to_dict() for r in self.arch_results]

    # ------------------------------------------------------------------ 5
    def stage_ideal(self):
        self.state.reference_profiles = [self.master.to_dict()]
        return "passed"

    # ------------------------------------------------------------------ 6
    def stage_fold_topology(self):
        limits = {"f_passband_max": self.params.target.f_high,
                  "c": self.params.simulation.c,
                  "wall_mm": float(self.limits.get("wall_mm", 18.0)),
                  "min_bend_radius_m": float(self.limits.get("min_bend_radius_m", 0.0)),
                  "max_fold_count": int(self.limits.get("max_fold_count", 99)),
                  "area_rms_tol": float(self.limits.get("area_rms_tol", 0.15))}
        self._fold_limits = limits
        self.fold_candidates = []
        self.saved_fold_candidate = None
        self.saved_path_problem = ""
        for gen in fold.generators():
            self.fold_candidates.extend(gen.generate(self.master, limits))
        # A saved bend path is one more fold candidate and competes under D3 like
        # the presets (HORN-96, plan Design call 3).  A path that no longer fits
        # this brief's length is refused in the log, not by crashing the run.
        raw = ((getattr(self.params, "raw", None) or {}).get("fold") or {})
        saved = raw.get("path_spec")
        # The moment the owner saved the path, when the app wrote it: the fold is
        # the design from then on and the header prints the day (ADR-0019).
        saved_utc = (((getattr(self.params, "raw", None) or {}).get("variant")
                      or {}).get("saved_utc"))
        if saved is not None:
            try:
                spec = fold.PathSpec.from_dict(saved)
                cand = fold.evaluate_path(spec, self.master, limits)
            except (TypeError, ValueError) as exc:
                self.saved_path_problem = str(exc)
                self.log.log(Stage.FOLD_TOPOLOGY_GENERATION.value,
                             "saved_path_refused", severity="warning",
                             detail=str(exc))
            else:
                cand.metadata["path_spec"] = spec.to_dict()
                cand.metadata["source"] = "saved path"
                if saved_utc:
                    cand.metadata["saved_utc"] = saved_utc
                self.saved_fold_candidate = cand
                self.fold_candidates.append(cand)
        # Every candidate carries the live numbers, so the state says what each
        # one costs before anything is chosen (HORN-95, HORN-96).
        for cand in self.fold_candidates:
            report = fold.report_from_candidate(cand, limits)
            cand.metadata["live"] = {
                "worst_risk": report["worst_risk"],
                "panel_count": report["panel_count"],
                "est_mass_kg": report["est_mass_kg"],
                "fits_depth": report["fits_depth"],
            }
        self.state.fold_candidates = [c.to_dict() for c in self.fold_candidates]
        return "passed"

    # ------------------------------------------------------------------ 7
    def stage_fold_validation(self):
        # D6: a fold whose outside depth exceeds the budget is never chosen.  The
        # budget comes from the brief (`max_outside_depth_mm`), not from the path.
        depth_mm = self.limits.get("max_outside_depth_mm")
        for cand in self.fold_candidates:
            fits = True
            if depth_mm is not None:
                fits = cand.packaging.get("bbox_d_m", 0.0) * 1000.0 <= float(depth_mm)
            cand.fits_depth = fits
        self.state.fold_candidates = [c.to_dict() for c in self.fold_candidates]
        valid = [c for c in self.fold_candidates if c.valid and c.fits_depth]
        reasons = [w for c in self.fold_candidates for w in c.warnings]
        if not valid:
            from ..domain.failures import StageFailure
            if depth_mm is not None and any(c.valid for c in self.fold_candidates):
                return StageFailure(
                    stage=Stage.FOLD_GEOMETRY_VALIDATION.value, category="GEOMETRY",
                    failed_checks=["no fold fits the depth budget"],
                    recoverable=True,
                    recommended_upstream_revision=(
                        "raise the brief's max depth or shorten the horn"),
                    evidence={"max_outside_depth_mm": float(depth_mm),
                              "n_candidates": len(self.fold_candidates)})
            return StageFailure(
                stage=Stage.FOLD_GEOMETRY_VALIDATION.value, category="GEOMETRY",
                # The candidates' own reasons, so a pinched bend reads as
                # "area_law_rms 0.412: at s=..." rather than as a generic
                # sentence about area law and clearances (HORN-92).
                failed_checks=(reasons[:3]
                               or ["no valid fold preserves area law and clearances"]),
                recoverable=False,
                recommended_upstream_revision="relax min_bend_radius or fold count",
                evidence={"n_candidates": len(self.fold_candidates)})
        # Decision D3: the fold with the lowest worst-bend risk among those that
        # fit the size limits wins, and compactness only breaks a tie (HORN-95).
        from ..fold import live as fold_live
        selection = fold_live.choose_fold(valid, self.limits)
        # A path the owner saved is built as the chosen fold unless it fails a
        # hard check (plan Design call 1); D3 ranks the presets only.  Task 0.4
        # records the reason and shows it in the Viewer.
        saved = next((c for c in valid
                      if (c.metadata or {}).get("source") == "saved path"), None)
        if saved is not None:
            selection = fold_live.choose_saved(saved, selection["considered"],
                                               self.limits)
        # The run says what happened to the owner's saved path, and the Viewer
        # prints the same sentence (task 0.4).
        self.saved_path = _saved_path_record(
            getattr(self, "saved_fold_candidate", None),
            getattr(self, "saved_path_problem", ""), selection, self.limits)
        # The chosen fold carries the 2-D side view the editor draws, so the
        # panel has it at page load and not only after a preview (task 0.5).
        from ..fold.side_view import side_view

        if selection.get("chosen") is not None:
            selection["chosen"].metadata["side_view"] = side_view(selection["chosen"])
            self.state.fold_candidates = [c.to_dict() for c in self.fold_candidates]
        self.fold_selection = selection
        self.chosen_fold = selection["chosen"]
        self._valid_folds = valid
        return "passed"

    # ------------------------------------------------------------------ 8
    def stage_1d(self):
        # ideal reference (straight) and the folded acoustic master share physics
        run = WebsterSolver(self.params).solve(master=self.master,
                                               candidate_id=self.master.candidate_id)
        self.runs[self.master.candidate_id] = run
        self.state.simulation_runs = [run.to_dict()]
        self._refresh_scores()
        return "passed"

    # ------------------------------------------------------------------ 9
    # ------------------------------------------------------------------ helpers
    def _rel(self, value) -> str:
        """``value`` relative to the run folder when it is inside it (HORN-66).

        A run must describe itself after it is moved or zipped; anything outside
        the run is named by role, never by an absolute path.
        """
        try:
            return Path(value).resolve().relative_to(
                self.run_dir.resolve()).as_posix()
        except (TypeError, ValueError, OSError):
            return str(value)

    def stage_fold_aware(self):
        # area law + length preserved -> 1-D response equals the reference;
        # bend effects are 3-D and are handled by bend screening + stage 10.
        self.folded_run = self.runs[self.master.candidate_id]
        self.folded_run.fold_id = self.chosen_fold.fold_id
        selection = getattr(self, "fold_selection", None) or {}
        # The design the app shows from here on (ADR-0019): the saved path when the
        # run built it, otherwise the straight candidate.  Every view reads this
        # record, and the exported scene is its geometry.
        design = _design_record(self.chosen_fold, self.fold_candidates,
                                getattr(self, "saved_path", None) or {})
        # The design carries its own picture, because the Viewer draws the design:
        # the straight channel until a fold is saved, the saved path after.
        from ..fold.side_view import side_view

        shown = next((c for c in self.fold_candidates
                      if c.fold_id == design.get("fold_id")), None)
        if shown is None:
            raise ValueError("the displayed design has no matching fold geometry")
        from ..fold.base import geometry_fingerprint

        self.design_fold = shown
        design["geometry_sha256"] = geometry_fingerprint(shown)
        shown.metadata["side_view"] = side_view(shown)
        self.state.fold_candidates = [c.to_dict() for c in self.fold_candidates]
        self.state.validation = {
            "fold_id": self.chosen_fold.fold_id,
            "design": design,
            "area_law_rms": self.chosen_fold.area_report.rms,
            "length_error_m": self.chosen_fold.centreline.length - self.master.length,
            "fold_aware_1d": "equals reference (area law + path preserved)",
            # Decision D3 in the state: why this fold, and whether it was a tie.
            "fold_selection": {
                "worst_risk": selection.get("worst_risk"),
                "tie": bool(selection.get("tie")),
                "eta_pack": selection.get("eta_pack"),
                "reason": selection.get("reason"),
                "chosen": dict(selection.get("chosen_row") or {}),
                "beaten": list(selection.get("beaten") or []),
                "considered": list(selection.get("considered") or []),
                "saved_path": dict(getattr(self, "saved_path", None)
                                   or {"present": False, "used": False,
                                       "check": None, "reason": ""}),
            },
        }
        return "passed"

    # ------------------------------------------------------------------ 10
    def prepare_design(self) -> "Pipeline":
        """Run the stages that choose the design, and stop before the 3-D solve.

        The split 3-D stage runs this in the plan, the solve and the collect job:
        the stages are deterministic from the definition alone, so every job
        rebuilds the same fold, the same body mesh and the same points (HORN-253).
        """
        from ..domain.failures import StageFailure

        steps = (self.stage_input_audit, self.stage_limit_impact,
                 self.stage_feasibility, self.stage_architecture, self.stage_ideal,
                 self.stage_fold_topology, self.stage_fold_validation,
                 self.stage_1d, self.stage_fold_aware)
        for step in steps:
            result = step()
            if isinstance(result, StageFailure):
                raise result
        return self

    def stage_3d(self):
        from ..physics.solvers import registry

        # The headless solver is the 3-D stage and the only one (HORN-217): no
        # recipe is written for a GUI and no import is waited for.  3-D evidence is
        # what this stage solves, and `validation.three_d` is the record the app
        # reads.
        requested = bool(self.limits.get("run_3d"))
        record = {"status": "skipped", "reason": "not requested",
                  "install": registry.INSTALL_HINT}
        # The app's check asks for the mouth check's 32-point grid; a run that
        # does not ask keeps the reference 24-point band.
        frequencies = None
        if requested:
            explicit = self.limits.get("three_d_frequencies")
            points = int(self.limits.get("three_d_points") or 0)
            if explicit:
                frequencies = [float(f) for f in explicit]
            elif points:
                from ..physics.solvers import bempp as _adapter

                frequencies = _adapter.band_frequencies(self.params, points)
            plan, frequencies = self.three_d_plan(frequencies)
            cases, skipped, plan = self._solve_three_d(registry, plan, frequencies)
            if not cases:
                record = skipped
            else:
                record = self.three_d_record(cases, plan)
        self.state.validation["three_d"] = record
        self.log.log(Stage.THREE_DIMENSIONAL_VERIFICATION.value, record["status"],
                     severity="warning" if record["status"] == "skipped" else "info",
                     detail=record.get("reason") or record.get("solver", ""),
                     artifacts=[])
        return "passed" if record["status"] == "passed" else "skipped"

    def three_d_plan(self, frequencies=None) -> tuple:
        """The design's one body mesh, the field and event points, and the band."""
        from ..physics import field_map

        plan = field_map.stage_points(self.params, self.design_fold)
        return plan, (None if frequencies is None
                      else [float(f) for f in frequencies])

    def solve_three_d_point(self, plan, frequency) -> tuple:
        """Both placements at one band point: the split stage's own solve job."""
        from ..physics.solvers import registry

        cases, skipped, _plan = self._solve_three_d(registry, plan,
                                                    [float(frequency)])
        return cases, skipped

    def three_d_record(self, cases, plan) -> dict:
        """The 3-D record, the comparison, the field and the event from the runs."""
        from ..physics import oracles

        ground = cases["ground"]
        validation = oracles.record()
        record = {
            "status": "passed", "solver": ground.solver,
            "solver_version": ground.solver_version,
            "fidelity": ground.fidelity,
            "formulation": ground.formulation,
            "radiation_condition": ground.radiation_condition,
            "drive_v": float(self.params.simulation.voltage),
            "distance_m": float(self.params.simulation.observation_distance),
            "geometry_sha256": self.state.validation["design"]["geometry_sha256"],
            "mesh_sha256": ground.mesh_sha256,
            "n_elements": ground.n_elements,
            "max_edge_over_lambda": ground.max_edge_over_lambda,
            "band_points": int(len(ground.frequency_hz)),
            "badge": oracles.badge(),
            "state": validation["state"],
            "validation": validation,
            "cases": {name: self._run_summary(run)
                      for name, run in cases.items()},
            "comparison": self._ground_comparison(cases["free"], ground),
        }
        self.state.validation["field"] = self._field_block(ground, plan)
        self.state.validation["event"] = self._event_block(
            cases["ground"], cases["free"], plan)
        return record

    def _solve_three_d(self, registry, plan, frequencies=None) -> tuple:
        """The two 3.8 cases on one body mesh: ground (the reference) and free.

        Both solves carry every point the 3.10 map and the 3.11 event read
        (``field_map.stage_points``) and share the one body mesh in the plan, so
        the stage costs two solves, not ten (Phase 3 review, should-fix 9).  A
        skipped solver records the registry's reason once and runs neither case:
        half a comparison would read as the answer.
        """
        cases: dict = {}
        skipped = None
        extra = {}
        fingerprint_hz = (getattr(self, "limits", {}) or {}).get(
            "three_d_fingerprint_hz")
        if fingerprint_hz:
            # A split stage solves one frequency per job; every job fingerprints the
            # mesh at the band's maximum, not at its own point (HORN-254).
            extra["fingerprint_frequency"] = float(fingerprint_hz)
        # One line per solved frequency: a 24-point band is most of an hour's wait
        # and the stage list alone says nothing about how far it is (HORN-258).
        extra["progress"] = self.progress
        for ground in (False, True):
            run, skip = registry.solve(self.params, master=self.master,
                                       candidate=self.design_fold, ground=ground,
                                       observation_points=plan["points"],
                                       body=plan["body"], frequencies=frequencies,
                                       **extra)
            if run is None:
                skipped = skip
                break
            cases["ground" if ground else "free"] = run
        if len(cases) != 2:
            return {}, skipped, plan
        for run in cases.values():
            summary = run.to_dict()
            # The per-point field is recorded once, in validation["field"] and
            # ["event"]; 382 points x 24 frequencies in state.json would be about
            # 0.7 MB per case and nothing reads it there.
            summary.pop("p_obs", None)
            self.state.simulation_runs.append(summary)
        # The 3-D cases stay out of ``self.runs``: the excursion gate and the DSP
        # recommendation read that mapping and require one frequency grid across
        # it (gates.py), while these two are the 24-point band grid.  The design's
        # gated curve therefore stays the 1-D model's, and the 3-D evidence
        # reaches the user through the record, the report and the app's block.
        return cases, None, plan

    def _field_block(self, ground, plan) -> dict:
        """The 3.10 field map, read off the band solve: six of its own rows."""
        from ..physics import field_map

        rows = field_map.polar_rows(getattr(ground, "frequency_hz", []))
        return field_map.field_block(self.params, self.design_fold, ground,
                                     plan=plan, rows=rows)

    def _event_block(self, ground, free, plan) -> dict:
        """The 3.11 sound at the event, read off the same two solves."""
        from ..physics import field_map

        return field_map.event_block(self.params, self.design_fold, ground, free,
                                     plan=plan)

    @staticmethod
    def _run_summary(run) -> dict:
        return {"solver": run.solver, "solver_version": run.solver_version,
                "radiation_condition": run.radiation_condition,
                "mesh_sha256": run.mesh_sha256, "n_elements": run.n_elements,
                "max_edge_over_lambda": run.max_edge_over_lambda}

    def _ground_comparison(self, free, ground) -> dict:
        """The difference of the two solves, and the -8.6 dB question left open.

        The badge is the oracle record's, so the comparison stops claiming
        "unvalidated" the day the record holds.  Either way the 1-D against 3-D
        offset is recorded as a number with its reason, never as a verdict: no
        tolerance is set on it, so the runner-up reading (that the image moves the
        mic level by so little that the offset cannot be a placement effect) is
        not drawn here either.
        """
        import numpy as np

        from ..physics import oracles

        f = np.asarray(ground.frequency_hz, dtype=float)
        z_db = 20.0 * np.log10(np.abs(ground.z_throat) / np.abs(free.z_throat))
        spl_db = np.asarray(ground.spl_db, dtype=float) - np.asarray(free.spl_db, dtype=float)
        offset = {"question": "-8.6 dB offset", "verdict": "not decided",
                  "reason": "3-D BEM not validated (HORN-142)",
                  "tolerance_db": 3.0, "mean_db": None, "worst_db": None}
        one_d = getattr(self, "folded_run", None)
        if one_d is not None:
            grid = np.asarray(one_d.frequency_hz, dtype=float)
            want = np.interp(f, grid, np.asarray(one_d.spl_db, dtype=float))
            against = np.asarray(ground.spl_db, dtype=float) - want
            offset.update({"mean_db": round(float(np.mean(against)), 2),
                           "worst_db": round(float(np.max(np.abs(against))), 2)})
            if oracles.state() == oracles.VALIDATED_STATE:
                offset["reason"] = (f"the measured offset against the 1-D model is "
                                    f"{offset['mean_db']:+.2f} dB mean and "
                                    f"{offset['worst_db']:.2f} dB worst, and no tolerance "
                                    f"is set on it")
        comparison = {
            "band_hz": [round(float(f[0]), 2), round(float(f[-1]), 2)],
            "n_frequencies": int(len(f)),
            "frequencies": [round(float(v), 2) for v in f],
            "z_diff_db": [round(float(v), 2) for v in z_db],
            "spl_diff_db": [round(float(v), 2) for v in spl_db],
            "mean_z_diff_db": round(float(np.mean(z_db)), 2),
            "mean_spl_diff_db": round(float(np.mean(spl_db)), 2),
            "worst_spl_diff_db": round(float(np.max(np.abs(spl_db))), 2),
            "offset": offset,
            "badge": oracles.badge(),
        }
        self.state.log(Stage.THREE_DIMENSIONAL_VERIFICATION.value, "note",
                       text=_ground_note(comparison), actor="pipeline")
        return comparison


    # ------------------------------------------------------------------ 11
    def stage_structural(self):
        pkg = self.chosen_fold.packaging
        self.state.validation["structural_screening"] = {
            "evidence": "STRUCTURAL_SCREENING",
            "max_span_m": max(pkg["bbox_w_m"], pkg["bbox_h_m"], pkg["bbox_d_m"]),
            "surface_area_m2": pkg["surface_area_m2"],
            "centre_of_mass_note": "driver low and central recommended",
            "brace_spacing_note": "keep brace spacing within a 2x thickness span rule",
        }
        return "passed"

    # ------------------------------------------------------------------ 12
    def stage_manufacturing(self):
        """Build the three manufacturing outputs; a failed one is a warning.

        Each output is wrapped on its own: a part that cannot be printed (a
        throat ring wider than the 256 mm bed, say) is a warning about that
        build, not a failure of the run.  The acoustic and safety stages have
        already run and their numbers stand, so the stage still passes; the
        message is logged and kept on the state (``manufacturing_warnings``),
        where the report and the app can say what was skipped.
        """
        from ..manufacturing import meshbuild as _mb
        c = self.chosen_fold
        wall = float(self.limits.get("wall_mm", 18.0))
        warnings: list = []
        built = []

        def skip(output: str, exc: Exception) -> None:
            message = f"{output}: {exc}"
            warnings.append(message)
            self.log.log(Stage.MANUFACTURING_TRANSFORMATION.value,
                         "manufacturing_output_skipped", severity="warning",
                         detail=message)

        try:
            add = AdditiveTransformer().transform(
                c, {"wall_mm": wall, "build_volume_mm": (350, 350, 350)})
            shell = _mb.shell_mesh(c, wall_mm=wall, k=4)
            stl = self.deliverables / "printed.stl"
            exporters.write_stl(shell, stl, "printed")
            add.artifacts["stl"] = self._rel(stl)
            built.append(add)
        except Exception as exc:                       # noqa: BLE001 - one output only
            skip("3D-print (additive) build", exc)
        try:
            built.append(PlywoodTransformer().transform(
                c, {"master": self.master,
                    "facet_len_mm": float(self.limits.get("facet_len_mm", 250.0))}))
        except Exception as exc:                       # noqa: BLE001
            skip("plywood build", exc)
        try:
            port = PortableTransformer().transform(
                c, {"master": self.master,
                    "split_mm": self.params.portable.split_mm,
                    "variant": self.params.portable.variant,
                    "panel_material": self.params.manufacturing.panel_material,
                    "panel_thickness_mm": self.params.manufacturing.panel_thickness_mm})
            portable_report.write_run_folder(self.deliverables, self.params, self.master)
            self.state.extra["portable"] = portable_report.portable_block(
                self.params, self.master)
            built.append(port)
        except Exception as exc:                       # noqa: BLE001
            self.state.extra.pop("portable", None)
            skip("portable / skeleton build", exc)
        self._deferred = {kind: str(exporters.deferred_stub(kind, self.deliverables, reason))
                          for kind, reason in exporters.DEFERRED.items()}
        self.variants = built
        if warnings:
            self.state.extra["manufacturing_warnings"] = list(warnings)
        self.state.manufacturing_variants = [v.to_dict() for v in self.variants]
        return "passed"

    # ------------------------------------------------------------------ 13
    def stage_sensitivity(self):
        # read the run's own snapshot, not the file it was started from (S7)
        snapshot = bool((self.state.run or {}).get("inputs"))
        self.sensitivity = run_sensitivity(run_input_path(self.run_dir, self.state),
                                           snapshot=snapshot)
        self.state.sensitivity_runs = self.sensitivity
        return "passed"

    # ------------------------------------------------------------------ 14
    def stage_critique(self):
        self.excursion = gate_mod.excursion_analysis(self.params,
                                                     list(self.runs.values()))
        self.gates = gate_mod.hard_gates(
            self.params, self.feasibility, list(self.runs.values()), self.variants,
            self.limits, excursion=self.excursion,
            manufacturing_warnings=self.state.extra.get("manufacturing_warnings"))
        # the gates were never stored: a report could not be re-read without them
        self.state.validation["gates"] = [g.to_dict() for g in self.gates]
        self.state.validation["excursion"] = self.excursion
        self.findings = critic.review(
            self.state, gates=self.gates, runs=list(self.runs.values()),
            fold_candidates=self.fold_candidates, variants=self.variants,
            scores=self.scores)
        self.state.critic_findings = [f.to_dict() for f in self.findings]
        if critic.rejected(self.findings):
            self.log.log(Stage.INDEPENDENT_CRITIQUE.value, "recommendation_rejected",
                         severity="warning",
                         detail="; ".join(f.check for f in self.findings
                                          if f.severity == "reject" and not f.passed))
        return "passed"

    # ------------------------------------------------------------------ 15
    def stage_final(self):
        from ..architecture import registry as _registry

        self.best_folded = self.chosen_fold
        self.best_overall = self.scores[0] if self.scores else None
        # The pipeline's own call, stored once, so the report, the CLI and the
        # view all read the same judgement (HORN-69, HORN-70).
        decisive = _registry.decisive_winner(self.scores or [])
        feasible = [s for s in (self.scores or []) if s.get("feasible")]
        if not feasible:
            note = "none: no feasible candidate passed the hard gates"
        elif decisive is None:
            note = (f"no acoustic winner: {self.best_overall.get('architecture_id')} "
                    "is listed first by preference only")
        else:
            note = None
        self.state.final_recommendations = {
            "best_folded_horn": {
                "family": self.best_folded.family, "fold_id": self.best_folded.fold_id,
                "valid": self.best_folded.valid,
                "area_law_rms": self.best_folded.area_report.rms,
                # D3: which risk band won, and whether it was a tie (HORN-95).
                "worst_risk": (self.state.validation.get("fold_selection") or {}
                               ).get("worst_risk"),
                "fold_tie": bool((self.state.validation.get("fold_selection") or {}
                                  ).get("tie")),
            },
            "best_overall": self.best_overall,
            "hard_gates_passed": all(g.passed for g in self.gates),
            "decisive_winner": decisive,
            "best_overall_note": note,
        }
        return "passed"

    # ------------------------------------------------------------------ 16
    def stage_report(self):
        # The viewer shell embeds the app view model. Both are written in
        # _finalize(), after the state is saved, so the embedded snapshot and
        # state.json can never disagree; here we only record the expected paths.
        vdir = self.deliverables / "viewer"
        self.viz_files = {"glb": vdir / "scene.glb", "viewer": vdir / "viewer.html",
                          "vendor": vdir / "vendor", "ui": vdir / "ui",
                          "app_view": vdir / "app_view.json"}
        ctx = {
            "schema_version": SCHEMA_VERSION, "run_id": self.run_id,
            "params": self.params, "master": self.master, "feasibility": self.feasibility,
            "constraints": self._constraint_list, "limit_impacts": self.limit_impacts,
            "scores": self.scores, "fold_candidates": self.fold_candidates,
            "best_folded": self.best_folded, "runs": self.runs,
            "best_overall": self.best_overall, "validation": self.state.validation,
            "decisive_winner": self.state.final_recommendations.get("decisive_winner"),
            "input_rel": ((self.state.run or {}).get("inputs") or {}).get(
                "definition", "inputs/definition.yaml"),
            "variants": self.variants, "sensitivity": self.sensitivity,
            "manufacturing_warnings": list(self.state.extra.get("manufacturing_warnings")
                                           or []),
            "gates": self.gates, "critic": self.findings, "viz_files": self.viz_files,
            "excursion": self.excursion,
        }

        text = markdown.render(ctx)
        self.store.put_text(text, kind="report", name="report.md", area="deliverables",
                            stage=Stage.REPORT_AND_EXPORT.value)
        return "passed"

    # ------------------------------------------------------------------
    def _finalize(self) -> dict:
        # The pipeline ran to its end; a stage may still have failed (a typed
        # StageFailure is data) or been blocked, and the stage record says which.
        self.state.set_run_status("completed")
        save_state(self.state, self.run_dir / "state.json")
        self.log.flush()
        # Now that state.json and logs.jsonl are on disk, emit the read-only view
        # model and embed it in the viewer shell (the Viewer tab plus the
        # Workflow/Results tabs).  Deferred import: app.view reads workflow.stages,
        # which would otherwise be a circular import.
        try:
            from ..app import view as app_view_mod
            view = app_view_mod.build_view(self.state, run_dir=self.run_dir,
                                           host="static")
            # The scene is the design's geometry (ADR-0019): the straight candidate
            # until the owner saves a fold, the saved path once they have.
            design_id = ((self.state.validation or {}).get("design") or {}).get("fold_id")
            shown = next((c for c in self.fold_candidates if c.fold_id == design_id),
                         None) or self.chosen_fold
            skeleton = (self.state.extra.get("portable") or {}).get("skeleton")
            self.viz_files = viz_export.write_viewer(
                shown, self.deliverables / "viewer",
                title=f"{self.params.project} - {shown.family}",
                field=self.state.validation.get("field"),
                skeleton=skeleton,
                app_view=view)
            app_view_mod.emit_view(view, self.deliverables / "viewer" / "app_view.json")
            self.state.visualization_artifacts = [
                {"name": "viewer.html", "path": "deliverables/viewer/viewer.html",
                 "kind": "html"},
                {"name": "scene.glb", "path": "deliverables/viewer/scene.glb",
                 "kind": "gltf"},
                {"name": "app_view.json", "path": "deliverables/viewer/app_view.json",
                 "kind": "view-model"},
            ]
            save_state(self.state, self.run_dir / "state.json")
        except Exception as exc:                      # noqa: BLE001 - never lose a run
            self.log.log(Stage.REPORT_AND_EXPORT.value, "app_view_failed",
                         severity="warning", detail=str(exc))
            self.log.flush()
        return {
            "run_id": self.run_id,
            "run_dir": str(self.run_dir),
            "deliverables": str(self.deliverables),
            "stages": dict(self.state.stages),
            "best_folded": (self.best_folded.family
                            if getattr(self, "best_folded", None) else None),
            "best_overall": (self.best_overall.get("architecture_id")
                             if getattr(self, "best_overall", None) else None),
            "best_overall_note": (self.state.final_recommendations or {}).get(
                "best_overall_note"),
            "n_fold_candidates": len(self.fold_candidates),
            "report": str(self.deliverables / "report.md"),
            "viewer": str(self.viz_files.get("viewer")) if self.viz_files else None,
        }
def _failed_check(report: dict) -> str:
    """The name of the check that refused a saved path, in the owner's words."""
    text = " ".join(report.get("reasons") or [])
    if "crosses itself" in text:
        return "the wall check"
    if "min_bend_radius_m" in text:
        return "the min_bend_radius_m limit"
    if "max_outside_depth_mm" in text:
        return "the depth budget"
    if "area_law" in text:
        return "the area law"
    return "the run's checks"


def _saved_path_record(saved, problem: str, selection: dict, limits: dict) -> dict:
    """What happened to the path the owner saved (plan Design call 1, task 0.4).

    ``used`` is true only when the run built that path; otherwise ``check`` names
    what refused it and ``reason`` carries the model's sentence.  A definition with
    no saved path records ``present: false`` and the Viewer shows no note.
    ``saved_utc`` is the moment the app saved the path, and is absent when the path
    came from a hand-written definition (ADR-0019).
    """
    stamp = (saved.metadata or {}).get("saved_utc") if saved is not None else None
    if saved is None:
        return {"present": False, "used": False, "check": None,
                "reason": problem or "", "saved_utc": None}
    if selection.get("chosen") is saved:
        return {"present": True, "used": True, "check": None, "reason": "",
                "saved_utc": stamp}
    from ..fold import report_from_candidate

    report = report_from_candidate(saved, limits)
    return {"present": True, "used": False, "check": _failed_check(report),
            "reason": (report.get("reasons")
                       or ["it did not pass the run's checks"])[0],
            "saved_utc": stamp}


def _design_record(chosen, folds, saved: dict) -> dict:
    """The design the app shows (ADR-0019): the saved path, else straight.

    D3 still ranks the folds and its winner stays in the fold selection record;
    a fold is the design only when the owner saved it and the run built it.
    """
    if (saved or {}).get("used") and chosen is not None:
        return {"kind": "fold", "fold_id": chosen.fold_id,
                "family": chosen.family, "saved_utc": (saved or {}).get("saved_utc")}
    straight = next((c for c in folds or [] if c.family == "straight"), None)
    return {"kind": "straight",
            "fold_id": straight.fold_id if straight is not None else None,
            "family": "straight", "saved_utc": None}





def _ground_note(comparison: dict) -> str:
    """The Diary note for the 3.8 comparison: both cases, the difference, no verdict."""
    band = comparison["band_hz"]
    offset = comparison.get("offset") or {}
    return (f"Ground by image: the mic reads {comparison['mean_spl_diff_db']:+.1f} dB mean "
            f"against free-standing over {band[0]:.0f} to {band[1]:.0f} Hz "
            f"(worst {comparison['worst_spl_diff_db']:.1f} dB), and the throat impedance "
            f"changes by {comparison['mean_z_diff_db']:+.1f} dB mean. "
            f"{comparison['badge']}. The {offset.get('question', '-8.6 dB offset')} is "
            f"not decided: {offset.get('reason', '3-D BEM not validated (HORN-142)')}.")


def run_pipeline(param_path, out_root="runs", limits=None, progress=None) -> dict:
    """Convenience entry point: run the whole pipeline and return a summary.

    The definition is validated first, before the run directory exists: a typo
    must not leave a half-written run behind (audit P12).
    """
    config.load(param_path)
    return Pipeline(param_path, out_root=out_root, limits=limits,
                    progress=progress).run()


