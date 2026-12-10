"""The 3-D validation oracles, one module each (HORN-194).

* ``common``: the constants, the 1-D reference and one graded solve, shared by all
* ``harness``: the D1 checks (convergence, wall sensitivity, the solver check)
* ``pipe``, ``piston``, ``sphere``, ``cap``, ``monopole``: the exact oracles, every
  one a problem with a closed-form answer, which is why a case is judged with no
  reference at all (ADR-0018)

``hornflow.bem_validate`` is the facade that re-exports all of this and keeps the
command line, so nothing outside this package imports a module directly.
"""

from __future__ import annotations

from . import cap, common, harness, monopole, pipe, piston, sphere  # noqa: F401

__all__ = ["cap", "common", "harness", "monopole", "pipe", "piston", "sphere"]
