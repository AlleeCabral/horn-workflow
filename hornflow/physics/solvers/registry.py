"""The 3-D solver registry: one place that knows what can solve and what cannot.

Stage 10 asks the registry, not a hardcoded class (audit B9).  A backend is a
factory ``params -> solver``; the solver answers ``solve(master=..., candidate=...,
frequencies=...)`` with a ``SimulationRun``.  ``bempp`` is registered lazily, so
importing the registry never imports numba or the BEM stack.

When a backend cannot be built the registry says why in the record the stage
writes: ``skipped: solver unavailable`` and the install line, never a silent pass
(plan Global Constraints: a skipped BEM test is not a pass).
"""

from __future__ import annotations

import importlib.util

INSTALL_HINT = "pip install -r requirements-optional.txt   (bempp-cl==0.4.2)"
DEFAULT = "bempp"

_FACTORIES: dict = {}


def register(name: str, factory) -> None:
    """Register a solver factory ``params -> solver`` under ``name``."""
    _FACTORIES[str(name)] = factory


def registered() -> list:
    return sorted(_FACTORIES)


def _bempp_factory(params):
    from .bempp import BemppSolver

    return BemppSolver(params)


register("bempp", _bempp_factory)


def bempp_installed() -> bool:
    return importlib.util.find_spec("bempp_cl") is not None


def available(name: str = DEFAULT) -> bool:
    if name not in _FACTORIES:
        return False
    if name == "bempp":
        return bempp_installed() and importlib.util.find_spec(
            "hornflow.physics.solvers.bempp") is not None
    return True


def create(name: str, params):
    if name not in _FACTORIES:
        raise KeyError(f"no 3-D solver registered as {name!r}; have {registered()}")
    return _FACTORIES[name](params)


def skip_record(detail: str = "") -> dict:
    return {"status": "skipped", "reason": "solver unavailable",
            "detail": detail or "bempp-cl is not installed",
            "install": INSTALL_HINT}


def choose(params, name: str = None) -> tuple:
    """Return ``(solver, None)`` or ``(None, skip_record)``."""
    name = name or DEFAULT
    if not available(name):
        if name == "bempp" and not bempp_installed():
            return None, skip_record("bempp-cl is not installed")
        if name == "bempp":
            return None, skip_record("the bempp adapter is not present")
        return None, skip_record(f"no solver registered as {name!r}")
    return create(name, params), None


def solve(params, *, master, candidate, frequencies=None, name: str = None,
          **solver_kw):
    """Run the chosen solver; ``(run, None)`` or ``(None, skip_record)``."""
    solver, skipped = choose(params, name)
    if solver is None:
        return None, skipped
    kwargs = {"master": master, "candidate": candidate, **solver_kw}
    if frequencies is not None:
        kwargs["frequencies"] = frequencies
    return solver.solve(**kwargs), None
