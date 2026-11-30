"""What "relative" means in a generated file.

Two conventions, and every writer picks one on purpose:

* **run-relative** (``inputs/definition.yaml``, ``deliverables/report.md``): a path
  inside the run folder, so the folder can be moved, zipped or copied.  This is what
  :func:`hornflow.io.state_store.run_input_path` and the BEM manifest use.
* **project-relative** (``runs/<id>/deliverables/bem/export``): a path as typed at
  the project root, which is the folder a person runs ``python3 -m hornflow.*``
  from.  Only a pasted command uses this, because it has to work when it is pasted.

Nothing here writes an absolute path: a run that cannot be replayed from its own
folder is the defect HORN-66 closed, and the GUI-required import command that named
run-relative paths was the one that survived it (whole-phase review, item 2).
"""

from __future__ import annotations

import os
from pathlib import Path


def project_rel(path, start) -> str | None:
    """``path`` as it reads from ``start``, the project root a command is run at.

    ``start`` is required and is the project root (the folder that holds ``runs/``
    and ``params/``), never the process folder: a run started from another folder
    used to record a path climbing out to the caller's home folder, because the
    default was ``Path.cwd()`` (HORN-90).  The result is relative (``..`` is allowed
    and honest), never absolute, so it carries no machine's home directory.
    """
    if path is None:
        return None
    origin = Path(start)
    try:
        return Path(os.path.relpath(Path(path), origin)).as_posix()
    except ValueError:            # another drive on Windows: the name is all we have
        return Path(path).name
