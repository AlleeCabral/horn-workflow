"""Shared fixtures for the whole test suite.

Why this file exists (audit findings T1 and T2):

* ``tests/test_app_api.py`` used to build its ``project`` fixture by copying a
  real ``runs/run_*`` folder from the repository.  ``runs/`` is generated output
  and is git ignored, so a clean checkout had no run to copy and every app test
  errored with ``ValueError: max() iterable argument is empty``.  The pipeline is
  now run once per session into a temporary folder instead, which makes the
  suite self-contained and still exercises real output.
* The app tests share one way of building ``AppActions`` and one way of touching
  ``state.json``, so the tests cannot drift from the production call path.

Nothing here writes into the repository.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path

import fcntl
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hornflow.app.actions import ACCEPT_REASONS, ApiError, AppActions  # noqa: E402
from hornflow.app.server import create_server                          # noqa: E402
from hornflow.io.artifacts import atomic_write                          # noqa: E402
from hornflow.io.state_store import load_state_file                     # noqa: E402
from hornflow.workflow.orchestrator import run_pipeline                 # noqa: E402

BASE_DEFINITION = "params/horn_jbl_1200b.yaml"
BEM_FIXTURES = ROOT / "tests" / "fixtures" / "bem_export"
BEM_MANIFEST = Path("deliverables") / "bem" / "bem_manifest.json"

__all__ = ["ACCEPT_REASONS", "ApiError", "AppActions", "copy_exports", "live_server_factory",
           "load_state_file", "project", "pipeline_run", "run_copy", "update_state"]


@contextmanager
def _in_repo_root():
    """Run with the repository root as the working directory, then restore it."""
    previous = Path.cwd()
    os.chdir(ROOT)
    try:
        yield
    finally:
        os.chdir(previous)


SHARED_RUN = "shared-run"


@contextmanager
def _exclusive(path: Path):
    """One worker at a time: the rest block here, then reuse the run."""
    with open(path, "a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def shared_root(factory) -> Path:
    """The base temp folder every worker sees: one level above a worker's own."""
    base = Path(factory.getbasetemp())
    return base.parent if os.environ.get("PYTEST_XDIST_WORKER") else base


@pytest.fixture(scope="session")
def pipeline_run(tmp_path_factory) -> Path:
    """One real run of the shipped example, in a temp folder.

    The pipeline writes a complete run directory (state, stages, deliverables),
    so any test that needs a run gets the same shape the app sees in production,
    and the repository never needs a ``runs/`` folder.

    Under ``pytest-xdist`` every worker gets its own base temp folder, so the
    run lives in the one they share, behind a file lock: the first worker to
    arrive computes it and the rest reuse it instead of running the pipeline
    four times over.
    """
    root = shared_root(tmp_path_factory)
    with _exclusive(root / f"{SHARED_RUN}.lock"):
        runs = sorted((root / "runs").glob("run_*")) if (root / "runs").is_dir() else []
        if not runs or not (runs[-1] / "state.json").is_file():
            shutil.rmtree(root / "runs", ignore_errors=True)
            with _in_repo_root():
                run_pipeline(BASE_DEFINITION, out_root=root / "runs")
            runs = sorted((root / "runs").glob("run_*"))
    run_dir = runs[-1]
    assert (run_dir / "state.json").is_file(), "the fixture run has no state"
    return run_dir


@pytest.fixture
def project(tmp_path, pipeline_run) -> tuple[Path, str]:
    """A throwaway project: a copy of params/ plus a copy of the fixture run."""
    proj = tmp_path / "proj"
    shutil.copytree(ROOT / "params", proj / "params")
    run_id = pipeline_run.name
    shutil.copytree(pipeline_run, proj / "runs" / run_id)
    return proj, run_id


@pytest.fixture
def run_copy(pipeline_run, tmp_path) -> Path:
    """A private copy of the session run, for tests that write into it.

    ``pipeline_run`` is session-scoped: the app tests assert on its untouched
    hand-over state, so any test that imports a BEM result works on a copy.
    """
    dst = tmp_path / "run"
    shutil.copytree(pipeline_run, dst)
    return dst


class _LiveServer:
    """A real server on an ephemeral port plus the one client the tests need."""

    def __init__(self, httpd) -> None:
        self.httpd = httpd
        host, port = httpd.server_address[:2]
        self.base = f"http://{host}:{port}"

    def get_text(self, path: str) -> tuple:
        """``(status, body)`` for a GET, decoded as UTF-8 (4xx is not raised)."""
        try:
            with urllib.request.urlopen(self.base + path, timeout=30) as r:
                return r.status, r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", errors="replace")

    def get_headers(self, path: str) -> dict:
        """The response headers of a GET, lower-cased (4xx included)."""
        try:
            with urllib.request.urlopen(self.base + path, timeout=30) as r:
                return {k.lower(): v for k, v in r.headers.items()}
        except urllib.error.HTTPError as exc:
            return {k.lower(): v for k, v in exc.headers.items()}


@pytest.fixture
def live_server_factory():
    """Start the app's real HTTP server for an ``AppActions`` (port 0 = free).

    The tests that need the socket (the first-run page, the static guard) use
    this instead of hand-rolling a thread; every server it started is shut down.
    """
    started = []

    def factory(actions) -> _LiveServer:
        httpd = create_server(actions, port=0)
        started.append(httpd)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        return _LiveServer(httpd)

    yield factory
    for httpd in started:
        httpd.shutdown()
        httpd.server_close()


def _actions(project, *, runner=None, run_dir=None) -> AppActions:
    """The one way tests build the action surface."""
    proj, run_id = project
    return AppActions(proj, base_definition=proj / "params" / "horn_jbl_1200b.yaml",
                      run_dir=(run_dir if run_dir is not None
                               else proj / "runs" / run_id),
                      author="tester", runner=runner)


def update_state(path, fn):
    """Locked read-modify-write of a state file.

    Imported lazily so this module can be imported before the locked writer
    lands (Phase 0 Task 2, audit S1).
    """
    from hornflow.io.state_store import update_state as _update
    return _update(path, fn)


def copy_exports(run_dir, pattern: str = "Akabak-Rad1_23Sept26-*") -> Path:
    """Copy the fixture ``.vips`` exports into a run and age its manifest.

    The fixture exports carry September 2026 timestamps in their headers, so the
    run manifest's ``generated_utc`` is moved back to 2026-09-01.  Without that,
    the import validation in Phase 0 Task 6 would reject every fixture as older
    than the generated inputs.
    """
    run_dir = Path(run_dir)
    dest = run_dir / "deliverables" / "bem" / "export"
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for src in sorted(BEM_FIXTURES.glob(pattern)):
        shutil.copy2(src, dest / src.name)
        copied.append(src.name)
    if not copied:
        raise FileNotFoundError(f"no fixture export matches {pattern} in {BEM_FIXTURES}")
    _set_manifest_generated(run_dir, "2026-09-01T00:00:00Z")
    return dest


def _set_manifest_generated(run_dir: Path, stamp: str) -> None:
    man = run_dir / BEM_MANIFEST
    if not man.is_file():
        raise FileNotFoundError(f"the run has no BEM manifest at {man}")
    raw = json.loads(man.read_text(encoding="utf-8"))
    raw["generated_utc"] = stamp
    atomic_write(man, (json.dumps(raw, indent=2, sort_keys=True) + "\n")
                 .encode("utf-8"))


def pinch_sections_at(monkeypatch, station: float, factor: float,
                      half_width: float) -> None:
    """Squeeze the duct near one station, as a test-only hook.

    ``build_fold_candidate`` used to take ``contraction=`` to do this: the hook
    lived in production code only so a test could reach the geometry failure it
    names, so it lives here now (plan task 0.2).  The measurement under test is
    still the production one; only its input is pinched.
    """
    from hornflow.domain.geometry import rect_dims
    from hornflow.fold import evaluate as E

    original = E.sections_along

    def pinched(cl, m, aspect=None):
        s, S, sections = original(cl, m, aspect)
        for sec, si in zip(sections, s):
            if abs(float(si) - float(station)) <= float(half_width):
                sec.area *= float(factor)
                sec.width, sec.height = rect_dims(sec.area, sec.aspect)
        return s, S, sections

    monkeypatch.setattr(E, "sections_along", pinched)


@pytest.fixture
def pinch_sections(monkeypatch):
    """The pinch hook as a fixture; see :func:`pinch_sections_at`."""
    return lambda station, factor, half_width: pinch_sections_at(
        monkeypatch, station, factor, half_width)
