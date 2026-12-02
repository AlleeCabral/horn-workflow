"""ADR-0018 quotes no BEM number without a source and a commit.

The badge depends on the numbers, and a number that cannot be placed cannot be
re-checked: every row that states a frequency or a decibel value carries the run id it
came from (or `laptop`) and the commit that was measured.  A row that is marked
superseded is history and is skipped: it stays on the record with its reason.

    python3 -m pytest tests/test_adr_bem_sources.py -q
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADR = ROOT / "docs" / "adr.md"
SOURCE = re.compile(r"^(run \d+|laptop)$")
COMMIT = re.compile(r"^[0-9a-f]{7,40}$")
CONVERGENCE = ("-0.72", "-0.59", "-0.28")


def adr_0018() -> list[tuple[int, str]]:
    """The lines of ADR-0018, numbered as the file numbers them."""
    lines = ADR.read_text(encoding="utf-8").splitlines()
    start = next(i for i, row in enumerate(lines) if row.startswith("## ADR-0018"))
    after = next((i for i, row in enumerate(lines)
                  if i > start and row.startswith("## ADR-")), len(lines))
    return [(i + 1, row) for i, row in enumerate(lines[start:after], start)]


def cells(row: str) -> list[str]:
    """A table row split into cells, with the `|Z|` token kept in one piece."""
    text = row.strip().strip("|").replace("|Z|", "Z_magnitude")
    return [cell.strip() for cell in text.split("|")]


def tables(rows: list[tuple[int, str]]):
    """Every markdown table in the range, as a list of (line number, row)."""
    table: list[tuple[int, str]] = []
    for number, row in rows:
        if row.strip().startswith("|"):
            table.append((number, row))
        elif table:
            yield table
            table = []
    if table:
        yield table


def states_a_number(row: str) -> bool:
    return " Hz" in row or " dB" in row


def test_every_bem_row_names_its_source_and_commit():
    problems: list[str] = []
    for table in tables(adr_0018()):
        header = [cell.lower() for cell in cells(table[0][1])]
        for number, row in table[1:]:
            if not states_a_number(row) or "superseded" in row.lower():
                continue
            if "source" not in header or "commit" not in header:
                problems.append(f"{number}: no source/commit column: {row.strip()[:70]}")
                continue
            values = cells(row)
            source = values[header.index("source")]
            commit = values[header.index("commit")]
            if not SOURCE.match(source):
                problems.append(f"{number}: source {source!r} is not a run id or laptop")
            if not COMMIT.match(commit):
                problems.append(f"{number}: commit {commit!r} is not a commit sha")
    assert not problems, "\n".join(problems)


def test_convergence_is_not_called_the_model_check():
    """The mesh convergence result and the D1 model check are two different checks."""
    bad = [f"{number}: {row.strip()[:90]}" for number, row in adr_0018()
           if "model check" in row.lower()
           and any(value in row for value in CONVERGENCE)]
    assert not bad, "\n".join(bad)


def test_the_parser_reads_the_tables_it_is_meant_to_guard():
    """A guard that sees no table proves nothing."""
    found = list(tables(adr_0018()))
    assert len(found) >= 6
    assert any("source" in [cell.lower() for cell in cells(table[0][1])]
               for table in found)
