"""The piston oracle's face mean is area weighted over DP0 elements (HORN-155).

Run:  python3 -m pytest tests/test_piston_face_mean.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hornflow.physics.solvers.bempp import area_weighted_mean            # noqa: E402


def test_the_piston_face_mean_weights_each_element_by_area():
    """A lip value must not count like a full element."""
    assert area_weighted_mean([10.0, 0.0], [1.0, 3.0]) == 2.5
    assert area_weighted_mean([10.0, 0.0], [1.0, 1.0]) == 5.0
