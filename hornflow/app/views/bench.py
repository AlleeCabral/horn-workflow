"""The Bench tab: the sliders, the run's own values, and the gate's recommendation."""

from __future__ import annotations


def bench_view(state, run_dir, first_run: bool) -> dict:
    """The slider table and the run's own values (Task 4).

    A value the run does not carry is not blank on screen: the gate's own
    recommendation fills the high-pass sliders and says it is a recommendation
    (T16 follow-up).  A slider the owner moves drops the mark in the page, and a
    run whose definition cannot be read has no values at all rather than two.
    """
    from ..preview import (HIGH_PASS_KEYS as _HIGH_PASS_KEYS, SLIDERS as _SLIDERS,
                           current_values as _current_values,
                           recommended_values as _recommended_values)

    bench_values = {} if first_run else _current_values(run_dir, state)
    gate = ({} if (first_run or not bench_values)
            else (_recommended_values(state) or {}))
    recommended = [key for key in _HIGH_PASS_KEYS
                   if bench_values.get(key) is None and key in gate]
    bench_values.update({key: gate[key] for key in recommended})
    return {"sliders": _SLIDERS,
            "values": bench_values,
            "recommended": recommended,
            # POST /api/variant exists from Task 7 (HORN-56) on, so the page can
            # offer saving a variant as a new run (HORN-55, HORN-56).
            "can_save_variant": True}
