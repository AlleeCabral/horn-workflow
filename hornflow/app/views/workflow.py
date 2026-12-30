"""The Workflow tab: the questions, the nine stages, the 3-D check, the decision.

Everything the tab renders is computed here from ``state.json`` and the stage
log; the page reads these records and derives no completion of its own.  The 3-D
check is the headless solve's own record (HORN-217): there is no manual step and
no external program in this tab.
"""

from __future__ import annotations

from ...workflow.stages import OPTIONAL_STAGES, STAGE_ORDER, prerequisites
from .common import (GATE_STATUS_LABELS, INTERNAL_WORDS, PROVENANCE_LABELS,
                     STALE_AFTER_S, _lookup, plain_stage, three_d_check)


# ---------------------------------------------------------------------------
#  the five required first-run questions (docs/app-local-multitab.md §8)
# ---------------------------------------------------------------------------
FIRST_RUN_QUESTIONS = (
    {
        "id": "Q-PRJ-01",
        "prompt": "What is this for, and where will it stand?",
        "wave": "A", "required": True,
        "why": "The boundary condition is the solid angle the mouth radiates into: "
               "free = in the open (4 pi); floor = on the floor (2 pi, half space); "
               "wall = on the floor against one wall (pi, quarter space); corner = "
               "on the floor in two walls' corner (pi/2, eighth space). It changes "
               "mouth loading and the whole path-length budget.",
        "fields": (
            {"name": "deployment", "type": "text", "unit": "", "enum": None, "path": None},
            {"name": "boundary", "type": "enum", "unit": "",
             "enum": ["free", "floor", "wall", "corner"], "path": None},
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
            # The six numbers off the data sheet.  Optional as a set, and the only
            # way to design for a speaker that has no file in params/drivers/:
            # all six, or the freeze names the ones still missing.
            {"name": "ts_fs_hz", "type": "number", "unit": "Hz", "enum": None,
             "path": None},
            {"name": "ts_qes", "type": "number", "unit": "", "enum": None, "path": None},
            {"name": "ts_qms", "type": "number", "unit": "", "enum": None, "path": None},
            {"name": "ts_vas_l", "type": "number", "unit": "L", "enum": None,
             "path": None},
            {"name": "ts_sd_cm2", "type": "number", "unit": "cm^2", "enum": None,
             "path": None},
            {"name": "ts_re_ohm", "type": "number", "unit": "ohm", "enum": None,
             "path": None},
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
#  field presentation + completion metadata
# --------------------------------------------------------------------------- #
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
    "ts_fs_hz": "Free-air resonance (Fs)",
    "ts_qes": "Electrical Q (Qes)",
    "ts_qms": "Mechanical Q (Qms)",
    "ts_vas_l": "Equivalent volume (Vas)",
    "ts_sd_cm2": "Piston area (Sd)",
    "ts_re_ohm": "Voice-coil DC resistance (Re)",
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
# Fields that never block completion because a required sibling already bounds
# them (W/H/D bound the volume) or because they are genuinely optional.
OPTIONAL_FIELDS = frozenset({"transport_orientation", "max_external_volume_m3",
                             "dance_floor_m", "ts_fs_hz", "ts_qes", "ts_qms",
                             "ts_vas_l", "ts_sd_cm2", "ts_re_ohm"})

FIELD_HELP = {
    "deployment": "One line, e.g. 'club subwoofer in a corner'.",
    "boundary": "The planes around the mouth: free is in the open (4 pi); floor "
                "is standing on the floor (2 pi, half space); wall is on the floor "
                "against one wall (pi, quarter space); corner is on the floor in "
                "two walls' corner (pi/2, eighth space).",
    "data_source": "Measured beats datasheet beats estimated. It sets the "
                   "confidence of every downstream number.",
    "ts_fs_hz": "The six T/S numbers are the driver model. Fill all six for a "
                "speaker that has no file in the driver library; leave all six "
                "blank for one that has.",
    "ts_qes": "From the data sheet, free air, with mechanical Q and Vas.",
    "ts_qms": "Free-air mechanical Q, with electrical Q and Vas.",
    "ts_vas_l": "Equivalent compliance volume, in litres.",
    "ts_sd_cm2": "Effective piston area, in square centimetres.",
    "ts_re_ohm": "Voice-coil DC resistance, in ohm. Not the nominal impedance.",
    "xmax_convention": "Data sheets usually quote one-way peak. Choose "
                       "peak-to-peak only if the sheet says so.",
    "thermal_power_w": "The voice-coil power rating, not the amplifier power.",
    "max_external_volume_m3": "Optional. Derived from width x height x depth "
                              "when left blank.",
    "max_depth_mm": "The outside depth of the finished horn. The freeze sizes the "
                    "horn to it: the cut-off is the lowest that reaches the mouth "
                    "rule (k*rm = 0.81) inside this depth, and the length follows; "
                    "a fold that sticks out further is refused.",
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
    {"id": "verification_bem", "name": "3-D check",
     "purpose": "The 3-D solve, its oracle badge and its field map.",
     "groups": (),
     "gates": ("FOLD_AWARE_SIMULATION", "THREE_DIMENSIONAL_VERIFICATION"),
     "panels": ("three_d",),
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

# What the open answers are once there is no stage left to hold them: a run that
# passed every stage is not blocked by its brief, and the answers belong to the
# revision that follows it.
ANSWERS_FOR_NEXT_REVISION = "Answers for the next brief revision"


def every_stage_passed(gates: list) -> bool:
    """True when no stage is left to run: every gate passed or was skipped."""
    return bool(gates) and all(g["status"] in GATE_OK_STATES for g in gates)


def _workflow_stages(questions: list, gates: list, *, run_exists: bool,
                     decided: bool = False, three_d_ran: bool = True) -> list:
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
        complete = answered_ok and gates_ok and not locked
        if spec["id"] == "final_decision" and not decided:
            # the last stage is done when the decision is recorded, not when its
            # gates passed: without a decision there is nothing to hand over (S8)
            complete = False

        if locked:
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
            "note": ("The 3-D solve has not run: the check is the only 3-D "
                     "evidence, and it runs without a window.")
                    if (spec["id"] == "verification_bem" and not three_d_ran)
                    else None,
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
                    if not r["complete"] and not r["locked"]), None)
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
    if can_freeze:
        freeze_reason = ("Every required answer is present; freezing writes the "
                         "definition file and records the revision and its input hash.")
    elif completion.get("blocking") is False:
        # The run passed every stage: its open answers are the next brief
        # revision's, so the freeze reason names that instead of a blocker.
        freeze_reason = ("Every stage has passed; the next brief revision is "
                         f"missing {blockers} required "
                         + ("answer." if blockers == 1 else "answers."))
    else:
        freeze_reason = (f"{blockers} required answer"
                         f"{'' if blockers == 1 else 's'} still missing.")
    return {
        "save_draft": {
            "label": "Save draft", "enabled": bool(editable and changed),
            "reason": save_reason,
        },
        "freeze_brief": {
            "label": "Freeze brief", "enabled": bool(editable and can_freeze),
            "reason": freeze_reason,
        },
    }
def _brief_actions(completion: dict) -> dict:
    return brief_actions_for(completion, editable=False)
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


def _completion(questions: list, *, run_exists: bool,
                stages_done: bool = False) -> dict:
    """Completion and blocker counts - the single source the UI renders.

    Rules (docs/app-local-multitab.md §7): a group is COMPLETE only when every
    *required* field is accepted; a wave is COMPLETE only when every required
    group in it is complete; empty optional fields never block; UNKNOWN never
    counts as answered.

    ``stages_done`` says the run passed every stage.  Its unanswered fields are
    still counted (the freeze rule needs the honest number), but they no longer
    block anything, so the Workflow tab titles them for the next brief revision
    instead of counting them (owner, 2026-12-12).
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
        # Does the unanswered set still hold this run back?  Not once every stage
        # has passed: then these are the next brief revision's answers.
        "blocking": not stages_done,
        "open_answers_title": (ANSWERS_FOR_NEXT_REVISION if stages_done else None),
        "next_required_field": (blockers[0] if blockers else None),
        "complete": bool(req_fields) and not blockers,
    }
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


def _three_d_block(check: dict) -> dict:
    """The headless 3-D check as the Workflow tab prints it.

    The record is the solver's own (validation.three_d): its state, its oracle
    badge and the cases it solved.  There is no button that runs it from here and
    no external program in the loop (HORN-217).
    """
    record = check.get("record") or {}
    return {
        "ran": check["ran"],
        "state": check["state"],
        "state_label": check["label"],
        "badge": check["badge"],
        "solver": check["solver"],
        "solver_version": check["solver_version"],
        "reason": check["reason"],
        "cases": sorted((record.get("cases") or {}).keys()),
        "drive_v": record.get("drive_v"),
        "distance_m": record.get("distance_m"),
        "field": bool(record.get("comparison")),
    }


def _outcome(state: dict, check: dict, findings: list) -> dict:
    """The outcome strip: the check's own state, and the critic's findings."""
    from ...workflow import decisions

    final = state.get("final_recommendations") or {}
    decided = decisions.is_decided(state)
    return {
        "decided": decided,
        # the model owns the verdict wording; the page renders these two
        "label": ("Decision recorded" if decided else check["label"]),
        "tone": ("ok" if decided or check["state"] == "BEM_VALIDATED"
                 else "warn"),
        "badge": check["badge"],
        "hard_gates": bool(final.get("hard_gates_passed")),
        "critic": [{"check": f.get("check"), "passed": f.get("passed"),
                    "severity": f.get("severity"), "detail": f.get("detail")}
                   for f in (findings or [])],
    }

def _decided(state: dict) -> bool:
    from ...workflow import decisions

    return decisions.is_decided(state)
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
def _current_state(state: dict, check: dict, gates: list, questions: list,
                   completion: dict | None = None,
                   stages: list | None = None) -> dict:
    run = state.get("run") or {}
    validation = state.get("validation") or {}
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
        # The headless 3-D record, in the words the tab prints (HORN-217).
        "three_d_state": check["state"],
        "three_d_label": check["label"],
        "three_d_badge": check["badge"],
        "solver": check["solver"],
        "solver_version": check["solver_version"],
        "assumptions": assumptions,
        "warnings": 0,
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
        "stages_complete": sum(1 for r in (stages or []) if r.get("complete")),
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


def _mode(state: dict, gates: list, now: str | None = None) -> str:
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
    # A recorded decision closes the run (a run may carry one from before the
    # manual path was removed; nothing in this app writes a new one).
    if _decided(state):
        return "decided"
    if any(g["stage"] == "REPORT_AND_EXPORT" and g["status"] == "passed"
           for g in gates):
        return "review"
    return "running"


def _next_action(mode: str, gates: list, questions: list, check: dict,
                 outcome: dict) -> dict:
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

    # The 3-D check is the headless solve: the next step is running it, never
    # importing a file from another program (HORN-217).
    if not check.get("ran"):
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
    return act("act.report", "Open the report",
               "The run is complete; the report holds the decision detail.",
               "Builder", "open_url", "deliverables/report.md")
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
