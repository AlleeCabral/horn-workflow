#!/usr/bin/env python3
"""The test files that name the modules a change touches, for `check.sh --fast`.

Red/green runs only the tests that can see the change. Guessing which those are is
how a five-minute suite gets run three times per task: measured 2026-11-30, the whole
suite is 538 tests and 304 s serial on this machine, almost all of it the 47
rendered-DOM tests. The full suite is still the gate before a push; this is the loop.

    tools/changed_tests.py            one test file per line, relative to the root

A changed test file is itself. A changed module is every test file whose text names
it, the dotted path (`hornflow.app.actions`), its package (`app`) or its stem
(`actions`). A stylesheet or a plan maps to nothing, and the caller says so rather
than pretending that something ran.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIN_TOKEN = 3


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def base_ref() -> str:
    """The branch this work started from: origin/main when it exists, else main."""
    for ref in ("origin/main", "main"):
        if _git("rev-parse", "--verify", "--quiet", ref).returncode == 0:
            return ref
    return ""


def changed_paths() -> list[str]:
    """Everything that differs from the base: committed, uncommitted and untracked."""
    ref = base_ref() or "HEAD"
    names = {line for line in _git("diff", "--name-only", ref).stdout.splitlines()
             if line}
    names |= {line for line in _git("diff", "--name-only", f"{ref}...").stdout.splitlines()
              if line}
    names |= {line for line in
              _git("ls-files", "--others", "--exclude-standard").stdout.splitlines()
              if line}
    return sorted(names)


def tokens_for(path: str) -> set[str]:
    p = Path(path)
    found: set[str] = set()
    if p.suffix == ".py":
        found.add(p.stem)
        found.add(p.with_suffix("").as_posix().replace("/", "."))
        parts = p.parts
        if len(parts) > 2 and parts[0] == "hornflow":
            found.add(parts[1])
    else:
        found.add(p.name)
    return {token for token in found if len(token) >= MIN_TOKEN}


def test_files() -> list[str]:
    return sorted(p.relative_to(ROOT).as_posix()
                  for p in (ROOT / "tests").glob("test_*.py"))


def _code_only(text: str) -> str:
    """Drop comment lines, so a word in prose does not select a test file.

    `preflight` is a word in an HTTP comment in `tests/test_app_api.py`; it is not a
    reference to `tools/preflight.py`.
    """
    kept = []
    for line in text.splitlines():
        if line.lstrip().startswith(("#", "//")):
            continue
        for marker in (" #", "\t#"):
            at = line.find(marker)
            if at > 0:
                line = line[:at]
                break
        kept.append(line)
    return "\n".join(kept)


def select(paths: list[str]) -> list[str]:
    available = test_files()
    chosen: set[str] = set()
    wanted: set[str] = set()
    for path in paths:
        if path in available:
            chosen.add(path)
        else:
            wanted |= tokens_for(path)
    if not wanted:
        return sorted(chosen)
    for name in available:
        text = _code_only((ROOT / name).read_text(encoding="utf-8", errors="replace"))
        for token in wanted:
            if re.search(rf"(?<![\w.]){re.escape(token)}(?![\w])", text):
                chosen.add(name)
                break
    return sorted(chosen)


def main() -> int:
    for name in select(changed_paths()):
        print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
