"""Merge the four shards' stored durations into one `.test_durations`.

Usage: python3 tools/merge_durations.py <baseline> <partial> [<partial> ...]

pytest-split's ``--store-durations`` rewrites the file it is given, so each CI
shard starts from a copy of the committed ``.test_durations`` and updates only
the tests it ran. A shard's file therefore holds the baseline plus its own fresh
numbers. This tool takes, from each partial, the entries that differ from the
baseline (and the ones the baseline does not have), and keeps the baseline for
the rest. The result is written back to the baseline path.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def load(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def merge(baseline: dict, partials: list) -> tuple[dict, int, int]:
    """The merged table, and how many entries were new and changed."""
    merged = dict(baseline)
    added = changed = 0
    for partial in partials:
        for node, seconds in partial.items():
            old = baseline.get(node)
            if old is None:
                added += 1
            elif seconds == old:
                continue
            else:
                changed += 1
            merged[node] = seconds
    return merged, added, changed


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 2:
        print("usage: tools/merge_durations.py <baseline> <partial> [<partial> ...]",
              file=sys.stderr)
        return 2
    baseline = load(argv[0])
    merged, added, changed = merge(baseline, [load(path) for path in argv[1:]])
    Path(argv[0]).write_text(json.dumps(merged, indent=1, sort_keys=True) + "\n",
                             encoding="utf-8")
    print(f"merge: {len(merged)} entries, {added} new, {changed} changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
