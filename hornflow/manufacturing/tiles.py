"""Wall tiles: stiffness, first resonance and weight of each flat tile (HORN-162).

The build is a skeleton of frames at the section joints plus braces that split
each large wall into flat tiles (owner decision, 2026-12-10). A wall vibrates
like a plate between its supports, so every tile is judged on three numbers:

- its bending stiffness D (N m), from the material and the thickness;
- its first resonance, the (1, 1) mode of a plate simply supported on all four
  edges (Navier), with no air loading;
- its weight, against the heaviest piece limit (D8, 10 kg by default).

Simply supported edges are the conservative case: a tile clamped in a stiff
frame rings higher, a tile on a soft gasket sits close to this estimate. Air
loading lowers a real panel a little more. These are planning numbers; a tap
test on a sample tile decides.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

DEFAULT_BAND_HZ = (60.0, 200.0)     # the JBL brief's passband
DEFAULT_MAX_PIECE_KG = 10.0         # D8: transport.max_piece_mass_kg
DEFAULT_LATCH_SPACING_M = 0.20      # one latch per 0.2 m of tile edge
THROAT_LATCH_SPACING_M = 0.10       # the pressure is highest near the throat


@dataclass(frozen=True)
class WallMaterial:
    """A wall build-up: one solid sheet, or two skins on a light core.

    Moduli are an isotropic estimate. Plywood is stiffer along its face grain
    than across it; the value here sits between the two.
    """

    name: str
    thickness_mm: float
    modulus_pa: float
    density_kg_m3: float
    poisson: float = 0.30
    core_mm: float = 0.0
    core_density_kg_m3: float = 0.0

    @property
    def is_sandwich(self) -> bool:
        return self.core_mm > 0.0

    @property
    def total_mm(self) -> float:
        """Overall wall thickness: one sheet, or both skins plus the core."""
        if self.is_sandwich:
            return 2.0 * self.thickness_mm + self.core_mm
        return self.thickness_mm

    @property
    def stiffness_nm(self) -> float:
        """Bending stiffness D per unit width, in N m.

        A solid sheet: E h^3 / (12 (1 - nu^2)). A sandwich with thin skins:
        E t d^2 / (2 (1 - nu^2)), d the distance between the skin centres. The
        core carries no bending and its shear give is ignored, so a soft core
        reads a little stiffer here than it is.
        """
        e = self.modulus_pa / (1.0 - self.poisson ** 2)
        t = self.thickness_mm * 1e-3
        if self.is_sandwich:
            d = (self.core_mm + self.thickness_mm) * 1e-3
            return e * t * d * d / 2.0
        return e * t ** 3 / 12.0

    @property
    def mass_kg_m2(self) -> float:
        t = self.thickness_mm * 1e-3
        if self.is_sandwich:
            return 2.0 * t * self.density_kg_m3 + self.core_mm * 1e-3 * self.core_density_kg_m3
        return t * self.density_kg_m3


BIRCH_PLY_E = 8.0e9          # Pa, between face grain (about 10) and cross grain (about 5)
BIRCH_PLY_RHO = 680.0        # kg/m3

MATERIALS = {
    "birch-ply-9": WallMaterial("9 mm birch plywood", 9.0, BIRCH_PLY_E, BIRCH_PLY_RHO),
    "birch-ply-12": WallMaterial("12 mm birch plywood", 12.0, BIRCH_PLY_E, BIRCH_PLY_RHO),
    "birch-ply-15": WallMaterial("15 mm birch plywood", 15.0, BIRCH_PLY_E, BIRCH_PLY_RHO),
    "sandwich-ply3-xps15": WallMaterial(
        "3 mm plywood skins on 15 mm XPS", 3.0, BIRCH_PLY_E, BIRCH_PLY_RHO,
        core_mm=15.0, core_density_kg_m3=35.0),
    "polycarbonate-5": WallMaterial("5 mm polycarbonate", 5.0, 2.3e9, 1200.0, poisson=0.37),
}


def first_mode_hz(span_a_m: float, span_b_m: float, material: WallMaterial) -> float:
    """The (1, 1) mode of a rectangular plate simply supported on all edges.

    f = (pi / 2) (1 / a^2 + 1 / b^2) sqrt(D / m), m the mass per area.
    """
    a, b = float(span_a_m), float(span_b_m)
    if a <= 0.0 or b <= 0.0:
        raise ValueError(f"a tile needs two positive spans, got {a:g} m by {b:g} m")
    return (math.pi / 2.0) * (1.0 / a ** 2 + 1.0 / b ** 2) * math.sqrt(
        material.stiffness_nm / material.mass_kg_m2)


def band_verdict(f1_hz: float, band_hz=DEFAULT_BAND_HZ) -> str:
    """Where the first resonance falls against the passband."""
    low, high = band_hz
    if f1_hz > high:
        return "above band"
    if f1_hz >= low:
        return "in band"
    return "below band"


@dataclass
class TilePlan:
    """How one wall is split into tiles, and what each tile does."""

    material: str
    wall_width_m: float
    wall_length_m: float
    tiles: int
    tile_width_m: float
    tile_length_m: float
    stiffness_nm: float
    first_mode_hz: float
    tile_mass_kg: float
    verdict: str
    brace_positions_m: list = field(default_factory=list)
    gasket_length_m: float = 0.0
    latches: int = 0
    reasons: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.reasons


def plan_wall(width_m: float, length_m: float, material: WallMaterial | str, *,
              band_hz=DEFAULT_BAND_HZ, max_piece_kg: float = DEFAULT_MAX_PIECE_KG,
              max_tiles: int = 6, near_throat: bool = False,
              latch_spacing_m: float | None = None) -> TilePlan:
    """Split one wall into the fewest tiles whose first mode clears the band.

    The wall is ``width_m`` across the duct and ``length_m`` along the path.
    Braces run across it, so every tile is the full width and an equal share of
    the length. The plan takes the smallest tile count, up to ``max_tiles``,
    whose tiles ring above the band and weigh at most ``max_piece_kg``; when no
    count gets there it keeps the stiffest one and says why.
    """
    if isinstance(material, str):
        material = MATERIALS[material]
    width, length = float(width_m), float(length_m)
    if width <= 0.0 or length <= 0.0:
        raise ValueError(f"a wall needs two positive sizes, got {width:g} m by {length:g} m")
    if max_tiles < 1:
        raise ValueError("max_tiles must be at least 1")

    chosen = None
    for count in range(1, int(max_tiles) + 1):
        tile_length = length / count
        f1 = first_mode_hz(width, tile_length, material)
        mass = width * tile_length * material.mass_kg_m2
        chosen = (count, tile_length, f1, mass)
        if band_verdict(f1, band_hz) == "above band" and mass <= max_piece_kg:
            break

    count, tile_length, f1, mass = chosen
    verdict = band_verdict(f1, band_hz)
    spacing = float(latch_spacing_m or (THROAT_LATCH_SPACING_M if near_throat
                                        else DEFAULT_LATCH_SPACING_M))
    gasket = count * 2.0 * (width + tile_length)
    latches = count * math.ceil(2.0 * (width + tile_length) / spacing)

    reasons = []
    if verdict != "above band":
        reasons.append(
            f"the first resonance is {f1:.0f} Hz, {verdict} {band_hz[0]:.0f} to "
            f"{band_hz[1]:.0f} Hz even with {count} tiles: choose a stiffer wall or "
            f"allow more tiles")
    if mass > max_piece_kg:
        reasons.append(f"a tile weighs {mass:.1f} kg, over the {max_piece_kg:g} kg "
                       f"piece limit")

    return TilePlan(
        material=material.name, wall_width_m=width, wall_length_m=length,
        tiles=count, tile_width_m=width, tile_length_m=tile_length,
        stiffness_nm=material.stiffness_nm, first_mode_hz=f1, tile_mass_kg=mass,
        verdict=verdict,
        brace_positions_m=[round(tile_length * i, 4) for i in range(1, count)],
        gasket_length_m=gasket, latches=latches, reasons=reasons)
