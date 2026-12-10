#!/usr/bin/env python3
"""Repository invariants that a review keeps finding by hand.

Each rule is here because the same class of finding came back more than once; the
counts are in `.superpowers/sdd/process-review.md`.  A rule is a script, not a
paragraph in `.clinerules`, so it cannot be forgotten and it costs nothing to run.

  paths     a reference to a file that was renamed or moved.  Two sessions of
            notes cite `.github/workflows/checks.yml`; the file is `ci.yml`.
  counts    the theory-check line in the documents an agent reads every batch.
            They said `147/147` for a whole phase after the suite reached 152.
  dashes    generated report and UI text uses no em dash and no en dash.
  ui text   a string the app shows reads as a sentence, so no spaced hyphen
            stands in for a dash.  The dashes rule reads characters, and
            `Nothing to save yet - no draft value has changed` is an ordinary
            hyphen: the sentence a reader sees is the one place it cannot see.
  absolute  no absolute path in code or generated files.  This was HORN-66:
            four writers, 21 sites, and a task of its own.
  plotting  the app and workflow layers import no plotting library.  A
            process-global matplotlib figure is why HORN-63 needed a lock.
  colours   the viewer's colours live in `app.css`; a hex literal in a script is
            a colour outside the one file that owns them.
  task      the task lifecycle is `tools/task`.  A copied `gh pr merge`, `git
            worktree` or `jira.py` in the rules or the Cline handoff skips the
            cap, the branch key and the board move.
  shards    a test module that imports another test module.  CI splits the suite
            into four groups by timing, so which modules meet is luck.
  context   a rule or a Cline note that plans around a context budget.  Cline
            compacts the context itself, so such a line only brings back a stop
            that costs a whole task.

Usage:
    tools/preflight.py                  exit 1 if any rule breaks
    HORNFLOW_THEORY_LINE="theory: 152/152 checks passed" tools/preflight.py
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# The documents an agent reads at the start of every batch, plus the template
# every pull request is written from.  These must be true today.  The plans, the
# audit, the closed-phase ledgers and `docs/archive/` are frozen history: they keep
# the paths and the numbers they were written with.
LIVE_DOCS = (".clinerules/", ".github/", "README.md", "CONTRIBUTING.md",
             "docs/cline/", "HANDOFF.md")

SOURCE_SUFFIXES = (".py", ".js", ".css", ".html")

PATH_TOKEN = re.compile(r"`([^`\s]+)`")
THEORY_CLAIM = re.compile(r"(\d+)/(\d+) (?:checks|theory)")
HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{6}\b")
TEST_IMPORT = re.compile(r"^\s*(from\s+test_\w+\s+import|import\s+test_\w+)")
ABS_PATH = re.compile(r"/home/|/Users/|[A-Z]:\\\\")  # preflight:ignore the rule's own pattern

# Anything the pipeline or a test writes; a mention of it is not a broken path.
GENERATED = ("runs/", "results/", "deliverables/", ".hornflow/", ".superpowers/",
             ".cline/", ".venv/", "AKABAK/")


def tracked_files() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout
    return [line for line in out.splitlines() if line]


def _skip(path: str) -> bool:
    return "/vendor/" in path or path.startswith("tests/fixtures/")


def _lines(name: str):
    text = (ROOT / name).read_text(encoding="utf-8", errors="replace")
    return enumerate(text.splitlines(), 1)



def rule_paths(files: list[str]) -> list[str]:
    bad = []
    for name in files:
        if not name.endswith(".md") or not name.startswith(LIVE_DOCS):
            continue
        for number, row in _lines(name):
            for token in PATH_TOKEN.findall(row):
                if not _looks_like_a_path(token):
                    continue
                if not (ROOT / token).exists():
                    bad.append(f"{name}:{number}: `{token}` does not exist")
    return bad


def _looks_like_a_path(token: str) -> bool:
    if "/" not in token or token.startswith(GENERATED):
        return False
    if token.startswith(("http", "~", "/", "$", "git@", "<", "#")) or "*" in token:
        return False
    token = token.split("#")[0]
    token = re.sub(r":\d+$", "", token)
    return bool(re.search(r"\.[A-Za-z0-9]{1,6}$", token))


def rule_counts(files: list[str]) -> list[str]:
    line = os.environ.get("HORNFLOW_THEORY_LINE", "").strip()
    actual = THEORY_CLAIM.search(line)
    if not actual:
        return []                  # nothing to compare against; check.sh sets it
    want = f"{actual.group(1)}/{actual.group(2)}"
    bad = []
    for name in files:
        if not name.endswith(".md") or not name.startswith(LIVE_DOCS):
            continue
        for number, row in _lines(name):
            for found in THEORY_CLAIM.finditer(row):
                got = f"{found.group(1)}/{found.group(2)}"
                if got != want:
                    bad.append(f"{name}:{number}: says {got}, the suite is {want}")
    return bad


def rule_dashes(files: list[str]) -> list[str]:
    return _scan(files,
                 lambda p: p.startswith("hornflow/") and p.endswith(SOURCE_SUFFIXES),
                 lambda row: "\u2014" in row or "\u2013" in row,
                 "an em or en dash")


# A hyphen with a space on each side, where a comma, colon or full stop belongs:
# the strings the app shows are read as sentences, and this is the dash the
# character rules cannot see.  Only string literals are read; a comment and a
# docstring are not on anyone's screen.
DASH_AS_SPACED_HYPHEN = re.compile(r"\s-\s")
UI_STRING_LAYERS = ("hornflow/app/", "hornflow/viz/")
JS_STRING = re.compile(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"")
DOCSTRING_PARENTS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def rule_ui_strings(files: list[str]) -> list[str]:
    """The text the app shows uses no spaced hyphen where punctuation belongs.

    Three sentences shipped with one: `Nothing to save yet - no draft value has
    changed`, `Disabled - 13 required answers still missing`, `in this process -
    no shell`.  The em and en dash rule reads characters, so an ordinary hyphen
    went through; a reader sees the sentence, which is what this scans.
    """
    bad = []
    for name in files:
        if _skip(name) or not name.startswith(UI_STRING_LAYERS):
            continue
        if name.endswith(".py"):
            found = _python_ui_strings(name)
        elif name.endswith(".js"):
            found = _js_ui_strings(name)
        elif name.endswith(".html"):
            found = _html_ui_strings(name)
        else:
            found = []
        bad += found
    return bad


def _dash_message(name: str, number: int, text: str) -> str:
    return f"{name}:{number}: a hyphen used as a dash: {text.strip()[:80]}"


def _python_ui_strings(name: str) -> list[str]:
    """Every string constant but the docstrings, which are prose, not screen."""
    tree = ast.parse((ROOT / name).read_text(encoding="utf-8", errors="replace"))
    docstrings = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(node, DOCSTRING_PARENTS) or not body:
            continue
        first = body[0]
        if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)):
            docstrings.add(id(first.value))
    bad = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in docstrings
                and DASH_AS_SPACED_HYPHEN.search(node.value)):
            bad.append(_dash_message(name, node.lineno, node.value))
    return bad


def _js_ui_strings(name: str) -> list[str]:
    """Quoted literals only: a `//` comment ends the row, so it is not read."""
    bad = []
    for number, row in _lines(name):
        if "preflight:ignore" in row:
            continue
        end = 0
        for match in JS_STRING.finditer(row):
            if "//" in row[end:match.start()]:
                break
            end = match.end()
            text = match.group(1) if match.group(1) is not None else match.group(2)
            if DASH_AS_SPACED_HYPHEN.search(text):
                bad.append(_dash_message(name, number, text))
    return bad


def _html_ui_strings(name: str) -> list[str]:
    """The text between two tags: the title, a label, a sentence."""
    bad = []
    for number, row in _lines(name):
        for match in re.finditer(r">([^<>]+)<", row):
            if DASH_AS_SPACED_HYPHEN.search(match.group(1)):
                bad.append(_dash_message(name, number, match.group(1)))
    return bad


def rule_absolute(files: list[str]) -> list[str]:
    suffixes = SOURCE_SUFFIXES + (".yaml", ".yml")
    return _scan(files,
                 lambda p: p.endswith(suffixes)
                 and not p.startswith(("docs/", "tests/")),
                 lambda row: bool(ABS_PATH.search(row)), "an absolute path")


REVIEW_HISTORY = re.compile(r"(review item|Review Focus item|used to)")  # preflight:ignore
TASK_COMMAND = re.compile(r"(gh\s+pr\s+merge|git\s+worktree|jira\.py)")


def rule_task_tool(files: list[str]) -> list[str]:
    """The task lifecycle runs through `tools/task`, and the rules say so.

    A command copied into the documents an agent reads is the one that gets run by
    hand, with the cap, the branch key and the board move checked by nobody.
    """
    return _scan(files,
                 lambda p: p.startswith((".clinerules/", "docs/cline/"))
                 and p.endswith(".md"),
                 lambda row: bool(TASK_COMMAND.search(row))
                 and "tools/task" not in row and "Never call" not in row,
                 "a task-lifecycle command outside tools/task")


CONTEXT_BUDGET = re.compile(r"context rule|percent of context|context passes|"
                            r"context full", re.IGNORECASE)


def rule_context(files: list[str]) -> list[str]:
    """A session that stops to save context costs a whole task.

    Cline compacts the context itself, so the rule is to work to the end of the
    part; a line that plans around a context budget brings the stop back.
    """
    return _scan(files,
                 lambda p: p.startswith((".clinerules/", "docs/cline/"))
                 and p.endswith(".md"),
                 lambda row: bool(CONTEXT_BUDGET.search(row)),
                 "a plan around the context size")


def rule_history(files: list[str]) -> list[str]:
    """A comment that retells the review teaches nothing at the call site.

    A one-line why, in the present tense, is what the next reader needs; the
    review itself is in the ledger and the pull request (plan task 0.6).
    """
    return _scan(files,
                 lambda p: p.endswith(".py")
                 and p.startswith(("hornflow/", "tools/")),
                 lambda row: bool(REVIEW_HISTORY.search(row)),
                 "a comment that retells review history")


def rule_plotting(files: list[str]) -> list[str]:
    layers = ("hornflow/app/", "hornflow/domain/", "hornflow/io/",
              "hornflow/workflow/")
    return _scan(files, lambda p: p.startswith(layers) and p.endswith(".py"),
                 lambda row: "matplotlib" in row and "import" in row,
                 "matplotlib imported here")


def rule_colours(files: list[str]) -> list[str]:
    return _scan(files,
                 lambda p: p.startswith("hornflow/viz/viewer/")
                 and p.endswith(".js"),
                 lambda row: bool(HEX_COLOUR.search(row)),
                 "a hex colour literal")


def rule_shards(files: list[str]) -> list[str]:
    """A test module that imports another passes only in the shard that holds both.

    CI gives each of its four groups a slice of the suite chosen by timing, and the
    slice moves as the durations move, so the import works by luck.  Five modules
    read `tests/test_workflow_ui.py`'s helpers; when one helper was renamed, a
    module that imported it broke collection in all four groups.  The shared
    support module is `tests/dom_support.py`: a file there is not a test, so it
    travels with the tests and is imported by all of them.
    """
    return _scan(files,
                 lambda p: p.startswith("tests/") and p.endswith(".py"),
                 lambda row: bool(TEST_IMPORT.search(row)),
                 "a test module importing another test module")


def _scan(files: list[str], wanted, hit, label: str) -> list[str]:
    bad = []
    for name in files:
        if _skip(name) or not wanted(name):
            continue
        for number, row in _lines(name):
            if "preflight:ignore" in row:
                continue
            if hit(row):
                bad.append(f"{name}:{number}: {label}: {row.strip()[:80]}")
    return bad


def main() -> int:
    files = tracked_files()
    checks = (("paths", rule_paths), ("counts", rule_counts),
              ("dashes", rule_dashes), ("ui-strings", rule_ui_strings),
              ("absolute", rule_absolute),
              ("context", rule_context), ("history", rule_history),
              ("plotting", rule_plotting), ("colours", rule_colours),
              ("shards", rule_shards), ("task", rule_task_tool))
    failed = 0
    for name, check in checks:
        found = check(files)
        for line in found:
            print(f"preflight: {name}: {line}")
        failed += len(found)
    if failed:
        print(f"preflight: {failed} violation(s) in {len(checks)} rules")
        return 1
    print(f"preflight: ok ({len(checks)} rules, {len(files)} tracked files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
