#!/usr/bin/env python3
"""Revert the production diff and name every new test that still passes.

A test that passes with the change undone proves nothing. The reviews kept finding
exactly that: a plan test that could not reach the failure it named (rulings 34 and
40), an assertion that read the whole document because its selector never matched,
a `logs.jsonl` check that matched the pytest temp directory inside an absolute
artifact path (HORN-44), two runs ordered by a random id (HORN-78). The Phase 1
batch B re-review did this by hand for 26 fixes; this is the same check, run by the
author before the push.

What it does: every test function this branch adds runs with the non-test files put
back at the merge base. Tests that fail are the proof. Tests that pass are printed.
Tests that skip did not run, so they are printed too and fail the run: a DOM test
that skips because no browser is on PATH proves nothing (HORN-100).

    tools/revert_proof.py                  against origin/main, else main
    tools/revert_proof.py --base main

The working tree is restored at the end, from a copy taken first, even on failure,
and on SIGTERM, SIGINT or SIGHUP. Nothing can catch SIGKILL, which is what a harness
that kills a slow command sends: the run takes some seconds, so run it in the
background, and if it is killed the tree is reverted but not lost, because the run
refuses to start unless tracked files are clean: `git checkout -- .` restores it.

Exit 0 means every new test failed without the change; 1 means at least one did not;
2 means the check could not run.

It works on the repository it is run in, not on the one it lives in, so the test
that covers it can drive a throwaway repository.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

CODE = (".py", ".js", ".css", ".html", ".yaml", ".yml", ".json", ".sh", ".md")
# `.md` is production too: a number's source and a decision's text live in a document,
# and a test that guards the document (tests/test_adr_bem_sources.py) passes with the
# document undone unless the proof reverts it.
ADDED_TEST = re.compile(r"^\+(async\s+)?def (test_\w+)")
ADDED_METHOD = re.compile(r"^\+\s+(async\s+)?def (test_\w+)")
RESULT = re.compile(r"^(FAILED|ERROR) (\S+)", re.MULTILINE)


def _git(root: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True,
                          text=True, check=check)


def repo_root() -> Path:
    found = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                           capture_output=True, text=True)
    if found.returncode == 0 and found.stdout.strip():
        return Path(found.stdout.strip())
    return Path(__file__).resolve().parents[1]


def base_ref(root: Path, explicit: str) -> str:
    if explicit:
        return explicit
    for ref in ("origin/main", "main"):
        if _git(root, "rev-parse", "--verify", "--quiet", ref).returncode == 0:
            return ref
    return ""


def merge_base(root: Path, ref: str) -> str:
    """The commit this branch started from: what "the branch changed" means.

    Diffing against `main` itself would call every file main gained since the branch
    was cut a production change of the branch, and the proof would run with main's
    newer version of code the branch never touched.
    """
    found = _git(root, "merge-base", "HEAD", ref)
    if found.returncode != 0 or not found.stdout.strip():
        return ref
    return found.stdout.strip()


def is_dirty(root: Path) -> bool:
    """True when a tracked file has uncommitted changes."""
    status = _git(root, "status", "--porcelain", "--untracked-files=no").stdout
    return bool(status.strip())


def changed(root: Path, base: str, *paths: str) -> list[str]:
    out = _git(root, "diff", "--name-only", base, "--", *paths).stdout
    return [line for line in out.splitlines() if line]


def new_tests(root: Path, base: str) -> tuple[list[str], list[str]]:
    """The test node ids, and the whole files a class method makes necessary."""
    nodes: list[str] = []
    files: list[str] = []
    for name in changed(root, base, "tests"):
        if not name.endswith(".py"):
            continue
        for line in _git(root, "diff", "-U0", base, "--", name).stdout.splitlines():
            method = ADDED_METHOD.match(line)
            function = ADDED_TEST.match(line)
            if method and name not in files:
                files.append(name)
            elif function:
                node = f"{name}::{function.group(2)}"
                if node not in nodes:
                    nodes.append(node)
    return nodes, files


def production(root: Path, base: str) -> list[str]:
    """Everything the tests can observe: code, scripts, and the hooks.

    A hook and `tools/task` carry no suffix, so a rule keyed on the extension alone
    leaves them at the branch's version and their tests pass with the change undone
    (HORN-205).
    """
    return [name for name in changed(root, base)
            if not name.startswith("tests/")
            and (name.endswith(CODE) or name.startswith(".githooks/")
                 or name.startswith(".clinerules/hooks/") or name == "tools/task")]


def revert(root: Path, base: str, files: list[str]) -> Path:
    """Copy the current files aside, then put them back at `base`.

    `git show` writes the content only: `git checkout <ref> -- <path>` would also
    rewrite the index, and the restore would leave every reverted file staged.
    """
    backup = Path(tempfile.mkdtemp(prefix="revert-proof-"))
    for name in files:
        copy = backup / name
        copy.parent.mkdir(parents=True, exist_ok=True)
        if (root / name).exists():
            shutil.copy2(root / name, copy)
        old = subprocess.run(["git", "show", f"{base}:{name}"], cwd=root,
                             capture_output=True)
        if old.returncode == 0:
            (root / name).write_bytes(old.stdout)
        else:
            (root / name).unlink(missing_ok=True)   # added by this branch
        _age(root / name)
    return backup


def _age(path: Path) -> None:
    """Backdate a reverted file so a stale .pyc cannot answer for it.

    A bytecode file is reused when the source size and mtime match the ones recorded
    when it was compiled. A revert that keeps the size and lands in the same second
    would then run the code the check is trying to remove, and the tool would report
    a passing test that did not pass. This was caught by its own test.
    """
    if not path.exists():
        return
    when = path.stat().st_mtime - 60
    os.utime(path, (when, when))


def restore(root: Path, files: list[str], backup: Path) -> None:
    for name in files:
        copy = backup / name
        if copy.exists():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(copy, target)
    shutil.rmtree(backup, ignore_errors=True)


def install_signal_handlers(root: Path, files: list[str], backup: Path) -> None:
    """Put the tree back if the run is killed, not only if it returns.

    The reverted files are restored from a copy, so an interrupted run leaves the
    branch exactly as it was. The working tree also has to be clean before the run
    starts (see `is_dirty`), so `git checkout -- .` always recovers it.
    """
    def leave(signum, _frame):
        restore(root, files, backup)
        print(f"revert_proof: signal {signum}, the working tree is restored",
              file=sys.stderr)
        raise SystemExit(128 + signum)

    for name in ("SIGTERM", "SIGINT", "SIGHUP"):
        number = getattr(signal, name, None)
        if number is not None:
            signal.signal(number, leave)



def _only_collected(root: Path, nodes: list[str]) -> list[str]:
    """Drop node ids pytest does not collect.

    A diff line that looks like a test definition can be part of a string literal
    (`tests/test_revert_proof.py` builds a test file in one). Collection is the
    authority, and it runs before the production files are touched. One node at a
    time: a single unknown id makes pytest refuse the whole invocation, which would
    quietly discard every other candidate.
    """
    kept = []
    for node in nodes:
        run = subprocess.run([sys.executable, "-m", "pytest", node, "--collect-only",
                              "-q", "-p", "no:cacheprovider"],
                             cwd=root, capture_output=True, text=True)
        if run.returncode == 0 and (node in run.stdout or f"{node}[" in run.stdout):
            kept.append(node)
    return kept


def _base_id(node: str) -> str:
    """A parametrised id counts for its base test (plan task 0.7).

    pytest reports a parametrised test as ``test_x[p]``; the branch diff names
    ``test_x``.  Without this, a parametrised test that did fail read as "passed
    without the change".
    """
    return node.split("[", 1)[0]


def _junit_names(node: str) -> tuple[str, str]:
    """The ``(classname, name)`` pytest writes in its junit report for a node id."""
    path, _, rest = node.partition("::")
    parts = [part for part in rest.split("::") if part]
    classname = path[:-3].replace("/", ".") if path.endswith(".py") else path
    if len(parts) > 1:
        classname = ".".join([classname, *parts[:-1]])
    return classname, (parts[-1] if parts else "")


def _skips_from_junit(report: Path, nodes: list[str]) -> set[str]:
    """The candidates whose outcome was SKIPPED, by node id.

    A skip is not evidence that the change was unnecessary: the target never ran
    without it.  Reading only FAILED lines would count a skip in a file that also
    failed as a pass (HORN-100).  The report is pytest's
    own, so a name that merely looks like a test cannot be mistaken for one.
    """
    wanted = {}
    for node in nodes:
        classname, name = _junit_names(node)
        wanted[(classname, name)] = node
        wanted.setdefault((classname, name.split("[")[0]), node)
    found: set[str] = set()
    try:
        tree = ElementTree.parse(report)
    except (OSError, ElementTree.ParseError):
        return found
    for case in tree.iter("testcase"):
        if case.find("skipped") is None:
            continue
        classname = case.get("classname") or ""
        name = case.get("name") or ""
        node = wanted.get((classname, name)) or wanted.get(
            (classname, name.split("[")[0]))
        if node is not None:
            found.add(node)
    return found


def _run_under_pytest(root: Path, nodes: list[str],
                      files: list[str]) -> tuple[set[str], set[str], set[str]]:
    """Run one pytest invocation per test file; return what failed, by id and by file.

    One invocation for everything would hide the rest: a module that cannot import
    aborts the session with exit code 4 and nothing else runs (this happened the
    first time this tool was used, and the module was the one it had just deleted).
    """
    failed: set[str] = set()
    failed_files: set[str] = set()
    skipped: set[str] = set()
    groups: dict[str, list[str]] = {}
    for node in nodes:
        groups.setdefault(node.split("::")[0], []).append(node)
    for name in files:
        groups.setdefault(name, [])
    for name, group in groups.items():
        report = Path(tempfile.mkdtemp(prefix="revert-proof-xml-")) / "report.xml"
        run = subprocess.run([sys.executable, "-m", "pytest", *(group or [name]),
                              "-q", "--tb=no", "-rs", "-p", "no:cacheprovider",
                              f"--junitxml={report}"],
                             cwd=root, capture_output=True, text=True)
        found = {_base_id(where) for _, where in RESULT.findall(run.stdout)}
        failed |= found
        if run.returncode != 0:
            failed_files |= {where.split("::")[0] for where in found} or {name}
        skipped |= _skips_from_junit(report, group)
        report.unlink(missing_ok=True)
        report.parent.rmdir()
    return failed, failed_files, skipped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Revert the production diff and "
                                                 "name any new test that still passes.")
    parser.add_argument("--base", default="", help="the ref to revert the code to")
    parser.add_argument("--exclude", action="append", default=[],
                        help="a test file to leave out (repeatable); the tool's own "
                             "tests are exempt because undoing the tool undoes the "
                             "prover")
    args = parser.parse_args(argv)

    root = repo_root()
    if _git(root, "rev-parse", "--is-inside-work-tree").returncode != 0:
        print("revert_proof: not inside a git work tree", file=sys.stderr)
        return 2
    ref = base_ref(root, args.base)
    if not ref:
        print("revert_proof: no main or origin/main to compare against", file=sys.stderr)
        return 2
    if is_dirty(root):
        print("revert_proof: the working tree has uncommitted changes to tracked "
              "files; commit or stash first", file=sys.stderr)
        return 2
    base = merge_base(root, ref)

    nodes, files = new_tests(root, base)
    excluded = tuple(args.exclude)
    if excluded:
        kept = [node for node in nodes if not node.startswith(excluded)]
        files = [name for name in files if not name.startswith(excluded)]
        skipped_by_rule = len(nodes) - len(kept)
        nodes = kept
        if skipped_by_rule:
            print(f"revert_proof: {skipped_by_rule} test(s) left out by --exclude")
    if not nodes and not files:
        print("revert_proof: this branch adds no test; nothing to prove")
        return 0

    files_to_revert = production(root, base)
    if not files_to_revert:
        print("revert_proof: this branch changes no production file; nothing to revert")
        return 0

    nodes = _only_collected(root, nodes)
    targets = nodes + files
    print(f"revert_proof: {len(targets)} new test(s), "
          f"{len(files_to_revert)} production file(s) back to {base[:9]}")
    backup = revert(root, base, files_to_revert)
    install_signal_handlers(root, files_to_revert, backup)
    try:
        failed, failed_files, skipped_nodes = _run_under_pytest(root, nodes, files)
    finally:
        restore(root, files_to_revert, backup)

    did_not_run = [node for node in nodes if node in skipped_nodes]
    suspects = [node for node in nodes
                if node not in failed and node.split("::")[0] not in failed_files
                and node not in skipped_nodes]
    suspects += [name for name in files if name not in failed_files]

    if not suspects and not did_not_run:
        print(f"revert_proof: ok, all {len(targets)} failed without the change")
        return 0
    if did_not_run:
        for name in did_not_run:
            print(f"revert_proof: test {name} did not run without the change")
    if suspects:
        print(f"revert_proof: {len(suspects)} of {len(targets)} passed without the change:")
        for name in suspects:
            print(f"  {name}")
    return 1


if __name__ == "__main__":
    sys.exit(main())


