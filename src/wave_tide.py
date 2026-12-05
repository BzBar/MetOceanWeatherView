"""MidasDWR (and legacy 730D) wave/tide parsing and processing (SPEC 4.3, 6.B 4.1-4.3)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

K = 10000 / (1025 * 9.8)  # dBar -> metres of seawater

WAVE_PARAMETER_DEFINITIONS = tuple({"label": label, "aliases": aliases} for label, aliases in (
    ("Mean Water Level (h)", ("WaterLevel", "h")),
    ("Significant Wave Height (Hs)", ("SigWaveHeight", "Hs")),
    ("Maximum Wave Height (Hmax)", ("MaxWaveHeight", "Hmax")),
    ("Maximum Elevation Above Mean (ETAMax)", ("ETAMax", "ETAMAX")),
    ("Minimum Elevation Below Mean (ETAMin)", ("ETAMin", "ETAMIN")),
    ("Mean Period (T1)", ("MeanWavePeriod", "T1")),
    ("Mean Zero Up-Crossing Period (Tz)", ("ZeroUpPeriod", "Tz")),
    ("Spectral Peak Period (Tp)", ("SpecPeakPeriod", "Tp")),
    ("Peak Direction", ("PeakDirection",)),
    ("Peak Frequency", ("PeakFrequency",)),
    ("Mean Direction", ("MeanDirection",)),
))
CURRENT_PARAMETER_DEFINITIONS = tuple({"label": label, "aliases": aliases} for label, aliases in (
    ("Sensor Heading (Dir)", ("SensorHeading", "Dir", "D")),
    ("Mean X Velocity (U)", ("VelocityEast", "U")),
    ("Mean Y Velocity (V)", ("VelocityNorth", "V")),
    ("Current Direction", ("CurrentDirection",)),
    ("Current Speed", ("CurrentSpeed",)),
))
TIDE_PARAMETER_DEFINITIONS = tuple({"label": label, "aliases": aliases} for label, aliases in (
    ("Mean Water Level (p)", ("Depth", "p")),
    ("Depth Standard Deviation (pd)", ("DepthSD", "pd")),
    ("Mean Temperature (T)", ("Temperature", "T")),
    ("Temperature Standard Deviation (Td)", ("TemperatureSD", "Td")),
    ("Mean Conductivity (C)", ("Conductivity", "C")),
    ("Conductivity Standard Deviation (Cd)", ("ConductivitySD", "Cd")),
    ("Mean Turbidity (O)", ("Turbidity", "O")),
    ("Turbidity Standard Deviation (Od)", ("TurbiditySD", "Od")),
))

_CURRENT_MAP = (
    (("D", "Dir"), "SensorHeading", "Deg", None),
    (("U", "X"), "VelocityEast", "m/s", None),
    (("V", "Y"), "VelocityNorth", "m/s", None),
)
# (source names, processed name, unit, conversion); conversion "level" = (x - baro)*K + WLC
_WAVE_MAP = (
    (("th",), "WaterLevel", "m", "level"),
    (("hts",), "TidalSlope", "m", K),
    (("Hs",), "SigWaveHeight", "m", K),
    (("ETAMAX",), "ETAMax", "m", K),
    (("ETAMIN",), "ETAMin", "m", "abs"),
    (("T1",), "MeanWavePeriod", "Secs", None),
    (("Tz",), "ZeroUpPeriod", "Secs", None),
    (("Tp",), "SpecPeakPeriod", "Secs", None),
    (("T1/3",), "SigPeriod", "Secs", None),
    (("E",), "Energy", "dBar^2.secs", None),
    (("Peak Direction",), "PeakDirection", "Deg", None),
    (("Peak Frequency",), "PeakFrequency", "Hz", None),
    (("Mean direction",), "MeanDirection", "Deg", None),
) + _CURRENT_MAP
_TIDE_MAP = (
    (("p",), "Depth", "m", "level"),
    (("pd",), "DepthSD", "m", K),
    (("T",), "Temperature", "°C", None),
    (("Td",), "TemperatureSD", "°C", None),
    (("C",), "Conductivity", "mS/cm", None),
    (("Cd",), "ConductivitySD", None, None),
    (("O",), "Turbidity", None, None),
    (("Od",), "TurbiditySD", None, None),
) + _CURRENT_MAP

_VERIFY_FIELDS = ("SigWaveHeight", "MaxWaveHeight", "ETAMin", "ETAMax", "MeanWavePeriod", "ZeroUpPeriod", "SpecPeakPeriod")


@dataclass(frozen=True)
class WaveTideField:
    name: str
    value: float
    unit: Optional[str]


@dataclass(frozen=True)
class WaveTideRecord:
    kind: str  # "wave" | "tide"
    source_format: str  # "MidasDWR" | "730D"
    received_at: datetime
    fields: tuple  # processed fields first, then raw fields

    def field(self, name: str) -> Optional[WaveTideField]:
        key = name.casefold()
        return next((f for f in self.fields if f.name.casefold() == key), None)

    def value(self, name: str) -> Optional[float]:
        f = self.field(name)
        return None if f is None else f.value


def _finite(text: str) -> Optional[float]:
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _tokens(items) -> list:
    """`name=value` tokens -> raw (name, value, None); tokens without `=` or non-finite skipped."""
    raw = []
    for item in items:
        name, sep, text = item.partition("=")
        value = _finite(text.strip()) if sep else None
        if value is not None:
            raw.append((name.strip(), value, None))
    return raw


class MidasDWRParser:
    source_format = "MidasDWR"

    def __init__(self, water_level_correction: float = 0.0,
                 baro_pressure_dbar: Optional[Callable[[], float]] = None):
        self.water_level_correction = water_level_correction
        self.baro_pressure_dbar = baro_pressure_dbar
        self._columns: Optional[list] = None
        self._units: Optional[list] = None
        self._expect_units = False
        self._pending: Optional[list] = None

    def parse_line(self, line: str, received_at: datetime) -> Optional[WaveTideRecord]:
        fields = line.strip().split("\t")
        head = fields[0]
        if not head:
            return None
        if head == "T":
            return self._record("tide", _tokens(fields[1:]), received_at)
        if head == ">":
            pending, self._pending = self._pending, None
            return self._record("wave", pending, received_at) if pending else None
        if head == "th":
            self._columns, self._units, self._expect_units, self._pending = fields, None, True, None
            return None
        if head.startswith(("Peak Direction =", "Mean direction =")):
            if self._pending is not None:
                for item in fields:
                    name, sep, rest = item.partition("=")
                    parts = rest.split()
                    value = _finite(parts[0]) if sep and parts else None
                    if value is not None:
                        self._pending.append((name.strip(), value, parts[1] if len(parts) > 1 else None))
            return None
        if self._expect_units:
            self._expect_units = False
            if len(fields) != len(self._columns):
                self._columns = None
            else:
                self._units = [" ".join(u.split()) for u in fields]
            return None
        if self._columns and len(fields) == len(self._columns):
            values = [_finite(v) for v in fields]
            if all(v is not None for v in values):
                self._pending = list(zip(self._columns, values, self._units))
                self._columns = None
        return None

    def _record(self, kind, raw, received_at):
        if not raw:
            return None
        processed = self._process_wave(raw) if kind == "wave" else self._process_tide(raw)
        return WaveTideRecord(kind, self.source_format, received_at,
                              tuple(WaveTideField(*f) for f in processed + raw))

    def _baro(self) -> float:
        return self.baro_pressure_dbar() if self.baro_pressure_dbar else 0.0

    def _process(self, raw, mapping) -> list:
        values = {name: value for name, value, _ in raw}
        out = []
        for sources, name, unit, conv in mapping:
            x = next((values[s] for s in sources if s in values), None)
            if x is None:
                continue
            if conv == "level":
                x = (x - self._baro()) * K + self.water_level_correction
            elif conv == "abs":
                x = abs(x) * K
            elif conv is not None:
                x *= conv
            out.append((name, x, unit))
        return out

    def _process_wave(self, raw) -> list:
        out = self._process(raw, _WAVE_MAP)
        got = {name: value for name, value, _ in out}
        if "SigWaveHeight" in got and "MeanWavePeriod" in got:
            hs, t1 = got["SigWaveHeight"], got["MeanWavePeriod"]
            out.append(("MaxWaveHeight", 0 if t1 == 0 else hs * (0.082 + math.sqrt(0.5 * math.log(1020 / t1))), "m"))
        return out

    def _process_tide(self, raw) -> list:
        return self._process(raw, _TIDE_MAP)


class Parse730DParser(MidasDWRParser):
    """Legacy 730D: `T`/`W` tag lines of `name=value` tokens, each emitted immediately (SPEC 4.5)."""
    source_format = "730D"

    def parse_line(self, line: str, received_at: datetime) -> Optional[WaveTideRecord]:
        fields = line.strip().split("\t")
        kind = {"T": "tide", "W": "wave"}.get(fields[0])
        return self._record(kind, _tokens(fields[1:]), received_at) if kind else None


def verify_wave(record: WaveTideRecord) -> bool:
    values = [record.value(n) for n in _VERIFY_FIELDS]
    if any(v is None or math.isnan(v) for v in values):
        return False
    return sum(values) != 0 and record.value("MeanWavePeriod") < 100


_730D_UNITS = {}
for _unit, _names in (
    ("m", "waterlevel tidalslope sigwaveheight maxwaveheight etamax etamin depth depthsd"),
    ("dBar", "th h hts hs hmax p pd"),
    ("sec", "t1 tz tp t1/3 meanwaveperiod zeroupperiod specpeakperiod sigperiod"),
    ("degree", "dir d sensorheading peakdirection meandirection currentdirection"),
    ("m/s", "u v x y velocityeast velocitynorth"),
    ("°C", "t td temperature temperaturesd"),
    ("mS/cm", "c cd conductivity conductivitysd"),
):
    _730D_UNITS.update(dict.fromkeys(_names.split(), _unit))
_MIDAS_UNITS = {"secs": "sec", "seconds": "sec", "degrees": "degree", "deg": "degree", "dbar": "dbar",
                "dbar abs": "dbar absolute", "dbar^2.secs": "dbar² sec"}


def display_unit(record: WaveTideRecord, name: str) -> Optional[str]:
    f = record.field(name)
    if f is None:
        return None
    if record.source_format == "730D" and f.name.casefold() in _730D_UNITS:
        return _730D_UNITS[f.name.casefold()]
    if not f.unit:
        return None
    return _MIDAS_UNITS.get(f.unit.casefold(), f.unit) if record.source_format == "MidasDWR" else f.unit


def derive_current_vector(record: WaveTideRecord) -> Optional[dict]:
    if record.source_format not in ("730D", "MidasDWR"):
        return None
    heading = record.value("Dir")
    if heading is None:
        heading = record.value("D")
    u, v = record.value("U"), record.value("V")
    if heading is None or u is None or v is None:
        return None
    bearing = heading + math.degrees(math.atan2(-u, v)) + (90.0 if record.source_format == "MidasDWR" else 0.0)
    return {"speed": 1.9438444 * math.hypot(u, v), "direction": bearing % 360}
