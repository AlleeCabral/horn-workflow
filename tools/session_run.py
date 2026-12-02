"""One pipeline run per test session, shared by every pytest-xdist worker.

`pipeline_run` in `tests/conftest.py` is the one expensive fixture in the suite: it
runs the shipped example into a temp folder.  Under `-n` every worker gets its own
session and its own base temp folder, so without this module each worker runs the
pipeline itself.  The run therefore lives in the one folder the workers share
(`shared_root`), behind a file lock (`exclusive`): the first worker to arrive builds
it, the rest wait for the lock and reuse it.

The logic lives here rather than in the fixture because `tools/revert_proof.py`
reverts the production diff, and a change that only touches `tests/` has nothing to
revert: a test of it would pass without the change, which is what the proof refuses.
"""

from __future__ import annotations

import fcntl
import os
import shutil
from contextlib import contextmanager
from pathlib import Path

SHARED_RUN = "shared-run"
RUNS = "runs"
LOCK_NAME = SHARED_RUN + ".lock"


@contextmanager
def exclusive(path: Path):
    """One worker at a time: the others block here, then reuse what it wrote."""
    with open(path, "a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def shared_root(factory) -> Path:
    """The base temp folder every worker sees: one level above a worker's own.

    pytest gives each xdist worker `<base>/popen-gw<n>` as its basetemp, and
    `PYTEST_XDIST_WORKER` is set only when the workers exist at all.
    """
    base = Path(factory.getbasetemp())
    return base.parent if os.environ.get("PYTEST_XDIST_WORKER") else base


def prepared_run(factory, build) -> Path:
    """The session run: built once by `build(out_root)`, then reused.

    A half-written run (no `state.json`) is thrown away and rebuilt, so a worker
    that died mid-pipeline costs one more run, not a broken session.
    """
    root = shared_root(factory)
    with exclusive(root / LOCK_NAME):
        runs = sorted((root / RUNS).glob("run_*")) if (root / RUNS).is_dir() else []
        if not runs or not (runs[-1] / "state.json").is_file():
            shutil.rmtree(root / RUNS, ignore_errors=True)
            build(root / RUNS)
            runs = sorted((root / RUNS).glob("run_*"))
    if not runs:
        raise RuntimeError(f"the pipeline wrote no run under {root / RUNS}")
    return runs[-1]
