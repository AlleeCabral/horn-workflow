"""6.2: the .vips import is one path, and the app and the headless run share it.

The two entry points a person uses are the app action and the CLI.  Both call
``bem_import.import_into_run`` and both refresh through ``emit.refresh_run``; a
second implementation is how the two disagree, so this test fails if one appears
(HORN-207).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# module -> the import or parse calls it is allowed to make itself
ALLOWED = {
    "hornflow/workflow/bem_import.py": {"bem_manual.import_and_validate(",
                                        "import_into_run("},
    # the reference reader moved into the oracle package (HORN-194); the call did not
    "hornflow/bem_oracles/harness.py": {"parse_any("},
    "hornflow/bem.py": {"parse_vips(", "parse_any("},
    "hornflow/app/actions.py": {"import_into_run("},
    "hornflow/cli.py": {"import_into_run("},
}
CALLS = ("bem_manual.import_and_validate(", "import_into_run(", "parse_vips(",
         "parse_any(")


def _sources():
    for path in (ROOT / "hornflow").rglob("*.py"):
        yield path, path.read_text(encoding="utf-8")


def test_the_app_action_and_the_cli_call_the_same_import():
    app = (ROOT / "hornflow" / "app" / "actions.py").read_text(encoding="utf-8")
    cli = (ROOT / "hornflow" / "cli.py").read_text(encoding="utf-8")

    assert "bem_import.import_into_run(" in app
    assert "bem_import.import_into_run(" in cli


def test_both_entry_points_refresh_through_one_function():
    app = (ROOT / "hornflow" / "app" / "actions.py").read_text(encoding="utf-8")
    cli = (ROOT / "hornflow" / "cli.py").read_text(encoding="utf-8")

    assert "emit.refresh_run(run_dir)" in app
    assert "emit.refresh_run(run_dir)" in cli


def test_no_module_opens_a_second_import_or_parse_path():
    """A second caller of the import or of the .vips parser is the bug."""
    offenders = []
    for path, text in _sources():
        name = str(path.relative_to(ROOT))
        allowed = ALLOWED.get(name, set())
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("def "):
                continue
            for call in CALLS:
                if call in stripped and call not in allowed:
                    offenders.append("%s: %s" % (name, stripped[:70]))
    assert offenders == []
