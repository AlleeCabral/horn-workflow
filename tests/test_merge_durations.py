"""The durations merge keeps each shard's fresh numbers and nobody else's.

Run standalone:   python3 tests/test_merge_durations.py
Run under pytest: python3 -m pytest tests/test_merge_durations.py -q
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import merge_durations                                            # noqa: E402


def test_a_partial_changes_only_the_tests_it_ran():
    baseline = {"a": 1.0, "b": 2.0}
    one = {"a": 1.5, "b": 2.0}
    two = {"a": 1.0, "b": 3.0}
    merged, added, changed = merge_durations.merge(baseline, [one, two])
    assert merged == {"a": 1.5, "b": 3.0}
    assert (added, changed) == (0, 2)


def test_a_test_the_baseline_never_had_is_added():
    merged, added, _changed = merge_durations.merge({"a": 1.0}, [{"a": 1.0, "new": 0.4}])
    assert merged["new"] == 0.4
    assert added == 1


def test_a_stale_entry_stays_and_hurts_nothing():
    """pytest-split ignores a duration for a test it does not collect."""
    merged, _, _ = merge_durations.merge({"gone": 9.0, "a": 1.0}, [{"a": 2.0}])
    assert merged["gone"] == 9.0 and merged["a"] == 2.0


def test_the_tool_writes_the_files_shape(tmp_path, capsys):
    baseline = tmp_path / "durations"
    baseline.write_text(json.dumps({"b": 1.0, "a": 2.0}), encoding="utf-8")
    partial = tmp_path / "partial"
    partial.write_text(json.dumps({"a": 3.0}), encoding="utf-8")
    assert merge_durations.main([str(baseline), str(partial)]) == 0
    text = baseline.read_text(encoding="utf-8")
    assert text == '{\n "a": 3.0,\n "b": 1.0\n}\n'
    assert "merge: 2 entries, 0 new, 1 changed" in capsys.readouterr().out
