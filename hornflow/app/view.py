"""M1 - the app view model: `app_view.json`.

HornFlow stays authoritative.  This module is the **single translation point**
from the authoritative run artifacts (`state.json`, `logs.jsonl`, the BEM
manifest, the export folder, `deliverables/`) to the read-only model the UI
renders, and the facade over one builder module per tab in
``hornflow/app/views/``.  The UI never reads `state.json` and never computes
anything.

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
from pathlib import Path

from ..domain.evidence import now_utc
from ..io.artifacts import atomic_write
from ..physics.oracles import ONE_D_NOTE
from ..workflow.stages import STAGE_ORDER
from .bend import acoustics_view, bend_view, design_view
from .evidence import event_view, field_view, ground_view
from .views.bench import bench_view
from .views.build import _tables
from .views.common import (MONTHS, VIEW_SCHEMA, _artifacts, _as_dict,
                           _list_runs, _read_logs, check3d_view, fold_words,
                           run_label_parts, three_d_check)
from .views.diary import _diary_block, _diary_top
from .views.sound import _mouth_3d, sound_view
from .views.viewer import annotations_for, viewer_view
from .views.workflow import (FIRST_RUN_QUESTIONS, WORKFLOW_STAGES,
                             _brief_actions, _completion, _current_state,
                             _decided, _gates, _mode, _next_action, _outcome,
                             _questions, _rerun, _three_d_block,
                             _workflow_stages, brief_actions_for, every_stage_passed,
                             internal_names)

__all__ = ["VIEW_SCHEMA", "FIRST_RUN_QUESTIONS", "WORKFLOW_STAGES",
           "build_view", "first_run_view", "annotations_for", "to_json",
           "emit_view", "brief_actions_for"]


def _read_only(run_rec: dict, first_run: bool) -> dict | None:
    """Why a run cannot be changed on this page, or None when it can.

    A run records the design it was made from under ``run.inputs``.  A run made
    before that existed has no design to change, and saying so once is better than
    offering a start that answers "freeze a brief first" (HORN-237).
    """
    if first_run:
        return None
    if (run_rec.get("inputs") or {}).get("definition"):
        return None
    return {"why": ("This design did not save the design file it was made from, so "
                    "the page is read only. Open another design, or freeze a brief "
                    "and start a new run.")}


def build_view(state, *, run_dir=None, brief=None, now=None, export_dir=None,
               runs_available=None, host: str = "static", logs=None,
               include_diary: bool = True) -> dict:
    """Build the read-only app view model from authoritative run artifacts."""
    from ..workflow import decisions as _decisions

    s = _as_dict(state)
    run_rec = s.get("run") or {}
    validation = s.get("validation") or {}
    # The headless 3-D record is the only 3-D evidence (HORN-217); an old run's
    # manual block is history in its state and is not read here.
    check = three_d_check(validation)
    # The warning belongs to the decision in force.  Reading a validation flag
    # that nothing clears would leave it true after the decision was superseded or
    # replaced by a validated acceptance (#22).
    current_decision = _decisions.last_decision(s)
    accepted_unvalidated = bool(current_decision
                                and current_decision.get("kind") == "accept_unvalidated")
    first_run = not run_rec.get("run_id")

    log_map = logs if logs is not None else _read_logs(run_dir)
    gates = _gates(s.get("stages") or {}, log_map)
    brief_in = brief if brief is not None else (s.get("requirements") or {})
    questions = _questions(s, first_run, brief_in)
    # A run with no stage left to run is not held back by its brief: what its
    # questions still lack becomes the next brief revision's answers.
    stages_done = every_stage_passed(gates)
    completion = _completion(questions, run_exists=not first_run, stages_done=stages_done)
    stages = _workflow_stages(questions, gates, run_exists=not first_run,
                              decided=_decided(s), three_d_ran=check["ran"])
    brief_actions = _brief_actions(completion)
    three_d = _three_d_block(check)
    outcome = _outcome(s, check, s.get("critic_findings") or [])
    mode = _mode(s, gates, now)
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

    # The bench: the slider table and the run's own values (views/bench.py).
    bench = bench_view(state, run_dir, first_run)
    # The Diary tab's static form: the run on screen, from the same reader the
    # host uses (the card is built without recursing back into this block).
    diary = (_diary_block(run_dir, run_rec) if include_diary
             else {"timeline": [], "current": None})
    action = _next_action(mode, gates, questions, check, outcome)
    diary["top"] = _diary_top(s, questions, action)
    tables = _tables(s)

    return {
        "view_schema": VIEW_SCHEMA,
        "generated_utc": now or now_utc(),
        "host": host,
        "mode": mode,
        # Why the page cannot change this run, when it cannot (HORN-237).  A run
        # made before the design snapshot existed has nothing to start the next
        # run from, so the honest answer is one sentence and no buttons.
        "read_only": _read_only(run_rec, first_run),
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
        "current_state": _current_state(s, check, gates, questions, completion,
                                        stages),
        "next_action": action,
        "gates": gates,
        "questions": questions,
        "completion": completion,
        "workflow_stages": stages,
        "brief_actions": brief_actions,
        # the headless 3-D check, and only that (HORN-217)
        "three_d": three_d,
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
                            event_view(s), mouth_3d=_mouth_3d(tables),
                            check=check3d_view(validation)),
        "diary": diary,
        "tables": tables,
        # The joint page, or an empty block for a run with no skeleton (HORN-223).
        "joint_detail": tables.get("joint_detail") or {},
        # The files this run wrote for the cards that offer them: the cut sheets, the
        # printed throat and now the test corner (HORN-235).  One place, so no card
        # names a file beside the run that wrote it.
        "downloads": ((tables.get("portable") or {}).get("build") or {}).get("downloads") or {},
        "artifacts": _artifacts(run_dir),
        "annotations": annotations_for(s),
        # The design the whole app shows, in the model's words (ADR-0019); the
        # header prints it and every tab reads this one record.
        "design": design,
        "viewer": viewer_view(s, project.get("name", ""), design_words),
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

