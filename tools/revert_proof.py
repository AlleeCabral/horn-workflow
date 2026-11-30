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

    tools/revert_proof.py                  against origin/main, else main
    tools/revert_proof.py --base main

The working tree is restored at the end, from a copy taken first, even on failure.
Exit 0 means every new test failed without the change; 1 means at least one did not;
2 means the check could not run.

It works on the repository it is run in, not on the one it lives in, so the test
that covers it can drive a throwaway repository.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CODE = (".py", ".js", ".css", ".html", ".yaml", ".yml", ".json", ".sh")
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
    """Everything the tests can observe: code, scripts, and the hooks."""
    return [name for name in changed(root, base)
            if not name.startswith("tests/")
            and (name.endswith(CODE) or name.startswith(".githooks/"))]


def revert(root: Path, base: str, files: list[str]) -> Path:
    """Copy the current files aside, then put them back at `base`."""
    backup = Path(tempfile.mkdtemp(prefix="revert-proof-"))
    for name in files:
        copy = backup / name
        copy.parent.mkdir(parents=True, exist_ok=True)
        if (root / name).exists():
            shutil.copy2(root / name, copy)
        if _git(root, "cat-file", "-e", f"{base}:{name}").returncode == 0:
            _git(root, "checkout", base, "--", name, check=True)
        else:
            (root / name).unlink(missing_ok=True)   # added by this branch
    return backup


def restore(root: Path, files: list[str], backup: Path) -> None:
    for name in files:
        copy = backup / name
        if copy.exists():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(copy, target)
    shutil.rmtree(backup, ignore_errors=True)



def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Revert the production diff and "
                                                 "name any new test that still passes.")
    parser.add_argument("--base", default="", help="the ref to revert the code to")
    args = parser.parse_args(argv)

    root = repo_root()
    if _git(root, "rev-parse", "--is-inside-work-tree").returncode != 0:
        print("revert_proof: not inside a git work tree", file=sys.stderr)
        return 2
    base = base_ref(root, args.base)
    if not base:
        print("revert_proof: no main or origin/main to compare against", file=sys.stderr)
        return 2

    nodes, files = new_tests(root, base)
    if not nodes and not files:
        print("revert_proof: this branch adds no test; nothing to prove")
        return 0

    files_to_revert = production(root, base)
    if not files_to_revert:
        print("revert_proof: this branch changes no production file; nothing to revert")
        return 0

    targets = nodes + files
    print(f"revert_proof: {len(targets)} new test(s), "
          f"{len(files_to_revert)} production file(s) back to {base}")
    backup = revert(root, base, files_to_revert)
    try:
        run = subprocess.run([sys.executable, "-m", "pytest", *targets, "-q",
                              "--tb=no", "-p", "no:cacheprovider"],
                             cwd=root, capture_output=True, text=True)
    finally:
        restore(root, files_to_revert, backup)

    failed = {where for _, where in RESULT.findall(run.stdout)}
    failed_files = {where.split("::")[0] for where in failed}
    suspects = [node for node in nodes if node not in failed]
    suspects += [name for name in files if name not in failed_files]

    if not suspects:
        print(f"revert_proof: ok, all {len(targets)} failed without the change")
        return 0
    print(f"revert_proof: {len(suspects)} of {len(targets)} passed without the change:")
    for name in suspects:
        print(f"  {name}")
    return 1


if __name__ == "__main__":
    sys.exit(main())


