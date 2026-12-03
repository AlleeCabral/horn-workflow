"""The portable build as a manufacturing variant (D14)."""

from __future__ import annotations

from dataclasses import asdict

from ...domain.ids import stable_id
from ..base import ManufacturingVariant
from ..plywood import PLY_DENSITY
from . import pieces

PANEL_DENSITY = {"polycarbonate_uv": 1200.0, "birch_ply": PLY_DENSITY}


class PortableTransformer:
    method = "portable"

    def transform(self, candidate, cfg: dict) -> ManufacturingVariant:
        cfg = dict(cfg or {})
        master = cfg.get("master")
        family = str(getattr(candidate, "family", "straight"))
        fold_id = str(getattr(candidate, "fold_id", ""))
        candidate_id = str(getattr(candidate, "master_id", ""))
        if family != "straight":
            vid = stable_id("mfg", {"method": self.method, "fold": fold_id,
                                    "family": family})
            return ManufacturingVariant(
                variant_id=vid, method=self.method, candidate_id=candidate_id,
                fold_id=fold_id, valid=False,
                warnings=[f"portable horn needs a straight master: {family} is folded"])

        split_mm = cfg.get("split_mm")
        split_m = (float(split_mm) * 1e-3 if split_mm is not None
                   else 0.5 * float(master.length))
        variant = str(cfg.get("variant", "ls"))
        parts = pieces.mouth_pieces(master, split_m, variant)
        thickness = float(cfg.get("panel_thickness_mm", 5.0))
        material = str(cfg.get("panel_material", "polycarbonate_uv"))
        density = PANEL_DENSITY.get(material, PANEL_DENSITY["polycarbonate_uv"])
        area = sum(part.area_m2 for part in parts)
        mass = area * thickness * 1e-3 * density

        vid = stable_id("mfg", {"method": self.method, "fold": fold_id,
                                "variant": variant,
                                "split_mm": round(split_m * 1e3, 1)})
        metrics = {
            "variant": variant,
            "split_mm": round(split_m * 1e3, 1),
            "piece_count": len(parts),
            "piece_area_m2": float(area),
            "sheet_thickness_mm": thickness,
            "panel_material": material,
            "sheet_mass_kg": float(mass),
            "note": "ribs not included",
        }
        return ManufacturingVariant(
            variant_id=vid, method=self.method, candidate_id=candidate_id,
            fold_id=fold_id, valid=bool(getattr(candidate, "valid", True)),
            metrics=metrics, deviations={"area_law_rms": 0.0},
            panels=[asdict(part) for part in parts], warnings=[], artifacts={})

    def exports(self, variant: ManufacturingVariant) -> dict:
        return dict(variant.artifacts)
