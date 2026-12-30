"""Parameter file (YAML) loading, unit conversion and validation.

The YAML definition file is the single source of truth for both stages:
  Stage 1 (native 1P/LE solver, this package)
  Stage 2 (ATH -> Gmsh -> AKABAK)

The file stores practical units (mm, cm^2, cm^3, g, mH, ohm); this module
converts everything to SI so the physics code has no unit handling at all.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .config_schema import ConfigError, error_lines, validate_raw

MM = 1.0e-3
CM2 = 1.0e-4
CM3 = 1.0e-6
GRAM = 1.0e-3
MH = 1.0e-3

PROFILE_FAMILIES = ("exponential", "hyperbolic", "conical", "os", "tractrix")


def _get(d: dict, key: str, where: str, default: Any = None, required: bool = False) -> Any:
    if key in d and d[key] is not None:
        return d[key]
    if required:
        raise KeyError(f"missing required item '{key}' in '{where}'")
    return default


def _bool(value: Any, name: str) -> bool:
    """A definition boolean must be a real boolean; ``"false"`` is not False (P12)."""
    if isinstance(value, bool):
        return value
    raise ValueError(f"'{name}': must be true or false (got {value!r})")


def _auto_or_float(value: Any, name: str) -> float | None:
    """Accepts a number, or the string 'auto' -> None."""
    if isinstance(value, str):
        if value.strip().lower() == "auto":
            return None
        raise ValueError(f"'{name}': expected a number or 'auto', got {value!r}")
    return float(value)


@dataclass
class Target:
    f_low: float
    f_high: float
    fc: float | None            # None = "auto": derive the flare from mouth + length
    krm_target: float

    def __post_init__(self) -> None:
        if not (self.f_low < self.f_high):
            raise ValueError("target.f_low must be below target.f_high")
        if self.fc is not None and self.fc <= 0.0:
            raise ValueError("target.fc must be > 0 or 'auto'")
        if not (0.0 < self.krm_target <= 1.5):
            raise ValueError("target.krm_target should be in (0, 1.5] (paper: 0.7-1 bass, >=1 mid)")


@dataclass
class Horn:
    profile: str
    throat_diameter: float      # [m] full exit diameter = 2*r0
    length: float | None        # [m] or None -> derived from the mouth target
    mouth_radius: float | None  # [m] or None -> derived from krm_target / mouth_area
    mouth_area: float | None = None   # [m^2] alternative to mouth_radius (equal-area circle)
    mouth_shape: str = "round"        # round | rectangular
    mouth_aspect: float = 1.6         # width / height when rectangular (wider than tall)
    T: float = 1.0              # hyperbolic family parameter
    coverage_angle: float = 45.0   # [deg] half included angle (os/conical)
    throat_angle: float = 0.0      # [deg] half included angle at the throat
    tractrix_angle: float = 90.0   # [deg] wall tangent angle at the mouth

    def __post_init__(self) -> None:
        if self.profile not in PROFILE_FAMILIES:
            raise ValueError(
                f"horn.profile must be one of {PROFILE_FAMILIES}, got {self.profile!r}"
            )
        if self.throat_diameter <= 0.0:
            raise ValueError("horn.throat_diameter must be > 0")
        if self.length is not None and self.length <= 0.0:
            raise ValueError("horn.length must be > 0 or 'auto'")
        if self.mouth_radius is not None and self.mouth_radius <= 0.0:
            raise ValueError("horn.mouth_radius must be > 0 or 'auto'")
        if self.mouth_area is not None and self.mouth_area <= 0.0:
            raise ValueError("horn.mouth_area must be > 0 or 'auto'")
        if self.mouth_radius is not None and self.mouth_area is not None:
            raise ValueError("give horn.mouth_radius or horn.mouth_area, not both")
        if self.mouth_shape not in ("round", "rectangular"):
            raise ValueError("horn.mouth_shape must be 'round' or 'rectangular'")
        if not (1.0 <= self.mouth_aspect <= 4.0):
            raise ValueError("horn.mouth_aspect (width/height) should be in 1.0 - 4.0")
        if self.profile == "hyperbolic" and not (0.0 < self.T <= 6.0):
            raise ValueError("horn.hyperbolic_T should be in (0, 6] (paper: 0.5-1 most useful)")
        if not (0.0 < self.coverage_angle < 90.0):
            raise ValueError("horn.coverage_angle must be in (0, 90) deg")


@dataclass
class Driver:
    """Lumped-element driver, same quantity set as the ABEC/AKABAK LE scripts."""

    name: str
    dD: float          # effective piston diameter [m]
    Mms: float         # moving mass [kg]
    Cms: float         # suspension compliance [m/N]
    Rms: float         # mechanical resistance [Ns/m]
    Bl: float          # force factor [T*m]
    Re: float          # voice coil DC resistance [ohm]
    Le: float          # voice coil inductance [H]
    ExpoRe: float = 1.0
    fre: float = 35.0  # [kHz] reference frequency of the Re loss model
    ExpoLe: float = 0.618
    rear_volume: float = 0.0  # [m^3], 0 -> open back
    rear_q: float = 7.0       # rear cavity loss (Q at the cavity resonance)
    Fr: float | None = None   # measured free-air resonance [Hz] (validation only)
    Nd: int = 1               # number of voice coils (informational)
    Xmax: float | None = None  # [m] excursion limit - see Xmax_convention below
    Xmax_convention: str = "one_way_peak"  # one_way_peak | peak_to_peak
    # data-sheet nominal load [ohm]; the excursion gate reports the power at the
    # amplifier voltage into it and falls back to Re when it is absent (D2)
    nominal_impedance: float | None = None
    # The voice coil's continuous (RMS) power rating [W], from the official data
    # sheet, and where it came from (the URL and the page) so a report can name
    # its source.  None means the driver declares no rating (HORN-47).
    thermal_power: float | None = None
    thermal_power_source: str | None = None

    @property
    def Sd(self) -> float:
        """Piston area [m^2]."""
        return math.pi * self.dD ** 2 / 4.0

    @property
    def fs(self) -> float:
        """Free-air resonance without air load / rear cavity [Hz]."""
        return 1.0 / (2.0 * math.pi * math.sqrt(self.Mms * self.Cms))

    @property
    def Qms(self) -> float:
        """Mechanical Q."""
        return 2.0 * math.pi * self.fs * self.Mms / self.Rms

    @property
    def Qes(self) -> float:
        """Electrical Q."""
        return 2.0 * math.pi * self.fs * self.Mms * self.Re / self.Bl ** 2

    @property
    def Qts(self) -> float:
        """Total Q."""
        return 1.0 / (1.0 / self.Qes + 1.0 / self.Qms)

    @property
    def Vas(self) -> float:
        """Equivalent suspension volume [m^3] at standard air conditions."""
        return 1.205 * 343.0 ** 2 * self.Sd ** 2 * self.Cms

    def __post_init__(self) -> None:
        for name in ("dD", "Mms", "Cms", "Rms", "Bl", "Re"):
            if getattr(self, name) <= 0.0:
                raise ValueError(f"driver.{name} must be > 0 (got {getattr(self, name)})")
        if self.Le < 0.0 or self.rear_volume < 0.0:
            raise ValueError("driver.Le and driver.rear_volume must be >= 0")
        if self.Xmax is not None and self.Xmax <= 0.0:
            raise ValueError("driver.Xmax must be > 0 (metres) when given")
        if self.nominal_impedance is not None and self.nominal_impedance <= 0.0:
            raise ValueError("driver.nominal_impedance must be > 0 (ohm) when given")
        if self.thermal_power is not None and self.thermal_power <= 0.0:
            raise ValueError("driver.thermal_power must be > 0 (W) when given")
        if (self.thermal_power_source is not None
                and not str(self.thermal_power_source).strip()):
            raise ValueError("driver.thermal_power_source must name its source")
        # Validate (do not guess) the excursion convention.  Imported locally so
        # this module stays importable from anywhere without a cycle.
        from .domain.excursion import normalize_convention

        self.Xmax_convention = normalize_convention(self.Xmax_convention)

    @property
    def Xmax_one_way_peak(self) -> float | None:
        """Xmax converted to one-way peak [m] - the like-for-like comparison value."""
        from .domain.excursion import xmax_one_way_peak

        return None if self.Xmax is None else xmax_one_way_peak(
            self.Xmax, self.Xmax_convention)


@dataclass
class Simulation:
    voltage: float = 2.83
    f_min: float = 20.0
    f_max: float = 1000.0
    n_frequencies: int = 400
    spacing: str = "log"
    c: float = 343.0
    rho: float = 1.205
    mouth_termination: str = "piston_infinite_baffle"
    segments: int = 200
    observation_distance: float = 1.0
    directivity: str = "piston"
    # The solid angle the mouth radiates into [sr]: 4*pi free space, 2*pi half
    # space (a floor), pi quarter space (floor + one wall), pi/2 eighth space (a
    # corner).  The old boolean `half_space` is the loader's legacy spelling:
    # true -> 2*pi, false -> 4*pi.
    solid_angle_sr: float = 2.0 * math.pi
    # the amplifier that will drive it.  The JP150 is voltage limited (PBTL
    # doubles the current, not the voltage), so the safety gate runs at the
    # maximum output voltage; amp_power_w is a label for the report only.
    amp_max_vrms: float | None = None
    amp_power_w: float | None = None
    # DSP high-pass on the drive voltage: {"fc_hz", "order", "type": "butterworth"}
    highpass: dict | None = None
    gate_band: str = "passband"   # "passband" | "full"

    MOUTH_TERMINATIONS = ("infinite_pipe", "piston_infinite_baffle", "sphere")
    GATE_BANDS = ("passband", "full")
    HIGHPASS_TYPES = ("butterworth",)

    @property
    def opening(self) -> float:
        """The solid angle in units of pi: 4 free, 2 half (floor), 1 quarter, 0.5 corner."""
        return self.solid_angle_sr / math.pi

    def __post_init__(self) -> None:
        if not (0.0 < self.solid_angle_sr <= 4.0 * math.pi):
            raise ValueError(
                "simulation.solid_angle_sr must be > 0 and <= 4 pi (12.566 sr): "
                "4 pi is free space, 2 pi half space (a floor), pi quarter space "
                "(a floor and one wall), pi/2 eighth space (a corner)")
        if self.f_min <= 0.0 or self.f_max <= self.f_min:
            raise ValueError("simulation.f_min/f_max are inconsistent")
        if self.n_frequencies < 5:
            raise ValueError("simulation.n_frequencies must be >= 5")
        if self.spacing not in ("log", "linear"):
            raise ValueError("simulation.spacing must be 'log' or 'linear'")
        if self.mouth_termination not in self.MOUTH_TERMINATIONS:
            raise ValueError(
                f"simulation.mouth_termination must be one of {self.MOUTH_TERMINATIONS}"
            )
        if self.segments < 20:
            raise ValueError("simulation.segments must be >= 20")
        if self.c <= 0.0 or self.rho <= 0.0:
            raise ValueError("simulation.c and simulation.rho must be > 0")
        if self.amp_max_vrms is not None and self.amp_max_vrms <= 0.0:
            raise ValueError("simulation.amp_max_vrms must be > 0 (V rms) when given")
        if self.amp_power_w is not None and self.amp_power_w <= 0.0:
            raise ValueError("simulation.amp_power_w must be > 0 (W) when given")
        if self.gate_band not in self.GATE_BANDS:
            raise ValueError(
                f"simulation.gate_band must be one of {self.GATE_BANDS}")
        if self.highpass is not None:
            if not isinstance(self.highpass, dict):
                raise ValueError(
                    "simulation.highpass must be a mapping with fc_hz, order and type")
            missing = {"fc_hz", "order", "type"} - set(self.highpass)
            if missing:
                raise ValueError("simulation.highpass is missing "
                                 + ", ".join(sorted(missing)))
            kind = str(self.highpass["type"]).strip().lower()
            if kind not in self.HIGHPASS_TYPES:
                raise ValueError(
                    "simulation.highpass.type must be 'butterworth'")
            if int(self.highpass["order"]) != float(self.highpass["order"]):
                raise ValueError("simulation.highpass.order must be a whole number")
            # the ADAU1452 runs each Butterworth section as cascaded biquads, and
            # above order 8 a section is no longer a practical cascade
            if not 1 <= int(self.highpass["order"]) <= 8:
                raise ValueError("simulation.highpass.order must be 1 to 8")
            if float(self.highpass["fc_hz"]) <= 0.0:
                raise ValueError("simulation.highpass.fc_hz must be > 0")

    @property
    def gate_voltage(self) -> float:
        """The drive voltage the excursion gate is evaluated at, in V rms.

        The JP150's bass channel is PBTL into one 4 ohm driver, so its limit is
        the maximum output voltage (24 V from the documentation), not a wattage.
        Without ``amp_max_vrms`` the gate keeps the historical behaviour and uses
        ``voltage``, the level the simulation is plotted at.
        """
        return (float(self.voltage) if self.amp_max_vrms is None
                else float(self.amp_max_vrms))

    def frequencies(self):
        import numpy as np

        if self.spacing == "log":
            return np.logspace(math.log10(self.f_min), math.log10(self.f_max),
                               int(self.n_frequencies))
        return np.linspace(self.f_min, self.f_max, int(self.n_frequencies))


@dataclass
class AthMesh:
    angular_segments: int = 64
    length_segments: int = 120
    throat_resolution: float = 4.0
    mouth_resolution: float = 20.0
    interface_resolution: float = 20.0
    interface_offset: float = 5.0
    subdomain_slices: Any = "auto"
    quadrants: int = 1


@dataclass
class AthAbec:
    sim_type: int = 2
    sim_profile: int = 0
    f1: float = 80.0
    f2: float = 250.0
    num_frequencies: int = 40
    abscissa: int = 1
    mesh_frequency: float = 2000.0


@dataclass
class AthConfig:
    """Stage 2 settings -> ATH horn definition file (Ath User Guide, chapter 4)."""

    profile: str = "os_se"
    term_s: float = 0.7
    term_q: float = 0.995
    term_n: float = 4.0
    os_k: float = 1.0
    coverage_angle: float = 45.0
    rollback: bool = False
    rollback_start: float = 0.6
    rollback_angle: float = 180.0
    mesh: AthMesh = field(default_factory=AthMesh)
    abec: AthAbec = field(default_factory=AthAbec)
    source: dict = field(default_factory=dict)
    le_script: str | None = None
    le_voltage: float = 2.83
    polars: list = field(default_factory=list)
    output: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.profile not in ("os_se", "circ_arc"):
            raise ValueError("ath.profile must be 'os_se' or 'circ_arc'")


@dataclass
class Environment:
    """Where ATH/Gmsh/AKABAK live (Stage 2 only)."""

    platform: str = "windows"
    ath_exe: str = "ath.exe"
    wine_prefix: str | None = None
    gmsh_cmd: str = "gmsh.exe %f -"
    gnuplot_path: str | None = None
    akabak_exe: str | None = None
    output_root: str = "C:/Horns"

    def __post_init__(self) -> None:
        if self.platform not in ("windows", "wine"):
            raise ValueError("environment.platform must be 'windows' or 'wine'")
        if "%f" not in self.gmsh_cmd:
            raise ValueError("environment.gmsh_cmd must contain the '%f' placeholder "
                             "(Ath User Guide 1.1.3)")


@dataclass
class Output:
    dir: str = "results"
    csv: bool = True
    plots: bool = True
    report_md: bool = True


@dataclass
class Portable:
    """The portable build (D14): which mouth variant, and where the throat ends."""

    variant: str = "ls"
    split_mm: float | None = None    # None = half the horn length

    def __post_init__(self) -> None:
        if self.variant not in ("ls", "flat-sheets"):
            raise ValueError("portable.variant must be 'ls' or 'flat-sheets'")
        if self.split_mm is not None and self.split_mm <= 0.0:
            raise ValueError("portable.split_mm must be > 0")


@dataclass
class Manufacturing:
    """Sheet panel material and thickness for the flat-pack mouth (D14)."""

    panel_material: str = "polycarbonate_uv"
    panel_thickness_mm: float = 5.0

    def __post_init__(self) -> None:
        if self.panel_material not in ("polycarbonate_uv", "birch_ply"):
            raise ValueError("manufacturing.panel_material must be "
                             "'polycarbonate_uv' or 'birch_ply'")
        if self.panel_thickness_mm <= 0.0:
            raise ValueError("manufacturing.panel_thickness_mm must be > 0")


@dataclass
class Params:
    meta: dict = field(default_factory=dict)
    target: Target | None = None
    horn: Horn | None = None
    driver: Driver | None = None
    simulation: Simulation = field(default_factory=Simulation)
    ath: AthConfig = field(default_factory=AthConfig)
    environment: Environment = field(default_factory=Environment)
    output: Output = field(default_factory=Output)
    portable: Portable = field(default_factory=Portable)
    manufacturing: Manufacturing = field(default_factory=Manufacturing)
    source_path: Path | None = None
    raw: dict = field(default_factory=dict)

    @property
    def project(self) -> str:
        return str(self.meta.get("project", "horn_project"))


def _build_driver(d: dict) -> Driver:
    # Sd (cm^2) is accepted as an alternative to dD (mm)
    if "Sd" in d and "dD" not in d:
        sd_m2 = float(d["Sd"]) * CM2
        d_diameter_mm = math.sqrt(4.0 * sd_m2 / math.pi) * 1e3
    else:
        d_diameter_mm = float(_get(d, "dD", "driver", required=True))
    return Driver(
        name=str(_get(d, "name", "driver", "driver")),
        dD=d_diameter_mm * MM,
        Mms=float(_get(d, "Mms", "driver", required=True)) * GRAM,
        Cms=float(_get(d, "Cms", "driver", required=True)),
        Rms=float(_get(d, "Rms", "driver", 0.1)),
        Bl=float(_get(d, "Bl", "driver", required=True)),
        Re=float(_get(d, "Re", "driver", required=True)),
        Le=float(_get(d, "Le", "driver", 0.0)) * MH,
        ExpoRe=float(_get(d, "ExpoRe", "driver", 1.0)),
        fre=float(_get(d, "fre", "driver", 35.0)),
        ExpoLe=float(_get(d, "ExpoLe", "driver", 0.618)),
        rear_volume=float(_get(d, "rear_volume", "driver", 0.0)) * CM3,
        rear_q=float(_get(d, "rear_q", "driver", 7.0)),
        Fr=None if _get(d, "Fr", "driver", None) is None else float(d["Fr"]),
        Nd=int(_get(d, "Nd", "driver", 1)),
        Xmax=None if _get(d, "Xmax", "driver", None) is None else float(d["Xmax"]) * MM,
        Xmax_convention=_get(d, "Xmax_convention", "driver", "one_way_peak"),
        nominal_impedance=(None if _get(d, "nominal_impedance", "driver", None) is None
                           else float(d["nominal_impedance"])),
        thermal_power=(None if _get(d, "thermal_power", "driver", None) is None
                       else float(d["thermal_power"])),
        thermal_power_source=_get(d, "thermal_power_source", "driver", None),
    )


def load(path: str | Path, overrides: dict | None = None, *,
         snapshot: bool = False) -> Params:
    """Read and validate a definition file, returning SI-unit dataclasses.

    ``overrides`` are dotted item paths, e.g. {"horn.mouth_radius": 600}, applied
    to the file content before validation.  The sweep mode uses this to run the
    same file with a grid of parameter values.

    ``snapshot`` says the file is a run's own copy (``inputs/definition.yaml``):
    a driver next to it then wins over an absolute reference, so a snapshot can
    never read a driver from outside the run (audit S7).  Any other caller gets
    the driver the file names, even when a same-named file sits beside it.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"definition file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if overrides:
        raw = apply_overrides(raw, overrides)
    # Validate before building anything: a bad definition must fail here, with
    # every problem named, and never start a run (audit P12).
    errors = validate_raw(raw)
    if errors:
        raise ConfigError(errors)
    try:
        return build(raw, source_path=path, snapshot=snapshot)
    except ConfigError:
        raise
    except ValueError as exc:
        # A rule that needs two fields at once (f_high > f_low) or a closed enum
        # (profile, Xmax_convention) lives in the dataclass and raises ValueError.
        # It is a definition error like any other, not a traceback (review of #19).
        raise ConfigError([str(exc)]) from None


def driver_reference(source_path: str | Path) -> str | None:
    """The driver file name a definition writes, exactly as it writes it."""
    raw = yaml.safe_load(Path(source_path).read_text(encoding="utf-8")) or {}
    return _driver_reference(raw)


def _driver_reference(raw: dict) -> str | None:
    """The driver file a definition names, or None when it carries one inline."""
    d = (raw or {}).get("driver", {}) or {}
    if isinstance(d, str):
        return d
    if isinstance(d, dict) and "file" in d:
        return str(d["file"])
    return None


def _resolve_driver(base: Path, ref: Path, *, snapshot: bool = False) -> Path:
    """The driver file a definition references, resolved the same way everywhere.

    A relative reference is looked up next to the definition, then under
    ``drivers/``.  An absolute reference is used as written unless ``snapshot``
    is set: a run's own copy sits next to its definition, and reading the
    snapshot must not reach back to the file it was copied from (audit S7).
    """
    if ref.is_absolute():
        if not snapshot:
            return ref
        sibling = base / ref.name
        return sibling if sibling.is_file() else ref
    cand = base / ref
    if cand.is_file():
        return cand
    return base / "drivers" / ref.name


def driver_path(source_path: str | Path) -> Path | None:
    """The driver file a definition points at, or None when it has none.

    Same resolution as :func:`build`, so a caller can copy exactly the file the
    pipeline will read.
    """
    source_path = Path(source_path)
    raw = yaml.safe_load(source_path.read_text(encoding="utf-8")) or {}
    name = _driver_reference(raw)
    if name is None:
        return None
    cand = _resolve_driver(source_path.resolve().parent, Path(name))
    return cand if cand.is_file() else None


def apply_overrides(raw: dict, overrides: dict) -> dict:
    """Return a copy of ``raw`` with dotted keys ('horn.mouth_radius') replaced.

    A ``driver.*`` override on a definition that names its driver file is applied
    by turning the reference into ``{"file": <ref>, ...}``, which :func:`build`
    merges over the loaded driver.  Without this the reference was replaced by a
    bare mapping and the driver lost every field, so a lever on the rear chamber
    could not run at all (audit P11).
    """
    import copy as _copy

    out = _copy.deepcopy(raw)
    if any(str(k).split(".")[0] == "driver" for k in overrides):
        ref = _driver_reference(out)
        if ref is not None:
            if isinstance(out.get("driver"), dict):
                out["driver"].setdefault("file", ref)
            else:
                out["driver"] = {"file": ref}
    for key, value in overrides.items():
        node = out
        parts = str(key).split(".")
        for part in parts[:-1]:
            nxt = node.get(part)
            if not isinstance(nxt, dict):
                nxt = {}
                node[part] = nxt
            node = nxt
        node[parts[-1]] = value
    return out


def parse_value(text: str):
    """Parse a CLI sweep value: '600' -> 600, '1e-4' -> 1e-4, 'auto' -> 'auto'."""
    return yaml.safe_load(str(text))


def build(raw: dict, source_path=None, *, snapshot: bool = False) -> Params:
    """Validate an already parsed definition mapping (use load() normally)."""
    t = raw.get("target", {}) or {}
    h = raw.get("horn", {}) or {}
    d = raw.get("driver", {}) or {}
    s = raw.get("simulation", {}) or {}

    # a driver may live in its own file:  driver: jbl_1200b.yaml
    #                              or:  driver: {file: drivers/jbl_1200b.yaml}
    name = _driver_reference(raw)
    if name is not None:
        base = Path(source_path).resolve().parent if source_path else Path.cwd()
        ref = Path(name)
        cand = _resolve_driver(base, ref, snapshot=snapshot)
        if not cand.is_file():
            raise FileNotFoundError(f"driver file not found: {name} (looked in {base})")
        loaded = yaml.safe_load(cand.read_text(encoding="utf-8")) or {}
        if isinstance(loaded, dict) and isinstance(loaded.get("driver"), dict):
            loaded = loaded["driver"]                      # allow a driver: wrapper
        if not isinstance(loaded, dict):
            raise ValueError(f"driver file {cand} must contain a mapping of driver items")
        if isinstance(d, dict):
            loaded = {**loaded, **{k: v for k, v in d.items() if k != "file"}}
        # the driver file is user input too: validate it here, once merged
        driver_errors = validate_raw({"driver": loaded})
        if driver_errors:
            raise ConfigError(driver_errors)
        d = loaded

    _len = _auto_or_float(_get(h, "length", "horn", default="auto"), "horn.length")
    _rm = _auto_or_float(_get(h, "mouth_radius", "horn", default="auto"), "horn.mouth_radius")
    _area = _auto_or_float(_get(h, "mouth_area", "horn", default="auto"), "horn.mouth_area")

    horn = Horn(
        profile=str(_get(h, "profile", "horn", "exponential")),
        throat_diameter=float(_get(h, "throat_diameter", "horn", required=True)) * MM,
        length=None if _len is None else _len * MM,
        mouth_radius=None if _rm is None else _rm * MM,
        mouth_area=None if _area is None else _area * CM2,
        mouth_shape=str(_get(h, "mouth_shape", "horn", "round")),
        mouth_aspect=float(_get(h, "mouth_aspect", "horn", 1.6)),
        T=float(_get(h, "hyperbolic_T", "horn", 1.0)),
        coverage_angle=float(_get(h, "coverage_angle", "horn", 45.0)),
        throat_angle=float(_get(h, "throat_angle", "horn", 0.0)),
        tractrix_angle=float(_get(h, "tractrix_angle", "horn", 90.0)),
    )

    target = Target(
        f_low=float(_get(t, "f_low", "target", required=True)),
        f_high=float(_get(t, "f_high", "target", required=True)),
        fc=_auto_or_float(_get(t, "fc", "target", default="auto"), "target.fc"),
        krm_target=float(_get(t, "krm_target", "target", 0.9)),
    )

    mt = str(_get(s, "mouth_termination", "simulation", "piston_infinite_baffle"))
    # `simulation.half_space` is the legacy boolean spelling of the solid angle:
    # true -> 2*pi, false -> 4*pi.  A file may set one of the two, never both.
    legacy = s.get("half_space") if isinstance(s, dict) else None
    angle = s.get("solid_angle_sr") if isinstance(s, dict) else None
    if legacy is not None and angle is not None:
        raise ValueError(
            "simulation.half_space is the legacy spelling of "
            "simulation.solid_angle_sr; set one of the two, not both")
    if angle is not None:
        solid_angle_sr = float(angle)
    elif legacy is not None:
        solid_angle_sr = (2.0 * math.pi if _bool(legacy, "simulation.half_space")
                          else 4.0 * math.pi)
    else:
        solid_angle_sr = 4.0 * math.pi if mt == "sphere" else 2.0 * math.pi
    sim = Simulation(
        voltage=float(_get(s, "voltage", "simulation", 2.83)),
        f_min=float(_get(s, "f_min", "simulation", 20.0)),
        f_max=float(_get(s, "f_max", "simulation", 1000.0)),
        n_frequencies=int(_get(s, "n_frequencies", "simulation", 400)),
        spacing=str(_get(s, "spacing", "simulation", "log")),
        c=float(_get(s, "c", "simulation", 343.0)),
        rho=float(_get(s, "rho", "simulation", 1.205)),
        mouth_termination=mt,
        segments=int(_get(s, "segments", "simulation", 200)),
        observation_distance=float(_get(s, "observation_distance", "simulation", 1.0)),
        directivity=str(_get(s, "directivity", "simulation", "piston")),
        solid_angle_sr=solid_angle_sr,
        amp_max_vrms=(None if _get(s, "amp_max_vrms", "simulation", None) is None
                      else float(s["amp_max_vrms"])),
        amp_power_w=(None if _get(s, "amp_power_w", "simulation", None) is None
                     else float(s["amp_power_w"])),
        highpass=s.get("highpass"),
        gate_band=str(_get(s, "gate_band", "simulation", "passband")),
    )

    a = raw.get("ath", {}) or {}
    am = a.get("mesh", {}) or {}
    aa = a.get("abec", {}) or {}
    default_mesh = AthMesh()
    default_abec = AthAbec()
    ath = AthConfig(
        profile=str(_get(a, "profile", "ath", "os_se")),
        term_s=float(_get(a, "term_s", "ath", 0.7)),
        term_q=float(_get(a, "term_q", "ath", 0.995)),
        term_n=float(_get(a, "term_n", "ath", 4.0)),
        os_k=float(_get(a, "os_k", "ath", 1.0)),
        coverage_angle=float(_get(a, "coverage_angle", "ath", 45.0)),
        rollback=_bool(_get(a, "rollback", "ath", False), "ath.rollback"),
        rollback_start=float(_get(a, "rollback_start", "ath", 0.6)),
        rollback_angle=float(_get(a, "rollback_angle", "ath", 180.0)),
        mesh=AthMesh(**{k: am.get(k, getattr(default_mesh, k)) for k in default_mesh.__dict__}),
        abec=AthAbec(**{k: aa.get(k, getattr(default_abec, k)) for k in default_abec.__dict__}),
        source=dict(a.get("source", {}) or {}),
        le_script=((a.get("le", {}) or {}).get("script")),
        le_voltage=float((a.get("le", {}) or {}).get("voltage", 2.83)),
        polars=list(a.get("polars", []) or []),
        output=dict(a.get("output", {}) or {}),
    )

    e = raw.get("environment", {}) or {}
    env = Environment(
        platform=str(_get(e, "platform", "environment", "windows")),
        ath_exe=str(_get(e, "ath_exe", "environment", "ath.exe")),
        wine_prefix=_get(e, "wine_prefix", "environment", None),
        gmsh_cmd=str(_get(e, "gmsh_cmd", "environment", "gmsh.exe %f -")),
        gnuplot_path=_get(e, "gnuplot_path", "environment", None),
        akabak_exe=_get(e, "akabak_exe", "environment", None),
        output_root=str(_get(e, "output_root", "environment", "C:/Horns")),
    )

    o = raw.get("output", {}) or {}
    out = Output(
        dir=str(_get(o, "dir", "output", "results")),
        csv=_bool(_get(o, "csv", "output", True), "output.csv"),
        plots=_bool(_get(o, "plots", "output", True), "output.plots"),
        report_md=_bool(_get(o, "report_md", "output", True), "output.report_md"),
    )

    p = raw.get("portable", {}) or {}
    split = p.get("split_mm")
    if split is None and horn.length is not None:
        split = 0.5 * horn.length * 1e3          # half the horn length [mm]
    portable = Portable(
        variant=str(_get(p, "variant", "portable", "ls")),
        split_mm=None if split is None else float(split),
    )
    mfg = raw.get("manufacturing", {}) or {}
    manufacturing = Manufacturing(
        panel_material=str(_get(mfg, "panel_material", "manufacturing",
                                "polycarbonate_uv")),
        panel_thickness_mm=float(_get(mfg, "panel_thickness_mm", "manufacturing", 5.0)),
    )

    return Params(meta=dict(raw.get("meta", {}) or {}), target=target, horn=horn,
                  driver=_build_driver(d), simulation=sim, ath=ath, environment=env,
                  output=out, portable=portable, manufacturing=manufacturing,
                  source_path=source_path, raw=raw)


