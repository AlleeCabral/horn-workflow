"""M1 - the app view model: `app_view.json`.

HornFlow stays authoritative.  This module is the **single translation point**
from the authoritative run artifacts (`state.json`, `logs.jsonl`, the BEM
manifest, the export folder, `deliverables/`) to the read-only model the UI
renders.  The UI never reads `state.json` and never computes anything.

Determinism: `to_json()` sorts keys and every timestamp is injectable (`now=`),
so the same state always produces byte-identical output - which is what the
golden tests assert.

Explicit assumption (M1-M3): the per-value `status`/`provenance` audit is not yet
stored in `state.json` (the orchestrator's `Constraint` list is report-only), so
a value that *resolves* from the run state is labelled
`status=FIXED, provenance=USER_INPUT, confidence=1.0` and a value that does not
is `status=UNKNOWN`.  The brief editor (M4) will carry the real provenance.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..domain.evidence import now_utc
from ..io.artifacts import atomic_write, sha256_file
from ..io.run_paths import project_rel
from ..physics.oracles import ONE_D_NOTE
from ..workflow.stages import (OPTIONAL_STAGES, STAGE_ORDER, Stage,
                               prerequisites)
from .bend import acoustics_view, bend_view, design_view
from .evidence import event_view, field_view, ground_view

VIEW_SCHEMA = "1.3"

# The words the model must never print: enum values, stage ids and question ids are
# addresses, and the screen reads the model's plain words instead (T1).  The model
# publishes the list (``internal_names``) so a tab's guard reads it from the view
# rather than carrying its own copy, which could drift from the state's ids.
INTERNAL_WORDS = (
    "GUI_REQUIRED", "MANUAL_SOLVE_PENDING", "MANUAL_SOLVE_COMPLETED",
    "VIPS_IMPORTED", "INPUTS_GENERATED", "BEM_VALIDATED",
    "BEM_ACCEPTED_WITH_TOLERANCE", "BEM_REJECTED", "pending_external",
    "needs_input", "in_progress", "closed_rejected", "first_run",
    "state_error", "not_applicable", "n/a dB", "headless",
)

# The eight manual-solve states, in order (the authoritative definition lives in
# hornflow.physics.solvers.manual; repeated here only as a display order).
BEM_STATES = (
    "GUI_REQUIRED", "MANUAL_SOLVE_PENDING", "VIPS_IMPORTED",
    "BEM_COMPARISON_COMPLETED", "BEM_VALIDATED", "BEM_REJECTED",
    "BEM_ACCEPTED_WITH_TOLERANCE",
)
BEM_OPEN = ("GUI_REQUIRED", "MANUAL_SOLVE_PENDING")


def _bem_state(bem) -> str:
    """The stored manual-solve state, migrated from the two retired names."""
    from ..physics.solvers.manual import migrate

    return migrate((bem or {}).get("state") or "GUI_REQUIRED")


def _chain(bem) -> list:
    """The display order of the states: the stored one, migrated, retired names dropped.

    A run written before 2026-12-02 may carry a chain with the two retired states in
    it; the page shows the machine it is running under, not the one it was written by.
    """
    from ..physics.solvers.manual import migrate

    stored = [migrate(name) for name in ((bem or {}).get("chain") or BEM_STATES)]
    seen: list = []
    for name in stored:
        if name in BEM_STATES and name not in seen:
            seen.append(name)
    return seen

# The chip class the page gives each BEM state (HORN-67).  The class is a model
# decision: special-casing one state in the page would render every other state
# unstyled, so a state with no entry is a bug, not a blank chip.
CHIP_CLASS = {
    "GUI_REQUIRED": "warn",
    "MANUAL_SOLVE_PENDING": "warn",
    "VIPS_IMPORTED": "warn",
    "BEM_COMPARISON_COMPLETED": "warn",
    "BEM_VALIDATED": "ok",
    "BEM_ACCEPTED_WITH_TOLERANCE": "warn",
    "BEM_REJECTED": "bad",
}

# What unlocks the Workflow tab's W7 band, in the model's words (HORN-67).
W7_LOCKED_TEXT = ("Unlocks at BEM_COMPARISON_COMPLETED, i.e. after a validated "
                  "import.")

# A run that still says "running" but has written no stage for this long is
# reported as stalled, not as live progress (HORN-64).
STALE_AFTER_S = 900
BEM_DECIDED = ("BEM_VALIDATED", "BEM_REJECTED", "BEM_ACCEPTED_WITH_TOLERANCE")

# ---------------------------------------------------------------------------
#  the five required first-run questions (docs/app-local-multitab.md §8)
# ---------------------------------------------------------------------------
FIRST_RUN_QUESTIONS = (
    {
        "id": "Q-PRJ-01",
        "prompt": "What is this for, and where will it stand?",
        "wave": "A", "required": True,
        "why": "The boundary condition changes mouth loading and the whole "
               "path-length budget; it is the most common reason a design works "
               "but not in situ.",
        "fields": (
            {"name": "deployment", "type": "text", "unit": "", "enum": None, "path": None},
            {"name": "boundary", "type": "enum", "unit": "",
             "enum": ["free", "wall", "corner"], "path": None},
            {"name": "operating_orientation", "type": "enum", "unit": "",
             "enum": ["upright", "on_side", "inverted"], "path": None},
            {"name": "transport_orientation", "type": "enum", "unit": "",
             "enum": ["upright", "on_side", "any"], "path": None},
        ),
    },
    {
        "id": "Q-DRV-01/02",
        "prompt": "Which driver, and where do its numbers come from?",
        "wave": "A", "required": True,
        "why": "Provenance sets the confidence on every downstream number, and "
               "the T/S set is the model.",
        "fields": (
            {"name": "manufacturer", "type": "text", "unit": "", "enum": None, "path": None},
            {"name": "model", "type": "text", "unit": "", "enum": None,
             "path": "driver.name"},
            {"name": "data_source", "type": "enum", "unit": "",
             "enum": ["measured", "datasheet", "estimated"], "path": None},
            {"name": "ts_set", "type": "text", "unit": "", "enum": None, "path": None},
        ),
    },
    {
        "id": "Q-DRV-04/05+Q-ELE-02",
        "prompt": "Driver limits: Xmax (and its convention), thermal rating, "
                  "amp's minimum safe impedance",
        "wave": "A", "required": True,
        "why": "The only safety-critical questions: without them excursion and "
               "thermal margins are untrustworthy and the impedance gate cannot "
               "be enforced.",
        "fields": (
            {"name": "Xmax", "type": "number", "unit": "mm", "enum": None,
             "path": "driver.Xmax_mm"},
            {"name": "xmax_convention", "type": "enum", "unit": "",
             "enum": ["one-way", "peak-to-peak"], "path": "driver.Xmax_convention"},
            {"name": "thermal_power_w", "type": "number", "unit": "W",
             "enum": None, "path": None},
            {"name": "min_safe_impedance_ohm", "type": "number", "unit": "ohm",
             "enum": None, "path": None},
        ),
    },
    {
        "id": "Q-TGT-01/02",
        "prompt": "Band and SPL target",
        "wave": "A", "required": True,
        "why": "Sets the required path length and mouth area, so it decides whether "
               "box is physically plausible at all.",
        "fields": (
            {"name": "f_min_hz", "type": "number", "unit": "Hz", "enum": None,
             "path": "constraints.acoustic.f_low_hz"},
            {"name": "f_max_hz", "type": "number", "unit": "Hz", "enum": None,
             "path": "constraints.acoustic.f_high_hz"},
            {"name": "spl_continuous_db", "type": "number", "unit": "dB",
             "enum": None, "path": None},
            {"name": "measurement_distance_m", "type": "number", "unit": "m",
             "enum": None, "path": None},
            {"name": "dance_floor_m", "type": "pair", "unit": "m",
             "enum": None, "path": None},
        ),
    },
    {
        "id": "Q-PHY-01/02+Q-MFG-01",
        "prompt": "Envelope and manufacturing method",
        "wave": "A", "required": True,
        "why": "The hard size gate, the hard mass gate, and the branch that "
               "selects the manufacturing transformer.",
        "fields": (
            {"name": "max_width_mm", "type": "number", "unit": "mm", "enum": None,
             "path": None},
            {"name": "max_height_mm", "type": "number", "unit": "mm", "enum": None,
             "path": None},
            {"name": "max_depth_mm", "type": "number", "unit": "mm", "enum": None,
             "path": "constraints.physical.depth_mm"},
            {"name": "max_external_volume_m3", "type": "number", "unit": "m^3",
             "enum": None, "path": None},
            {"name": "max_mass_kg", "type": "number", "unit": "kg", "enum": None,
             "path": None},
            {"name": "method", "type": "enum", "unit": "",
             "enum": ["print", "plywood", "either"],
             "path": "constraints.manufacturing.method"},
        ),
    },
)



# --------------------------------------------------------------------------- #
#  the accept-as-unvalidated reason list (fixed list, plus Other)
# --------------------------------------------------------------------------- #
ACCEPT_REASONS = (
    "Boundary-condition mismatch is understood but unresolved",
    "AKABAK Free/export limitation",
    "Partial evidence accepted for prototype only",
    "Comparison tolerance intentionally waived",
    "Candidate retained for geometry/manufacturing review only",
    "Other",
)

# ---------------------------------------------------------------------------
#  field presentation + completion metadata
# ---------------------------------------------------------------------------
# The model - not the UI - owns the human labels, the required flags and the
# completion arithmetic, so the browser can never derive "wave A complete" on its
# own (the defect this replaced: W4 said "wave A complete" while five required
# values were blank).  ``key`` keeps the internal name for a developer tooltip.
FIELD_LABELS = {
    "deployment": "What is it for?",
    "boundary": "Where will it stand?",
    "operating_orientation": "Operating orientation",
    "transport_orientation": "Transport orientation",
    "manufacturer": "Driver manufacturer",
    "model": "Driver model",
    "data_source": "Where the numbers come from",
    "ts_set": "Thiele/Small parameter set",
    "Xmax": "Excursion limit (Xmax)",
    "xmax_convention": "Xmax convention",
    "thermal_power_w": "Thermal power rating",
    "min_safe_impedance_ohm": "Amplifier minimum safe impedance",
    "f_min_hz": "Lowest required frequency",
    "f_max_hz": "Highest required frequency",
    "spl_continuous_db": "Continuous SPL target",
    "measurement_distance_m": "Measuring distance",
    "dance_floor_m": "Dance floor size",
    "max_width_mm": "Maximum width",
    "max_height_mm": "Maximum height",
    "max_depth_mm": "Maximum depth",
    "max_external_volume_m3": "Maximum external volume",
    "max_mass_kg": "Maximum mass",
    "method": "Manufacturing method",
}

# The sensitivity levers' plain names.  The stored `limit` is a model key, and
# it reached the Diary table as "passband_bottom (Hz)" (T1, HORN-182).
SENSITIVITY_LABELS = {
    "passband_bottom": "Lowest frequency",
    "depth_budget": "Path length",
    "mouth_area": "Mouth area",
    "rear_chamber": "Rear chamber",
    "drive_voltage": "Drive voltage",
}

# Fields that never block completion because a required sibling already bounds
# them (W/H/D bound the volume) or because they are genuinely optional.
OPTIONAL_FIELDS = frozenset({"transport_orientation", "max_external_volume_m3",
                             "dance_floor_m"})

FIELD_HELP = {
    "deployment": "One line, e.g. 'club subwoofer in a corner'.",
    "data_source": "Measured beats datasheet beats estimated. It sets the "
                   "confidence of every downstream number.",
    "xmax_convention": "Data sheets usually quote one-way peak. Choose "
                       "peak-to-peak only if the sheet says so.",
    "thermal_power_w": "The voice-coil power rating, not the amplifier power.",
    "max_external_volume_m3": "Optional. Derived from width x height x depth "
                              "when left blank.",
    "max_depth_mm": "The outside depth of the finished horn: box depth when "
                    "folded, total extended length when straight. It is not the "
                    "horn's path length.",
    "dance_floor_m": "Optional, width then depth in metres, e.g. 10, 8. The "
                     "floor the sound-at-the-event map draws; two positive "
                     "numbers, default 10 x 8 m.",
}
# ---------------------------------------------------------------------------
#  the nine progressive stages (docs/app-local-multitab.md §4)
# ---------------------------------------------------------------------------
# Each stage owns the question groups it collects and the pipeline gates it
# reports, and declares what must be complete before it unlocks.  The UI renders
# this list; it never invents a stage, an order, or a lock.
# A stage with no owned gates is complete on its answers alone (true for the five
# question stages on a first run, where every gate is still pending).
WORKFLOW_STAGES = (
    {"id": "project_deployment", "name": "Project and deployment",
     "purpose": "What the system is for and the boundary it will load into.",
     "groups": ("Q-PRJ-01",), "gates": (), "requires": ()},
    {"id": "driver_provenance", "name": "Driver and provenance",
     "purpose": "Which driver, and how trustworthy its numbers are.",
     "groups": ("Q-DRV-01/02",), "gates": (), "requires": ()},
    {"id": "safety_limits", "name": "Safety and electrical limits",
     "purpose": "The excursion, thermal and impedance limits that bound output.",
     "groups": ("Q-DRV-04/05+Q-ELE-02",), "gates": ("INPUT_AUDIT",),
     "requires": ("driver_provenance",)},
    {"id": "acoustic_target", "name": "Acoustic target",
     "purpose": "Band, level and distance: what the system must actually deliver.",
     "groups": ("Q-TGT-01/02",),
     "gates": ("LIMIT_IMPACT_ANALYSIS", "PHYSICAL_FEASIBILITY"), "requires": ()},
    {"id": "envelope_manufacturing", "name": "Envelope and manufacturing",
     "purpose": "The size and mass gates, and how it will be built.",
     "groups": ("Q-PHY-01/02+Q-MFG-01",), "gates": (), "requires": ()},
    {"id": "architecture_selection", "name": "Architecture selection",
     "purpose": "Which acoustic family wins, on scored evidence.",
     "groups": (), "gates": ("ARCHITECTURE_SCREENING",),
     "requires": ("acoustic_target", "envelope_manufacturing")},
    {"id": "acoustic_design", "name": "Acoustic and folded design",
     "purpose": "The unfolded reference, the fold, and its area-law check.",
     "groups": (),
     "gates": ("IDEAL_ACOUSTIC_OPTIMIZATION", "FOLD_TOPOLOGY_GENERATION",
               "FOLD_GEOMETRY_VALIDATION", "ONE_DIMENSIONAL_SIMULATION"),
     "requires": ("architecture_selection",)},
    {"id": "verification_bem", "name": "Verification and AKABAK",
     "purpose": "The manual 3-D solve, its import and the validation outcome.",
     "groups": (),
     "gates": ("FOLD_AWARE_SIMULATION", "THREE_DIMENSIONAL_VERIFICATION"),
     "panels": ("manual_bem", "import", "outcome"),
     "requires": ("acoustic_design",)},
    {"id": "final_decision", "name": "Final decision",
     "purpose": "Structure, manufacture, sensitivity, and the recorded decision.",
     "groups": (),
     "gates": ("STRUCTURAL_SCREENING", "MANUFACTURING_TRANSFORMATION",
               "CONSTRAINT_SENSITIVITY", "INDEPENDENT_CRITIQUE",
               "FINAL_COMPARISON", "REPORT_AND_EXPORT"),
     "panels": ("rerun",),
     "requires": ("verification_bem",)},
)

# A gate in one of these states is not holding its stage back; "skipped" is how
# the pipeline records an optional stage it deliberately did not run.
GATE_OK_STATES = ("passed", "skipped")


def _workflow_stages(questions: list, gates: list, *, run_exists: bool,
                     bem_open: bool = False, decided: bool = False,
                     bem_rejected: bool = False) -> list:
    """Derive the nine stage rows: status, answer counts, lock reason, default open.

    A stage is complete when none of its required answers is outstanding and every
    gate it owns is done.  On a first run the gates are all still pending by
    definition, so only the answers can hold a stage back - otherwise the brief
    could never be frozen.
    """
    qmap = {q["id"]: q for q in questions}
    gmap = {g["stage"]: g for g in gates}
    status_by_id: dict = {}
    rows = []
    for spec in WORKFLOW_STAGES:
        groups = [qmap[g] for g in spec["groups"] if g in qmap]
        owned = [gmap[g] for g in spec["gates"] if g in gmap]

        req_total = sum(g["required_total"] for g in groups)
        req_done = sum(g["required_answered"] for g in groups)
        blockers = [{"group": g["id"], "field": f}
                    for g in groups for f in (g["blocked_by"] or [])]
        failed = [g["stage"] for g in owned if g["status"] in ("failed", "blocked")]
        not_done = ([] if not run_exists else
                    [g["stage"] for g in owned if g["status"] not in GATE_OK_STATES])

        # The manual BEM loop is not a pipeline gate: while it is open (the human
        # still has to solve and export), the verification stage is unfinished even
        # though every gate it owns has "passed" or been deliberately "skipped".
        manual_open = bool(bem_open) and "THREE_DIMENSIONAL_VERIFICATION" in spec["gates"]

        missing = [s for s in spec["requires"] if status_by_id.get(s) != "complete"]
        # Evidence beats the lock: a stage whose own gates have already run is not
        # "locked" - the work visibly happened.  Without this, the four
        # engineering stages would read "locked" forever on a real run whose brief
        # questions were never entered, even though their gates had all passed.
        gates_done = bool(owned) and run_exists and all(
            g["status"] in GATE_OK_STATES for g in owned)
        locked = bool(missing) and not gates_done

        # Answer-driven stages complete on their answers; gates are then
        # informational, so a pending pipeline stage cannot hold the brief back.
        # A stage with no questions of its own is pure pipeline work, and cannot
        # be complete before a run exists - otherwise it would claim "complete"
        # simply because nothing was measurable yet.
        has_questions = bool(groups)
        if has_questions:
            gates_ok = not (failed or not_done)
        else:
            gates_ok = bool(owned) and all(
                g["status"] in GATE_OK_STATES for g in owned)
        answered_ok = not blockers
        complete = answered_ok and gates_ok and not locked and not manual_open
        if spec["id"] == "final_decision" and not decided:
            # the last stage is done when the decision is recorded, not when its
            # gates passed: without a decision there is nothing to hand over (S8)
            complete = False

        if spec["id"] == "verification_bem" and bem_rejected:
            # a rejected BEM result closes the stage; it is not "still running"
            status = "closed_rejected"
        elif locked:
            status = "locked"
        elif failed:
            status = "blocked"
        elif not answered_ok:
            status = "needs_input"
        elif not complete:
            status = "in_progress"
        else:
            status = "complete"
        status_by_id[spec["id"]] = status

        rows.append({
            "id": spec["id"], "order": len(rows), "name": spec["name"],
            "purpose": spec["purpose"], "status": status, "complete": complete,
            "manual_open": manual_open,
            "note": ("The external solve is still outstanding: solve in the AKABAK "
                     "GUI, export the .vips spectra, then import them."
                     if manual_open else None),
            "required_total": req_total, "required_answered": req_done,
            "blocker_count": len(blockers), "blockers": blockers,
            "group_ids": [g["id"] for g in groups],
            "locked": locked,
            "locked_by": (missing if locked else []),
            "locked_reason": (("Finish " + ", ".join(missing) + " first.")
                              if locked else None),
            "blocked_by_evidence": (missing if (missing and not locked) else []),
            "gates": [{"stage": g["stage"], "label": plain_stage(g["stage"]),
                       "status": g["status"],
                       "status_label": GATE_STATUS_LABELS.get(
                           g["status"], plain_stage(g["status"]).lower()),
                       "optional": g["optional"], "detail": g["detail"]}
                      for g in owned],
            "gate_failed": failed,
            "gate_failed_labels": [plain_stage(name) for name in failed],
            "panels": list(spec.get("panels") or ()),
        })

    # the first stage that still needs work and is not locked - opened by default
    current = next((r["id"] for r in rows
                    if not r["complete"] and not r["locked"]
                    and r["status"] != "closed_rejected"), None)
    for r in rows:
        r["open_by_default"] = (r["id"] == current)
    return rows


def brief_actions_for(completion: dict, *, editable: bool = False,
                      changed: bool = False) -> dict:
    """Save draft / Freeze brief, each with the reason it is enabled or not.

    ``editable`` is true only in the local host (M4); the static snapshot has no
    way to write anything, so both actions explain themselves instead.
    """
    can_freeze = bool(completion.get("complete"))
    blockers = completion.get("blocker_count") or 0
    if not editable:
        save_reason = ("No editable values in a static snapshot. Start the local "
                       "host with: python3 -m hornflow.app --run-dir <run dir>")
    elif changed:
        save_reason = ("Unsaved changes in the draft; saving records them and the "
                       "frozen revision stays as it is.")
    else:
        save_reason = "Nothing to save yet: no draft value has changed."
    return {
        "save_draft": {
            "label": "Save draft", "enabled": bool(editable and changed),
            "reason": save_reason,
        },
        "freeze_brief": {
            "label": "Freeze brief", "enabled": bool(editable and can_freeze),
            "reason": ("Every required answer is present; freezing writes the "
                       "definition file and records the revision and its input hash."
                       if can_freeze else
                       f"{blockers} required answer"
                       f"{'' if blockers == 1 else 's'} still missing."),
        },
    }


def _brief_actions(completion: dict) -> dict:
    return brief_actions_for(completion, editable=False)






EXPORT_EXTS = (".vips", ".txt", ".csv", ".dat", ".tsv", ".asc")

# deliverables we fingerprint for the artifact list (relative to the run dir)
ARTIFACT_PATHS = (
    "state.json", "logs.jsonl", "deliverables/report.md",
    "deliverables/printed.stl", "deliverables/viewer/viewer.html",
    "deliverables/viewer/scene.glb", "deliverables/bem/bem.msh",
    "deliverables/bem/driver_le.txt", "deliverables/bem/bem_manifest.json",
    "deliverables/bem/akabak_recipe.md", "deliverables/bem/bem_manual_report.md",
    "deliverables/bem/compare.md", "deliverables/bem/compare.png",
    "deliverables/bem/curves_stage2.csv",
    "stages/LIMIT_IMPACT_ANALYSIS/limit_impact.md",
)


def _as_dict(state) -> dict:
    """Accept a DesignState or an already-serialised dict."""
    if state is None:
        return {}
    if hasattr(state, "to_dict"):
        return state.to_dict()
    return dict(state)


def _lookup(ctx, dotted):
    """Resolve a dotted path against nested dicts; ``None`` when absent."""
    if not dotted:
        return None
    cur = ctx
    for key in str(dotted).split("."):
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def _read_logs(run_dir) -> dict:
    """``{stage: {duration_s, cache, severity, artifacts}}`` from logs.jsonl."""
    if not run_dir:
        return {}
    path = Path(run_dir) / "logs.jsonl"
    if not path.is_file():
        return {}
    out: dict = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        stage = rec.get("stage")
        if not stage:
            continue
        rec_clean = {k: rec.get(k) for k in
                     ("duration_s", "cache", "severity", "artifacts", "event")}
        # keep the last event that carries a duration (stage_done), else the first
        prev = out.get(stage)
        if prev is None or rec_clean.get("duration_s") is not None:
            out[stage] = rec_clean
    return out


def _scan_exports(export_dir) -> dict:
    """Presence-only view of the `.vips` export folder (never parses content)."""
    if not export_dir:
        return {"count": 0, "newest_utc": None, "names": []}
    d = Path(export_dir)
    if not d.is_dir():
        return {"count": 0, "newest_utc": None, "names": []}
    files = sorted(p for p in d.rglob("*")
                   if p.is_file() and p.suffix.lower() in EXPORT_EXTS)
    newest = None
    if files:
        import datetime as _dt
        newest = _dt.datetime.fromtimestamp(
            max(p.stat().st_mtime for p in files), tz=_dt.timezone.utc
        ).isoformat(timespec="seconds")
    return {"count": len(files), "newest_utc": newest,
            "names": [p.name for p in files]}


def _artifacts(run_dir) -> list:
    if not run_dir:
        return []
    run_dir = Path(run_dir)
    out = []
    for rel in ARTIFACT_PATHS:
        p = run_dir / rel
        if not p.is_file():
            continue
        out.append({"name": Path(rel).name, "path": rel,
                    "bytes": p.stat().st_size, "sha256": sha256_file(p)})
    return out


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep",
          "Oct", "Nov", "Dec")


def run_date(run_id) -> str:
    """The day a run id names, as "4 Dec", in the reader's own zone.

    The id carries a UTC stamp.  Printing its date alone showed the previous day
    for a run made after midnight east of UTC (T16), so the stamp is converted.
    """
    match = re.match(r"run_(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})",
                     str(run_id or ""))
    if not match:
        return run_date_only(run_id)
    import datetime as _dt
    year, month, day, hour, minute, second = (int(group) for group in match.groups())
    try:
        moment = _dt.datetime(year, month, day, hour, minute, second,
                              tzinfo=_dt.timezone.utc).astimezone()
    except ValueError:
        return ""
    return f"{moment.day} {MONTHS[moment.month - 1]}"


def run_date_only(run_id) -> str:
    """The date in an id that carries no time: nothing to convert."""
    match = re.match(r"run_(\d{4})(\d{2})(\d{2})", str(run_id or ""))
    if not match:
        return ""
    month = int(match.group(2))
    if not 1 <= month <= 12:
        return ""
    return f"{int(match.group(3))} {MONTHS[month - 1]}"


def run_label_parts(run_id, state) -> dict:
    """What the run picker shows: the day, the brief and the mouth, never the id.

    The id is an address, not a sentence: a reader picks "3 Dec, jbl_1200b, mouth
    1.60 m2" and the page sends the id behind it (T1b, HORN-190).
    """
    s = _as_dict(state)
    brief = (s.get("project") or {}).get("name") or ""
    ref = (s.get("reference_profiles") or [{}])[0] or {}
    mouth = ref.get("mouth_area_m2")
    date = run_date(run_id)
    mouth_text = ("mouth %.2f m2" % float(mouth)) if mouth else "mouth not set"
    words = [word for word in (date, brief) if word]
    words.append(mouth_text)
    return {"date": date or None, "brief": brief or None,
            "mouth_m2": float(mouth) if mouth else None,
            "label": ", ".join(words)}


def _list_runs(run_dir):
    """Sibling run ids, newest last (deterministic, filesystem-derived)."""
    if not run_dir:
        return []
    parent = Path(run_dir).parent
    if not parent.is_dir():
        return []
    return sorted(p.name for p in parent.iterdir()
                  if p.is_dir() and (p / "state.json").is_file())



# ---------------------------------------------------------------------------
#  section builders
# ---------------------------------------------------------------------------
def _field_record(f: dict, value, source) -> dict:
    """One field: presentation + the acceptance rule, computed here and nowhere else."""
    required = f["name"] not in OPTIONAL_FIELDS
    if value is None or value == "":
        status, provenance, confidence = "UNKNOWN", None, None
    else:
        status, provenance, confidence = "FIXED", "USER_INPUT", 1.0
    # The acceptance rule (docs/app-local-multitab.md §7): a value counts only
    # when it is present, not UNKNOWN, and carries provenance *and* confidence.
    # Fixed values therefore count only when they are valid and provable, and
    # UNKNOWN never counts - which is exactly what the old W4 got wrong.
    accepted = bool(value not in (None, "") and status != "UNKNOWN"
                    and provenance is not None and confidence is not None)
    return {
        "key": f["name"],
        "label": FIELD_LABELS.get(f["name"], f["name"]),
        "help": FIELD_HELP.get(f["name"]),
        "type": f["type"], "unit": f["unit"], "enum": f["enum"],
        "path": f["path"], "value": value,
        "required": required,
        "status": status, "provenance": provenance, "confidence": confidence,
        "provenance_label": PROVENANCE_LABELS.get(str(provenance or "").upper(),
                                                  (provenance or "").replace("_", " ")),
        "accepted": accepted,
        "source": source if accepted else None,
    }


def _questions(state: dict, first_run: bool, brief: dict | None = None) -> list:
    """The five questions: each field resolved from the brief, then the run state.

    Every completion number below is emitted by this function.  The UI renders
    them; it must never recompute them.
    """
    out = []
    for group in FIRST_RUN_QUESTIONS:
        fields = []
        for f in group["fields"]:
            value, source = None, None
            # Resolution order: the brief by declared path, then the brief by the
            # field's own key (some required fields - the SPL target, the
            # envelope - have no run-state path), then the run state by path.
            # Without the second step those fields could never be answered and a
            # group could never complete.
            if brief:
                if f["path"]:
                    value = _lookup(brief, f["path"])
                if value is None:
                    value = _lookup(brief, f["name"])
                if value is not None:
                    source = "brief"
            if value is None and not first_run and f["path"]:
                value = _lookup(state, f["path"])
                if value is not None:
                    source = "run_state"
            fields.append(_field_record(f, value, source))
        req = [f for f in fields if f["required"]]
        done = [f for f in req if f["accepted"]]
        out.append({
            "id": group["id"], "prompt": group["prompt"], "wave": group["wave"],
            "required": group["required"], "why": group["why"],
            "fields": fields,
            "fields_total": len(fields),
            "fields_answered": sum(1 for f in fields if f["accepted"]),
            "required_total": len(req), "required_answered": len(done),
            "complete": bool(req) and len(done) == len(req),
            "blocked_by": [f["key"] for f in req if not f["accepted"]],
            "blocking": bool(group["required"]) and len(done) != len(req),
            "first_unanswered": next((f["key"] for f in req if not f["accepted"]), None),
        })
    return out


def _completion(questions: list, *, run_exists: bool) -> dict:
    """Completion and blocker counts - the single source the UI renders.

    Rules (docs/app-local-multitab.md §7): a group is COMPLETE only when every
    *required* field is accepted; a wave is COMPLETE only when every required
    group in it is complete; empty optional fields never block; UNKNOWN never
    counts as answered.
    """
    waves: dict = {}
    for wave in sorted({q["wave"] for q in questions}):
        groups = [q for q in questions if q["wave"] == wave]
        req = [g for g in groups if g["required"]]
        waves[wave] = {
            "groups": [g["id"] for g in groups],
            "required_groups": len(req),
            "complete_groups": sum(1 for g in req if g["complete"]),
            "complete": bool(req) and all(g["complete"] for g in req),
            "blocked_by": [g["id"] for g in req if not g["complete"]],
        }
    req_fields = [f for q in questions for f in q["fields"] if f["required"]]
    blockers = [{"group": q["id"], "field": f["key"], "label": f["label"]}
                for q in questions for f in q["fields"]
                if f["required"] and not f["accepted"]]
    return {
        "run_exists": run_exists,
        "waves": waves,
        "wave_a_complete": bool((waves.get("A") or {}).get("complete")),
        "groups_total": len(questions),
        "groups_complete": sum(1 for q in questions if q["complete"]),
        "required_fields_total": len(req_fields),
        "required_fields_answered": sum(1 for f in req_fields if f["accepted"]),
        "blockers": blockers,
        "blocker_count": len(blockers),
        "next_required_field": (blockers[0] if blockers else None),
        "complete": bool(req_fields) and not blockers,
    }


BEM_STATE_LABELS = {
    "INPUTS_GENERATED": "inputs ready",
    "GUI_REQUIRED": "waiting for the manual solve",
    "MANUAL_SOLVE_PENDING": "solve done, import pending",
    "VIPS_IMPORTED": "imported, not compared yet",
    "BEM_COMPARISON_COMPLETED": "compared with the 1-D model",
    "BEM_VALIDATED": "validated",
    "BEM_REJECTED": "rejected",
    "BEM_ACCEPTED_WITH_TOLERANCE": "accepted above the tolerance",
}
GATE_STATUS_LABELS = {"passed": "done", "failed": "failed", "blocked": "blocked",
                      "running": "running", "skipped": "skipped",
                      "pending": "not started"}
PROVENANCE_LABELS = {"USER_INPUT": "from you", "USER": "from you",
                     "DERIVED": "derived", "DEFAULT": "a default",
                     "ASSUMPTION": "an assumption"}


def bem_label(state) -> str:
    """A BEM state as words: the enum is an address, not a sentence (T7)."""
    return BEM_STATE_LABELS.get(str(state or ""), "not run yet")


FOLD_WORDS = {"u_fold": "U-fold", "j_fold": "J-fold", "straight": "straight path"}


def fold_words(name) -> str:
    """A fold family as a reader's words: the enum's underscore never shows."""
    text = str(name or "")
    if text in FOLD_WORDS:
        return FOLD_WORDS[text]
    return text.replace("_", " ").strip().capitalize()


def plain_stage(name) -> str:
    """A pipeline stage id as words."""
    return str(name or "").replace("_", " ").strip().capitalize()


def _gates(stages: dict, logs: dict) -> list:
    out = []
    for stage in STAGE_ORDER:
        name = stage.value
        rec = dict(stages.get(name) or {})
        log = logs.get(name) or {}
        blocked_by = []
        if str(rec.get("status", "pending")) == "blocked":
            for pre in prerequisites(stage):
                if str((stages.get(pre.value) or {}).get("status", "pending")) != "passed":
                    blocked_by.append(pre.value)
        status = str(rec.get("status", "pending"))
        out.append({
            "stage": name,
            "label": plain_stage(name),
            "status": status,
            "status_label": GATE_STATUS_LABELS.get(status, plain_stage(status).lower()),
            "optional": stage in OPTIONAL_STAGES,
            "detail": str(rec.get("detail", "") or ""),
            "blocked_by": blocked_by,
            "duration_s": log.get("duration_s"),
            "cache": log.get("cache"),
            "artifacts": list(log.get("artifacts") or []),
            "failure": rec.get("failure"),
        })
    return out


def _manual_bem(bem: dict, stages: dict, exports: dict) -> dict:
    if not bem:
        return {"state": None, "state_label": bem_label(None), "reason": None,
                "checklist": [], "available": False, "export_dir": None,
                "manifest": None, "recipe": None,
                "exported_files": exports["count"],
                "newest_export_utc": exports["newest_utc"],
                "chain": list(BEM_STATES),
                "chain_labels": [bem_label(s) for s in BEM_STATES]}
    state = _bem_state(bem)
    chain = _chain(bem)
    return {
        "state": state,
        "state_label": bem_label(state),
        "chain_labels": [bem_label(s) for s in chain],
        "available": True,
        "reason": bem.get("reason"),
        "solver": bem.get("solver"),
        "solver_version": bem.get("solver_version"),
        "solver_label": "AKABAK Free 3.3.2 b144",
        "export_dir": bem.get("export_dir"),
        "manifest": bem.get("manifest"),
        "recipe": _recipe_path(bem),
        "chain": chain,
        "checklist": list(CHECKLIST_ITEMS),
        "exported_files": exports["count"],
        "newest_export_utc": exports["newest_utc"],
        "next_action": bem.get("next_action"),
    }


CHECKLIST_ITEMS = (
    {"key": "start", "text": "Start AKABAK (./AKABAK/akabak.sh)"},
    {"key": "project", "text": "Open/build the project and load the mesh"},
    {"key": "tree", "text": "Verify the BEM tree (Throat / Hornwall / Mouth)"},
    {"key": "lem", "text": "Verify the LEM network (s/t = coil, u = front, v = rear)"},
    {"key": "level", "text": "Set the drive level (Is rms ticked)"},
    {"key": "solve", "text": "Solve (BEM-Meshing -> Solving -> LE -> Ob)"},
    {"key": "export", "text": "Export the .vips spectra to the export folder"},
    {"key": "confirm", "text": "Confirm the export folder is non-empty"},
    {"key": "send", "text": "Send it back with the import command"},
)


def _recipe_path(bem: dict):
    manifest = bem.get("manifest")
    if not manifest:
        return None
    return str(Path(manifest).parent / "akabak_recipe.md")



def _import_panel(bem: dict, state: dict, export_dir, project_root=None) -> dict:
    stored = bem.get("export_dir")
    # The payload keeps the run-relative folder (state's own form, never absolute);
    # the command names the same folder as typed at the project root, because that is
    # where it is pasted (whole-phase review, item 2).  The project root is the folder
    # above the run root; only a page with no run folder falls back to this process's
    # folder (HORN-90).
    export = stored or (str(export_dir) if export_dir else None)
    command = None
    target = Path(export_dir) if export_dir is not None else (
        Path(stored) if stored else None)
    if target is not None:
        start = Path(project_root) if project_root is not None else Path(".")
        command = f"python3 -m hornflow.cli --bem-import {project_rel(target, start)}"
    bem_state = _bem_state(bem)
    return {
        "available": False,            # static host: no mutation (M4 adds /api/import)
        "ready": bem_state in ("MANUAL_SOLVE_PENDING",),
        "state": bem_state,
        "enabled_when_state": "MANUAL_SOLVE_PENDING",
        "enabled_when_label": "after the manual solve",
        "export_dir": export,
        "last_source": bem.get("source"),
        "last_utc": bem.get("imported_utc"),
        "command": command,
    }


def _outcome(bem: dict, state: dict, findings: list) -> dict:
    from ..workflow import decisions

    final = state.get("final_recommendations") or {}
    bem_state = _bem_state(bem)
    if bem_state in BEM_OPEN or bem_state == "VIPS_IMPORTED":
        exit_name = None
    elif bem_state in ("BEM_VALIDATED", "BEM_ACCEPTED_WITH_TOLERANCE"):
        exit_name = "record_decision"
    else:
        exit_name = "re_export_or_relax_tolerance"
    metrics = bem.get("metrics")
    decided = decisions.is_decided(state)
    label, tone = decisions.outcome_label(bem_state, decided=decided,
                                         tolerance_db=bem.get("tolerance_db"))
    return {
        "bem": bem_state,
        "decided": decided,
        # the model owns the verdict wording; the page renders these two
        "label": label,
        "tone": tone,
        "chip_class": CHIP_CLASS.get(bem_state, "warn"),
        "w7_locked_text": W7_LOCKED_TEXT,
        "allowed_decisions": ([] if decided else
                              sorted(decisions.allowed_decisions(bem_state))),
        "hard_gates": bool(final.get("hard_gates_passed")),
        "validation_passed": bem.get("validation_passed"),
        "checks": list(bem.get("checks") or []),
        "metrics": metrics,
        "warnings": list(bem.get("warnings") or []),
        "source": bem.get("source"),
        "tolerance_db": bem.get("tolerance_db"),
        "evidence": "BEM_SIMULATION" if metrics else None,
        "critic": [{"check": f.get("check"), "passed": f.get("passed"),
                    "severity": f.get("severity"), "detail": f.get("detail")}
                   for f in (findings or [])],
        "exit": exit_name,
    }


def _decided(state: dict) -> bool:
    from ..workflow import decisions

    return decisions.is_decided(state)



def _winner_note(scored: list, winner: str | None) -> str:
    """The one sentence the Results tab prints about the winner (or the absence).

    A tie and "nothing feasible" are different findings, and the report already
    words them differently, so the page reads this instead of hard-coding the
    tie sentence for both (review of HORN-54).
    """
    from ..architecture import registry as _registry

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


def internal_names(view: dict) -> list:
    """The words the model must never print, read off a built view (T1).

    A guard that keeps an address off the screen has to know every address: the
    fixed enum words, each stage's id, each gate's stage, each question's id and
    the fold family the run chose.  The list is computed from the view, not stored
    in it: a page carries the model's data, and the words this names are exactly
    the ones that must not reach it.
    """
    view = view or {}
    names = list(INTERNAL_WORDS)
    names += [row.get("id") for row in view.get("workflow_stages") or []
              if row.get("id")]
    names += [row.get("stage") for row in view.get("gates") or []
              if row.get("stage")]
    names += [row.get("id") for row in view.get("questions") or []
              if row.get("id")]
    # The bend block's family is the design's family, and the header prints the
    # design's own words (ADR-0019): "straight" and a saved "path" are on screen on
    # purpose, while an enum such as "u_fold" is still a name to hide.
    family = str((view.get("bend") or {}).get("family") or "")
    if "_" in family:
        names.append(family)
    return sorted({str(name) for name in names if name})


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
    from ..architecture import registry as _registry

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
    return tables


def _portable_for_view(portable, state) -> dict:
    """The portable block with the fields a run made earlier can still fill (T4).

    A run written before the mouth card or the 05b regions existed carries the
    pieces, the mouth sizes and the mouth-ground record; the card fills those from
    the stored block and names only what a new run would add. The words live here,
    not in the page.
    """
    from ..manufacturing.portable import report as _report

    filled = dict(portable)
    rows = portable.get("mouth_options") or []
    if "mouth_decision" not in filled and rows:
        filled["mouth_decision"] = _report.mouth_decision_from_rows(rows)
    if "build" not in filled:
        filled["build"] = _report.build_from_rows(portable,
                                                  state.get("constraints") or {})
    return filled


def _current_state(state: dict, bem_state: str, gates: list, questions: list,
                   completion: dict | None = None,
                   stages: list | None = None) -> dict:
    run = state.get("run") or {}
    validation = state.get("validation") or {}
    bem = validation.get("bem_manual") or {}
    passed = sum(1 for g in gates if g["status"] == "passed")
    failed = [g["stage"] for g in gates if g["status"] in ("failed", "blocked")]
    assumptions = sum(1 for q in questions for f in q["fields"]
                      if f["provenance"] in ("DEFAULT", "ESTIMATED"))
    comp = completion or {}
    current = next((r for r in (stages or []) if r.get("open_by_default")), None)
    return {
        "brief_revision": (validation.get("brief") or {}).get("revision"),
        "input_hash": (validation.get("brief") or {}).get("input_hash"),
        "run_id": run.get("run_id"),
        "input_path": run.get("input_path"),
        # how the run ended: interrupted and failed runs are not "running"
        # (HORN-64); the browser shows what the model says here
        "run_status": str(run.get("status") or "completed"),
        "stages_total": len(gates),
        "stages_passed": passed,
        "stages_failed": failed,
        "bem_state": bem_state,
        "bem_label": bem_label(bem_state),
        "bem_status": validation.get("bem_status"),
        "solver": bem.get("solver"),
        "solver_version": bem.get("solver_version"),
        "solver_label": "AKABAK Free 3.3.2 b144" if bem else None,
        "assumptions": assumptions,
        "warnings": len(bem.get("warnings") or []),
        # completion is emitted by the model, never derived in the browser
        "questions_complete": comp.get("complete"),
        "required_fields_total": comp.get("required_fields_total"),
        "required_fields_answered": comp.get("required_fields_answered"),
        "blocker_count": comp.get("blocker_count"),
        "wave_a_complete": comp.get("wave_a_complete"),
        # the stage the UI opens by default, and the single next action's owner
        "current_stage": (None if current is None else
                          {"id": current["id"], "name": current["name"],
                           "status": current["status"],
                           "order": current["order"]}),
        "stages_complete": sum(1 for r in (stages or [])
                               if r.get("complete")
                               or r.get("status") == "closed_rejected"),
        "stages_total_workflow": len(stages or []),
    }


def _stalled(state: dict, now: str | None) -> bool:
    """A run that says ``running`` but has not written a stage for a while.

    A killed process cannot finalise its own state, so the last word is the
    newest stage write.  Past :data:`STALE_AFTER_S` the page says the run stalled
    instead of showing progress that will never arrive (HORN-64).
    """
    import datetime as _dt

    stamps = [rec.get("updated_utc") for rec in (state.get("stages") or {}).values()
              if isinstance(rec, dict) and rec.get("updated_utc")]
    if not stamps:
        return False
    try:
        last = _dt.datetime.fromisoformat(max(stamps))
        ref = (_dt.datetime.fromisoformat(now) if isinstance(now, str)
               else _dt.datetime.now(_dt.timezone.utc))
    except (TypeError, ValueError):
        return False
    if last.tzinfo is None:
        last = last.replace(tzinfo=_dt.timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=_dt.timezone.utc)
    return (ref - last).total_seconds() > STALE_AFTER_S


def _mode(state: dict, bem_state: str, gates: list, now: str | None = None) -> str:
    if not (state.get("run") or {}).get("run_id"):
        return "first_run"
    # How the run ended beats what the stages were doing: a run that was
    # interrupted or failed must never read as live progress (HORN-64).
    status = str((state.get("run") or {}).get("status") or "completed")
    if status in ("failed", "interrupted"):
        return status
    if status == "running" and _stalled(state, now):
        return "stalled"
    if any(g["status"] in ("failed", "blocked") for g in gates):
        return "blocked"
    # A recorded decision closes the run: accepting the result unvalidated is
    # exactly the case where the BEM state stays open (audit S8).
    if _decided(state):
        return "decided"
    if bem_state in BEM_OPEN:
        return "manual_bem"
    if any(g["stage"] == "REPORT_AND_EXPORT" and g["status"] == "passed"
           for g in gates):
        return "review"
    return "running"


def _next_action(mode: str, gates: list, questions: list, bem_state: str,
                 outcome: dict, import_panel: dict) -> dict:
    """The ordered rule table (docs/app-local-multitab.md §10). First match wins."""
    def act(aid, label, why, owner, kind="none", value=None, blockers=()):
        return {"id": aid, "label": label, "why": why, "owner": owner,
                "blockers": list(blockers), "cta": {"kind": kind, "value": value}}

    if mode in ("failed", "interrupted"):
        return act("act.run.restart",
                   "Re-run from the frozen brief",
                   f"This run was {mode} and cannot continue; a re-run mints a new "
                   "run id and keeps this one addressable.",
                   "Acoustics", "run")
    if mode == "stalled":
        return act("act.run.stalled",
                   "This run stopped writing: start a new run",
                   f"No stage has been written for over {STALE_AFTER_S // 60} "
                   "minutes, so the run is not progressing and will not finish.",
                   "Acoustics", "run")
    if mode == "first_run":
        missing = [q["id"] for q in questions if q["blocking"]]
        if missing:
            return act("act.brief.answer", "Answer the required questions",
                       "Five answers make architecture selection possible.",
                       "Requester", "none", None, missing)
        return act("act.brief.freeze", "Freeze brief",
                   "Freezing writes the brief and its input hash; only then can a "
                   "run start.", "Requester")

    failed = [g for g in gates if g["status"] in ("failed", "blocked")]
    if failed:
        g = failed[0]
        from_stage = ((g.get("failure") or {}).get("recommended_upstream_revision")
                      or g["stage"])
        return act("act.rerun.from", f"Re-run from {from_stage}",
                   g.get("detail") or "A stage did not pass.",
                   "Acoustics", "copy_command", from_stage)

    if bem_state == "MANUAL_SOLVE_PENDING":
        return act("act.bem.import", "Import & validate (.vips)",
                   "The .vips export is the last manual step; the import validates "
                   "it and compares it with the 1-D reference.",
                   "Builder", "copy_command", import_panel.get("command"))
    if bem_state == "GUI_REQUIRED":
        # T7: the next step is the 3-D check the app can run, not a checklist to
        # copy into another program's GUI.
        return act("act.bem.run", "Run the 3-D check",
                   "The 3-D check answers what the 1-D model cannot, and the "
                   "pipeline runs it without a window.",
                   "Builder", "run")

    # A tie is a finding, not a reason to re-run: the pipeline is deterministic,
    # so "Re-run from <STAGE>" could not change it.  The report says "No acoustic
    # winner" and the owner's decision is the honest next step (decision D4).
    rejects = [c for c in (outcome.get("critic") or [])
               if c.get("severity") == "reject" and not c.get("passed")
               and c.get("check") != "preference_not_decisive"]
    if rejects:
        return act("act.critic", "Re-run from <STAGE>",
                   f"Critic: {rejects[0].get('check')}", "Acoustics")

    metrics = outcome.get("metrics") or {}
    if bem_state == "BEM_REJECTED":
        why = "Compared but outside tolerance."
        if metrics:
            why = (f"Compared, worst |difference| "
                   f"{metrics.get('worst_diff_db', 0):.2f} dB vs "
                   f"{outcome.get('tolerance_db')} dB tolerance.")
        return act("act.bem.retry", "Re-export and retry", why, "Builder")
    if bem_state in ("BEM_VALIDATED", "BEM_ACCEPTED_WITH_TOLERANCE") \
            and not outcome.get("decided"):
        return act("act.decide", "Mark decided",
                   "Validated against the 1-D reference.", "Owner")
    return act("act.report", "Open the report",
               "The run is complete; the report holds the decision detail.",
               "Builder", "open_url", "deliverables/report.md")



# ---------------------------------------------------------------------------
#  annotations for the viewer's Dimensions overlay (M2, decision D1/D3)
# ---------------------------------------------------------------------------
def annotations_for(state, *, units: str = "m") -> dict:
    """Dimension figures for the viewer overlay. Default unit is metres."""
    import math
    from .bend import chosen_fold

    s = _as_dict(state)
    ref = (s.get("reference_profiles") or [{}])[0] or {}
    chosen = chosen_fold(s)
    pack = chosen.get("packaging") or {}

    throat_a = ref.get("throat_area_m2")
    mouth_a = ref.get("mouth_area_m2")
    aspect = float(ref.get("aspect") or 1.6) or 1.6
    mouth_w = mouth_h = None
    if mouth_a:
        mouth_h = math.sqrt(mouth_a / aspect)          # h = sqrt(A/aspect)
        mouth_w = mouth_a / mouth_h                    # w = A/h  ->  w*h = A
    bbox = None
    if pack.get("bbox_w_m") is not None:
        bbox = [pack["bbox_w_m"], pack["bbox_h_m"], pack["bbox_d_m"]]

    bends = []
    for i, b in enumerate((chosen or {}).get("bends") or [], start=1):
        bends.append({
            "id": f"B{i}",
            "radius_m": b.get("radius_m"),
            "angle_deg": (b.get("angle_rad") or 0.0) * 180.0 / math.pi,
            "phase_skew_deg": b.get("phase_skew_deg"),
            "risk": b.get("risk"),
        })
    return {
        "units": units,
        "path_length_m": ref.get("length_m"),
        "throat_diameter_mm": (2.0 * math.sqrt(throat_a / math.pi) * 1e3)
                              if throat_a else None,
        "mouth_area_cm2": (mouth_a * 1e4) if mouth_a else None,
        "mouth_width_mm": (mouth_w * 1e3) if mouth_w else None,
        "mouth_height_mm": (mouth_h * 1e3) if mouth_h else None,
        "bbox_m": bbox,
        "aspect": aspect,
        "compression_ratio": ref.get("compression_ratio"),
        "bends": bends,
    }


def _rerun(gates: list) -> dict:
    failed = [g for g in gates if g["status"] in ("failed", "blocked")]
    from_stage = reason = None
    if failed:
        g = failed[0]
        from_stage = ((g.get("failure") or {}).get("recommended_upstream_revision")
                      or g["stage"])
        reason = g.get("detail") or "A stage did not pass."
    return {"available": True, "from_stage": from_stage, "reason": reason,
            "keeps": ["brief", "decision record"],
            "regenerates": ["run_id", "all artifacts"]}





#  public API
# ---------------------------------------------------------------------------
def _diary_top(state, questions, next_action) -> dict:
    """The Diary's top line: the design, the open question, the next step (T5).

    Every word is the model's: the design from the run's own annotations, the
    question from the first incomplete group, the step from next_action.
    """
    s = _as_dict(state)
    note = annotations_for(s)
    design = []
    name = (s.get("project") or {}).get("name")
    if name:
        design.append(name)
    if note.get("mouth_width_mm") and note.get("mouth_height_mm"):
        design.append("mouth %.0f x %.0f mm" % (note["mouth_width_mm"],
                                                note["mouth_height_mm"]))
    if note.get("path_length_m"):
        design.append("path %.0f mm" % (note["path_length_m"] * 1e3))
    open_question = None
    for group in questions or []:
        if group.get("required_answered", 0) < group.get("required_total", 0):
            open_question = group.get("prompt")
            break
    return {"current_design": ", ".join(design) or "this run",
            "open_question": open_question or "No required answer is open.",
            "next_step": (next_action or {}).get("label") or "nothing to do"}


def _diary_block(run_dir, run_rec) -> dict:
    """The Diary tab's read-only form: the run on screen, and nothing else.

    A file:// page has no host to ask for the other runs, so it shows the one run
    it was written for - its label, its evidence badges and its note - and says
    that comparing runs needs the host (Phase 1 Task 8).
    """
    from . import diary as _diary

    empty = {"timeline": [], "current": None, "top": None}
    if run_dir is None or not (run_rec or {}).get("run_id"):
        return empty
    root = Path(run_dir).parent
    want = run_rec["run_id"]
    # One row for one run, and the card only when this run is the newest
    # completed one (HORN-72: a view reads one run's state, not every run's).
    rows = [_diary.row(run_dir)]
    card = _diary.current_card(root, only_run_id=want)
    return {"timeline": rows,
            "current": card if (card or {}).get("run_id") == want else None}


def _mouth_3d(tables: dict) -> bool:
    """True when the Build mouth card carries the three 3-D mouth records.

    Sound's ground card asks the same question, so it reads the same flag rather
    than deciding on its own (T16).
    """
    return bool(((tables.get("portable") or {}).get("mouth_decision") or {})
                .get("has_three_d"))


def sound_view(acoustics, ground, field, event, mouth_3d: bool = False) -> dict:
    """The Sound tab's cards, in the mockup's order, with the empty sentences (T6).

    A region the run does not carry is not a blank: it says what it is and what
    produces it, in the model's words, so the page never invents a number.
    """
    def region(key, title, available, empty, what):
        return {"key": key, "title": title, "available": bool(available),
                "empty": empty, "produces": what}
    return {"regions": [
        region("acoustics", "The 1-D label", (acoustics or {}).get("label"),
               "Not run yet: the label comes from the 1-D model.",
               "Run the fold stage."),
        region("ground", "Ground against free-standing",
               (ground or {}).get("available") or mouth_3d,
               ("The three mouths have a 3-D ground record in Build, Mouth size; "
                "this run has no ground case of its own."
                if mouth_3d else
                "Not run yet: the 3-D ground comparison is written by the 3-D check."),
               "Run the 3-D check (about 2 minutes)."),
        region("field", "The field from above", (field or {}).get("available"),
               "Not run yet: the field map is written by the 3-D check.",
               "Run the 3-D check."),
        region("event", "At the event", (event or {}).get("available"),
               "Not run yet: the event figures read the 3-D field map.",
               "Run the 3-D check."),
    ]}


def build_view(state, *, run_dir=None, brief=None, now=None, export_dir=None,
               runs_available=None, host: str = "static", logs=None,
               include_diary: bool = True) -> dict:
    """Build the read-only app view model from authoritative run artifacts."""
    from ..workflow import decisions as _decisions

    s = _as_dict(state)
    run_rec = s.get("run") or {}
    validation = s.get("validation") or {}
    bem = validation.get("bem_manual") or {}
    # The warning belongs to the decision in force.  Reading a validation flag
    # that nothing clears would leave it true after the decision was superseded or
    # replaced by a validated acceptance (#22).
    current_decision = _decisions.last_decision(s)
    accepted_unvalidated = bool(current_decision
                                and current_decision.get("kind") == "accept_unvalidated")
    bem_state = _bem_state(bem)
    first_run = not run_rec.get("run_id")

    log_map = logs if logs is not None else _read_logs(run_dir)
    gates = _gates(s.get("stages") or {}, log_map)
    brief_in = brief if brief is not None else (s.get("requirements") or {})
    questions = _questions(s, first_run, brief_in)
    completion = _completion(questions, run_exists=not first_run)
    stages = _workflow_stages(questions, gates, run_exists=not first_run,
                              bem_open=bem_state in BEM_OPEN,
                              decided=_decided(s), bem_rejected=bem_state == "BEM_REJECTED")
    brief_actions = _brief_actions(completion)
    exp_dir = export_dir
    if exp_dir is None and run_dir is not None:
        exp_dir = Path(run_dir) / "deliverables" / "bem" / "export"
    exports = _scan_exports(exp_dir)
    manual = _manual_bem(bem, s.get("stages") or {}, exports)
    project_root = (Path(run_dir).parent.parent if run_dir is not None else None)
    import_panel = _import_panel(bem, s, exp_dir, project_root)
    outcome = _outcome(bem, s, s.get("critic_findings") or [])
    mode = _mode(s, bem_state, gates, now)
    project = s.get("project") or {}
    # The design the app shows (ADR-0019): straight until the owner saved a fold.
    # The header states it once, and the viewer's own title names the same design.
    design = design_view(s)
    design_words = ("straight path" if design.get("kind") != "fold"
                    else design.get("name") or "a fold")
    runs = runs_available if runs_available is not None else _list_runs(run_dir)

    # The curves and the headline come from the stored run and the stored gate
    # analysis; the view never re-solves anything (Phase 1 Task 2).
    from .curves import curves_from_run, headline as _headline
    sim_runs = s.get("simulation_runs") or []
    excursion = validation.get("excursion") or {}
    curves = (curves_from_run(sim_runs[0], None, analysis=excursion)
              if sim_runs else None)
    headline = (_headline(s, excursion) if sim_runs else [])

    # The bench: the slider table and the run's own values, so the page starts
    # from what was simulated instead of from hard-coded numbers (Task 4).
    from .preview import (HIGH_PASS_KEYS as _HIGH_PASS_KEYS, SLIDERS as _SLIDERS,
                          current_values as _current_values,
                          recommended_values as _recommended_values)
    bench_values = {} if first_run else _current_values(run_dir, state)
    # A value the run does not carry is not blank on screen: the gate's own
    # recommendation fills the high-pass sliders and says it is a recommendation
    # (T16 follow-up).  A slider the owner moves drops the mark in the page, and a
    # run whose definition cannot be read has no values at all rather than two.
    gate = ({} if (first_run or not bench_values)
            else (_recommended_values(state) or {}))
    recommended = [key for key in _HIGH_PASS_KEYS
                   if bench_values.get(key) is None and key in gate]
    bench_values.update({key: gate[key] for key in recommended})
    bench = {"sliders": _SLIDERS,
             "values": bench_values,
             "recommended": recommended,
             # POST /api/variant exists from Task 7 (HORN-56) on, so the page can
             # offer saving a variant as a new run (HORN-55, HORN-56).
             "can_save_variant": True}
    # The Diary tab's static form: the run on screen, from the same reader the
    # host uses (the card is built without recursing back into this block).
    diary = (_diary_block(run_dir, run_rec) if include_diary
             else {"timeline": [], "current": None})
    action = _next_action(mode, gates, questions, bem_state, outcome, import_panel)
    diary["top"] = _diary_top(s, questions, action)
    tables = _tables(s)

    return {
        "view_schema": VIEW_SCHEMA,
        "generated_utc": now or now_utc(),
        "host": host,
        "mode": mode,
        "project": {"name": project.get("name", ""),
                    "author": project.get("author", "")},
        "run": None if first_run else dict({
            "run_id": run_rec.get("run_id"),
            **run_label_parts(run_rec.get("run_id"), s),
            "input_path": run_rec.get("input_path"),
            "brief_revision": (validation.get("brief") or {}).get("revision"),
            "input_hash": (validation.get("brief") or {}).get("input_hash"),
            "runs_available": list(runs),
        }),
        # a persistent, non-dismissable warning: an unvalidated result was accepted
        "unvalidated_accepted": accepted_unvalidated,
        "current_state": _current_state(s, bem_state, gates, questions, completion,
                                        stages),
        "next_action": action,
        "gates": gates,
        "questions": questions,
        "completion": completion,
        "workflow_stages": stages,
        "brief_actions": brief_actions,
        # the fixed reason list the UI offers when a result is accepted unvalidated
        "accept_reasons": list(ACCEPT_REASONS),
        "manual_bem": manual,
        "import_panel": import_panel,
        "outcome": outcome,
        "rerun": _rerun(gates),
        "curves": curves,
        "headline": headline,
        # The 1-D model check's own sentence: it describes the 1-D model, so the page
        # prints it beside the 1-D curves and never as a verdict on the 3-D solve.
        "one_d_note": ONE_D_NOTE,
        "measurement": s.get("measurement"),
        "measurement_import": {"enabled": host != "static",
                               "action": "/api/measure"},
        "bench": bench,
        "bend": bend_view(s, host=host),
        "acoustics": acoustics_view(s),
        "ground": ground_view(s),
        "field": field_view(s),
        "event": event_view(s),
        "sound": sound_view(acoustics_view(s), ground_view(s), field_view(s),
                            event_view(s), mouth_3d=_mouth_3d(tables)),
        "diary": diary,
        "tables": tables,
        "artifacts": _artifacts(run_dir),
        "annotations": annotations_for(s),
        # The design the whole app shows, in the model's words (ADR-0019); the
        # header prints it and every tab reads this one record.
        "design": design,
        "viewer": {
            "title": f"{project.get('name', '')}, {design_words}",
            "html": "viewer/viewer.html",
            # The scene is per run: the page reloads it when the run changes, so
            # the geometry on screen always belongs to the numbers beside it
            # (HORN-65).
            "scene": "viewer/scene.glb",
            "features": {"dimensions": True, "units": "m", "mm_toggle": True,
                         "compare": False, "reference_glb": None},
        },
        "brief": brief if brief is not None else brief_in,
    }


def first_run_view(*, project=None, brief=None, now=None) -> dict:
    """The `run: null` fixture: five required questions, no gates."""
    view = build_view({}, now=now, brief=brief)
    view["mode"] = "first_run"
    view["run"] = None
    view["current_state"]["stages_total"] = len(STAGE_ORDER)
    if project:
        view["project"] = {"name": project, "author": ""}
    return view


def to_json(view: dict) -> str:
    """Deterministic serialisation (sorted keys) - the golden-test contract."""
    return json.dumps(view, indent=2, sort_keys=True) + "\n"


def emit_view(view: dict, path) -> Path:
    """Write `app_view.json` atomically."""
    path = Path(path)
    atomic_write(path, to_json(view).encode("utf-8"))
    return path

