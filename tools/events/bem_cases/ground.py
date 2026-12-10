"""The 3.8 ground case: one body on the ground and free-standing (ADR-0018).

One case lives here: ``ground-3.8``, which records rather than passes or fails.
"""

from __future__ import annotations

from .common import Case, _band, _jbl_body, _jbl_params


def frequencies() -> list:
    """The 24 reference frequencies."""
    return _band()


def point(case: str, frequency: float, adapter) -> dict:
    """One frequency: the same body with and without the ground image.

    The 1-D values of the same design travel with the point, so collect can load the
    driver network on all 24 frequencies at once instead of inventing a drive per job.
    """
    from hornflow import bem_validate as bv
    from hornflow import mesh as meshmod

    params, body, mic = _jbl_body()
    sim = params.simulation
    free = adapter.exterior_response(body, frequency=float(frequency), c=sim.c, rho=sim.rho,
                                     points=mic)
    ground = adapter.exterior_response(meshmod.ground_image_mesh(body),
                                       frequency=float(frequency), c=sim.c, rho=sim.rho,
                                       points=mic)
    z_1d, pq_1d = bv._one_dimensional([float(frequency)])
    z_free, p_free = complex(free[0]), complex(free[1][0])
    z_ground, p_ground = complex(ground[0]), complex(ground[1][0])
    return {"z": z_ground, "p": p_ground, "elements": len(body.tris),
            "extra": {"free_z_re": z_free.real, "free_z_im": z_free.imag,
                      "free_p_re": p_free.real, "free_p_im": p_free.imag,
                      "z_1d_re": complex(z_1d[0]).real,
                      "z_1d_im": complex(z_1d[0]).imag,
                      "pq_1d": float(pq_1d[0])}}


def judge(case: str, points: list) -> tuple:
    """Ground against free, and the 3-D ground against the 1-D model, on one drive."""
    import numpy as np

    from hornflow import bem_validate as bv
    from hornflow.physics import oracles
    from hornflow.physics.solvers.webster import WebsterSolver

    frequencies = [p["frequency"] for p in points]

    def series(real: str, imag: str) -> list:
        return [complex(p[real], p[imag]) for p in points]

    # The configuration mounts the 1-D model on half space, so the coupling the stage
    # uses is the 2 pi one; the difference between ground and free is read on it.
    spl_ground = bv.finish_at(frequencies, series("z_re", "z_im"),
                              series("p_re", "p_im"), half_space=True)["spl_db"]
    spl_free = bv.finish_at(frequencies, series("free_z_re", "free_z_im"),
                            series("free_p_re", "free_p_im"),
                            half_space=True)["spl_db"]
    one_d = WebsterSolver(_jbl_params()).solve()
    spl_one_d = np.interp(frequencies, np.asarray(one_d.frequency_hz, dtype=float),
                          np.asarray(one_d.spl_db, dtype=float))
    difference = [float(g) - float(f) for g, f in zip(spl_ground, spl_free)]
    against = [float(g) - float(w) for g, w in zip(spl_ground, spl_one_d)]
    worst = max(range(len(against)), key=lambda index: abs(against[index]))
    above = max(range(len(against)), key=lambda index: against[index])
    result = {"points": len(points),
              "mean_spl_diff_db": round(sum(difference) / len(difference), 2),
              "worst_spl_diff_db": round(max(abs(v) for v in difference), 2),
              "offset_mean_db": round(sum(against) / len(against), 2),
              "offset_worst_db": round(abs(against[worst]), 2),
              "offset_worst_frequency": frequencies[worst],
              "furthest_above_frequency": frequencies[above],
              "furthest_above_db": round(against[above], 2),
              "one_d_baseline": "the configured 1-D model (half_space on), the stage's own",
              "badge": oracles.badge()}
    rows = [(f"{frequency:g}",
             f"ground {float(g):.2f} dB, free {float(f):.2f} dB, 1-D {float(w):.2f} dB",
             point_row)
            for frequency, g, f, w, point_row
            in zip(frequencies, spl_ground, spl_free, spl_one_d, points)]
    return "recorded", result, rows


CASES = {"ground-3.8": Case(name="ground-3.8", oracle="harness", frequencies=frequencies,
                            point=point, judge=judge)}
