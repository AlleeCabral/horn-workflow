"""Two BEM imports at once must both answer (HORN-63).

`compare_figure` used `matplotlib.pyplot`, whose global figure state is not
thread-safe. The app is a `ThreadingHTTPServer`, so two imports run in two
threads; the second one corrupted the figure manager and answered 500.
"""

from __future__ import annotations

import threading
from pathlib import Path

from conftest import _actions, copy_exports

from hornflow import bem


def test_compare_figure_never_uses_the_global_pyplot_state():
    """The figure is built with the object-oriented API, not pyplot."""
    src = Path(bem.__file__).read_text(encoding="utf-8")
    block = src[src.index("def compare_figure"):src.index("def compare_md")]
    assert "import matplotlib.pyplot" not in block
    assert "plt." not in block
    assert "FigureCanvasAgg" in block


def test_imports_into_two_different_runs_both_answer(project, tmp_path):
    """matplotlib's mathtext parser is process-global, not per figure.

    The per-run lock only serializes one run; two runs still draw their
    semilogx tick labels at the same time, and that is what broke (HORN-63).
    """
    import shutil

    proj, run_id = project
    first = _actions(project)
    copy_exports(first.run_dir)
    proj2 = tmp_path / "proj2"
    shutil.copytree(proj, proj2)
    second = _actions((proj2, run_id))
    copy_exports(second.run_dir)

    answers, errors = [], []

    def one(actions):
        try:
            answers.append(actions.import_vips(run_id=run_id))
        except Exception as exc:               # noqa: BLE001 - reported below
            errors.append(exc)

    threads = ([threading.Thread(target=one, args=(first,)) for _ in range(2)]
               + [threading.Thread(target=one, args=(second,)) for _ in range(2)])
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors, errors
    assert len(answers) == 4
    for actions in (first, second):
        png = actions.run_dir / "deliverables" / "bem" / "compare.png"
        assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_two_concurrent_imports_both_answer_and_leave_a_readable_figure(project):
    proj, run_id = project
    a = _actions(project)
    copy_exports(a.run_dir)
    answers, errors = [], []

    def one():
        try:
            answers.append(a.import_vips(run_id=run_id))
        except Exception as exc:               # noqa: BLE001 - reported below
            errors.append(exc)

    threads = [threading.Thread(target=one) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors, errors
    assert len(answers) == 2
    for answer in answers:
        assert "notice" in answer and "state" in answer
    png = a.run_dir / "deliverables" / "bem" / "compare.png"
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
