"""The brief: the user's answers, validated, then frozen into a definition file.

Two artifacts, both inside the project root:

* ``.hornflow/brief.draft.yaml`` - the editable draft (what the user typed);
* ``.hornflow/brief.yaml`` - the frozen record (revision, input hash, timestamp);
* ``.hornflow/generated/<slug>.yaml`` - the definition file the pipeline loads.

The frozen definition is **verified by loading it** with the real
``config.load()`` before it is accepted, so a frozen brief can never produce a
definition the pipeline would reject.  Nothing here writes ``state.json``: the
brief is an input, and only the pipeline writes run state.
"""

from __future__ import annotations

import datetime as _dt
import math
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import yaml

from .. import advise, config
from ..io.artifacts import atomic_write

BRIEF_DIR = ".hornflow"
DRAFT_NAME = "brief.draft.yaml"
FROZEN_NAME = "brief.yaml"
GENERATED_DIR = "generated"

# The mouth criterion the brief sizes a horn to: k*rm at the cut-off.  It is the
# shipped JBL horn's own target (0.81; the paper's window is 0.7 to 1.0), so the
# brief reproduces that design when the speaker is the JBL's.  advise.run keeps
# its own 0.7 default: this is the brief's choice, not the advisor's.
BIEF_K_MIN = 0.81

# The solid angle the mouth radiates into, per boundary answer: free space in the
# open, half space on the floor, quarter space on the floor against one wall
# (wall = floor + one wall), eighth space in a corner (floor + two walls).  An
# answer the table does not have leaves the definition's own default (2*pi).
BOUNDARY_SOLID_ANGLE = {"free": 4.0 * math.pi, "floor": 2.0 * math.pi,
                        "wall": math.pi, "corner": math.pi / 2.0}


# --------------------------------------------------------------------------- #
#  the field rules - one table, used by save-draft and by freeze
# --------------------------------------------------------------------------- #
# kind: "number" (with an inclusive range) or "enum" (closed list) or "text"
# or "pair" (two finite numbers in the range, e.g. a width x depth in metres).
FIELD_RULES: dict = {
    "deployment": ("text", None),
    "boundary": ("enum", ("free", "floor", "wall", "corner")),
    "operating_orientation": ("enum", ("upright", "on_side", "inverted")),
    "transport_orientation": ("enum", ("upright", "on_side", "any")),
    "manufacturer": ("text", None),
    "model": ("text", None),
    "data_source": ("enum", ("measured", "datasheet", "estimated")),
    "ts_set": ("text", None),
    # The six numbers a data sheet gives (free air).  Optional as a set: a model
    # in params/drivers/ needs none of them, and a model that is not there needs
    # all six - `_driver_block` refuses a partial set rather than guessing.
    "ts_fs_hz": ("number", (5.0, 1000.0)),
    "ts_qes": ("number", (0.05, 50.0)),
    "ts_qms": ("number", (0.2, 100.0)),
    "ts_vas_l": ("number", (0.1, 5000.0)),
    "ts_sd_cm2": ("number", (10.0, 5000.0)),
    "ts_re_ohm": ("number", (0.1, 100.0)),
    "Xmax": ("number", (0.01, 200.0)),
    "xmax_convention": ("enum", ("one-way", "peak-to-peak", "one_way_peak",
                                 "peak_to_peak")),
    "thermal_power_w": ("number", (1.0, 100000.0)),
    "min_safe_impedance_ohm": ("number", (0.1, 100.0)),
    "f_min_hz": ("number", (5.0, 1000.0)),
    "f_max_hz": ("number", (5.0, 2000.0)),
    "spl_continuous_db": ("number", (60.0, 160.0)),
    "measurement_distance_m": ("number", (0.25, 100.0)),
    "max_width_mm": ("number", (50.0, 10000.0)),
    "max_height_mm": ("number", (50.0, 10000.0)),
    "max_depth_mm": ("number", (50.0, 10000.0)),
    "max_external_volume_m3": ("number", (0.001, 100.0)),
    "max_mass_kg": ("number", (0.1, 2000.0)),
    "method": ("enum", ("print", "plywood", "either")),
    # The 3-D stage is a choice, not a default: it costs minutes per run.
    # "yes" is what the app's Run 3-D check button and the CLI's --run-3d set.
    "run_3d": ("enum", ("yes", "no")),
    # Which of the fold's own axes is vertical (domain.orientation); absent means
    # "derive it from the fold", which is the D10 assumption.
    "placement.up_axis": ("enum", ("x", "y", "z")),
    # The floor the event map draws on: width x depth, two positive metres.
    # strict: a string, a negative or a third number is a field error, never
    # coerced (Phase 3 review, should-fix 8).
    "dance_floor_m": ("pair", (0.5, 200.0)),
}


@dataclass
class BriefValidation:
    ok: bool
    errors: dict          # field key -> message
    warnings: list

    def to_dict(self) -> dict:
        return {"ok": self.ok, "field_errors": self.errors,
                "warnings": list(self.warnings)}


def slugify(text: str, fallback: str = "brief") -> str:
    s = re.sub(r"[^a-z0-9]+", "_", str(text or "").strip().lower()).strip("_")
    return s[:60] or fallback


def validate_values(values: dict) -> BriefValidation:
    """Per-field type/range/enum checks plus the two cross-field rules."""
    errors: dict = {}
    warnings: list = []
    for key, value in (values or {}).items():
        if key not in FIELD_RULES:
            errors[key] = "unknown field"
            continue
        if value is None or value == "":
            continue                     # absence is the model's business, not ours
        kind, spec = FIELD_RULES[key]
        if kind == "number":
            try:
                num = float(value)
            except (TypeError, ValueError):
                errors[key] = "must be a number"
                continue
            if not math.isfinite(num):
                errors[key] = "must be a finite number"
                continue
            lo, hi = spec
            if not (lo <= num <= hi):
                errors[key] = f"must be between {lo:g} and {hi:g}"
        elif kind == "enum":
            if str(value) not in spec:
                errors[key] = "must be one of: " + " / ".join(spec)
        elif kind == "text":
            if not isinstance(value, (str, int, float)) or str(value).strip() == "":
                errors[key] = "must be text"
        elif kind == "pair":
            lo, hi = spec
            pair = value if isinstance(value, (list, tuple)) else None
            if pair is None or len(pair) != 2:
                errors[key] = "must be two numbers"
                continue
            numbers = []
            for part in pair:
                if isinstance(part, bool) or not isinstance(part, (int, float)):
                    numbers = []
                    break
                numbers.append(float(part))
            if not numbers:
                errors[key] = "must be two numbers, not text"
                continue
            if not all(math.isfinite(n) and lo <= n <= hi for n in numbers):
                errors[key] = f"both must be between {lo:g} and {hi:g}"

    f_lo, f_hi = values.get("f_min_hz"), values.get("f_max_hz")
    if f_lo not in (None, "") and f_hi not in (None, ""):
        try:
            if float(f_lo) >= float(f_hi):
                errors["f_max_hz"] = "must be above the lowest required frequency"
        except (TypeError, ValueError):
            pass
    xc = values.get("xmax_convention")
    if xc in ("peak-to-peak", "peak_to_peak"):
        warnings.append("Xmax declared peak-to-peak: the limit is halved to compare "
                        "with one-way peak travel.")
    return BriefValidation(ok=not errors, errors=errors, warnings=warnings)


# --------------------------------------------------------------------------- #
#  the driver a data sheet describes
# --------------------------------------------------------------------------- #
# The six numbers a beginner has on the sheet, and the name each one is called
# there.  FIELD_LABELS in the view carries the long name for the screen.
TS_FIELDS = ("ts_fs_hz", "ts_qes", "ts_qms", "ts_vas_l", "ts_sd_cm2", "ts_re_ohm")
TS_NAMES = {"ts_fs_hz": "Fs", "ts_qes": "Qes", "ts_qms": "Qms",
            "ts_vas_l": "Vas", "ts_sd_cm2": "Sd", "ts_re_ohm": "Re"}


def driver_from_ts(ts: dict) -> dict:
    """The lumped driver the six data-sheet numbers describe, in driver-file units.

    Each line inverts one property of :class:`hornflow.config.Driver`: ``Vas``,
    ``fs``, ``Qms`` and ``Qes``.  The constants are the driver model's own
    (rho 1.205 kg/m3, c 343 m/s), so a driver read back through ``config.load``
    gives the numbers it was built from.
    Units are the driver YAML's: Sd cm^2, Mms g, Cms m/N, Rms N s/m, Bl T m, Re ohm.
    """
    fs = float(ts["ts_fs_hz"])
    qes, qms = float(ts["ts_qes"]), float(ts["ts_qms"])
    vas_m3 = float(ts["ts_vas_l"]) * 1e-3
    sd_cm2 = float(ts["ts_sd_cm2"])
    sd_m2 = sd_cm2 * 1e-4
    re = float(ts["ts_re_ohm"])
    cms = vas_m3 / (1.205 * 343.0 ** 2 * sd_m2 ** 2)
    mms = 1.0 / ((2.0 * math.pi * fs) ** 2 * cms)
    rms = 2.0 * math.pi * fs * mms / qms
    bl = math.sqrt(2.0 * math.pi * fs * mms * re / qes)
    return {"Sd": sd_cm2, "Mms": mms * 1e3, "Cms": cms, "Rms": rms,
            "Bl": bl, "Re": re}


# --------------------------------------------------------------------------- #
#  the store
# --------------------------------------------------------------------------- #
class BriefStore:
    """Load / save / freeze the brief, constrained to one project root."""

    def __init__(self, project_root, base_definition=None, definitions_dir=None):
        self.root = Path(project_root).resolve()
        self.dir = self.root / BRIEF_DIR
        self.generated = self.dir / GENERATED_DIR
        self.definitions_dir = Path(definitions_dir) if definitions_dir else \
            self.root / "params"
        if base_definition is not None:
            self.base_definition = Path(base_definition).resolve()
            return
        cands = self.definition_choices()
        if not cands:
            raise FileNotFoundError(
                f"no definition file (*.yaml) under {self.definitions_dir}")
        # Two definitions and no run on screen: do not guess by file name.  Building
        # from the alphabetically first one whatever the page showed would make the
        # brief a different horn (audit U1).
        self.base_definition = cands[0] if len(cands) == 1 else None

    def definition_choices(self) -> list:
        """Every definition the brief may start from, alphabetically resolved."""
        return [p.resolve() for p in sorted(self.definitions_dir.glob("*.yaml"))
                if p.name != DRAFT_NAME]

    def generated_path(self):
        """The definition the last freeze wrote, or ``None`` before the first one."""
        rel = self._read_yaml(self.dir / FROZEN_NAME).get("definition")
        return (self.root / rel) if rel else None

    # ------------------------------------------------------------------ io
    def _read_yaml(self, path: Path) -> dict:
        if not path.is_file():
            return {}
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return data if isinstance(data, dict) else {}

    def _write_yaml(self, path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=88)
        atomic_write(path, text.encode("utf-8"))

    def draft(self) -> dict:
        """``{"values", "revision", "input_hash", "frozen_utc", "definition"}``

        The values are the **draft overlaid on the frozen record**, so the current
        brief is always the latest known set whether the user has typed anything
        since freezing or not.
        """
        raw = self._read_yaml(self.dir / DRAFT_NAME)
        frozen = self._read_yaml(self.dir / FROZEN_NAME)
        values = dict(frozen.get("values") or {})
        values.update(raw.get("values") or {})
        return {"values": values,
                "revision": frozen.get("revision"),
                "input_hash": frozen.get("input_hash"),
                "frozen_utc": frozen.get("frozen_utc"),
                "definition": frozen.get("definition"),
                # the frozen record's own warnings: they outlive the freeze response
                "warnings": list(frozen.get("warnings") or [])}

    def save_draft(self, values: dict) -> dict:
        values = {k: v for k, v in (values or {}).items() if v not in (None, "")}
        check = validate_values(values)
        if not check.ok:
            return {"ok": False, "field_errors": check.errors,
                    "warnings": check.warnings}
        current = self.draft()["values"]
        current.update(values)
        self._write_yaml(self.dir / DRAFT_NAME,
                         {"schema": "hornflow-brief-draft/1", "values": current})
        return {"ok": True, "field_errors": {}, "warnings": check.warnings,
                "values": current}

    # -------------------------------------------------------------- helpers
    def available_drivers(self) -> list:
        base = self.definitions_dir / "drivers"
        return sorted(p.name for p in base.glob("*.yaml")) if base.is_dir() else []

    def resolve_driver(self, model, manufacturer=None):
        """Find a driver file from the brief's model/manufacturer text.

        Matching is deliberately forgiving (normalised substring either way) but
        never invented: no match returns ``None`` and the base definition's driver
        is kept, with a warning.
        """
        def norm(s):
            return re.sub(r"[^a-z0-9]", "", str(s or "").lower())

        want = norm(model)
        if not want:
            return None
        base = self.definitions_dir / "drivers"
        if not base.is_dir():
            return None
        for path in sorted(base.glob("*.yaml")):
            raw = self._read_yaml(path)
            name = raw.get("name")
            hay = norm(f"{path.stem} {name or ''} {manufacturer or ''}")
            if want in hay or norm(name) and norm(name) in want:
                return path.resolve()
        # last resort: does the normalised model appear in a filename?
        for path in sorted(base.glob("*.yaml")):
            if want in norm(path.stem) or norm(path.stem) in want:
                return path.resolve()
        return None

    def _relative(self, path) -> str | None:
        """The path under the project, or ``None`` when it is outside it (HORN-88)."""
        try:
            return str(Path(path).resolve().relative_to(self.root))
        except ValueError:
            return None

    def definitions(self) -> list:
        """The allow-list of definitions a run may use (names only, never paths)."""
        out = []
        for p in sorted(self.definitions_dir.glob("*.yaml")):
            if p.name == DRAFT_NAME:
                continue
            out.append({"name": p.name, "path": self._relative(p)})
        for p in sorted(self.generated.glob("*.yaml")):
            # A variant's driver copy sits beside it, but it is not a definition
            # a run may start from (review of HORN-56).  Only the copy's own
            # suffix is skipped: a user definition named `something-driver.yaml`
            # stays listed (HORN-73).
            if p.stem.endswith(".driver"):
                continue
            out.append({"name": p.name, "path": self._relative(p),
                        "generated": True})
        return out

    # ----------------------------------------------------------------- freeze
    def write_variant(self, source_definition, overrides, *, parent_run_id,
                      drop=(), stamps=None) -> Path:
        """Write a run's snapshot with ``overrides`` applied, as a new definition.

        The variant is self-contained: the driver the source names is copied
        beside the variant under a name of its own, so a definition never reads
        outside its folder and never holds an absolute path.  A ``{file: ...}``
        mapping keeps its inline values; only ``file`` is replaced.  The name is
        claimed with an exclusive create, so two tabs never write the same file,
        and a variant that does not load leaves nothing behind (Phase 1 Task 7,
        review of HORN-56).
        """
        source = Path(source_definition)
        raw = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise ValueError(f"{source.name} is not a definition mapping")
        if overrides is not None and not isinstance(overrides, dict):
            raise ValueError("overrides must be a mapping of slider name to value")
        raw = config.apply_overrides(raw, dict(overrides or {}))
        for dotted in drop or ():
            parts = str(dotted).split(".")
            node = raw
            for part in parts[:-1]:
                node = node.get(part) if isinstance(node, dict) else None
                if node is None:
                    break
            if isinstance(node, dict):
                node.pop(parts[-1], None)
        slug = slugify((raw.get("meta") or {}).get("project") or "variant",
                       fallback="variant")
        self.generated.mkdir(parents=True, exist_ok=True)
        path, n = self._reserve_variant(slug)
        copied = []
        try:
            driver = raw.get("driver")
            reference = driver.get("file") if isinstance(driver, dict) else driver
            beside = config.driver_path(source) if reference else None
            if beside is not None and beside.is_file():
                driver_name = f"{slug}-v{n}.driver{beside.suffix or '.yaml'}"
                shutil.copyfile(beside, self.generated / driver_name)
                copied.append(driver_name)
                if isinstance(driver, dict):
                    raw["driver"] = dict(driver, file=driver_name)
                else:
                    raw["driver"] = driver_name
            raw["variant"] = {"parent_run_id": str(parent_run_id),
                              "overrides": dict(overrides or {})}
            # The moment the owner saved this variant: a saved fold is the design
            # from then on, and the header prints the day it was saved (ADR-0019).
            raw["variant"].update(dict(stamps or {}))
            self._write_yaml(path, raw)
            config.load(path)
        except BaseException:
            path.unlink(missing_ok=True)
            for name in copied:
                (self.generated / name).unlink(missing_ok=True)
            raise
        return path

    def _reserve_variant(self, slug: str):
        """Claim ``<slug>-v<n>.yaml`` with an exclusive create, and return it.

        The exists-then-write loop let two tabs choose the same ``n`` and the
        later write replaced the earlier variant (review of HORN-56).
        """
        n = 1
        while True:
            path = self.generated / f"{slug}-v{n}.yaml"
            try:
                with path.open("x", encoding="utf-8"):
                    return path, n
            except FileExistsError:
                n += 1

    def limits(self, values: dict) -> dict:
        """The pipeline limits implied by the brief (only what maps cleanly)."""
        out = {}
        z = values.get("min_safe_impedance_ohm")
        if z not in (None, ""):
            out["min_safe_impedance_ohm"] = float(z)
        vol = values.get("max_external_volume_m3")
        if vol in (None, ""):
            w, h, d = (values.get("max_width_mm"), values.get("max_height_mm"),
                       values.get("max_depth_mm"))
            if None not in (w, h, d) and "" not in (w, h, d):
                vol = float(w) * float(h) * float(d) / 1e9      # mm^3 -> m^3
        if vol not in (None, ""):
            out["max_external_volume_m3"] = float(vol)
        depth = values.get("max_depth_mm")
        if depth not in (None, ""):
            # The depth budget bounds the finished horn's outside (HORN-41) and,
            # since HORN-261, sizes the horn itself (_size_horn): the path length
            # it sets is this budget, and a fold that sticks out further is refused.
            out["max_outside_depth_mm"] = float(depth)
        run_3d = values.get("run_3d")
        if run_3d not in (None, ""):
            out["run_3d"] = str(run_3d).strip().lower() == "yes"
        up_axis = values.get("placement.up_axis")
        if up_axis not in (None, ""):
            out["up_axis"] = str(up_axis).strip().lower()
        return out

    def _base_driver_file(self):
        """The driver file the base definition names, resolved, or None."""
        path = config.driver_path(self.base_definition)
        return path.resolve() if path is not None else None

    def _library_drivers(self) -> list:
        """The driver names a model may match in this project (file stems)."""
        folder = self.definitions_dir / "drivers"
        return sorted(p.stem for p in folder.glob("*.yaml")) if folder.is_dir() else []

    def _write_ts_driver(self, ts: dict, values: dict, warnings: list, applied: dict,
                         *, slug: str, revision: int, base_driver) -> str:
        """Write the driver the six T/S numbers describe, beside the definition.

        The rear chamber (``rear_volume`` and its loss ``rear_q``) is what the
        horn was designed around, so it is copied from the driver the base
        definition names; nothing else is.  ``Fr`` is left out on purpose: it is a
        measured cross-check for the old driver and would be reported as a
        discrepancy against this one.  Returns the file name to put in the
        definition - relative, so the two files travel together.
        """
        driver = driver_from_ts(ts)
        driver["name"] = slugify(values.get("model") or "driver", fallback="driver")
        copied = []
        if base_driver is not None and Path(base_driver).is_file():
            found = self._read_yaml(Path(base_driver))
            for key in ("rear_volume", "rear_q"):
                if key in found:
                    driver[key] = found[key]
                    copied.append(key)
        if "rear_volume" not in driver:
            warnings.append(
                "the base definition's driver has no rear chamber volume, so the "
                "sealed back chamber behind this speaker is 0 L")
        elif copied:
            warnings.append(
                f"the rear chamber ({float(driver['rear_volume']) / 1000:g} L) was "
                "copied from the base driver, not derived from your speaker")
        name = f"{slug}-r{revision}.driver.yaml"
        self.generated.mkdir(parents=True, exist_ok=True)
        self._write_yaml(self.generated / name, driver)
        applied["driver.from_ts"] = {
            **{key: float(ts[key]) for key in TS_FIELDS},
            "derived": {key: driver[key] for key in ("Mms", "Cms", "Rms", "Bl")},
            "copied_from_base": copied,
        }
        return name

    def _driver_block(self, raw: dict, values: dict, warnings: list, applied: dict,
                      *, slug: str = "brief", revision: int = 1) -> dict:
        """Put the brief's driver into the definition; return field errors, if any.

        Three cases, in this order:

        * the six T/S numbers are all given: the driver is built from them and
          written beside the definition, so the horn is the one this speaker
          needs and not the base definition's;
        * the model names a driver in ``params/drivers/``: that file is used, with
          the brief's Xmax laid over it, as before this entry existed;
        * neither: the freeze is refused.  Keeping the base definition's driver
          would design a horn for another speaker and only warn once, in a note
          the next page load forgets.

        The horn geometry is sized next, by ``_size_horn``: the throat follows
        this speaker's Sd and the cut-off and length follow the depth budget.
        """
        d = raw.get("driver")
        if isinstance(d, dict):
            overrides = {k: v for k, v in d.items() if k != "file"}
        else:
            overrides = {}
        ts = {key: values.get(key) for key in TS_FIELDS}
        given = [key for key in TS_FIELDS if ts[key] not in (None, "")]
        found = (self.resolve_driver(values["model"], values.get("manufacturer"))
                 if values.get("model") else None)
        if len(given) == len(TS_FIELDS):
            target = self._write_ts_driver(ts, values, warnings, applied,
                                           slug=slug, revision=revision,
                                           base_driver=self._base_driver_file())
            if found is not None:
                warnings.append(
                    f"the six T/S numbers were used instead of the library driver "
                    f"{Path(found).name}; the horn keeps the base definition's "
                    "geometry")
        elif found is not None:
            target = str(Path(found).resolve())
            if given:
                warnings.append(
                    f"only {len(given)} of the six T/S numbers were given, so the "
                    f"library driver {Path(found).name} is used; fill all six to "
                    "replace it")
        else:
            missing = [TS_NAMES[key] for key in TS_FIELDS if key not in given]
            library = self._library_drivers()
            hint = ", ".join(library) if library \
                else "none in this project's params/drivers/"
            return {"driver": (
                f"no driver in the library matches {values.get('model')!r}. "
                f"Enter the six T/S numbers from the data sheet (missing: "
                f"{', '.join(missing)}), or use a model that has a driver file: "
                f"{hint}.")}
        if values.get("Xmax") not in (None, ""):
            overrides["Xmax"] = float(values["Xmax"])
            applied["driver.Xmax"] = overrides["Xmax"]
        if values.get("xmax_convention"):
            overrides["Xmax_convention"] = str(values["xmax_convention"])
            applied["driver.Xmax_convention"] = overrides["Xmax_convention"]
        raw["driver"] = {"file": target, **overrides}
        applied["driver.file"] = target
        if values.get("thermal_power_w") not in (None, ""):
            warnings.append(
                "thermal_power_w is recorded in the brief, but the driver model has "
                "no thermal field yet, so the thermal limit stays estimate-only")
        return {}

    def _driver_sd_cm2(self, raw: dict, values: dict, applied: dict):
        """The piston area of the driver this freeze wrote, in cm^2, or None.

        The inline T/S set carries it as ts_sd_cm2, a driver block written inline
        carries Sd, and a library driver carries Sd in its own file.  Nothing is
        guessed from a name.
        """
        if applied.get("driver.from_ts") is not None:
            return float(values["ts_sd_cm2"])
        d = raw.get("driver")
        if isinstance(d, dict) and d.get("Sd") not in (None, ""):
            return float(d["Sd"])
        ref = d.get("file") if isinstance(d, dict) else d
        if not ref:
            return None
        path = Path(str(ref))
        if not path.is_absolute():
            beside = self.generated / path
            path = beside if beside.is_file() else self.base_definition.parent / path
        found = self._read_yaml(path) if path.is_file() else {}
        if found.get("Sd") not in (None, ""):
            return float(found["Sd"])
        return None

    def _size_horn(self, raw: dict, values: dict, warnings: list, applied: dict) -> None:
        """Size the horn from the speaker's cone and the brief's depth budget.

        The rule the shipped JBL horn was drawn by hand with: the throat is
        1.00 x Sd (rounded to 5 mm, a number a builder can cut), and the cut-off
        is the lowest that still reaches the mouth criterion (k*rm =
        BIEF_K_MIN) inside the depth budget, with the length and mouth that
        cut-off reaches.  The relations are advise.py's own (floor_fc,
        make_candidate), so the advisor and the brief cannot disagree.

        The requested f_low is left as asked: when the floor sits above it, the
        warning says so and the horn is sized at the floor.
        """
        sd = self._driver_sd_cm2(raw, values, applied)
        horn = raw.setdefault("horn", {})
        if sd is None:
            warnings.append("this driver has no piston area (Sd): the base "
                            "definition's throat is kept")
            return
        throat_mm = round(math.sqrt(4.0 * sd * 1e-4 / math.pi) * 1e3 / 5.0) * 5.0
        horn["throat_diameter"] = throat_mm
        applied["horn.throat_diameter"] = throat_mm
        depth = values.get("max_depth_mm")
        if depth in (None, ""):
            warnings.append("no depth budget entered; the base horn's fc and "
                            "length are kept")
            return
        depth_mm = float(depth)
        depth_m = depth_mm / 1e3
        c = float((raw.get("simulation") or {}).get("c", 343.0) or 343.0)
        aspect = float(horn.get("mouth_aspect", 1.6) or 1.6)
        rt = throat_mm / 2.0 * 1e-3
        fc_raw = advise.floor_fc(rt, depth_m, BIEF_K_MIN, c)
        if not math.isfinite(fc_raw):
            warnings.append(
                f"a {depth_mm:g} mm horn cannot reach k*rm = {BIEF_K_MIN:g} at any "
                "cut-off; the base horn's fc and length are kept")
            return
        cand = advise.make_candidate(fc_raw, rt, depth_m, aspect, BIEF_K_MIN, 1.0, c)
        fc = round(fc_raw, 1)
        target = raw.setdefault("target", {})
        target["fc"] = fc
        target["krm_target"] = BIEF_K_MIN
        horn["length"] = cand.depth * 1e3
        horn["mouth_area"] = cand.mouth_area * 1e4
        horn["mouth_radius"] = "auto"
        applied.update({
            "target.fc": fc, "target.krm_target": BIEF_K_MIN,
            "horn.length": cand.depth * 1e3, "horn.mouth_area": cand.mouth_area * 1e4,
            "horn.mouth_radius": "auto",
            "horn.sizing": {"sd_cm2": sd, "throat_mm": throat_mm,
                            "depth_mm": depth_mm, "aspect": aspect,
                            "k_min": BIEF_K_MIN, "k_rm": cand.k_rm},
        })
        f_low = values.get("f_min_hz")
        if f_low not in (None, "") and float(f_low) < fc:
            warnings.append(
                f"{float(f_low):g} Hz is below the {fc:.1f} Hz a {depth_mm:g} mm horn "
                f"reaches with a proper mouth (k*rm = {BIEF_K_MIN:g}); the horn is "
                f"sized at {fc:.1f} Hz")

    def freeze(self, values: dict, *, author=None, now=None, base=None) -> dict:
        """Validate, write the definition, prove it loads, then record the revision.

        ``base`` names the definition the brief is built on, by file name, when
        the project holds more than one and no run has chosen one yet (a fresh
        project).  It is remembered for the rest of this session.
        """
        import copy
        import hashlib

        from ..domain.ids import canonical_json
        from .actions import ApiError            # lazy: actions imports this module

        if base:
            picks = {p.name: p for p in self.definition_choices()}
            if base not in picks:
                raise ApiError(
                    "unknown_base",
                    f"{base!r} is not one of the project's definitions: "
                    f"{', '.join(sorted(picks))}",
                    status=400, choices=sorted(picks))
            self.base_definition = picks[base]
        if self.base_definition is None:
            choices = [str(p.relative_to(self.root)) for p in self.definition_choices()]
            raise ApiError(
                "base_ambiguous",
                "there is more than one definition and no run is selected; "
                f"choose one: {', '.join(choices)}",
                status=409, choices=choices)

        check = validate_values(values)
        if not check.ok:
            return {"ok": False, "field_errors": check.errors,
                    "warnings": check.warnings}
        warnings = list(check.warnings)
        prev = self._read_yaml(self.dir / FROZEN_NAME)
        revision = int(prev.get("revision") or 0) + 1
        stamp = now or _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
        digest = hashlib.sha256(
            canonical_json({k: v for k, v in sorted(values.items())})
            .encode("utf-8")).hexdigest()

        raw = copy.deepcopy(self._read_yaml(self.base_definition))
        applied: dict = {}
        # The name the generated files carry.  It is read before the driver block
        # so a driver built from the brief's T/S numbers can be named beside the
        # definition it belongs to, one driver per revision.
        slug = slugify(values.get("deployment") or values.get("model")
                       or (raw.get("meta") or {}).get("project") or "brief")

        def setp(path, value):
            keys = path.split(".")
            cur = raw
            for k in keys[:-1]:
                cur = cur.setdefault(k, {})
            cur[keys[-1]] = value
            applied[path] = value

        for section in ("target", "horn", "simulation"):
            raw.setdefault(section, {})
        if values.get("f_min_hz") not in (None, ""):
            setp("target.f_low", float(values["f_min_hz"]))
        if values.get("f_max_hz") not in (None, ""):
            setp("target.f_high", float(values["f_max_hz"]))
        if values.get("measurement_distance_m") not in (None, ""):
            setp("simulation.observation_distance",
                 float(values["measurement_distance_m"]))
        b = values.get("boundary")
        if b:
            # The planes around the mouth are a solid angle: free 4*pi, floor
            # 2*pi (half space), wall pi (quarter space), corner pi/2 (eighth
            # space).  The mapping is recorded rather than assumed.
            setp("simulation.solid_angle_sr", BOUNDARY_SOLID_ANGLE.get(str(b), 2.0 * math.pi))
            applied["simulation.solid_angle_sr.from_boundary"] = b
        errors = self._driver_block(raw, values, warnings, applied,
                                    slug=slug, revision=revision)
        if errors:
            return {"ok": False, "field_errors": errors, "warnings": warnings}
        self._size_horn(raw, values, warnings, applied)
        dance = values.get("dance_floor_m")
        sizes = ([float(v) for v in dance]
                 if isinstance(dance, (list, tuple)) and len(dance) == 2 else None)
        if sizes is not None:
            applied["brief.dance_floor_m"] = sizes

        raw.setdefault("meta", {})
        if "driver.from_ts" in applied:
            # The design is the brief's speaker, not the base definition's: the
            # pages and the run picker label it with the model, so the old
            # driver's name does not follow the new one around.
            raw["meta"]["project"] = (slugify(values.get("model") or "",
                                              fallback="brief") + "_horn")
        raw["meta"]["project"] = raw["meta"].get("project") or slug
        raw["meta"]["notes"] = (
            f"Generated from the HornFlow brief rev {revision} on {stamp}. "
            "Do not edit by hand: edit the brief and freeze again.")
        raw.setdefault("output", {})
        raw["output"]["dir"] = raw["output"].get("dir") or f"results/{slug}"
        raw["brief"] = {
            "schema": "hornflow-brief/1", "revision": revision,
            "input_hash": digest, "frozen_utc": stamp, "author": author,
            "source": str(self.base_definition.relative_to(self.root)),
            "values": {k: v for k, v in sorted(values.items())},
            "applied": applied, "warnings": warnings,
            "limits": self.limits(values),
        }
        if sizes is not None:
            raw["brief"]["dance_floor_m"] = sizes

        # Write, then PROVE the pipeline can load it, then keep it.
        self.generated.mkdir(parents=True, exist_ok=True)
        staging = self.generated / f".{slug}.staging.yaml"
        self._write_yaml(staging, raw)
        try:
            config.load(staging)
        except Exception as exc:               # noqa: BLE001 - reported, not raised
            staging.unlink(missing_ok=True)
            return {"ok": False, "warnings": warnings, "field_errors": {
                "_definition": f"the definition would not load: {exc}"}}
        # One file per revision: a later freeze must not overwrite the definition
        # an earlier run was started from (audit S7).
        target = self.generated / f"{slug}-r{revision}.yaml"
        staging.replace(target)
        rel = str(target.relative_to(self.root))
        self._write_yaml(self.dir / FROZEN_NAME, {
            "schema": "hornflow-brief-frozen/1", "revision": revision,
            "input_hash": digest, "frozen_utc": stamp, "author": author,
            "definition": rel, "values": {k: v for k, v in sorted(values.items())},
            "applied": applied, "warnings": warnings, "limits": self.limits(values)})
        return {"ok": True, "revision": revision, "input_hash": digest,
                "frozen_utc": stamp, "definition": rel, "applied": applied,
                "warnings": warnings, "limits": self.limits(values),
                "field_errors": {}}



