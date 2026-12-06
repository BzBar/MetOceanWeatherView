"""Load and validate metrtgen2.ini (legacy MetOceanRT layout + [System]); SPEC 5.2."""
from __future__ import annotations

import codecs
from configparser import ConfigParser, SectionProxy
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ConfigurationError(ValueError):
    pass


@dataclass(frozen=True)
class ApplicationSettings:
    mode: str
    capture_directory: Path
    shared_report_directory: Path


@dataclass(frozen=True)
class DashboardSettings:
    bind_address: str
    port: int
    refresh_seconds: float
    debug: bool


@dataclass(frozen=True)
class SerialSettings:
    port: str
    baud_rate: int
    parity: str
    data_bits: int
    stop_bits: float
    timeout_ms: int = 5000
    flow_control: str = "none"
    encoding: str = "ascii"
    line_terminator: str = "\r\n"


@dataclass(frozen=True)
class FileSettings:
    path: Path
    replay_interval_ms: float
    loop: bool = True


@dataclass(frozen=True)
class SensorSettings:
    section: str
    name: str
    model: str
    protocol: str
    freshness_threshold_seconds: float


@dataclass(frozen=True)
class SensorConfig:
    section: str
    enabled: bool = True
    source_type: str = "file"
    file: Optional[FileSettings] = None
    serial: Optional[SerialSettings] = None
    name: str = ""
    model: str = ""
    protocol: str = ""
    freshness_threshold_seconds: float = 60.0
    data_format: str = ""
    log_raw: bool = False


@dataclass(frozen=True)
class WindSensorConfig:
    windtracker_port_number: int = 14
    wind_direction_reference: str = "RELATIVE"
    location_image_type: int = 4


@dataclass(frozen=True)
class WindSensorNames:
    wind_sensor_1_label: str = "Starboard"
    wind_sensor_2_label: str = "Port"


@dataclass(frozen=True)
class CalibrationChannel:
    enabled: bool = False
    constant: float = 0.0
    factor: float = 1.0


_DISABLED = CalibrationChannel()


@dataclass(frozen=True)
class MetCalibrationConfig:
    wind_speed_1: CalibrationChannel = _DISABLED
    wind_direction_1: CalibrationChannel = _DISABLED
    wind_speed_2: CalibrationChannel = _DISABLED
    wind_direction_2: CalibrationChannel = _DISABLED
    temperature: CalibrationChannel = _DISABLED
    humidity: CalibrationChannel = _DISABLED
    pressure: CalibrationChannel = _DISABLED
    rainfall: CalibrationChannel = _DISABLED
    pressure_height: float = 0.0


@dataclass(frozen=True)
class ManualHeadingConfig:
    manual_heading: float = 0.0
    turret_latitude: float = 0.0
    turret_longitude: float = 0.0
    centreline_correction: float = 0.0


@dataclass(frozen=True)
class HeaveDisplayConfig:
    heave_at_sensor_enabled: bool = False


@dataclass(frozen=True)
class AdcpConfig:
    head_depth: float = 0.0
    blanking: float = 0.0
    bin_size: float = 0.0
    number_of_bins: int = 0
    update_rate: float = 0.0


@dataclass(frozen=True)
class TideWaveConfig:
    head_depth: Optional[float] = None
    water_level_correction: float = 0.0
    update_rate: float = 0.0
    remote_tide_wave_location_id: int = 0


@dataclass(frozen=True)
class MetEmailWarningsConfig:
    # shortcut: key names are not in the spec, options kept verbatim; name them once the legacy INI is seen.
    options: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class AmolConfig:
    test_mode: int
    logging_mode: int
    met_ocean_version: str
    location_id: int
    location_name: str = ""
    location_short_name: str = ""
    web_svc_url: str = ""


@dataclass(frozen=True)
class RTDataLoggerConfig:
    enabled: bool
    dll_folder: Path
    logging_dir: Path


LIMIT_KEYS = ("WindSpeedLimit", "WindGustLimit", "HsLimit", "HmaxLimit", "PitchLimit", "RollLimit",
              "HeaveLimit", "CurrentSpeedLimit")


@dataclass(frozen=True)
class OperationalLimits:
    amber_fraction: float
    limits: Mapping[str, float]


@dataclass(frozen=True)
class OperationalDisplayConfig:
    current_slice_seconds: float = 10.0


@dataclass(frozen=True)
class DemoConfig:
    seed_history_hours: int = 0  # demo INI only; 0 = never seed


@dataclass(frozen=True)
class PocSettings:
    application: ApplicationSettings
    dashboard: DashboardSettings
    input_mode: str
    serial: Optional[SerialSettings]
    file: Optional[FileSettings]
    sensor: SensorSettings
    sensors: tuple[SensorConfig, ...]
    wind_sensor: WindSensorConfig
    wind_sensor_names: WindSensorNames
    met_calibration: MetCalibrationConfig
    manual_heading: ManualHeadingConfig
    heave_display: HeaveDisplayConfig
    adcp: AdcpConfig
    tide_wave: TideWaveConfig
    met_email_warnings: Optional[MetEmailWarningsConfig]
    amol: Optional[AmolConfig]
    rtdatalogger: Optional[RTDataLoggerConfig]
    operational_limits: Optional[OperationalLimits] = None
    operational_display: OperationalDisplayConfig = OperationalDisplayConfig()
    demo: DemoConfig = DemoConfig()


RESERVED_SECTIONS = frozenset({
    "System", "File", "AMOL", "RTDataLogger", "MetOceanRT", "WindSensorConfig", "WindSensorNames",
    "Met_Calibration", "Manual_Heading", "HeaveDisplay", "ADCP_Configuration", "TideWave_Configuration",
    "Met_EmailWarnings_Configuration", "Operational_Limits", "Operational_Display", "Demo",
})
SYSTEM_KEYS = ("Mode", "InputMode", "CaptureDirectory", "SharedReportDirectory", "ActiveSensor", "DashboardPort",
               "DashboardRefreshSeconds", "DashboardDebug", "DevelopmentBindAddress", "TestSiteBindAddress")
CALIBRATION_CHANNELS = (("wind_speed_1", "WindSpeed1"), ("wind_direction_1", "WindDirection1"),
                        ("wind_speed_2", "WindSpeed2"), ("wind_direction_2", "WindDirection2"),
                        ("temperature", "Temperature"), ("humidity", "Humidity"),
                        ("pressure", "Pressure"), ("rainfall", "Rainfall"))
PARITY_CODES = {"0": "N", "1": "O", "2": "E", "3": "M", "4": "S"}
TIDEWAVE_FORMATS = ("730D", "MidasDWR")
FORMAT_BY_SECTION = {"dwr": "MidasDWR", "tide": "730D"}
POC_FILE_SECTIONS = ("rmyoung", "metsensor")
MET_EMAIL_OPTION_COUNT = 6


# ---------------------------------------------------------------- value helpers

def _convert(conv: Callable, section: str, key: str, raw: str):
    try:
        return conv(raw)
    except (TypeError, ValueError) as exc:
        raise ConfigurationError(f"Invalid configuration value: [{section}] {key} = {raw!r}") from exc


def _bool(raw: str) -> bool:
    value = ConfigParser.BOOLEAN_STATES.get(raw.strip().lower())
    if value is None:
        raise ValueError(raw)
    return value


def _get(sec: SectionProxy, key: str, conv: Callable = str, default=None):
    """Optional key: default when absent, else converted."""
    raw = sec.get(key)
    if raw is None:
        return default
    return _convert(conv, sec.name, key, raw)


def _req(sec: SectionProxy, key: str, conv: Callable = str):
    raw = sec.get(key)
    if raw is None or raw.strip() == "":
        raise ConfigurationError(f"[{sec.name}] {key} is required.")
    return _convert(conv, sec.name, key, raw)


def _check(ok: bool, message: str) -> None:
    if not ok:
        raise ConfigurationError(message)


def resolve_path(raw: str) -> Path:
    # INI paths use Windows backslashes; relative ones are project-root relative.
    path = Path(raw.strip().replace("\\", "/")).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


# ---------------------------------------------------------------- loader

def load_settings(path) -> PocSettings:
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise ConfigurationError(f"Configuration file does not exist: {path}")
    parser = ConfigParser(interpolation=None)
    parser.read(path, encoding="utf-8-sig")

    if not parser.has_section("System"):
        raise ConfigurationError("[System] section is required.")
    system = parser["System"]
    for key in SYSTEM_KEYS:
        _req(system, key)
    mode = system["Mode"].strip().lower()
    _check(mode in ("development", "test_site"), "[System] Mode must be 'development' or 'test_site'.")
    input_mode = system["InputMode"].strip().lower()
    _check(input_mode in ("file", "port"), "[System] InputMode must be 'File' or 'Port'.")

    application = ApplicationSettings(
        mode=mode,
        capture_directory=resolve_path(system["CaptureDirectory"]),
        shared_report_directory=resolve_path(system["SharedReportDirectory"]),
    )
    port = _req(system, "DashboardPort", int)
    _check(1 <= port <= 65535, "dashboard.port must be between 1 and 65535.")
    refresh = _req(system, "DashboardRefreshSeconds", float)
    _check(refresh > 0, "[System] DashboardRefreshSeconds must be greater than 0.")
    dashboard = DashboardSettings(
        bind_address=system["DevelopmentBindAddress" if mode == "development" else "TestSiteBindAddress"].strip(),
        port=port,
        refresh_seconds=refresh,
        debug=_req(system, "DashboardDebug", _bool),
    )

    sensors = tuple(
        _load_sensor(parser, parser[name], input_mode)
        for name in parser.sections()
        if name not in RESERVED_SECTIONS and ("Enabled" in parser[name] or "DataSource" in parser[name])
    )
    _check(bool(sensors), "No sensor sections found (sections with Enabled or DataSource).")

    active_name = system["ActiveSensor"].strip()
    active = next((s for s in sensors if s.section.casefold() == active_name.casefold()), None)
    _check(active is not None, f"[System] ActiveSensor '{active_name}' is not a sensor section.")
    _check(active.enabled, f"[System] ActiveSensor '{active_name}' is not enabled.")

    return PocSettings(
        application=application,
        dashboard=dashboard,
        input_mode=input_mode,
        serial=active.serial,
        file=active.file,
        sensor=SensorSettings(active.section, active.name, active.model, active.protocol,
                              active.freshness_threshold_seconds),
        sensors=sensors,
        wind_sensor=_load_wind_sensor(parser),
        wind_sensor_names=_load_wind_sensor_names(parser),
        met_calibration=_load_met_calibration(parser),
        manual_heading=_load_manual_heading(parser),
        heave_display=_load_heave_display(parser),
        adcp=_load_adcp(parser),
        tide_wave=_load_tide_wave(parser),
        met_email_warnings=_load_met_email_warnings(parser),
        amol=_load_amol(parser),
        rtdatalogger=_load_rtdatalogger(parser),
        operational_limits=_load_operational_limits(parser),
        operational_display=_load_operational_display(parser),
        demo=_load_demo(parser),
    )


def _load_sensor(parser: ConfigParser, sec: SectionProxy, input_mode: str) -> SensorConfig:
    name = sec.name
    legacy = "Enabled" not in sec
    is_tidewave = name.casefold() == "tidewave_source"
    if legacy:
        enabled = True
        freshness = _get(sec, "FreshnessThresholdSeconds", float, 60.0)
    else:
        enabled = _req(sec, "Enabled", _bool)
        _req(sec, "Name")
        freshness = _req(sec, "FreshnessThresholdSeconds", float)
    _check(freshness > 0, f"[{name}] FreshnessThresholdSeconds must be greater than 0.")

    source_type = (sec.get("DataSource") or sec.get("SourceType") or input_mode).strip().lower()
    _check(source_type in ("file", "port", "none"), f"[{name}] DataSource must be 'File', 'Port' or 'NONE'.")
    if source_type == "none":
        enabled = False

    data_format = (sec.get("DataFormat") or FORMAT_BY_SECTION.get(name.casefold(), "")).strip()
    if is_tidewave:
        _check(data_format in TIDEWAVE_FORMATS, f"[{name}] DataFormat must be '730D' or 'MidasDWR'.")

    file = serial = None
    if enabled and source_type == "file":
        if legacy or is_tidewave:
            file = _legacy_file(sec, data_format)
        else:
            file_sec = parser["File"] if name.casefold() in POC_FILE_SECTIONS and parser.has_section("File") else sec
            file = _poc_file(file_sec)
    elif enabled and source_type == "port":
        serial = _serial(sec, legacy or is_tidewave)

    return SensorConfig(
        section=name,
        enabled=enabled,
        source_type=source_type,
        file=file,
        serial=serial,
        name=_get(sec, "Name", default=name).strip() or name,
        model=_get(sec, "Model", default="").strip(),
        protocol=_get(sec, "Protocol", default="").strip(),
        freshness_threshold_seconds=freshness,
        data_format=data_format,
        log_raw=_get(sec, "LogRaw", _bool, False),
    )


def _existing_file(sec: SectionProxy, raw: str, delay: float, loop: bool) -> FileSettings:
    path = resolve_path(raw)
    _check(path.is_file(), f"File.FilePath does not exist: [{sec.name}] {path}")
    _check(delay > 0, f"[{sec.name}] FileReadDelay/ReplayIntervalMs must be greater than 0.")
    return FileSettings(path=path, replay_interval_ms=delay, loop=loop)


def _legacy_file(sec: SectionProxy, data_format: str) -> FileSettings:
    delay = _get(sec, "FileReadDelay", float) if "FileReadDelay" in sec else _get(sec, "ReplayIntervalMs", float, 6000.0)
    return _existing_file(sec, sec.get("FilePath") or f"data\\{data_format}.txt", delay, _get(sec, "Loop", _bool, True))


def _poc_file(sec: SectionProxy) -> FileSettings:
    return _existing_file(sec, _req(sec, "FilePath"), _req(sec, "ReplayIntervalMs", float), _req(sec, "Loop", _bool))


def _parity(raw: str) -> str:
    raw = raw.strip()
    return PARITY_CODES.get(raw, raw[:1].upper())


def _serial(sec: SectionProxy, legacy: bool) -> SerialSettings:
    keys = (("ComPortNo", "ComPortBaud", "ComPortParity", "ComPortBitLength", "ComPortStopBits") if legacy
            else ("Port", "BaudRate", "Parity", "DataBits", "StopBits"))
    port_key, baud_key, parity_key, bits_key, stop_key = keys
    port = _req(sec, port_key).strip()
    if port.isdigit():
        port = f"COM{port}"
    baud = _req(sec, baud_key, int)
    parity = _parity(_req(sec, parity_key))
    data_bits = _req(sec, bits_key, int)
    stop_bits = _req(sec, stop_key, float)
    timeout_ms = _get(sec, "TimeoutMs", int, 5000)
    flow = _get(sec, "FlowControl", default="none").strip().lower()
    encoding = _get(sec, "Encoding", default="ascii").strip()
    raw_terminator = _get(sec, "LineTerminator", default="\\r\\n").strip()
    try:
        terminator = codecs.decode(raw_terminator, "unicode_escape")
    except UnicodeDecodeError as exc:
        raise ConfigurationError(f"[{sec.name}] LineTerminator is not a valid escape sequence: {raw_terminator!r}") from exc

    n = sec.name
    _check(baud > 0, f"[{n}] baud rate must be greater than 0.")
    _check(parity in ("N", "E", "O", "M", "S"), f"[{n}] parity must be one of N, E, O, M, S.")
    _check(5 <= data_bits <= 8, f"[{n}] data bits must be between 5 and 8.")
    _check(stop_bits in (1, 1.5, 2), f"[{n}] stop bits must be 1, 1.5 or 2.")
    _check(timeout_ms > 0, f"[{n}] TimeoutMs must be greater than 0.")
    _check(flow in ("none", "rtscts", "xonxoff"), f"[{n}] flow control must be none, rtscts or xonxoff.")
    _check(bool(encoding), f"[{n}] Encoding must not be empty.")
    _check(bool(terminator), f"[{n}] LineTerminator must not be empty.")
    return SerialSettings(port, baud, parity, data_bits, stop_bits, timeout_ms, flow, encoding, terminator)


# ---------------------------------------------------------------- optional sections

def _section(parser: ConfigParser, name: str) -> Optional[SectionProxy]:
    return parser[name] if parser.has_section(name) else None


def _load_wind_sensor(parser: ConfigParser) -> WindSensorConfig:
    sec = _section(parser, "WindSensorConfig")
    if sec is None:
        return WindSensorConfig()
    reference = _get(sec, "WindDirectionReference", default="RELATIVE").strip().upper()
    _check(reference in ("RELATIVE", "TRUE"), "[WindSensorConfig] WindDirectionReference must be RELATIVE or TRUE.")
    image_type = _get(sec, "LocationImageType", int, 4)
    _check(0 <= image_type <= 4, "[WindSensorConfig] LocationImageType must be between 0 and 4.")
    return WindSensorConfig(_get(sec, "WindtrackerPortNumber", int, 14), reference, image_type)


def _load_wind_sensor_names(parser: ConfigParser) -> WindSensorNames:
    sec = _section(parser, "WindSensorNames")
    if sec is None:
        return WindSensorNames()
    return WindSensorNames(_get(sec, "WindSensor1Label", default="Starboard"),
                           _get(sec, "WindSensor2Label", default="Port"))


def _load_met_calibration(parser: ConfigParser) -> MetCalibrationConfig:
    sec = _section(parser, "Met_Calibration")
    if sec is None:
        return MetCalibrationConfig()  # absent section: every channel disabled
    channels = {
        field: CalibrationChannel(_req(sec, f"{key}Enabled", _bool), _req(sec, f"{key}Constant", float),
                                  _req(sec, f"{key}Factor", float))
        for field, key in CALIBRATION_CHANNELS
    }
    return MetCalibrationConfig(**channels, pressure_height=_req(sec, "PressureHeight", float))


def _load_manual_heading(parser: ConfigParser) -> ManualHeadingConfig:
    sec = _section(parser, "Manual_Heading")
    if sec is None:
        return ManualHeadingConfig()
    return ManualHeadingConfig(_get(sec, "ManualHeading", float, 0.0), _get(sec, "TurretLatitude", float, 0.0),
                               _get(sec, "TurretLongitude", float, 0.0),
                               _get(sec, "CentrelineCorrection", float, 0.0))


def _load_heave_display(parser: ConfigParser) -> HeaveDisplayConfig:
    sec = _section(parser, "HeaveDisplay")
    if sec is None:
        return HeaveDisplayConfig()
    return HeaveDisplayConfig(_get(sec, "HeaveAtSensorEnabled", _bool, False))


def _load_adcp(parser: ConfigParser) -> AdcpConfig:
    sec = _section(parser, "ADCP_Configuration")
    if sec is None:
        return AdcpConfig()
    adcp = AdcpConfig(_get(sec, "HeadDepth", float, 0.0), _get(sec, "Blanking", float, 0.0),
                      _get(sec, "BinSize", float, 0.0), _get(sec, "NumberOfBins", int, 0),
                      _get(sec, "UpdateRate", float, 0.0))
    _check(min(adcp.head_depth, adcp.blanking, adcp.bin_size, adcp.number_of_bins) >= 0,
           "[ADCP_Configuration] HeadDepth, Blanking, BinSize and NumberOfBins must be >= 0.")
    return adcp


def _load_tide_wave(parser: ConfigParser) -> TideWaveConfig:
    sec = _section(parser, "TideWave_Configuration")
    if sec is None:
        return TideWaveConfig()
    return TideWaveConfig(_get(sec, "HeadDepth", float), _get(sec, "WaterLevelCorrection", float, 0.0),
                          _get(sec, "UpdateRate", float, 0.0), _get(sec, "RemoteTideWaveLocationId", int, 0))


def _load_met_email_warnings(parser: ConfigParser) -> Optional[MetEmailWarningsConfig]:
    sec = _section(parser, "Met_EmailWarnings_Configuration")
    if sec is None:
        return None
    _check(len(sec) >= MET_EMAIL_OPTION_COUNT,
           f"[Met_EmailWarnings_Configuration] all {MET_EMAIL_OPTION_COUNT} options are required.")
    return MetEmailWarningsConfig(tuple(sec.items()))


def _load_amol(parser: ConfigParser) -> Optional[AmolConfig]:
    sec = _section(parser, "AMOL")
    if sec is None:
        return None
    return AmolConfig(
        test_mode=_req(sec, "TestMode", int),
        logging_mode=_req(sec, "LoggingMode", int),
        met_ocean_version=_req(sec, "MetOceanVersion").strip(),
        location_id=_req(sec, "LocationID", int),
        location_name=_get(sec, "LocationName", default="").strip(),
        location_short_name=_get(sec, "LocationShortName", default="").strip(),
        web_svc_url=_get(sec, "WebSvcURL", default="").strip(),
    )


def _load_rtdatalogger(parser: ConfigParser) -> Optional[RTDataLoggerConfig]:
    sec = _section(parser, "RTDataLogger")
    if sec is None:
        return None
    enabled = _get(sec, "Enabled", _bool, False)
    dll_folder = _req(sec, "DllFolder") if enabled else _get(sec, "DllFolder", default="RTDataLogger")
    return RTDataLoggerConfig(enabled, resolve_path(dll_folder),
                              resolve_path(_get(sec, "LoggingDir", default="RTDataLogger_LogFiles")))


def _load_operational_limits(parser: ConfigParser) -> Optional[OperationalLimits]:
    sec = _section(parser, "Operational_Limits")
    if sec is None:
        return None
    # ConfigParser keeps inline comments (`35 ; kts [VERIFY]`); strip them for this section only.
    raw = {key: value.split(";", 1)[0].strip() for key, value in sec.items()}
    amber = _convert(float, sec.name, "AmberFraction", raw.pop("amberfraction", "0.8"))
    _check(0 < amber < 1, "[Operational_Limits] AmberFraction must be between 0 and 1 (exclusive).")
    allowed = {key.casefold(): key for key in LIMIT_KEYS}
    limits = {}
    for key, value in raw.items():
        _check(key in allowed, f"[Operational_Limits] unknown key: {key}")
        number = _convert(float, sec.name, allowed[key], value)
        _check(number > 0 and number != float("inf"), f"[Operational_Limits] {allowed[key]} must be a positive number.")
        limits[allowed[key]] = number
    return OperationalLimits(amber, limits) if limits else None


def _load_operational_display(parser: ConfigParser) -> OperationalDisplayConfig:
    sec = _section(parser, "Operational_Display")
    if sec is None:
        return OperationalDisplayConfig()
    raw = (sec.get("CurrentSliceSeconds") or "").split(";", 1)[0].strip()
    if not raw:
        return OperationalDisplayConfig()
    seconds = _convert(float, sec.name, "CurrentSliceSeconds", raw)
    _check(0 < seconds < float("inf"), "[Operational_Display] CurrentSliceSeconds must be a positive number.")
    return OperationalDisplayConfig(seconds)


def _load_demo(parser: ConfigParser) -> DemoConfig:
    sec = _section(parser, "Demo")
    raw = ((sec.get("SeedHistoryHours") if sec is not None else None) or "").split(";", 1)[0].strip()
    if not raw:
        return DemoConfig()
    hours = _convert(int, "Demo", "SeedHistoryHours", raw)
    _check(0 <= hours <= 24, "[Demo] SeedHistoryHours must be an integer from 0 to 24.")
    return DemoConfig(hours)
