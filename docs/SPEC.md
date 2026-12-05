<!--
Transcribed from 55 photos in current_spec/ (IMG_3549..IMG_3603) of
C:\#GitHub\MetRTNextGen\current_spec_md.txt (1,647 lines, 210,700 chars).
Photo text is the source of truth. "[?]" marks text that was unreadable or cut off in the photo.
Original line numbers are noted as <!-- Lnnn --> anchors at section starts.
-->

# MetRTGen2 – Evidence-Based Reconstruction Specification (current system)

Snapshot: repository `C:\#GitHub\MetRTNextGen`, git HEAD `303e3b2` (2026-12-03 17:04 +0700, "TideWave-02: record failed Wave buffer recovery attempt"), working tree dirty only in `.gitignore`. 308 unit tests are discovered under `tests/` (discovery only was run for this document; nothing else was executed against sensors or networks).
Purpose of this document: a self-contained specification from which another engineer/AI agent can rebuild MetRTGen2 without the source. It was produced by reading the source, tests, captures, tickets, ADRs and legacy artifacts. It does **not** copy the older `docs/architecture/SPEC.md`; where that file or other docs disagree with the code, the code wins and the conflict is listed in section 9.7.

## 0. Conventions

### 0.1 Evidence labels
| Label | Meaning |
|---|---|
| VERIFIED | Read directly in current source and/or reproduced from a real capture, real DB row or real legacy output (a test or script exists). |
| OWNER-CONFIRMED | Stated by the project owner in tickets/SPEC (e.g. active sensor scope, SensorDepth source, Wave/Tide send cadence, TEST DB row confirmations). |
| IMPLEMENTED | Present in current code and wired, but no independent real-device or legacy evidence. |
| INFERRED | Deduced from code shape, naming or partial evidence; not proven. |
| UNKNOWN | No evidence available; stated as a gap. Never guess. |

### 0.2 Confirmed constraints (owner)
* Active sensors: **RM Young** (meteorology/wind), **AWAC/ADCP** (current profile), **MidasDWR** (wave and tide), **TSS1** (motion). Obsolete formats are not implementation targets.
* `SharedInputModel` is the dashboard source of truth.
* MidasDWR `HeadDepth` (`[TideWave_Configuration] HeadDepth`) is the **SensorDepth** sent in Wave/Tide datagrams (not `[ADCP_Configuration] HeadDepth`).
* Wave/Tide DB schemas and server mapping were already investigated (section 8.6). TideWave-01A/B/C are CLOSED. Motion is merged into master.
* No secrets appear here. Credential-bearing config files (`poc_RTDataLogger/*.config`, `host.config`) are referenced by name only.

### 0.3 Repository map (what exists)
| Path | Content | Role |
|---|---|---|
| `src/` | 49 tracked files (about 45 Python modules) | Application (the only code that matters for reconstruction) |
| `config/metrtgen2.ini` | Gen2 configuration in legacy MetOceanRT layout | Runtime config |
| `congfit/` | `MetOceanRT_Legacy_ini.txt`, `MetOceanRT_Gen2_dev.txt`, `MetOceanRT_Gen2_new.txt` | Legacy vs Gen2 INI samples (used by `test_legacy_config.py`) |
| `tests/` | 25 test modules + `adcp_fixtures.py` | Unit/integration tests (`unittest`) |
| `data/` | replay fixtures and real captures (RM Young, AWAC, MidasDWR, 730D, Continental) | FILE-mode inputs. NOTE: `.gitignore` lists `data/` but many files are tracked |
| `captures/` | `sensor_TTS_DMS-25.bin` (real TSS1 capture, 1,999,750 bytes), MidasDWR binary logs | Real captures |
| `RawData/` | Output of `LogRaw=1` | Runtime output |
| `db_ref/` | `TBLWAVE_top20.txt`, `TBLTIDE_top20.txt` | Real legacy DB rows (golden evidence) |
| `open_ticket/` | Tickets 00-07, Motion-00..06, TideWave-00..02 and probe scripts | Activity/decision records |
| `docs/architecture/` | `SPEC.md` (1,000+ lines), ADRs (`decisions.md`), inventory | Prior documentation (partly stale) |
| `docs/extracted/` | `tidewave-trace.md`, `motion-trace.md`, `current-adcp-trace.md`, pylabview extraction | Legacy LabVIEW trace evidence |
| `poc_RTDataLogger/` | `RTDataLogger4.dll`, dependencies, configs (secret-bearing) | Legacy DLL set |
| `poc_MetOceanRT/` | Legacy LabVIEW MetOceanRT executable package | Legacy reference |
| `15585-meto-WinDT-RTDataLogger/` | C# source of RTDataLogger (`RTDataLogger2/LogData.cs`, `TransmitData.cs`, `Services/MetoApiService.cs`) | Legacy source, read-only |
| `labview_trace/`, `pylabview/` | LabVIEW block-diagram screenshots/extraction tooling | Legacy evidence |
| `.github/skills/rtdatalogger-test/` | `SKILL.md`, `scripts/rtl.py`, `rtl_common.py` | Offline-by-default RTDataLogger test harness |

Repo-hygiene facts: (a) `config/metrtgen2.ini` points `[Met_Source] FilePath = data\RMYoung_2.txt`, which exists in the working folder but is **not tracked** (`git ls-files` does not list it); on a clean clone `load_settings` raises `ConfigurationError("File.FilePath does not exist")`. (b) `.gitignore` ignores `tests/`-adjacent evidence folders (`data/`, `captures/`, `db_ref`, `RawData/`, `tools/`, `labview_trace/`, `15585-meto-WinDT-RTDataLogger/`) although many files in them were committed earlier.

---

## 1. System purpose and end goal

### 1.1 Business/operational purpose
MetRTGen2 is the Python/PySide6 replacement for the legacy LabVIEW application **MetOceanRT** used on Chevron offshore locations. MetOceanRT acquires meteorology (RM Young anemometers + weather station), current profile (AWAC ADCP), wave/tide (MIDAS DWR) and vessel motion (TSS/DMS) data from COM ports, shows operator dashboards (reference images `docs/references/Dashboards Ref/*.png`), computes one-minute/ per-record summaries and delivers them through `RTDataLogger4.dll` (a .NET Framework client) to the MetOcean Azure web service/SQL database (tables `TBLMETDATA`, `TBLCURRENT`, `TBLWAVE`, `TBLTIDE`, `TBLMOTION`).

### 1.2 Target capabilities (intended final system)
1. Acquire the four active sensor types from serial ports (PORT) or recorded files (FILE).
2. Parse, validate, calibrate and summarize to the same numbers the legacy system produced.
3. Show them on a desktop (PySide6) and a LAN browser dashboard fed from one in-process model.
4. Keep raw data logs.
5. Deliver legacy-compatible datagrams to TEST then PROD through the *original* `RTDataLogger4.dll` (reused through pythonnet, not rewritten).

### 1.3 Current implementation versus intended final system
| Capability | Status | Evidence |
|---|---|---|
| RM Young FILE+PORT acquisition, parse, calibration, pressure correction, gust, dashboards | IMPLEMENTED; PORT verified on COM3 (2026-10-01, delivery only, not accuracy) | `docs/poc/rm-young-port-monitoring.md`, `src/rm_young_*.py` |
| AWAC acquisition (PORT/FILE), frame assembly, checksum, parse, display model, history, dashboards | IMPLEMENTED; VERIFIED on real capture `data/AWAC_BELQ_bin_can_run.txt` (31 frames); live PORT not run on hardware | `tests/test_awac_real_capture.py` |
| MidasDWR acquisition (PORT/FILE), parse, processing, dashboards | IMPLEMENTED; replay-VERIFIED on real captures (TideWave-01A/B/C CLOSED); live PORT user-reported only | `tests/test_wave_tide*.py` |
| TSS1 motion acquisition, parse, statistics, CAP437 view, dashboards | IMPLEMENTED; VERIFIED on real capture (74,062 records) | `tests/test_motion*.py` |
| RTDataLogger Meteorology → TEST | IMPLEMENTED; OWNER-CONFIRMED DB rows (Ticket 04/05) | `open_ticket/Ticket-04,05` |
| RTDataLogger Current → TEST | IMPLEMENTED; one 30-row profile OWNER-CONFIRMED (Ticket 06) | `open_ticket/Ticket-06` |
| RTDataLogger Wave and Tide → TEST | IMPLEMENTED; one fixture-value Wave row and one Tide row OWNER-CONFIRMED in TEST DB (2026-12-03); buffer recovery for Wave FAILED/NOT VERIFIED (attempt 1); Tide recovery not run; live DWR run not done | `open_ticket/Ticket-TideWave-02` Findings |
| RTDataLogger Motion → TEST/PROD | **NOT IMPLEMENTED in the runtime**: formatter exists (`rtdatalogger_motion_payload.py`), `RtDataLoggerService` never calls it and nothing calls `SharedInputModel.take_motion_minute` | grep of `src/` |
| PROD delivery | Blocked by design: gate allows only the TEST host | `rtdatalogger_gate.py` |
| GPS/Navigation/AIS/HMS100/RMY pressure/remote ocean data/email warnings/NMEA wind-tracker output | NOT implemented (out of current scope) | section 4.5 |

TideWave-02 status (assigned after inspecting the implementation): implementation DONE (formatters, service path, gate, tests), TEST delivery of one Wave and one Tide record VERIFIED by owner DB queries; ticket header still says OPEN because buffer-recovery verification (Wave attempt 1 failed with unknown cause) and live-data run are outstanding. The ticket header line "no TEST send yet" is stale (see 9.7).

### 1.4 Scope and limitations
* Single process, single machine (Windows, 64-bit Python 3.11), single location.
* One active weather source (`System.ActiveSensor`), plus at most one reader each for Wave/Tide, Current, Motion per enabled section (the runtime builds one per matching section).
* No persistence of its own beyond raw logs and NDJSON capture; DB delivery and buffering belong to the legacy DLL.
* Dashboards are read-only. No alarms, no remote control.
* Live-hardware validation (PORT) of MidasDWR, AWAC and TSS1 is absent; units/datum fields marked `[VERIFY]` in the INI are unverified.

---

## 2. System architecture and design

### 2.1 Component inventory and responsibilities
| Component (file) | Class/function | Responsibility | Depends on |
|---|---|---|---|
| `config.py` | `load_settings`, `PocSettings` and nested frozen dataclasses | Read/validate INI, resolve paths | stdlib `configparser` |
| `acquisition_runtime.py` | `AcquisitionRuntime` | Sole owner of readers; builds model, logger, parsers; starts/stops everything; weather pipeline `_publish_weather` | all readers, `rtdatalogger_service` |
| `reader_factory.py` | `create_input_reader` | Choose `FileReader` (if `settings.file`) else `SerialReader` for the active (weather) sensor – **by transport, not by DataFormat** | `file_reader`, `serial_reader` |
| `input_reader.py` | `RawMessageReader` | Thread base class for line sources: `emit_raw_message`, status | model, logger |
| `file_reader.py` / `serial_reader.py` | `FileReader`, `SerialReader` | Line replay / `serial.Serial.read_until(terminator)` | pyserial |
| `rm_young_parser.py` | `RMYoungParser.parse` | 12-token record → `WeatherSnapshot` | – |
| `rm_young_calibration.py` | `RMYoungCalibrationEngine.calibrate` | gust window, (v+const)*factor, pressure correction | `gust_processor`, `pressure_correction` |
| `shared_model.py` | `SharedInputModel`, `InputSnapshot` | Lock-protected state | all snapshot dataclasses |
| `wave_tide.py`, `wave_tide_reader.py` | `MidasDWRParser`, `Parse730DParser` (legacy), `WaveTideSourceReader` | MidasDWR text → `WaveTideRecord`; thread; FILE/PORT | model, `raw_log_file` |
| `current_adcp.py`, `current_reader.py`, `current_factory.py`, `current_snapshot.py` | AWAC/Continental parser, frame assemblers, `CurrentSourceReader`, `create_current_reader` | ADCP chain | model |
| `motion.py`, `motion_reader.py`, `motion_view.py` (+legacy `motion_em3000.py`, `motion_spbin3.py`) | TSS1 parser, `LineFramer`, stats, `MotionSourceReader`, `motion_view` | Motion chain and view shaping | model |
| `message_logger.py`, `raw_log_file.py` | `MessageLogger`, `RawLogFile` | NDJSON capture; raw data files | – |
| `rtdatalogger_host.py` | `load_logdata_type` | pythonnet `netfx` host for the DLL | pythonnet |
| `rtdatalogger_adapter.py` | `RtDataLoggerAdapter` | LogData lifecycle, property order, `invoke`, shutdown grace | host |
| `rtdatalogger_gate.py` | `evaluate_gate`, `GateResult` | Fail-closed TEST-only pre-send gate | config |
| `rtdatalogger_service.py` | `RtDataLoggerService` | Own thread; one-minute Met, Current and Wave/Tide ticks | adapter, gate, payload modules |
| `rtdatalogger_*_payload.py` | `format_*_datagram` | Pure datagram formatters (met, current, wavetide, motion) | – |
| `met_minute_collector.py`, `meteorological_statistics.py`, `meteorological_summary.py` | collector/accumulator/summary builder | One-minute Met summary | – |
| `pyside_dashboard.py`, `pyside_widgets.py`, `current_widgets.py`, `met_widgets.py` | `OperatorMainWindow`, pages, custom-painted widgets | Desktop UI (all four modules used; six older gauge classes in `pyside_widgets.py` are unused) | model |
| `web_dashboard.py` | `LocalWebDashboard`, `snapshot_payload` | Stdlib HTTP server + inline HTML/JS | model |
| `run_dashboard.py` | `main` | Launcher; resolves config path | pyside_dashboard |
| `dashboard.py` | Streamlit POC | **Dead/legacy**: needs `streamlit`, `plotly` (not in `pyproject.toml`), has its own `parse_rm_young_message` | – |
| `meteorological_formatter.py`, `nmea_checksum.py` | `$WIMWV`/`$PRMET` NMEA composers | **Unwired** (tests only): legacy "wind tracker" output | – |

### 2.2 End-to-end data flow
```
COM port / replay file (per sensor)
   |  (one reader thread per sensor; AcquisitionRuntime owns them)
   v
Weather:  RawMessageReader.emit_raw_message -> model.publish_raw_message + MessageLogger NDJSON
            └ AcquisitionRuntime._publish_weather: RawLogFile.write -> RMYoungParser -> RMYoungCalibrationEngine -> model.publish_weather
                                                   └ RtDataLoggerService.observe(raw, calibrated)   (guarded)
Wave/Tide: WaveTideSourceReader._consume_line -> publish_raw_message + NDJSON + RawLogFile -> MidasDWRParser -> model.publish_wave_tide
Current:   CurrentSourceReader: frame assembler -> parse_awac -> build_display -> model.publish_current(record, display, received_at)
Motion:    MotionSourceReader: LineFramer -> parse_tss1_line -> model.publish_motion | model.reject_motion
   v
SharedInputModel (one threading.Lock; immutable snapshots)
   ├─> PySide6 OperatorMainWindow (QTimer 1000 ms -> model.snapshot())
   ├─> LocalWebDashboard (GET / and GET /api/state; client polls 1000 ms)
   └─> RtDataLoggerService worker thread (every 60 s: _tick_met, _tick_current, _tick_wave_tide) -> format_* -> RtDataLoggerAdapter.invoke -> RTDataLogger4.dll
         (LogMetData/LogCurrentData/LogWaveData/LogTideData) -> Azure web service -> SQL
                                                    └ on failure the DLL buffers to <LoggingDir>\Buffer_<Type>.txt and retries on next call
```

Important data-flow facts (VERIFIED in code):
* Weather is the only domain that publishes `latest_raw_message` through `RawMessageReader`; Wave/Tide ALSO calls `publish_raw_message` (overwrites `latest_raw_message`/`last_update_utc`, known defect F1; Current and Motion do not).
* Only the weather path feeds `RtDataLoggerService.observe`; Current/Wave/Tide records are *pulled* by the service from the model histories.
* Barometric pressure feeds Wave/Tide: `WaveTideSourceReader._baro_pressure_dbar` = calibrated weather pressure (hPa) / 100 if `last_weather_update_utc` is younger than 7200 s, else 0.

### 2.3 Runtime lifecycle, threading, startup and shutdown
Startup (`run_dashboard.py:main` → `pyside_dashboard.main(config_path)`), VERIFIED:
1. Config path = `$METRTGEN2_CONFIG` or `<root>\config\metrtgen2.ini`. `load_settings`; `ConfigurationError` → `SystemExit("Startup configuration error: ...")`.
2. `AcquisitionRuntime(settings)`: builds `SharedInputModel`, `MessageLogger(capture_directory)` (creates dir), weather parser/calibration engine, weather reader (`create_input_reader`), Wave/Tide readers (every enabled section whose lowercase name is `tidewave_source`, `dwr` or `tide`), Current readers (`current_source`), Motion readers (`motion_source`), RTDataLogger service (None unless enabled). Reader construction errors for Current/Motion are caught: status `error` on that domain only, weather continues. Wave/Tide reader construction errors (bad format, no source) are NOT caught (propagate).
3. `runtime.start()`: `_reader.start()`, then wave/tide, current, motion readers, then `_rtdatalogger_call("start")`.
4. Web server: `LocalWebDashboard(model, bind=$METRTGEN2_WEB_BIND_ADDRESS or "0.0.0.0", port=$METRTGEN2_WEB_PORT or settings.dashboard.port, tide_head_depth, motion_freshness)`; `start()`; a busy port raises (no fallback).
5. `QApplication`; `OperatorMainWindow(settings, runtime, web_dashboard)`; `show()`; `app.exec()`.
Shutdown: `OperatorMainWindow.closeEvent` → `web_dashboard.stop()` then `runtime.stop()`: RTDataLogger `stop` (join ≤ 25 s; adapter waits up to 15 s after last invoke for in-flight .NET transmit threads, then `Dispose`), then motion, current, wave/tide, weather readers (`stop()` sets event, joins), closes weather raw log.
Threads (all daemon): `metrtgen2-input-reader` (weather), `metrtgen2-<section>-file-reader` (wave/tide; name used for PORT too), `metrtgen2-current-reader`, `metrtgen2-motion-reader`, `RTDataLogger service`, `metrtgen2-web-dashboard` (+ per-request threads from `ThreadingHTTPServer`), the Qt main thread. The DLL additionally starts a foreground .NET thread per `Log*Data` call (not joinable from Python; killed by process exit).
Limits: FILE replay sleeps are not interruptible in weather/motion paths (join timeout `delay+1` s for weather); Wave/Tide uses `Event.wait`.

### 2.4 SharedInputModel contract (the only coupling point)
`InputSnapshot` (frozen): `connection_status` (weather: `not_started|connected|error|stopped`), `last_update_utc`, `latest_raw_message`, `last_error`, `weather: WeatherSnapshot|None`, `last_weather_update_utc`, `wave_tide: WaveTideSnapshot`, `current: CurrentSnapshot`, `motion: MotionSnapshot`.
Mutators (each takes the single lock): `set_connection_status`, `publish_raw_message(msg, received_at)`, `publish_weather(w)` (stamps `last_weather_update_utc=now UTC`), `set_error(detail)`, `set_wave_tide_status`, `publish_wave_tide(record)` (appends to `wave_history`/`tide_history`, each capped to the **latest 360**, sets `latest_*`, status `connected`, `last_update_utc=record.received_at`; other `kind` values ignored), `set_current_status`, `publish_current(record, display, received_at)` (requires tz-aware `received_at`; appends a history row `(received_at.timestamp(), speed/dir deepest, speed/dir middle, speed/dir surface)` only when all three rose depths exist; history capped to **30**; `latest` always replaced), `set_motion_status`, `publish_motion(record)` (feeds `MotionStatisticsAccumulator`, `MotionDashboardHistory` (60 per-second points), `Cap437Window` (600 per-second ring); counts valid/unsettled), `reject_motion`, `take_motion_minute(time)` (closes statistics window; **never called by the runtime**), `version` (runtime counter incremented per raw message incl. rejected ones), `raw_message`.
`WeatherSnapshot` fields: `observed_at` (naive datetime parsed from the record), `wind_speed_1`, `wind_direction_1`, `wind_gust_1`, `wind_speed_2`, `wind_direction_2`, `wind_gust_2`, temperature, humidity, pressure, rainfall (all `Optional[float]`), `raw_message`.
Snapshots are replaced wholesale; consumers treat them read-only. Weather freshness = age of `last_weather_update_utc` (publication time of the last *valid* record), not the sensor clock (ADR-004).

### 2.5 Error handling and recovery
| Failure | Behavior (VERIFIED) |
|---|---|
| Reader exception (weather) | `set_error(detail)` → status `error`, `last_error`, NDJSON transport event; thread ends; **no automatic reconnect** |
| Serial read timeout (weather) | `read_until` returns empty → loop continues silently |
| Wave/Tide reader exception | status `error`; thread ends. Normal end → `stopped` |
| Current per-frame errors (checksum 5050, other `AdcpError`, `ValueError`, `struct.error`) | non-fatal: status stays `connected`, error text shown; idle > 5 s → `FrameReadTimeout`, status `connected` with detail, one transport log per idle streak. `NotVerifiedError`/unexpected → status `error`, thread ends |
| Motion invalid record | `reject_motion()`; PORT timeouts → status `timeout` with `Timeout after N seconds` |
| Bad Current/Motion setup | status `error` for that domain only |
| RTDataLogger any problem | contained: `_rtdatalogger_call` and the service catch all exceptions and log `rtdatalogger_*` transport events; acquisition/dashboards unaffected |
| API down / auth failure | handled **inside the DLL**: datagram appended to `Buffer_<Type>.txt`; retried on the next `Log*Data` call of the same type (details 8.5) |
| Hard kill during send | in-flight record may be lost (VERIFIED Ticket 05 case D); the adapter's 15 s grace avoids loss on clean stop |

### 2.6 Deployment architecture
* Windows workstation, conda env `C:\ProgramData\Miniconda3\envs\MetRTGen2` (Python 3.11.16, `pyserial 3.5`, `PySide6 6.11.2`, `pythonnet 3.2.1`, `clr_loader 0.3.1`).
  `pyproject.toml` lists only `pyserial>=3.5,<4` and `PySide6>=6.8,<7` – **pythonnet is required for RTDataLogger but not declared** (gap).
* Launch: `src\run_dash_with_env.bat` → `"C:\ProgramData\Miniconda3\envs\MetRTGen2\python.exe" "C:\#GitHub\MetRTNextGen\src\run_dashboard.py"`; `pause`.
* Embedded web server: default `0.0.0.0:<DashboardPort 8501>`; LAN clients use `http://<host>:8501/`. The INI keys `Mode`/`TestSiteBindAddress` (192.168.0.154) do **not** control binding (see 5.3).
* RTDataLogger DLL folder (default `<project root>\RTDataLogger`, not in the repo) is staged by `open_ticket/ticket01_stage.ps1`: copies `*.dll`, `*.xml`, `*.pdb` (not `XYWin*`) from `poc_MetOceanRT` and copies `MetOceanRT.exe.config` to `host.config`, then `Unblock-File` (Mark-of-the-Web otherwise causes `FileLoadException 0x80131515`). No `secrets.config` is needed (owner-confirmed).
* Local output folders: `data\capture\raw-messages.ndjson`, `RawData\`, `<LoggingDir>` (default `RTDataLogger_LogFiles`).

### 2.7 Design decisions and constraints (ADR summary; code is authoritative where noted)
ADR-001 single COM-port owner (`AcquisitionRuntime`); ADR-002 SharedInputModel is the source of truth; ADR-003 browser reads processed data only (no raw messages in `/api/state`); ADR-004 one data model, freshness from valid publication time; ADR-005 embedded browser dashboard in the desktop process; ADR-006/009 pages per enabled sensor, no fabricated values; ADR-007 "Hmax only for 730D" (**superseded by code**: Hmax is recomputed for MidasDWR too; confirmed TideWave-01A); ADR-008 "RTDataLogger deferred" (**superseded**: implemented in Tickets 00-07); ADR-010 operational data separate from persistence data.
Hard constraints: (1) parsers never depend on UI; (2) one reader per port, owned by the runtime; (3) RTDataLogger problems never stop acquisition; (4) never send to anything but the exact TEST host (gate); (5) do not add Python-side buffering/retry/auth.

---

## 3. Main and core functionality

### 3.1 Acquisition (PORT / FILE / NONE)
Generic rules from `config.py`:
* `DataSource` (case-insensitive) `FILE | PORT | NONE`; `NONE` ⇒ section disabled (no reader, no tab). Fallback chain when `DataSource` absent: `SourceType`, then `[System] InputMode`.
* PORT uses pyserial: port, baud, bytesize, parity (`N/E/O/M/S`), stopbits (1, 1.5, 2), `timeout`, `rtscts`/`xonxoff` from `FlowControl`.
* FILE: replay with delay `FileReadDelay` ms between **records**, `Loop` (default true) restarts at EOF.
Per domain:
| Domain | PORT read | FILE replay | Timeout semantics |
|---|---|---|---|
| Weather (`RawMessageReader`) | `port.read_until(LineTerminator.encode(Encoding))`, decode with `errors="replace"`, each non-empty chunk is one message (terminator **retained** in text; parser tolerates via `split()`) | text file opened `utf-8-sig`, each line `rstrip("\r\n")`, `sleep(FileReadDelay/1000)` after every line | none (blank reads ignored) |
| Wave/Tide | `read_until(terminator)` per line → `_consume_line` | file lines; **MidasDWR paced once per `>` prompt line** (`stop.wait(FileReadDelay/1000)`), other formats per line | none |
| Current | raw bytes via short serial poll (0.25 s), `AwacFrameAssembler`, idle timeout 5.0 s | `extract_frames` pre-splits file into checksum-valid frames; `ListFrameSource` waits `FileReadDelay` before each frame, loops if `Loop` | 5 s idle |
| Motion | TSS1: `read_until(b"\r\n")`; empty read = timeout | file read in 65,536-byte chunks, `LineFramer`, delay applied **per frame** | `Timeout after N seconds` status |

### 3.2 Per-message processing and publication
Weather `AcquisitionRuntime._publish_weather(raw)`: (1) `RawLogFile.write(raw)` if `LogRaw`; (2) `_weather_version += 1`; (3) `RMYoungParser.parse(raw, version)`; if `None` → nothing else (raw already stored in model/NDJSON by the reader); (4) `RMYoungCalibrationEngine.calibrate(weather, met_calibration, wind_sensor)`; (5) `model.publish_weather(calibrated)`; (6) `service.observe(weather(raw), calibrated)`.
Exact formulas are in 4.1.3; Wave/Tide in 4.3.4; Current in 4.2.4; Motion in 4.4.4.

### 3.3 Raw data logging
* `MessageLogger`: file `<CaptureDirectory>\raw-messages.ndjson`, append, UTF-8, `\n`. Events: `{"event_type":"raw_message","received_at_utc":<ISO-8601 UTC>,"raw_message":<text>}`; `{"event_type":"transport","occurred_at_utc":<ISO>,"state":<str>[, "detail":<str>]}`; compact separators, `ensure_ascii=True`. Written for weather and Wave/Tide lines (not Current/Motion frames). Transport states used: `connected`, `stopped`, `error`, `timeout`, `rtdatalogger_error|info|blocked`.
* `RawLogFile` (`LogRaw=1`): `RawData\<DataFormat>_<yymmddHHMMSS local>.txt` (falls back to section name if no format), `write(text)` appends CRLF if the text does not already end in `\r\n`/`\n`; `write_bytes` writes exact bytes (no encoding/EOL) – the file is opened as UTF-8 text `newline=""` and binary goes through `.buffer`; new file when current size `>= 5,000,000` bytes (checked before each write, so a file can exceed 5 MB by one write). Used by: weather (active sensor only, `_publish_weather`), Wave/Tide (per line), Current (**PORT only**, raw chunks before parsing), Motion (all raw chunks, both PORT and FILE).

### 3.4 Dashboard publication
Both dashboards pull `model.snapshot()` once per second (section 6). Nothing is pushed.

### 3.5 RTDataLogger integration and transmission (summary; full contract in section 8)
`RtDataLoggerService` is enabled only when `[RTDataLogger] Enabled=1`, `[AMOL]` exists and `TestMode ∈ {0,1}`. Worker thread: (TestMode 0) gate → adapter start (≈10 s DLL startup off the main thread) → `RUNNING`; then `while not stop_event.wait(60.0): _tick()`. `_tick()` = `_tick_met()`, `_tick_current()`, `_tick_wave_tide()`. All timestamps in datagrams are **local time at logging** (`datetime.now()` truncated to seconds), not sensor time.
Triggers: Met – every 60 s tick if ≥1 weather sample was observed during the interval; Current – every tick if the latest profile's `received_at` differs from the last sent; Wave – each new `verify_wave`-passing wave record; Tide – each new tide record with finite `Depth`. Motion – none.
Failure behavior: an `invoke` returning False records `rtdatalogger_error` and is not retried by Python; formatter exceptions are caught per record; records failing validation are skipped permanently.

---

## 4. Sensor equipment and support

### 4.0 Summary table
| Domain | Equipment | Format | Transport | Parser entry | Status |
|---|---|---|---|---|---|
| Meteorology / wind | RM Young anemometers (2) + temp/RH/pressure/rain, delivered as one 12-token text record | `RMYoung` | PORT (pyserial line) / FILE | `RMYoungParser.parse` (hard-wired in `AcquisitionRuntime`) | ACTIVE |
| Current profile | Nortek AWAC ADCP | `AWAC` binary record `0xA5 0x20` | PORT / FILE | `parse_awac` via `make_parser` | ACTIVE |
| Wave / Tide | MIDAS DWR (manufacturer/model not stated in repository evidence) | `MidasDWR` tab text | PORT / FILE | `MidasDWRParser.parse_line` | ACTIVE |
| Motion | TSS DMS-25 (TSS1 output) | `TSS1` ASCII | PORT / FILE | `parse_tss1_line` via `motion_reader.FORMATS` | ACTIVE |

Equipment model/units are UNKNOWN where the INI says `[VERIFY]` (RM Young `Model`, units, Motion units, Wave/Tide vertical reference).

### 4.1 RM Young – Meteorology / Wind

#### 4.1.1 Purpose, transport, configuration
Two cup/propeller anemometers (labels "Starboard" and "Port" from `[WindSensorNames]`) plus temperature, humidity, pressure and rain, reported once per record. Config: `[Met_Source]` (`DataFormat = RMYoung`, active when `[System] ActiveSensor = Met_Source`). PORT example in INI: COM3, 9600 8N1, `TimeoutMs=10000`, `FlowControl=none`, `Encoding=ascii`, `LineTerminator=\r\n` (observed on the 2026-10-01 COM3 test; not universal). The record is produced by an upstream logger/"translator" (it supplies 3-second gusts); the physical RM Young model and the translator hardware are UNKNOWN (`Model=` blank; 05103 is only a historical candidate).

#### 4.1.2 Datagram structure, framing, validation (VERIFIED)
* One ASCII line per record, whitespace-delimited, **exactly 12 tokens**: `date time ws1 wd1 wg1 ws2 wd2 wg2 temp rh pressure rain`. Framing = terminator `\r\n` (PORT) or line end (FILE). **No checksum, no start character.**
* Date/time: tokens 0-1 joined by a space, tried as `%y-%m-%d %H:%M:%S` then `%d-%m-%y %H:%M:%S`; neither → record rejected (not published). The formats are ambiguous (e.g. `10-08-12`): the first successful format wins. `observed_at` is a naive datetime (sensor/translator clock; the COM3 device clock was historical, so freshness never uses it).
* Numeric tokens: `float()`; non-numeric (`******`) or non-finite → `None` (field unavailable, record still published).
* Token count ≠ 12 → rejected (`None`). The raw line is still stored (`latest_raw_message`, NDJSON, raw log) and increments the version counter.

Real examples (VERIFIED):
```
20-06-12 09:22:34 008.8 255.8 007.7 006.0 236.0 005.8 029.5 067.0 1006.0 000.0      (data\RMYoung_2.txt; replay file, 2020-06-12)
20-06-12 09:22:34 008.8 255.8 007.7 006.0 236.0 005.8 029.5 067.0 ****** 000.0      (src\data\RMYoung.txt: pressure missing)
10-08-00 00:34:09   0.0 49.2 0.0 0.0 354.9 0.0 -74.9 -25.0 475.4 0.0\r\n            (real COM3 frame; parses as %d-%m-%y = 2000-08-10)
```

Field table:
| # | Token | Field | Type | Unit (INI `[VERIFY]`) |
|---|---|---|---|---|
| 0-1 | date, time | `observed_at` | datetime | – |
| 2 | ws1 | `wind_speed_1` | float | knots (`WindUnits`) |
| 3 | wd1 | `wind_direction_1` | float | deg, wind-FROM, relative (`WindDirectionReference=RELATIVE`) |
| 4 | wg1 | `wind_gust_1` | float | knots, translator 3-s gust |
| 5-7 | ws2, wd2, wg2 | sensor 2 equivalents | float | same |
| 8 | temp | `temperature` | float | degC (unverified) |
| 9 | rh | `humidity` | float | % (unverified) |
| 10 | pressure | `pressure` | float | hPa (unverified) |
| 11 | rain | `rainfall` | float | mm (unverified) |

#### 4.1.3 Processing (VERIFIED, `rm_young_calibration.py`, `gust_processor.py`, `pressure_correction.py`)
Order in `RMYoungCalibrationEngine.calibrate(weather, MetCalibrationConfig, WindSensorConfig, external_heading=0.0)`:
1. Gust: `GustProcessor.process(observed_at, gust1, gust2)`: append non-None gusts to two deques keyed by `observed_at`; drop entries older than `observed_at - 2 minutes`; output = max over the deque (or None). Uses the *record* clock, independent per sensor.
2. Generic channel: `apply(v, ch) = 0.0 if not ch.enabled or v is None else (v + ch.constant) * ch.factor`. Used for ws1, ws2, temperature, humidity, rainfall.
3. Direction: `0.0` if disabled/None else `(((v + constant) * factor) + external_heading + 360) % 360`. Runtime always passes heading 0.
4. Pressure: `calibrated = apply(pressure, pressure channel)`; then `correct_pressure(calibrated, pressure.enabled, PressureHeight)`:
   * not enabled or `calibrated is None` → return as is (so disabled ⇒ `0.0`);
   * `calibrated <= 0` → `None`;
   * `alt = 44330.77 - 11880.32 * P^0.190263`; `base = 1 - 0.00665*(alt - PressureHeight)/288.15`; `base <= 0` → `None`; result `1013.25 * base^5.25588` (hPa). (Constant is 0.00665 in code; a brief mentioning 0.0065 is wrong.)
   A missing raw pressure with the channel enabled therefore yields `None`.
5. Wind speed/direction, gusts: gusts are NOT multiplied by the speed factor.
Golden (VERIFIED by running the code with the shipped INI calibration: ws1 const 0 factor 1.001; wd1 const -2.0 factor 1.003; ws2/wd2 disabled; temp, hum enabled 0/1; pressure enabled const 10 factor 1.0, height 20.0; rain disabled):
```
in : 20-06-12 09:22:34 008.8 255.8 007.7 006.0 236.0 005.8 029.5 067.0 1006.0 000.0
out: ws1 8.8088  wd1 254.5614 (=(255.8-2.0)*1.003)  wg1 7.7  ws2 0.0  wd2 0.0  wg2 5.8
     temp 29.5  hum 67.0  pressure 1018.5235470726898 (=correct((1006+10)*1,h=20))  rain 0.0
in : 20-06-12 09:22:35 009.0 252.2 008.0 006.0 237.9 005.9 029.5 067.0 1006.0 000.0
out: ws1 9.009  wd1 250.9506  wg1 8.0 (max of 7.7, 8.0)  ws2 0.0  wd2 0.0  wg2 5.9  pressure 1018.5235...
Pure function checks (tests): correct_pressure(1000,True,0)=999.6900; (1000,True,35)=1003.952; (1006→1002.1238 with const 0 height 20); disabled → input; None → None; 0 or negative → None.
> **Reconstruction note (T04):** the photo (IMG_3557 line 274) reads `1006→1002.1238` as transcribed, but the formula gives 1008.2731 for 1006 and 1002.1238 for **1000** (h=20). The primary golden 1018.5235 (=correct(1016,h=20)) reproduces, so this example is treated as a typo in the original spec; the test keeps it as `expectedFailure`.
```
Calibration with test config (ws1 const 1.0 factor 2.0, input 3.0) = 8.0; wd1 const -2, input -350, heading 20 → 28.0.

#### 4.1.4 One-minute Meteorology summary (for RTDataLogger; VERIFIED)
`MetMinuteCollector.observe(raw, calibrated)`: `have_wind = raw.ws1 or raw.ws2 is not None`; `have_misc = any(raw.temp, raw.hum, raw.pressure is not None)`; `MeteorologicalStatisticsAccumulator.accumulate(calibrated, have_wind, have_misc)`:
* if have_wind: `no_of_wind+=1`; `ws1_total += ws1 or 0`; same ws2; `wdN_sin_total += sin(rad(wdN))`, `cos` (None→0); `wgN_max = max(prev, gust)`;
* if have_misc: `no_of_misc+=1`; temp, pressure, humidity totals; **`rainfall += rainfall`** (a sum, not average).
`take(observed_at)` builds the summary then resets: `wsN_average = total/no_of_wind`; `wdN_mean = atan2(sum_sin,sum_cos)` in degrees normalized to [0,360); `wgN_max`; `temperature/pressure/humidity_average = total/no_of_misc`; `rainfall` = sum; `pressure_available = a raw pressure was seen in the window`. Averages over zero counts are `None`.

#### 4.1.5 Normalized output, dashboards, logging, transmission
Normalized output is the calibrated `WeatherSnapshot` in the model. Dashboards: Meteorology page (section 6). Raw logging: NDJSON + optional `RawData\RMYoung_*.txt`. Transmission: `LogMetData` once per 60 s tick (section 8.3.1).

#### 4.1.6 Validation evidence and limitations
Evidence: `tests/test_rm_young_parser.py` (3), `test_rm_young_processing.py` (11; the pressure test re-implements the formula, so production equivalence relies on the explicit golden values above), COM3 capture 2026-10-01, TEST DB rows for Met (Ticket 04/05). Limitations: units, hardware model and calibration physical validity UNKNOWN; heading correction (`Manual_Heading`) not wired; legacy HMS100 gust logic (last 7 samples within 3 s) is NOT implemented; `GustProcessor` assumes monotonic `observed_at`.

### 4.2 AWAC / ADCP – Current profile

#### 4.2.1 Purpose, transport, configuration
Nortek AWAC profiler giving a velocity profile (bins). `[Current_Source]` must be literally named `Current_Source` (only `current_source` sections start a reader). `DataFormat` ∈ `AWAC | Continental` (supported); `WORKHORSE`, `WORKHORSE_PD8` raise `NotVerifiedError` (Current status `error`). PORT: INI default COM3 115200 8N1 (`[VERIFY]`). Geometry from `[ADCP_Configuration]` (`HeadDepth 6.8, Blanking 2, BinSize 2, NumberOfBins 30, UpdateRate 600 (unused)`).

#### 4.2.2 Setup derivation (`derive_setup`, VERIFIED from LabVIEW `sub_Read_ADCP_Config`)
`NumberOfBins<1` or `BinSize<=0` → `AdcpConfigError`. `interval=(N-1)//26+1`; `q=(N-1)//interval`; `depth_offset=HeadDepth+Blanking`; `max_grid_bin=interval*q+1`; `mid_grid_bin=interval*(q//2)+1`; `data_grid_rows=q+1`; `data_grid_interval=interval`. For N=30,BinSize 2,Head 6.8,Blank 2: interval 2, q 14, offset 8.8, max_grid_bin 29, mid 15, rows 15.

#### 4.2.3 Datagram and framing (AWAC record 0x20; all VERIFIED on the real capture)
All little-endian. Frame length for N bins: `cells_start + 9N + 2` rounded up to even, with `cells_start = 2 + 28 + 88 = 118` ⇒ N=30 → **390 bytes**; frame must be ≤ 510 bytes (Units is one byte counted in 2-byte words; larger N raises `AdcpConfigError`).
| Offset | Len | Type | Meaning |
|---|---|---|---|
| 0 | 1 | u8 | Sync `0xA5` |
| 1 | 1 | u8 | RecordID `0x20` (must match; other ids rejected; `Type=0` or `Units=0` never completes a frame) |
| 2 | 1 | u8 | Units = frame bytes / 2 (this is also the low byte of the header's RecordLength; byte 3 = high byte, 0 for N=30) |
| 4-9 | 6 | BCD | time: minute, second, day, hour, year (+2000), month (each `10*(b>>4)+(b&15)`, input clamped `min(b,99)` as in LabVIEW); invalid date → `record_time=None` + warning |
| 28-29 | 2 | i16 | temperature raw; `°C = raw*0.01` |
| 30-117 | 88 | – | undecoded gap |
| 118 | 6N | i16 | velocities, beam-major: beam1[0..N-1], beam2[0..N-1], beam3[0..N-1]; only beams 1 and 2 are used (as X and Y), beam 3 unused |
| 118+6N | 3N | u8 | amplitudes (unused) |
| end-2 | 2 | u16 | checksum |
Checksum (`awac_checksum`): `frame[0]==0xA5`, length even and ≥4; `(0xB58C + Σ u16LE(frame[:-2])) mod 65536 == u16LE(last two bytes)`; failure ⇒ `ChecksumError` (code **5050**, message "Checksum Error"). Odd lengths are rejected (LabVIEW would round; deliberate). Odd-total fill byte is INFERRED.
Live framing (`AwacFrameAssembler`, from `sub_Current_ReadPort`): drop bytes until `0xA5`; once >2 bytes, `Type=byte1`, `Units=byte2`; complete when `Type>0 and Units>0 and len == Units*2` **exactly** (a longer buffer never completes; one warning logged); `reset()` before every frame (LabVIEW starts each ReadPort from an empty buffer); idle >5.0 s ⇒ `FrameReadTimeout`, partial frame dropped. FILE replay (`extract_frames`): scan for `0xA5`; accept a candidate only if `byte1>0`, `Units>0`, the whole frame fits and the checksum passes, else advance one byte; the capture tool had inserted a stray `0x0A` after a `0x0D` data byte at offset `0xF3` of the first frame, which breaks that frame's checksum (VERIFIED, `test_lf_inserted_after_cr...`) – such frames are skipped (31 frames are found in the 54,419-byte file; 2 positions verified: offsets 16,045 and 37,972).
Continental (supported, non-active): text frame complete when number of `\n` equals `NumberOfBins+1`; header line length 47/48 `^\s*\S+\s+(\d{4}|\d{2})\s+m\s+d\s+H\s+M\s+S\s+(-?\d+)` (temperature raw ×0.01); cell line length 15/16 `%3d%7d%5d` = bin, speed mm/s, dir×0.1; other line lengths ignored.

#### 4.2.4 Processing (VERIFIED)
Per cell i (0-based; bin number `i+1`): `a=beam1[i], b=beam2[i]`; `speed_mm_s = round(hypot(a,b))`; `bearing = (450 - 180*atan2(b,a)/π) mod 360`; `dir10 = round(10*bearing)`; `dir_deg = dir10*0.1`; `speed_kts = speed_mm_s * 0.0019438444`; `depth = (i+1)*BinSize + HeadDepth + Blanking`; `type = 0` (ADCP); only bin 1 carries `temperature` (others None). Direction frame (toward/from, earth/beam reference) is UNKNOWN; no FROM/TO conversion is applied.
Display model (`build_display`): `profile_speed/profile_dir` = (depth, value) per bin; `rose = {deepest: row[max_grid_bin-1], middle: row[mid_grid_bin-1], surface: row[0]}` as (speed_kts, dir_deg); `grid` = for r in 0..rows-1, index `r*interval` (stop at end): `("{round(depth)}m", "{speed:.1f}kts", "{round(dir):03d}°")`. History row = `(received_at epoch, deepest speed, deepest dir, middle speed, middle dir, surface speed, surface dir)`; 30 rows kept.
Golden (VERIFIED, real frame at offset 16,045 of `data\AWAC_BELQ_bin_can_run.txt`, `derive_setup(6.8,2.0,2.0,30)`):
```
header bytes: a5 20 c3 00 03 24 03 21 26 11 00 00 00 00 98 00 64 3c 70 00 f5 ff fe ff 00 31 72 20 cc 0b   (bytes 0..29); cells start (byte 118): ab 00 68 00 63 00 7a 00 6a 00 73
00; last 4 bytes: 82 a9 7c 04 (checksum 0x047C)
record_time 2026-11-03 21:03:24; temperature 30.20
bin depth speed(mm/s) dir10  -> kts     deg
 1 10.8 210 1255 0.4082 125.5
 2 12.8 138 1312 0.2683 131.2
 3 14.8 165 1431 0.3207 143.1
 4 16.8 155 1279 0.3013 127.9
 5 18.8 194 1470 0.3771 147.0
 6 20.8 191 1429 0.3713 142.9
 7 22.8 207 1478 0.4024 147.8
 8 24.8 154 1395 0.2994 139.5
 9 26.8 181 1346 0.3518 134.6
10 28.8 175 1195 0.3402 119.5
11 30.8 238 1246 0.4626 124.6
12 32.8 236 1541 0.4587 154.1
13 34.8 149  338 0.2896  33.8
14 36.8  95 1367 0.1847 136.7
15 38.8 139 1097 0.2702 109.7
16 40.8 145 1077 0.2819 107.7
17 42.8 142  753 0.2760  75.3
18 44.8 143 1201 0.2780 120.1
19 46.8 141 1147 0.2741 114.7
20 48.8 119   14 0.2313   1.4
21 50.8 189  439 0.3674  43.9
22 52.8 166  340 0.3227  34.0
23 54.8  94  930 0.1827  93.0
24 56.8 107 1643 0.2080 164.3
25 58.8 169 1902 0.3285 190.2
26 60.8  15  824 0.0292  82.4
27 62.8 115 1208 0.2235 120.8
28 64.8  54 3429 0.1050 342.9
29 66.8 364    8 0.7076   0.8
30 68.8 129 3166 0.2508 316.6
grid =
[('11m','0.4kts','126°'),('15m','0.3kts','143°'),('19m','0.4kts','147°'),('23m','0.4kts','148°'),('27m','0.4kts','135°'),('31m','0.5kts','125°'),('35m','0.3kts','034°'),('39m','0.3kts','110°'),('43m','0.3kts','075°'),('47m','0.3kts','115°'),('51m','0.4kts','044°'),('55m','0.2kts','093°'),('59m','0.3kts','190°'),('63m','0.2kts','121°'),('67m','0.7kts','001°')
]
rose deepest (0.7075593616 kt, 0.8°) @66.8 m; middle (0.2701943716, 109.7) @38.8 m; surface (0.408207324, 125.5) @10.8 m
Second frame at offset 37,972: 2026-11-04 06:23:24, temperature 30.25, grid[0]=('11m','0.1kts','027°'), grid[14]=('67m','0.6kts','256°').
```
Synthetic builder (`tests/adcp_fixtures.py`): header bytes `TIME_BCD=30 45 13 12 26 10` = 2026-10-13 12:30:45; `CARDINALS=[(0,100,5),(100,0,5),(0,-100,5),(-100,0,5)]` → dirs 0/90/180/270; temp raw 2345 → 23.45.

#### 4.2.5 Normalized output, dashboards, logging, transmission
`CurrentSnapshot(status, error, latest=CurrentSample(record, display, received_at), history, last_update_utc)`. Dashboards: Current page (section 6). Raw log: PORT only (raw chunks). Transmission: section 8.3.2. Validation evidence: `test_current_*.py` (about 79 tests), real capture tests, BELQ legacy DB comparison (skipped unless `poc_MetOceanRT/data_meto_test_TBLCURRENT_BELQ.txt` is present; ≥8 profiles compared). Limitations: coordinate frame/timezone of the AWAC clock, beam 3, odd-N fill byte, bin-1 temperature policy (Gen2 sends the decoded header value; legacy rows hold an unrelated 0.0-0.6 value – documented difference).

### 4.3 MidasDWR – Wave / Tide

#### 4.3.1 Purpose, transport, configuration
MIDAS DWR directional wave recorder: periodic wave summaries and tide/pressure records. `[TideWave_Source] DataFormat = MidasDWR` (validated: only `730D` or `MidasDWR`, case-sensitive; validated even when `DataSource=NONE`). INI PORT defaults COM4 19200 8N1 (`[VERIFY]`; legacy default COM6 9600, FileReadDelay 30000). Config `[TideWave_Configuration]`: `HeadDepth` (=SensorDepth, OWNER-CONFIRMED), `WaterLevelCorrection` (added to water level/depth), `UpdateRate` and `RemoteTideWaveLocationId` unused.
**Shipped INI has `DataSource = NONE` ⇒ no Wave/Tide tab and no reader until set to FILE/PORT.**

#### 4.3.2 Datagram structure and framing (VERIFIED on real captures)
Tab-separated ASCII lines (CRLF), one of:
* Tide record: `T<TAB>p=15.267<TAB>pd=0.021<TAB>T=29.795<TAB>Td=0.006` (real DWR captures also carry `D=110.2 U=0.006 V=0.009`).
* Prompt: `>` alone.
* Wave summary block: header `th<TAB>hts<TAB>Hs<TAB>ETAMAX<TAB>ETAMIN<TAB>T1<TAB>Tz<TAB>Tp<TAB>T1/3<TAB>Hmax<TAB>E`; units `dBar abs<TAB>dBar<TAB>dBar<TAB>dBar<TAB>dBar<TAB>Secs<TAB>Secs<TAB>Secs<TAB>Secs<TAB>dBar<TAB>dBar^2.secs`; values `15.261394<TAB>-0.000006<TAB>0.294395<TAB>0.252048<TAB>-0.289718<TAB>3.257405<TAB>3.181594<TAB>3.011765<TAB>3.162353<TAB>0.462200<TAB>54.573203`; optional `Peak Direction = 292.6 Deg<TAB>Peak Frequency = 0.203125 Hz` (one tab-joined line in real captures) and `Mean direction = 243.889623`; then `>`. Real captures also contain long matrix lines (ignored: wrong column count).
Real file excerpt (`src\data\MidasDWR.txt`):
```
T<TAB>p=15.267<TAB>pd=0.021<TAB>T=29.795<TAB>Td=0.006
>
th<TAB>hts<TAB>Hs<TAB>ETAMAX<TAB>ETAMIN<TAB>T1<TAB>Tz<TAB>Tp<TAB>T1/3<TAB>Hmax<TAB>E
dBar abs<TAB>dBar<TAB>...<TAB>dBar^2.secs
15.261394<TAB>-0.000006<TAB>0.294395<TAB>0.252048<TAB>-0.289718<TAB>3.257405<TAB>3.181594<TAB>3.011765<TAB>3.162353<TAB>0.462200<TAB>54.573203
>
```
The 730D (legacy) format is tag-prefixed lines `T<TAB>p=...` / `W<TAB>Hs=...` with `name=value` tokens (out of scope).

#### 4.3.3 Parser state machine (`MidasDWRParser.parse_line(line, received_at)`; one instance per replay pass/stream; VERIFIED)
`fields = line.strip().split("\t")`; empty → `None`.
1. `T` → tide record from the following `name=value` tokens (tokens without `=` or with non-finite values skipped; no valid token → `None`), processed immediately (does not disturb a pending wave block).
2. `>` → flush: if a pending wave dict exists emit a wave record (`_process_wave`) and clear it; else `None`.
3. `th` → remember column names (whole `fields` list), clear units, `expect_units=True`, clear pending.
4. first field startswith `Peak Direction =` or `Mean direction =` → only if pending exists: for each tab item `name=rest`: `value=float(rest.split()[0])` finite, `unit=rest.split()[1]` if present; append `(name.strip(), value, unit)`. A standalone `Peak Frequency =` line is NOT handled (never observed).
5. if `expect_units`: if column count ≠ header count → drop header; else units = normalized (whitespace-collapsed) strings.
6. else if columns known and count equals header count and all values finite → pending = [(col, value, unit)]; columns cleared. Otherwise ignored.
Records are emitted at `>` only; the real stream order "T…, >, th…, units, values, Peak…, Mean…, >" therefore yields tide then wave records.

#### 4.3.4 Processing (VERIFIED against LabVIEW `ParseDWRWave/ParseDWRTide`)
Constant `K = 10000/(1025*9.8) = 0.99552…` (dBar → metres of seawater). `baro_dBar` = weather pressure/100 (hPa→dBar) if weather updated <7200 s ago, else 0 (rule VERIFIED; whether the calibrated pressure is the right LabVIEW source is UNKNOWN).
Wave (`_process_wave(raw)`): processed fields (name, unit) in this order, then raw fields appended unchanged with their source units: `th → WaterLevel = (th - baro)*K + WaterLevelCorrection [m]`; `hts → TidalSlope = x*K [m]`; `Hs → SigWaveHeight = x*K [m]`; `ETAMAX → ETAMax = x*K [m]`; `ETAMIN → ETAMin = |x|*K [m]`; `T1 → MeanWavePeriod`, `Tz → ZeroUpPeriod`, `Tp → SpecPeakPeriod`, `T1/3 → SigPeriod [Secs]`; `E → Energy [dBar^2.secs]`; `Peak Direction → PeakDirection [Deg]`; `Peak Frequency → PeakFrequency [Hz]`; `Mean direction → MeanDirection [Deg]`; `D`/`Dir → SensorHeading [Deg]`; `U`/`X`, `V`/`Y` velocities; `U/X → VelocityEast`, `V/Y → VelocityNorth [m/s]`; the instrument `Hmax` column is ignored. `MaxWaveHeight = SigWaveHeight*(0.082 + sqrt(0.5*ln(1020/T1)))` [m], `0` if `T1==0`, computed when `SigWaveHeight` and `MeanWavePeriod` exist (about 10 % above the instrument Hmax; confirmed by TideWave-01A). Unknown column names are dropped from the processed list but remain as raw fields. `record.value(name)` returns the first case-insensitive match (processed before raw), so a column such as `PeakDirection` present only as a raw column (synthetic fixture `data\MidasDWR_directional_test.txt`) is still found.
Tide (`_process_tide`): `p → Depth = (p - baro)*K + WaterLevelCorrection [m]`; `pd → DepthSD = pd*K [m]`; `T → Temperature [°C]`, `Td → TemperatureSD [°C]`, `C → Conductivity [mS/cm]`, `Cd → ConductivitySD`, `O → Turbidity`, `Od → TurbiditySD` (unit None); `D`/`Dir → SensorHeading`, `U/X`, `V/Y` velocities; raw fields appended.
Current vector (`derive_current_vector`, used by dashboards): needs `Dir` or `D`, `U`, `V`; `speed_kt = 1.9438444*hypot(U,V)`; `bearing = (heading + degrees(atan2(-U, V)) + 90.0) mod 360` (the +90 only for MidasDWR; 730D +0).
`verify_wave(record)`: all of SigWaveHeight, MaxWaveHeight, ETAMin, ETAMax, MeanWavePeriod, ZeroUpPeriod, SpecPeakPeriod present and not NaN, sum ≠ 0 and MeanWavePeriod < 100.
Display units (`display_unit`) for MidasDWR map source units: `secs/seconds→sec`, `degrees/deg→degree`, `dbar→dbar`, `dbar abs→dbar absolute`, `dbar^2.secs→dbar² sec`, else unchanged.
Golden (VERIFIED, `tests/test_wave_tide.py` BLOCK_A/TIDE_A from `data\MidasDWR_261102102133_SVF.txt`; baro 0, WLC 0):
```
Wave: WaterLevel 16.851090094574413 m; SigWaveHeight 0.5598765555002488; ETAMax 0.373820806371329; ETAMin 0.46627476356396214;
      MeanWavePeriod 4.086143; ZeroUpPeriod 4.011902; SpecPeakPeriod 4.063492; SigPeriod 4.266667; Energy 199.161179;
      PeakDirection 292.6; PeakFrequency 0.203125; MeanDirection 243.889623; MaxWaveHeight 0.976042996509246; TidalSlope -6.968641e-06
Tide: Depth 16.82130413140866 (p=16.897); DepthSD 0.030861124937777999 [?]; Temperature 29.756; TemperatureSD 0.006; SensorHeading 110.2; VelocityEast 0.006; VelocityNorth 0.009;
      Conductivity/Turbidity absent
Current vector: 0.0210258919671706 kt, 166.50993247402022 deg
With baro 10.1 dBar and WLC 0.25: WaterLevel=(16.926920-10.1)*K+0.25; Depth=(16.897-10.1)*K+0.25
BLOCK_B: th 16.885956 ... Peak 129.2 Deg / 0.226563 Hz / Mean 192.700366; TIDE_B p=16.851 D=112.8 U=0.034 V=0.036 → vector speed 1.9438444*hypot(0.034,0.036)
```

#### 4.3.5 Normalized output, dashboards, logging, transmission
`WaveTideRecord(kind, source_format, received_at, fields)`; model keeps `latest_wave`, `latest_tide`, 360-record histories. Dashboards: Wave and Tide pages (section 6). Transmission: section 8.3.3-8.3.4 (SensorDepth = `HeadDepth` 4.27 in the shipped INI). Validation: `test_wave_tide.py` (9), `test_wave_tide_dashboard.py` (5), `test_rtdatalogger_wavetide_payload.py` (19), real legacy DB rows (`db_ref`). `test_wave_tide_replay.py` (4: 14 wave + 16 tide records from the real 7,652-line capture), `.dsp` frequency matrices are not parsed; `MidasDWR_legacy_prod.txt` has the same structure (19 wave / 20 tide records).
Limitations: live PORT framing and barometric source unverified; vertical datum (`VerticalReference`) unknown.

### 4.4 TSS1 – Motion

#### 4.4.1 Purpose, transport, configuration
Vessel motion reference (TSS DMS-25 emitting TSS1): heave, roll, pitch, settled flag. `[Motion_Source]` (must be named `Motion_Source`), `DataFormat` ∈ `TSS1` (active), `EM3000` (legacy, implemented), others raise at construction (Motion status `error`). Real device: 9600 baud 8 data bits, ASCII, CRLF (capture header `COM5 9600 8N1`); INI default `ComPortStopBits = 2` (legacy default; `[VERIFY]`). FILE example: `FilePath = captures\sensor_TTS_DMS-25.bin`, `FileReadDelay = 1000` (per frame!), `Loop=1`.

#### 4.4.2 Datagram, framing, validation (VERIFIED, real capture)
Record = 25 ASCII characters + `\r\n` (27 bytes): `:HHHHHH<sp>heave(5)status(1)roll(5)<sp>pitch(5)` where `HHHHHH` are 6 hex digits (parsed by legacy, unused), numbers are right-aligned 5-char signed integers in 0.01 units, a negative number occupies `-dddd`, so there may be no space between status and a negative roll. Python regex: `:[0-9A-Fa-f]{6}([ \d-]{5})(\S)([ \d-]{5}) ([ \d-]{5})` full-match on exactly 25 characters; each numeric field must also match ` *-?\d+`. No checksum.
Framing: `LineFramer` splits the byte stream on `\r\n` only (never joins across a lost terminator); decode ASCII `errors="replace"`; the remainder after the last CRLF is kept; at the end of a replay pass a non-empty remainder is counted as rejected.
Rejection: wrong length/pattern ⇒ `reject_motion()` (counter), nothing published (legacy published zeros; Gen2 deliberately does not).
Real examples: `:013D0F  0000U 0141 -0041`, `:053D31 -0001U 0279  0205`, `:0A3C82 -0010U-2522  1875`, `:023CA2 -0010U 1001  3656`, `:053C4B -0017U 0078 -0195`, `:133BE8  0009U 0401  0581`. Real error lines: first line of capture `3D21  0000U 0141 -0041` (partial) and a glued pair `:003D0F  0000U 0112 -00552013D1C  0000U 0115 -0051` (lost CRLF).
Capture facts: 1,999,750 bytes; 74,062 valid records (all status `U`); raw heave -17..9 cm, roll -2522..2304, pitch -2907..3656 (0.01°); average ≈30.5-32 records/s (exact rate UNKNOWN; no per-record time).

#### 4.4.3 Field mapping
`heave = round(int(heave_field)*0.01, 2)` (m, `[VERIFY]`); `roll = round(int*0.01,2)` and `pitch` likewise (deg, `[VERIFY]`); `settled = (status == "U")`; `source_format="TSS1"`; `received_at` = receive time UTC. Sign/axis conventions UNKNOWN.
Golden (VERIFIED): `:013D0F  0000U 0141 -0041` → heave 0.0, roll 1.41, pitch -0.41, settled True. `:0A3C82 -0010U-2522  1875` → heave -0.1, roll -25.22, pitch 18.75, settled True.

#### 4.4.4 Statistics, history, CAP437 (VERIFIED, `motion.py`)
* `MotionStatisticsAccumulator` (every valid sample): per pitch/roll `total, min, max, count`; heave only when `|heave| <= 20.0` (separate `heave_count`); summary averages are `round(total/count, 4)`; `peek(t)` non-destructive, `take(t)` resets. `MotionMinuteSummary(record_time, count, heave_count, heave/pitch/roll avg/min/max)`.
* `MotionDashboardHistory`: one point per wall-clock second of `received_at` (the latest sample of that second), appended when the second changes, last **60** populated points kept; the in-progress second is held back; no interpolation.
* `Cap437Window`: ring of 600 per-second cells `(roll_min, roll_max, pitch_max, pitch_min, max_heave(|h|≤20))`; snapshot `entries`, `minutes = entries/60`, `text = "CAP 437 (Max over last {minutes:.1f} mins)"`, and min/max across the ring. Port/Starboard/Up/Down semantics are UNVERIFIED (values exposed under legacy names).
Golden over the first 40 lines of the capture with synthetic 100 ms spacing: 39 valid + 1 reject (partial first line); heave avg/min/max 0.0; pitch avg -0.4097 min -0.41 max -0.4; roll avg 1.4182 min 1.41 max 1.42; CAP437 entries 3 (text `CAP 437 (Max over last 0.1 mins)`), dashboard history 3 points.
Model-level counters: `valid_count`, `rejected_count`, `unsettled_count`. **Gap:** `take_motion_minute` is never invoked in the running application, so `statistics.window` covers the whole run and `statistics.last_minute` is always null.

#### 4.4.5 Normalized output, dashboards, logging, transmission
`motion_view(snapshot.motion, freshness)` shapes `/api/state.motion` and the desktop page (age, `stale = age is None or age > FreshnessThresholdSeconds(60)`, `last_update_time` `"%H:%M:%S UTC"`, `logging_enabled` always null → UI shows N/A). Raw log: all bytes. Transmission: **none wired**. Formatter (`format_motion_datagram`): `RECORD_TIME,HEAVE_MEAN,HEAVE_MIN,HEAVE_MAX,PITCH_MEAN,PITCH_MIN,PITCH_MAX,ROLL_MEAN,ROLL_MIN,ROLL_MAX`, time `%Y-%m-%d %H:%M:%S`, heave `%.2f`, pitch/roll `%.1f`, NULL for empty window (count 0 ⇒ all nine NULL; heave_count 0 ⇒ heave NULL only). Golden: summary above at 2026-01-01 00:01:00 → `2026-01-01 00:01:00,0.00,0.00,0.00,-0.4,-0.4,-0.4,1.4,1.4,1.4`. The legacy `LogData.LogMotionData` exists (DataType 2, location prepended). No TBLMOTION schema or TEST evidence exists (UNKNOWN).

#### 4.4.6 Evidence/limitations
`test_motion.py` (33), `test_motion_dashboard.py` (15); live PORT never run on hardware; rate, heave semantics (heave at sensor vs helideck), axis signs, Settled=False behavior (absent from capture; synthetic only) unknown.

### 4.5 Legacy / out-of-scope equipment (kept only as evidence)
| Item | State in code | Notes |
|---|---|---|
| 730D wave/tide | IMPLEMENTED (`Parse730DParser`, `data\730D.txt` fixture) | Out of scope; Hmax and mapping identical; Wave direction never from `D/Dir` |
| SBE26PLUS | not implemented | named in INI comments |
| Motion EM3000 | IMPLEMENTED (10-byte `<BBhhhH` records, sync `90 90 / 91 90 / A0 90`; screenshot-derived, synthetic tests only) | legacy |
| Motion SPBIN3 | checksum+framing only (52-byte frames; Σbytes[2..50] mod 256 == byte 51) | payload undecoded |
| TSS3 | rejected | |
| Continental ADCP | IMPLEMENTED parser/assembler | not active |
| WORKHORSE / PD8 | refused (`NotVerifiedError`) | |
| HMS100, RMYPressure, FurunoGPS, Gyrotrac, GPS, Nav, AIS | not implemented | `[Nav_Source]`/`[GPS_Source]` sections parse (DataSource NONE) and the desktop shows placeholder "Position"/"AIS" tabs only if such sections are enabled |
| Remote ocean data / wind-tracker NMEA (`$WIMWV`,`$PRMET`) | formatter functions exist, unwired | `meteorological_formatter.py` |
| Email warnings, heave-at-sensor, manual heading | config parsed only | |

### 4.6 Integrating future equipment into the existing domains (no plugin system exists)
The architecture has **no registry/plugin interface**; extension means editing the dispatch points below.
* **Meteorology:** `AcquisitionRuntime.__init__` hard-codes `RMYoungParser` and `RMYoungCalibrationEngine`; `DataFormat` for `Met_Source` is not dispatched. A new met instrument must either emit the same 12-token record upstream or the runtime must be changed to choose another parser that returns `WeatherSnapshot`. Reader choice is by transport only (`reader_factory`).
* **Wave/Tide:** add a parser class exposing `parse_line(line, received_at) -> WaveTideRecord|None`, add the format name to the validation set in `config._load_sensor_config` (currently `{730D, MidasDWR}`) and to the constructor branch of `WaveTideSourceReader`; produce `WaveTideRecord` with processed field names from `WAVE/TIDE_PARAMETER_DEFINITIONS` so dashboards and `rtdatalogger_wavetide_payload` work unchanged.
* **Current:** extend `DataFormat`, `make_parser`, `make_assembler`, `extract_frames` in `current_adcp.py` and `_SUPPORTED` in `current_factory.py`; produce `CurrentProfileRecord` (bins with depth, type, temperature, speed_kts, dir_deg).
* **Motion:** add `(framer_factory, frame_parser, terminator)` to `motion_reader.FORMATS`; produce `MotionRecord`.
Everything downstream (model, dashboards, payload formatters) consumes only the normalized records.

---

## 5. Configuration: METOCEANRT.INI (legacy) vs METRTGEN2.INI (Gen2)

### 5.1 Legacy versus Gen2
Legacy `MetOceanRT.ini` (sample `congfit/MetOceanRT_Legacy_ini.txt`, location 61 "BUK", PROD-looking URL redacted here) has: `[AMOL]`, six `[*_Source]` sections (`DataSource PORT|FILE|NONE`, `DataFormat`, `ComPortNo` (integer), `ComPortBaud`, `ComPortParity` 0-4, `ComPortBitLength`, `ComPortStopBits`, `FileReadDelay`, `LogRaw`), `[WindSensorConfig]`, `[WindSensorNames]`, `[HeaveDisplay]`, `[Manual_Heading]`, `[ADCP_Configuration]`, `[TideWave_Configuration]`, `[Met_EmailWarnings_Configuration]`, `[Met_Calibration]`, `[MetOceanRT]` (WebServer.DirectoryIndex, TcpAccess). Gen2 (`config/metrtgen2.ini`) keeps those section/key names and semantics and adds: `[System]` (Gen2-only), `[RTDataLogger]` (Gen2-only, absent from the shipped file), per-source optional keys `FilePath, Loop, TimeoutMs, FlowControl, Encoding, LineTerminator`, descriptive keys (`Name, Model, Protocol, FreshnessThresholdSeconds`, `*Units`, `CoordinateReference`, `TimestampSource`, `VerticalReference`). The legacy `[MetOceanRT]` section is accepted but ignored. Site values differ: shipped Gen2 uses LocationID 900 "TEST" and the TEST URL; legacy sample used location 61.
The loader also accepts an even older POC layout: sensor sections that carry `Enabled` or `DataSource` with `Enabled`, `Name`, `FreshnessThresholdSeconds` plus `SourceType`, `Port`, `BaudRate`, `Parity`, `DataBits`, `StopBits`, `TimeoutMs`, `FlowControl`, `Encoding`, `LineTerminator`, `FilePath`, `ReplayIntervalMs`, `Loop`, and a `[File]` section for sections named `rmyoung`/`metsensor`.

### 5.2 Loading workflow (`config.load_settings(path)`; VERIFIED)
1. Resolve path; missing file → `ConfigurationError("Configuration file does not exist: …")`.
2. `ConfigParser(interpolation=None)`, `read(path, encoding="utf-8-sig")`. Section names are case-sensitive, option names case-insensitive; `;` and `#` start full-line comments; inline comments are NOT stripped.
3. `[System]` must contain all of: `Mode, InputMode, CaptureDirectory, SharedReportDirectory, ActiveSensor, DashboardPort, DashboardRefreshSeconds, DashboardDebug, DevelopmentBindAddress, TestSiteBindAddress` (non-empty). `Mode ∈ {development, test_site}`; `InputMode ∈ {file, port}` (case-insensitive).
4. Dashboard settings: `bind_address` = `DevelopmentBindAddress` if Mode=development else `TestSiteBindAddress`; `port` int 1-65535; `refresh_seconds` float >0; `debug` boolean (`1/yes/true/on/0/no/false/off`).
5. Sensor discovery: every section not in `{System, File, AMOL, RTDataLogger, MetOceanRT, WindSensorConfig, WindSensorNames, Met_Calibration, Manual_Heading, HeaveDisplay, ADCP_Configuration, TideWave_Configuration, Met_EmailWarnings_Configuration}` that has an `Enabled` or `DataSource` option. None found → error. For each: legacy style = no `Enabled` option (then `enabled=True` unless DataSource NONE; freshness default 60.0 or `FreshnessThresholdSeconds`); new style requires `Enabled, Name, FreshnessThresholdSeconds`. Freshness must be >0.
6. `source_type` = `DataSource` → else `SourceType` → else `[System] InputMode`; `none` ⇒ `enabled=False`; other than file/port/none ⇒ error "DataSource must be 'File', 'Port' or 'NONE'".
7. `DataFormat` (fallback by section name: `DWR→MidasDWR`, `Tide→730D`); for `TideWave_Source` must be `730D` or `MidasDWR` (error otherwise, even if disabled).
8. Enabled FILE source: legacy/TideWave: `FilePath` (default `data\<DataFormat>.txt`), delay = `FileReadDelay` else `ReplayIntervalMs` else 6000, `Loop` default true; new-style: `FilePath, ReplayIntervalMs, Loop` required. **The file must exist and delay>0 or loading fails.** Relative paths resolve against the project root (parent of `src`); absolute paths are used as is.
9. Enabled PORT source: legacy/TideWave style: required `ComPortNo, ComPortBaud, ComPortParity, ComPortBitLength, ComPortStopBits`; `ComPortNo` digits → `COM<n>`, else used verbatim; parity code `0..4 → N,O,E,M,S` or text (`None→N`, else first letters uppercased); defaults `TimeoutMs 5000`, `FlowControl none`, `Encoding ascii`, `LineTerminator \r\n` (decoded with unicode-escape; invalid escape → error). Validation: baud>0; parity ∈ N,E,O,M,S; data bits 5-8; stop bits 1/1.5/2; timeout>0; flow ∈ none/rtscts/xonxoff; encoding and terminator non-empty.
10. `ActiveSensor` must name an existing sensor section (case-insensitive) that is enabled, else `ConfigurationError`. Its `file`/`serial`/`sensor` become the weather-source settings.
11. Optional sections loaded with defaults/validation (5.4). `[AMOL]` and `[RTDataLogger]` are `None` when absent.
12. Errors from numeric parsing are wrapped as `ConfigurationError("Invalid configuration value: …")`; the launcher exits with `Startup configuration error: …`.
Precedence: INI is the only configuration source. Environment overrides: `METRTGEN2_CONFIG` (path to the INI, used by `run_dashboard.py`, `serial_reader.py`, `dashboard.py`), `METRTGEN2_WEB_PORT` (overrides `DashboardPort`), `METRTGEN2_WEB_BIND_ADDRESS` (default `0.0.0.0`, **overrides/ignores** INI bind). Skill tooling uses `RTL_PYTHON`. Site-specific: `[AMOL]` (LocationID, URL), COM ports, calibrations, `[ADCP_Configuration]`, `[TideWave_Configuration]`, freshness; system-wide: `[System]`, formats, units.

### 5.3 Key dictionary with consumers
Legend: **U** = used at runtime; **p** = parsed/validated only (no consumer); **N** = not read.

`[System]`
| Key | Type/allowed/default | Consumer |
|---|---|---|
| InputMode | File\|Port, required | U: fallback source type for sections without `DataSource`; `serial_reader.py` standalone requires Port; legacy `dashboard.py` label |
| Mode | development\|test_site, required | only selects which bind-address key is copied into `settings.dashboard.bind_address`; **p** (the PySide launcher ignores that value) |
| LogLevel, EnableDashboard | – | **N** (`[VERIFY]` comment in INI) |
| DashboardPort | int 1-65535, required | U: web port unless `METRTGEN2_WEB_PORT` |
| DashboardRefreshSeconds | float >0, required | **p**: only the standalone `serial_reader.py` print loop; neither dashboard uses it (both fixed 1000 ms) |
| DashboardDebug | bool, required | **p** |
| DevelopmentBindAddress / TestSiteBindAddress | required non-empty (selected one non-empty) | **p** (see Mode) |
| CaptureDirectory | path, required | U: `MessageLogger` folder (`data\capture`) |
| SharedReportDirectory | path, required | **p** (resolved, no consumer) |
| ActiveSensor | section name, required | U: weather source |

`[AMOL]` (section optional; if present `TestMode, LoggingMode, MetOceanVersion, LocationID` required)
| Key | Meaning | Consumer |
|---|---|---|
| TestMode | 0 web service, 1 file, 2 disabled | U: service enabled for 0/1; gate requires 0; mode 1 writes `<LoggingDir>\<yymmdd>_<Kind>.txt` |
| LoggingMode | 0 None,1 Error,2 Warning,3 Concise,4 Detail,5 Trace | U: DLL `LoggingMode` enum |
| MetOceanVersion | `a.b.c.d` | U: DLL property; formatters require ≥4.0.0.0; gate requires ≥4.0.0.0 |
| LocationID | int >0 | U: DLL `LocationID`; gate requires >0 |
| LocationName, LocationShortName | text | **p** |
| WebSvcURL | URL | U: DLL `WebSvcURL`; gate allows only `https://api-test.example.invalid` |

`[RTDataLogger]` (Gen2-only, **absent in `config/metrtgen2.ini`** ⇒ service OFF)
| Key | Default | Consumer |
|---|---|---|
| Enabled | false | U: opt-in |
| DllFolder | `RTDataLogger` (required when Enabled; project-relative) | U: adapter/host/gate (`RTDataLogger4.dll` + `host.config` must exist) |
| LoggingDir | `RTDataLogger_LogFiles` | U: DLL `LoggingDir`, buffers, TestMode-1 files, gate writability |

Source sections `[Motion_Source] [Met_Source] [Nav_Source] [GPS_Source] [Current_Source] [TideWave_Source]`
| Key | Consumer |
|---|---|
| DataSource | U (FILE/PORT/NONE; `NONE` disables) |
| DataFormat | U: selects Motion/Current/Wave-Tide parser; for `Met_Source` **not dispatched** (only used for raw-log file name and the desktop tab-detection string) |
| ComPortNo, ComPortBaud, ComPortParity, ComPortBitLength, ComPortStopBits | U (PORT) |
| TimeoutMs, FlowControl, Encoding, LineTerminator | U for weather/wave-tide/motion PORT; Current ignores TimeoutMs/Encoding/LineTerminator (binary, 0.25 s poll, 5 s idle) |
| FileReadDelay | U (FILE pacing, ms) |
| FilePath, Loop | U (FILE) |
| LogRaw | U (`RawLogFile`) for sections consumed by a reader |
| Name, Model, Protocol | **p/descriptive** (used to build the desktop tab-matching string) |
| FreshnessThresholdSeconds | U only for the active (weather) sensor – status bar/Meteorology page – and for `Motion_Source`; Current/TideWave values are not consumed |
| `*Units`, CoordinateReference, TimestampSource, VerticalReference | **N** |
| `[Nav_Source]`/`[GPS_Source]` | loaded, DataSource NONE → disabled; no consumer when enabled except placeholder tab logic |

Other sections (missing section ⇒ defaults in parentheses)
| Section.Key | Validation | Consumer |
|---|---|---|
| WindSensorConfig.WindtrackerPortNumber | int (14) | **p** |
| WindSensorConfig.WindDirectionReference | RELATIVE\|TRUE (RELATIVE) | U: desktop anemometer caption/reference |
| WindSensorConfig.LocationImageType | 0-4 (4) | **p** |
| WindSensorNames.WindSensor1Label / 2Label | text (Starboard / Port) | U: desktop anemometer panel titles |
| HeaveDisplay.HeaveAtSensorEnabled | bool (false) | **p** |
| Manual_Heading.* (ManualHeading, TurretLatitude, TurretLongitude, CentrelineCorrection) | floats (0) | **p** |
| ADCP_Configuration.HeadDepth, Blanking, BinSize, NumberOfBins | float/float/float/int ≥0 (all 0 ⇒ Current reader fails: NumberOfBins<1) | U: `derive_setup` |
| ADCP_Configuration.UpdateRate | float | **p** |
| TideWave_Configuration.HeadDepth | float | U: SensorDepth in Wave/Tide payloads; Tide gauge in both dashboards |
| TideWave_Configuration.WaterLevelCorrection | float | U: added to WaterLevel/Depth |
| TideWave_Configuration.UpdateRate, RemoteTideWaveLocationId | float/int | **p** |
| Met_EmailWarnings_Configuration.* | all 6 options must exist if section present | **p** |
| Met_Calibration.PressureHeight | float (0) | U: `correct_pressure` |
| Met_Calibration.{WindSpeed1,WindDirection1,WindSpeed2,WindDirection2,Temperature,Humidity,Pressure,Rainfall}{Enabled,Constant,Factor} | all 25 keys required if section present; **section absent ⇒ every channel disabled ⇒ calibrated values 0.0** | U: calibration engine; Enabled flags also gate payload NULLs |

Shipped INI values (VERIFIED by loading): Met FILE `data\RMYoung_2.txt`, delay 5000, freshness 5 s; Current FILE `data\AWAC_BELQ_bin_can_run.txt`, delay 1000, freshness 900; Motion FILE `captures\sensor_TTS_DMS-25.bin`, delay 1000, TSS1; TideWave `DataSource NONE`; Nav/GPS NONE; calibration ws1 factor 1.001, wd1 const -2.0 factor 1.003, ws2/wd2 off, temp/hum on, pressure on const 10 height 20, rain off; ADCP 6.8/2/2/30/600; TideWave 4.27/0/1/3; AMOL TestMode 0, LoggingMode 5, version 4.0.0.0, LocationID 900, TEST.

### 5.4 Sensor initialization and PORT/FILE/NONE behavior
Initialization order at runtime construction: model → logger → weather reader (from `ActiveSensor`) → wave/tide readers → current readers → motion readers → RTDataLogger service.
A reader only exists for an enabled section; `NONE` ⇒ no thread, no status change, and the desktop shows no tab for it. FILE ⇒ status `connected` immediately and records replay on a loop. PORT ⇒ the port is opened inside the reader thread; open failure sets `error` (weather: `connection_status`; others: domain status) and the thread ends (no retry). Current/Motion setup errors surface as domain `error` states; configuration errors abort startup.

### 5.5 Parsed-but-unused keys (complete list)
`[System] LogLevel, EnableDashboard` (not read), `DashboardRefreshSeconds` (standalone tool only), `DashboardDebug`, `Mode/Dev/TestSite` bind (unused by launcher), `SharedReportDirectory`; `[AMOL] LocationName, LocationShortName`; all `*Units`, `CoordinateReference`, `TimestampSource`, `VerticalReference`, `Model`/`Protocol` (descriptive), `Nav_Source`/`GPS_Source`; `WindtrackerPortNumber`, `LocationImageType`, `HeaveAtSensorEnabled`, all `[Manual_Heading]`, `[ADCP_Configuration] UpdateRate`, `[TideWave_Configuration] UpdateRate, RemoteTideWaveLocationId`, all `[Met_EmailWarnings_Configuration]`; `FreshnessThresholdSeconds` for Current and TideWave; `DataFormat` of `Met_Source` (identification only).

---

## 6. Dashboard specifications

Two dashboards run in the same process and read only `SharedInputModel.snapshot()` (via `motion_view`/`snapshot_payload` shaping for the web). Neither parses or calibrates. Common facts (VERIFIED):
* Desktop: PySide6 `QMainWindow` 1500×950, titled "MetRTGen2 Meteorological Data", one `QTimer` at 1000 ms repaints every tab; background `#EDEDEE`, text `#0B2D71` (Chevron navy), accent red `#E21836`, font Segoe UI.
* Web: stdlib `ThreadingHTTPServer`; `GET /` returns one inline HTML page (hand-built SVG gauges, no external libraries, no Dash/Plotly/Flask); `GET /api/state` returns the JSON projection; client polls every 1000 ms; any other path → 404 `Not found`; headers `Cache-Control: no-store`.
* Tabs are present only for enabled sources: Meteorology (always when `Met_Source` enabled), Wave and Tide (when a TideWave section is enabled), Current, Motion; desktop also has placeholder Position/AIS tabs when matching sections are enabled. With the shipped INI (TideWave NONE) there are no Wave/Tide tabs on the desktop.
* Visual references: `docs/references/Dashboards Ref/Dashboards_Weather.png`, `Dashboards_Wave_Exist.png` (legacy LabVIEW look the Gen2 pages imitate); style guide `docs/theme/chevron_color_builds_210525[9].pdf`.
* Acceptance criteria common to both: each value shown equals the model value formatted per the tables below; missing data shows the exact "empty" strings and never a fabricated number; data older than the configured/hard-coded freshness limit turns amber (`#FAAB18`) and is flagged stale.

The two sub-sections below were extracted widget-by-widget from the current source (`pyside_dashboard.py`, `pyside_widgets.py`, `met_widgets.py`, `current_widgets.py`, `web_dashboard.py`) and are normative for appearance. Their internal headings are numbered independently (6.A and 6.B) and use labels [V] (verified in code/tests) and [I] (inferred).

### 6.A PySide6 Desktop dashboard (detailed)

# MetRTGen2 PySide6 DESKTOP dashboard – implementation spec

Legend: **[V]** = VERIFIED (read in code/test/image); **[I]** = INFERRED.
All paths relative to `C:\#GitHub\MetRTNextGen`. Files: `src\pyside_dashboard.py` (PD), `src\pyside_widgets.py` (PW), `src\met_widgets.py` (MW), `src\current_widgets.py` (CW), `src\motion_view.py` (MV), `src\weather_snapshot.py`, `src\current_snapshot.py`, `src\run_dashboard.py`, `src\acquisition_runtime.py`, `src\shared_model.py`.
Fonts: everywhere `QFont("Segoe UI", n)` (QPainter widgets, point sizes) or stylesheet `font-family: Segoe UI` + px sizes. No custom font files. [V]

---------------------------------------------------------------------------
## 0. Module / file map and which widgets desktop uses

| File | Role | Used by desktop? |
|---|---|---|
| PD `src\pyside_dashboard.py` | Main window, SensorTabs, all pages, Wave/Motion/Tide custom painters, `main()` | yes |
| MW `src\met_widgets.py` | `WindCompassWidget, WindSpeedDialWidget, PressureDialWidget, VerticalScaleWidget, IndicatorLight` | yes (Meteorology + LEDs on Motion) [V: imported in PD] |
| PW `src\pyside_widgets.py` | `ClinometerWidget, HeaveTankWidget, NeedleGaugeWidget, ScaledThermometerWidget, WaterLevelGaugeWidget` (+ legacy unused: `CompassGaugeWidget, CircularGaugeWidget, WindSpeedGaugeWidget, ThermometerWidget, HumidityGaugeWidget, WindGustWidget`) | the 5 named are used; legacy 6 are imported nowhere in PD [V] |
| CW `src\current_widgets.py` | `CurrentTrendWidget, CurrentRoseWidget, CurrentProfileWidget` + pure helpers | yes (Current tab) |
| MV `src\motion_view.py` | `motion_view()` model→dict adapter, shared with web `/api/state` | yes (Motion tab) |
| `src\web_dashboard.py` | `LocalWebDashboard` | Browser dashboard started alongside the desktop window (not described here) | started by `main()` |

Everything is hand-painted with QPainter (`paintEvent`). **No QtCharts** (import commented out at top of PD). [V]
No `QSS` image assets; all gradients are QLinearGradient/QRadialGradient/QConicalGradient. [V]

---------------------------------------------------------------------------
## 1. Launch & runtime wiring [V]

1. Entry: `src\run_dashboard.py::main()` → `resolve_config_path()` = `Path(os.environ.get("METRTGEN2_CONFIG", PROJECT_ROOT/"config"/"metrtgen2.ini")).expanduser().resolve()`; lazy-imports `pyside_dashboard.main` and calls `launch_operator_dashboard(path)`.
   Batch launcher `src\run_dash_with_env.bat`: `"C:\ProgramData\Miniconda3\envs\MetRTGen2\python.exe" "C:\#GitHub\MetRTNextGen\src\run_dashboard.py"` then `pause`.
2. `pyside_dashboard.main(config_path=None)`:
   - config path = arg or env `METRTGEN2_CONFIG` or `DEFAULT_CONFIG_PATH = PROJECT_ROOT/"config"/"metrtgen2.ini"`.
   - `load_settings(path)`; on `ConfigurationError` → `raise SystemExit(f"Startup configuration error: {error}")`.
   - `runtime = AcquisitionRuntime(settings); runtime.start()` (BEFORE the QApplication is created).
   - Web dashboard: env `METRTGEN2_WEB_BIND_ADDRESS` (default `"0.0.0.0"`), `METRTGEN2_WEB_PORT` (default `settings.dashboard.port`); motion freshness = first `motion_source` sensor's `freshness_threshold_seconds` else `60.0`; `LocalWebDashboard(runtime.model, bind, port, settings.tide_wave.head_depth, motion_freshness).start()`.
   - `app = QApplication(sys.argv); window = OperatorMainWindow(settings, runtime, web_dashboard); window.show(); raise SystemExit(app.exec())`.
3. `AcquisitionRuntime` (`src\acquisition_runtime.py`) owns `self.model = SharedInputModel()` and all readers:
   - weather reader: `create_input_reader(settings, model, message_logger, self._publish_weather)` (File replay: `FileReader`, sleeps `replay_interval_ms/1000` per line, loops if `loop`; Port: `SerialReader`, `port.read_until(terminator)`). `RawMessageReader` subclass runs its own thread (start/stop).
   - `_publish_weather(raw)`: optional `RawLogFile.write`, `_weather_version += 1`, `RMYoungParser.parse(raw, version)`, `RMYoungCalibrationEngine.calibrate(weather, settings.met_calibration, settings.wind_sensor)`, `model.publish_weather(calibrated)`, then `_rtdatalogger_call("observe", weather, calibrated)`.
   - `WaveTideSourceReader` per enabled sensor whose `section.casefold() ∈ {"tidewave_source","dwr","tide"}` – daemon `Thread` (wave_tide_reader.py).
   - `CurrentSourceReader` per enabled `current_source` – daemon thread name `metrtgen2-current-reader`; failures → `model.set_current_status("error", str(e))`.
   - `MotionSourceReader` per enabled `motion_source` – daemon thread `metrtgen2-motion-reader`; failures → `model.set_motion_status("error", str(e))`.
   - `RtDataLoggerService` optional; errors never reach dashboards.
   - `stop()` order: rtdatalogger, motion, current, wave/tide, weather reader, close raw log.
4. Threading model: **reader threads write; GUI thread polls.** `SharedInputModel` has a `threading.Lock`; `snapshot()` returns an immutable `InputSnapshot` (frozen dataclass) built under the lock. Widgets never touch the model directly except through `OperatorMainWindow._refresh`. No Qt signals/slots between reader and GUI – pure polling. [V]
5. `closeEvent`: `web_dashboard.stop()`, `runtime.stop()`, `event.accept()`.

### InputSnapshot fields [V] (`shared_model.py`)
`connection_status:str` ("not_started","connected","error"…), `last_update_utc`, `latest_raw_message`, `last_error`, `weather: Optional[WeatherSnapshot]`, `last_weather_update_utc`, `wave_tide: WaveTideSnapshot`, `current: CurrentSnapshot`, `motion: MotionSnapshot`.

`WeatherSnapshot` (frozen): `observed_at:datetime, version:int, wind_speed_1, wind_direction_1, wind_gust_1, wind_speed_2, wind_direction_2, wind_gust_2, temperature, humidity, pressure, rainfall` (all Optional[float]), `raw_message:str`.

`WaveTideSnapshot`: `status="not_started"`, `error`, `latest_wave`, `latest_tide`, `wave_history`, `tide_history` (tuples of `WaveTideRecord`, capped at last **360** each in `publish_wave_tide`), `last_update_utc`.

`CurrentSnapshot` (`current_snapshot.py`): `status="not_started"`, `error=None`, `latest: CurrentSample|None`, `history: tuple[HistoryRow,...]` (cap `CURRENT_HISTORY_SIZE=30`), `last_update_utc`. `CurrentSample(record: CurrentProfileRecord, display: DisplayModel, received_at)`. History row = `(unix_ts, deepest_spd, deepest_dir, middle_spd, middle_dir, surface_spd, surface_dir)`; a row is added only when rose has all 3 depths (`history_values`). [V]

`MotionSnapshot` (motion.py): `status, error, latest (MotionRecord: heave,pitch,roll,settled,received_at, source_format), last_update_utc, valid_count, rejected_count, unsettled_count, dashboard_history (≤60 points, 1 Hz, DASHBOARD_HISTORY_SIZE=60), current_window, last_minute_summary, cap437 (Cap437Snapshot)`.

---------------------------------------------------------------------------
## 2. Main window – `OperatorMainWindow(QMainWindow)` [V]

- Title: `"MetRTGen2 Meteorological Data"`; `resize(1500, 950)`.
- Refresh: `self._timer = QTimer(self)`, `setInterval(1000)` ms, `timeout → _refresh`, `start()`, and one immediate `_refresh()` in `__init__`.
- `_refresh()`: `snapshot = runtime.model.snapshot()`; `status_bar.update_status(snapshot)`; `sensor_tabs.update_snapshot(snapshot)`; `diagnostics.setText(f"Raw message: {snapshot.latest_raw_message}\n\nTyped weather: {snapshot.weather}")`.
- Central widget (QVBoxLayout, default margins/spacing):
  1. `QLabel("METEOROLOGICAL DATA  |  Marine Operations Weather Monitoring")` objectName `operatorTitle`, centered.
  2. `StatusBar(settings.sensor.freshness_threshold_seconds)` (objectName `operatorStatusBar`).
  3. `SensorTabs(settings)` stretch 1.
- Bottom `QDockWidget("Diagnostic Detail")` containing `self.diagnostics` QLabel (selectable by mouse, word-wrap); **hidden by default** (`dock.setVisible(False)`), `BottomDockWidgetArea`.
- No menu bar, no toolbar, no QStatusBar.

### Global stylesheet (set on QMainWindow) – exact [V]
```
QMainWindow, QWidget { background: #EDEDEE; color: #0B2D71; font-family: Segoe UI; }
QLabel#operatorTitle { color: #FFFFFF; background: #0B2D71; border-bottom: 4px solid #E21836; font-size: 25px; font-weight: 700; padding: 10px; }
QLabel#panelTitle { color: #0B2D71; font-size: 16px; font-weight: 700; }
QFrame#metPanel { background: #FFFFFF; border: 1px solid #DBDCDD; border-radius: 8px; }
QFrame#metPanel QLabel { background: transparent; }
QLabel#panelSubtitle { color: #6B6D6F; font-size: 11px; }
QLabel#summaryTitle { color: #0B2D71; font-size: 14px; font-weight: 600; }
QWidget#operatorStatusBar { background: #FFFFFF; border: 1px solid #DBDCDD; }
QLabel#statusIndicatorLabel { color: #0B2D71; font-size: 12px; font-weight: 700; }
QFrame#waveMetricCard { background: #FFFFFF; border: 1px solid #DBDCDD; border-radius: 4px; }
QLabel#waveMetricTitle { color: #0B2D71; font-size: 11px; font-weight: 700; }
QLabel#waveMetricValue { color: #0B2D71; font-size: 28px; font-weight: 700; }
QLabel#waveMetricUnit { color: #6B6D6F; font-size: 11px; }
QFrame#waveMetricCardCompact { background: #FFFFFF; border: 1px solid #DBDCDD; border-radius: 3px; }
QLabel#waveMetricTitleCompact { color: #6B6D6F; font-size: 9px; font-weight: 700; }
QLabel#waveMetricValueCompact { color: #0B2D71; font-size: 16px; font-weight: 600; }
QLabel#waveMetricUnitCompact { color: #6B6D6F; font-size: 9px; }
QLabel#waveUnavailable, QLabel#waveTrendPlaceholder { color: #6B6D6F; font-size: 13px; }
QWidget#waveRose { border: 1px solid #DBDCDD; }
QTableWidget { background: #FFFFFF; gridline-color: #DBDCDD; selection-background-color: #009DD9; selection-color: #0B2D71; }
QHeaderView::section { background: #0B2D71; color: #FFFFFF; padding: 5px; border: 0; font-weight: 600; }
QDockWidget::title { background: #DBDCDD; padding: 6px; }
QTabBar::tab { background: #DBDCDD; color: #0B2D71; padding: 8px 18px; border: 0; margin-right: 2px; }
QTabBar::tab:selected { background: #FFFFFF; color: #0B2D71; border-bottom: 3px solid #E21836; font-weight: 700; }
```
Note: `QMainWindow, QWidget {background:#EDEDEE}` applies to every widget unless overridden; custom QPainter widgets fill their own rect white in paintEvent. The `directionalRose` objectName is set on DirectionalRoseWidget but no stylesheet rule targets it (the `waveRose` rule targets a different objectName → no effect). [V]
Note: `objectName "waveRose"` never assigned → rule is dead. [V]

### Palette ("Chevron-like" brand set) [V]
| Hex | Use |
|---|---|
| `#0B2D71` | navy: text, title bar bg, table headers, tick labels (`TEXT` in MW) |
| `#E21836` | red accent: title underline, selected-tab underline, gust needle, "N" label, error LED, direction trace |
| `#EDEDEE` | window background |
| `#FFFFFF` | panel/card/dial background |
| `#DBDCDD` | panel border, grid, inactive tab, "neutral" LED |
| `#6B6D6F` | muted grey text (`MARINE_MUTED`/`MUTED`), "N/A" LEDs in status bar |
| `#8C8F93` | dial border (`MARINE_BORDER`/`BORDER`) |
| `#009DD9` | cyan-blue: Hs series, humidity gradient start, table selection |
| `#0066B2` | speed-blue (`SPEED_BLUE`), humidity gradient end, water surface line |
| `#FAAB18` | amber: stale/warn (`MARINE_AMBER`/`STALE`), Hmax series, chart-datum line |
| `#769231` | green: fresh/ok (`MARINE_GREEN`), Tp trend, wind needle |
| `#E5601F` | orange: pressure needle, temp gradient start |
| `#397BFF` | `MARINE_TEXT` in PW (readout text, light blue) |
| `#FA788B` | `MARINE_RED` in PW (needle gauge needle; soft red) |
| `#B3261E` | Motion error text |
| `#F7F8FA`, `#F3F4F6`, `#E3E5E8`, `#C9CCD0`, `#EEF1F8`, `#E6E8EB` | Motion/clinometer light fills & grid |

---------------------------------------------------------------------------
## 3. `_titled_panel(title, subtitle="")` helper [V]
Returns `(QFrame#metPanel, QVBoxLayout)`. Layout margins `(12,10,12,12)`, spacing 6. Heading `QLabel#panelTitle` centered (16px bold navy); optional `QLabel#panelSubtitle` centered (11px grey). Used by every tab except Motion (uses `_card`).

`_place_grid(grid, widgets, columns)`: empties the grid (`takeAt(0)` loop), re-adds widgets row-major `index//columns, index%columns`, sets column stretch 1 for `column < columns` else 0 for columns 0..3. Used by Wave and Current responsive layouts.

---------------------------------------------------------------------------
## 4. `StatusBar(QWidget)` – operator strip under the title [V]
- 6 `QLabel#statusIndicatorLabel` in QHBoxLayout (margins 8,1,8,1; spacing 14; trailing stretch). Each is rich text: `<span style="color:{color}">●</span> {text}`.
- `update_status(snapshot)` (called every 1 s):
  | # | Text | Colour logic |
  |---|---|---|
  | 0 | `COM` | `#769231` if `snapshot.connection_status == "connected"` else `#E21836` |
  | 1 | `Weather` | age=None or > 3×threshold → `#E21836`; > threshold → `#FAAB18`; else `#769231` |
  | 2 | `Age: {age:.0f} s` or `Age: --` | None `#6B6D6F`; ≤5 s `#769231`; ≤30 s `#FAAB18`; else `#E21836` |
  | 3 | `Updated: HH:MM:SS` (local time via `.astimezone()`) or `Updated: --` | `#0B2D71` if present else `#6B6D6F` |
  | 4 | `RTDataLogger: N/A` | `#6B6D6F` (static; not wired) |
  | 5 | `Buffer: N/A` | `#6B6D6F` (static; not wired) |
- Age = `max(0, now_utc - snapshot.last_weather_update_utc)`; threshold = `settings.sensor.freshness_threshold_seconds`.
- Status bar reflects **weather only**; no per-sensor connection indicators for Wave/Current/Motion (those are in each tab's status label). [V]

---------------------------------------------------------------------------
## 5. `SensorTabs(QWidget)` – tab construction [V]
- `QTabWidget` in zero-margin VBox. Pages instantiated **only if** an *enabled* sensor's lower-cased string `"{section} {name} {model} {protocol} {data_format or ''}"` contains any marker:

| Tab | Markers | Page class | Placeholder fields |
|---|---|---|---|
| Meteorology | rmyoung, meteorology, metsensor, weather | `MeteorologyPage(settings)` | – |
| Wave | wave, dwr, tidewave | `WavePage()` (page ignores) | |
| Tide | tide, tidewave, dwr | `TidePage(settings.tide_wave.head_depth)` | |
| Current | current, adcp | `CurrentPage()` | |
| Motion | motion_source | `MotionPage(motion_sensor.freshness_threshold_seconds)` (first enabled sensor w/ section "motion_source") | |
| Position | position, gps, navigation | `PlaceholderSensorPage("Position", [Latitude, Longitude, Heading])` | |
| AIS | ais | `PlaceholderSensorPage("AIS", [Vessel Count, Recent Targets, AIS Status])` | |

  Order is fixed: Meteorology, Wave, Tide, Current, Motion, Position, AIS. Tab text = first tuple item. `update_snapshot` loops all pages. (Test `test_tab_added_only_when_motion_enabled`: disabled Motion → no pages; freshness 45.0 propagated.)
- `PlaceholderSensorPage`: VBox: `QLabel("{NAME.upper()} DATA")` (`panelTitle`, centered), `QLabel("Acquisition not implemented for this sensor module.")` centered, 1-row `QTableWidget` with header=fields, every cell `"--"`, `setStretchLastSection(True)`, vertical header hidden, trailing stretch. `update_snapshot` is a no-op.
- There is **no** dedicated raw-log, config or settings tab. Raw message is only in the hidden "Diagnostic Detail" dock. [V]

---------------------------------------------------------------------------
## 6. METEOROLOGY tab – `MeteorologyPage(QWidget)` [V]

### Layout
`QVBoxLayout(spacing=10)`:
1. `top = QHBoxLayout(spacing 12)` with three equal (stretch 1) panels, layout stretch 1:
   - `AnemometerPanel("ANEMOMETER 1", settings.wind_sensor_names.wind_sensor_1_label, reference)` stored as `self.starboard`
   - `AnemometerPanel("ANEMOMETER 2", settings.wind_sensor_names.wind_sensor_2_label, reference)` stored as `self.port`
   - `WeatherStationPanel()` (`self.weather_station`)
   - `reference = settings.wind_sensor.wind_direction_reference` (string shown lower-cased in compass caption).
   - (Reference image: panel subtitles "Starboard"/"Port" – come from config labels.)
2. Summary header HBox: `QLabel#summaryTitle` (initial `"Rolling Summary: waiting for data"`), stretch, `IndicatorLight("Port Timeout")`, `IndicatorLight("Logging: N/A")`.
3. `self.summary = QTableWidget(1, 10)`, `setFixedHeight(88)`, vertical header hidden, horizontal header `Stretch`, no edit.

### AnemometerPanel (title, location, reference)
`_titled_panel(title, location)` → `WindCompassWidget(reference)` (layout stretch 3), `WindSpeedDialWidget()` (stretch 2), `QLabel#panelSubtitle` `"Sensor time: --"` → `"Sensor time: HH:MM:SS"` from `weather.observed_at.strftime('%H:%M:%S')`.
`update_weather(speed, direction, gust, observed_at, fresh)` → `compass.set_value(direction, fresh)`, `speed.set_values(speed, gust, fresh)`.

### WeatherStationPanel
`_titled_panel("WEATHER STATION", "Pressure / Temperature / Humidity")`; `PressureDialWidget()` (stretch 3); HBox (stretch 3) of `VerticalScaleWidget("TEMPERATURE", "°C", 0, 50, 10, ("#E5601F","#E21836"), bulb=True)` and `VerticalScaleWidget("REL. HUMIDITY", "%", 0, 100, 20, ("#009DD9","#0066B2"), bulb=False)`.
Binding: `pressure.set_value(weather.pressure, fresh)`, `temperature.set_value(weather.temperature, fresh)`, `humidity.set_value(weather.humidity, fresh)`.

### Behaviour (`update_snapshot`)
- `fresh = last_weather_update_utc is not None and (now_utc - it) ≤ settings.sensor.freshness_threshold_seconds`.
- Every tick: `port_timeout.set_state("#DBDCDD" if fresh else "#E21836")` (label unchanged "Port Timeout"). `Logging: N/A` LED left at default `#DBDCDD` (never updated – not wired).
- If `snapshot.weather is None` → return (widgets keep last/blank painting `--`).
- Redraw skipped if `(weather.version, fresh)` unchanged vs last.
- When `version` changes: append to `deque(maxlen=HISTORY_LIMIT=360)` and `_update_summary()`.

### Rolling summary table (`_update_summary`)
Header labels (exact, with newlines): `"AVG TEMP\n°C"`, `"AVG PRESSURE\nhPa"`, `"AVG HUMIDITY\n%"`, `"RAINFALL\n(cum)"`, `"AVG WIND\nSPEED 1"`, `"AVG WIND\nDIR 1"`, `"WIND\nGUST 1"`, `"AVG WIND\nSPEED 2"`, `"AVG WIND\nDIR 2"`, `"WIND\nGUST 2"`.
Values: mean temp, mean pressure, mean humidity, **last** rainfall, mean speed1, circular-mean dir1, **max** gust1, mean speed2, circular-mean dir2, max gust2. Format `f"{v:.1f}"` (all columns), `"--"` for None, centered. `None`s skipped in means. Direction mean = `degrees(atan2(Σsin, Σcos)) % 360`.
Title: `f"Rolling Summary ({n} samples) at {last.observed_at.strftime('%H:%M:%S %d-%b-%Y')}"` ("rolling" = last ≤360 snapshots, not true 1-minute window). Note: the LabVIEW ref says "One Minute Summary at …" [V image]; the desktop is a **rolling approximation**.

### MW widgets (met_widgets.py) – painting spec
Colours: `BACKGROUND/FACE #FFFFFF, BORDER #8C8F93, TEXT #0B2D71, MUTED #6B6D6F, SPEED_BLUE #0066B2, GUST_RED #E21836, STALE #FAAB18`. `_font(size,bold)` = `QFont("Segoe UI", size, Bold|Normal)`. `_value_color(fresh,color)` = color if fresh else `#FAAB18`. Stale ⇒ **colour changes to amber; value still shown**. None ⇒ `"--"` and needle omitted.
`_needle(painter, center, angle, length, width, color, tail)`: screen-radian angle (0=east, clockwise +), filled triangle polygon (tip, ±normal*width at `back`).
`_draw_face`: radial gradient white→white, 2px border `#8C8F93`.

**WindCompassWidget(reference)** min 220×240. radius = `min(w, h-46)/2 - 10`; center `(w/2, 10+radius)`.
- Ticks every 5°; len 12 (multiples of 45, pen TEXT w2), 7 (multiples of 15), 3 else (MUTED w1).
- Labels N NE E SE S SW W NW, font 9 bold, at `radius-26`, rect 28×18; "N" red `#E21836`, others navy.
- Hull outline (bow-up ship): length `0.62r`, width `0.17r`, bezier path, pen `#8C8F93` 1px, brush `rgba(0,102,178,26)`.
- Needle: **wind-from** degrees, **0° = up/north, clockwise** (`angle = radians(value - 90)`); length `radius-30`, half-width 5, tail `0.55 r`; colour `#769231` fresh, `#FAAB18` stale. Hub circle r7 `#6B6D6F`.
- Readout bottom: `f"{v:.0f}°"` (font 17 bold navy) rect y=h-40,h24 or `"--"`; caption (font 8 muted) `"Wind Direction (from)"` + `" · {reference.lower()}"` if reference.
**WindSpeedDialWidget(maximum=30.0, unit="kts")** min 220×190. radius=`min(w/2-16,(h-62)/1.45)`, centre `(w/2,14+radius)`. Arc 240° sweep starting at 210° (`drawArc(band, 210*16, -240*16)`): grey track pen `#DBDCDD` 12 flat; conical-gradient pen width 8, stops 0.0 `#769231`, 0.333 `#E21836`, 0.45 `#E21836`, 0.555 `#E5601F`, 0.667 `#FAAB18`, 0.8 `#769231`, 1.0 `#769231` (conical centre angle 210). Ticks/labels every 5 (max≤40; else 10) from 0..30 (`{value:g}`), tick `radius-10..-20` navy w2; labels font 8 muted at `radius-32`. Unit text `"kts"` at `center.y + 0.25 r`. Needle angle = `radians(150 + 240*ratio)` (ratio=value/max clamped 0..1). Needles: gust red width 3, speed blue width 4 (length radius-14).
Bottom readouts font 14 bold in two halves: `"Speed {v:.1f} kts"` blue and `"Gust {v:.1f} kts"` red (or `--`); amber when stale.
**PressureDialWidget(900, 1040, "hPa")** min 230×230. Title `"BAROMETRIC PRESSURE"` (font 9 bold muted, y=2). Radius `min(w,h-60)/2-6`, centre `(w/2, 24+radius)`. Angle = `radians(135 + 270*ratio)` (270° sweep, 900 at lower-left). Ticks every 2 hPa; major (%10==0) len 11 navy w2, minor 5; numeric label every 20 (font 8) at `radius-28`. Needle colour `#E5601F` (amber if stale), width 4, tail 14. Readout `f"{v:.1f} hPa"` font 16 bold, navy (amber if stale) at y=h-30.
**VerticalScaleWidget(title, unit, min, max, step, (c0,c1), bulb)** min 120×260. Title top (font 9 bold muted). Tube width 18 at x centre, top y=28; bottom reserve 40 (+`1.6*bulb_radius`); bulb radius 17 if bulb. Ticks every `step`: left of tube, labels `{value:g}` font 8 muted. Fill = vertical linear gradient c0 (top) → c1 (bottom), clamps value to [min,max]. Readout `f"{v:.1f} {unit}"` font 15 bold (amber stale). Temperature 0-50 step 10, humidity 0-100 step 20.
**IndicatorLight(label)** fixed height 20, min width 130; draws 24×10 rounded rect (r3) at (2,5) in the state colour (pen `#EDEDEE`), label at x=32 font 9 navy. Default colour `#DBDCDD`. `set_state(color, label=None)`.

Responsive: top HBox equal thirds; widgets have fixed minimums and scale radii with size; table header stretches. No scroll area on this tab. [V]

---------------------------------------------------------------------------
## 7. WAVE tab – `WavePage(QWidget)` [V] (docstring: "Experimental fixture-backed Wave view; values retain source units")

### Hierarchy
`WavePage` → zero-margin VBox → `QScrollArea` (widgetResizable, NoFrame, scrollbars as-needed) → `_content` QWidget (VBox, margins 12,10,12,12; spacing 9):
1. **SEA STATE** panel `_titled_panel("SEA STATE")`: `_state` QLabel#panelSubtitle (word-wrap, centered; initial `"Waiting for wave record"`), then `_metric_grid` QGridLayout (hspacing 10, vspacing 8) with 2 `WaveMetricCard` (non-compact): `Hs` = `"Significant Wave Height (Hs)"`, `Hmax` = `"Maximum Wave Height (Hmax)"`, initial unit text `"source value"`.
2. `_plot_grid` (QGridLayout hsp 12, vsp 10; layout stretch 1) containing two panels:
   - `"WAVE HEIGHT AND DIRECTION (FROM)"` → `DirectionalRoseWidget` (`_wave_rose`, stretch 1)
   - `"CURRENT SPEED AND DIRECTION (TOWARDS)"` → `_current_rose` + `_current_legend` QLabel#panelSubtitle (initial `"Current vector unavailable"`, wrap, centered).
3. **WAVE PARAMETERS** panel (only if detail definitions exist): `_detail_grid` (hsp 8, vsp 6) of compact `WaveMetricCard`s – one per `WAVE_PARAMETER_DEFINITIONS` entry except Hs and Hmax labels, i.e. 9 cards: Mean Water Level (h); Maximum Elevation Above Mean (ETAMax); Minimum Elevation Below Mean (ETAMin); Mean Period (T1); Mean Zero Up-Crossing Period (Tz); Spectral Peak Period (Tp); Peak Direction; Peak Frequency; Mean Direction.
4. **WAVE TRENDS** panel: `WaveTrendWidget` (min height 330, Expanding/MinimumExpanding).

### Responsive (`resizeEvent` → `_resize_layouts(width)`)
- metric columns: 2 if width ≥ 520 else 1
- detail columns: 4 if ≥1100, 3 if ≥780, 2 if ≥480, else 1
- plot columns: 2 if ≥860 else 1 (rose panels stack vertically when narrow)

### `WaveMetricCard(title, unit, compact=False)`
objectName `waveMetricCard`/`waveMetricCardCompact`; VBox margins (11,8,11,8); title UPPERCASE (word-wrap), value label (default `"--"`), unit label. `set_value(value, unit)`: text `"N/A"` if None else `f"{value:.3f}".rstrip("0").rstrip(".")`; unit text `unit or "source unit unavailable"`. Normal style: title 11px bold navy, value 28px bold navy, unit 11px grey. Compact: title 9px bold grey, value 16px 600 navy, unit 9px grey.

### Bindings / `update_snapshot(snapshot)` [V]
`state = snapshot.wave_tide; record = state.latest_wave`.
- No record → `_state.setText("Waiting for wave record")`, return (rest not cleared).
- `_state` = `f"{record.source_format} · latest wave record at {record.received_at (UTC) %H:%M:%S} UTC · source {state.status}"`.
- `_set_metric("Hs", record, ("SigWaveHeight","Hs"))`, `("Hmax", ("MaxWaveHeight","Hmax"))`: first alias with non-None value; unit = `display_unit(record, field)` or `"unit not established"`; None → `N/A` + `"source unit unavailable"`.
- `_wave_rose.set_wave_records(state.wave_history)`.
- Current source selection: `state.tide_history if record.source_format == "MidasDWR" else state.wave_history` → `_current_rose.set_current_records(...)`; comment: MIDAS DWR carries D/U/V on T (tide) lines; 730D on W records.
- Legend: `derive_current_vector(current_record)`; None → `"Current vector unavailable for this source record"`; else two lines:
  `f"Current Speed: {speed:.3f} kts   Current Direction: {direction:.1f}°\nSensor Heading: {heading:.1f}°   Mean X Velocity: {x:.3f} m/s   Mean Y Velocity: {y:.3f} m/s"` (heading from `Dir` else `D`; X=`U`, Y=`V`).
- `_trend.set_records(state.wave_history)`.
- Detail cards: for each `(label, aliases)` in `WAVE_PARAMETER_DEFINITIONS` present in `_detail_cards`: `_find_record_field(record, aliases)` (case-insensitive name match to alias set); value shown via `set_value(field.value, unit or "unit not established")`.
- Tests (`test_wave_tide_dashboard.py`) assert: Hs/Hmax card text == `f"{v:.3f}".rstrip("0").rstrip(".")`; missing Peak Direction/Frequency/Mean Direction → `"N/A"`; Peak Direction 129.2 → `"129.2"`; Peak Frequency `"0.227"`; sensor heading must never appear as wave direction. [V]

### `WAVE_PARAMETER_DEFINITIONS` (wave_tide.py) [V]
```
("Mean Water Level (h)", ("WaterLevel","h")), ("Significant Wave Height (Hs)", ("SigWaveHeight","Hs")),
("Maximum Wave Height (Hmax)", ("MaxWaveHeight","Hmax")), ("Maximum Elevation Above Mean (ETAMax)", ("ETAMax","ETAMAX")),
("Minimum Elevation Below Mean (ETAMin)", ("ETAMin","ETAMIN")), ("Mean Period (T1)", ("MeanWavePeriod","T1")),
("Mean Zero Up-Crossing Period (Tz)", ("ZeroUpPeriod","Tz")), ("Spectral Peak Period (Tp)", ("SpecPeakPeriod","Tp")),
("Peak Direction", ("PeakDirection",)), ("Peak Frequency", ("PeakFrequency",)), ("Mean Direction", ("MeanDirection",))
```
`display_unit` (730D): metres for waterlevel/tidalslope/sigwaveheight/maxwaveheight/etamax/etamin/depth/depthsd; `dBar` for th,h,hts,hs,hmax,p,pd; `sec` for t1,tz,tp,t1/3,meanwaveperiod,zeroupperiod,specpeakperiod,sigperiod; `degree` for dir/d/sensorheading/peakdirection/meandirection/currentdirection; `m/s` for u,v,x,y,velocityeast,velocitynorth; (T/Td/Temperature → °C by reference). Other formats handled in wave_tide.py (not fully read) [I].
`derive_current_vector(record)`: only for source_format in {`730D`,`MidasDWR`}; needs heading (`Dir` else `D`), `U`, `V`; `speed_kts = 1.9438444*hypot(U,V)`; `bearing = heading + degrees(atan2(-U, V))`; MidasDWR adds +90; result `% 360`. Returns `(speed_kts, direction_deg_towards)`.

### `DirectionalRoseWidget` (PD) – used twice (wave mode, current mode) [V]
- objectName `directionalRose`; min height 180, Expanding/Expanding. White background fill `#FFFFFF`.
- Geometry: centre = rect centre; `radius = max(18, min(w,h)*0.30)`; rings at 1.0, 0.66, 0.33 (pen `#8C8F93` 1px); spokes every 45° (0° = up/north, clockwise: `angle=radians(deg-90)`); compass labels N NE E SE S SW W NW at `radius+17` in `#6B6D6F`.
- Scale: `_nice_ceiling(v)` = smallest of {1,2,2.5,5,10}×10^floor(log10 v) ≥ v (v≤0 → 1.0). `_scale_max` = nice ceiling of max Hs/Hmax over entire history (wave) or max speed (current). Ring labels `f"{maximum*scale:.2f}"` at 0.33/0.66/1.0 (font Segoe UI 8, grey).
- Wave mode data tuple: `(PeakDirection, SigWaveHeight|Hs, MaxWaveHeight|Hmax)` per record; **only the latest** drawn (`history[-1:]`, mimics LabVIEW sub_DrawWaveVector). Wedge: filled triangular path from centre ±5° around direction, length = `radius*value/scale_max` (clamped 0..1); Hs `#009DD9` offset -2°, Hmax `#FAAB18` offset +2°. Direction = "from".
- Current mode tuple `(direction_deg, speed_kts, None)`; drawn as 5px round-cap `#009DD9` line + arrowhead triangle (head length `min(16, max(8, 0.22*end_radius))`, ±150°). Direction = "towards".
- Colour key (top-left, font Segoe UI 9, navy `#0B2D71`): heading `"From {dir:.1f}°"` (wave) / `"Towards {dir:.1f}°"` (current); per-series swatch 12×10 + `"Hs  {v:.3f} {unit}"`/`"Hmax  …"`/`"Speed  {v:.3f} kts"` (`N/A` if None); last line grey `"Ring scale 0 - {scale:g}"`.
- **No-direction fallback (wave)** when no valid (direction & first value): if a sample with Hs or Hmax exists → draws horizontal bars: width `radius*1.25`, labels `"Hs  {v:.3f} {unit}"` (`#009DD9`, DemiBold 11 at y=cy-27) and `"Hmax  …"` (`#FAAB18` at cy+22), rounded 9px bars relative to max(Hs,Hmax); plus grey text `"NO WAVE DIRECTION FROM SOURCE"` (DemiBold 11). If none: grey centred `"No Wave height or direction available"` (DemiBold 13). Current mode empty: `"CURRENT VECTOR N/A\nSpeed/direction fields absent"`.

### `WaveTrendWidget` [V]
Three stacked time-series rows (height `h//3` each), white bg, series: `Significant Wave Height (Hs)` `#009DD9`, `Maximum Wave Height (Hmax)` `#FAAB18`, `Spectral Peak Period (Tp)` `#769231`. Row header text `f"{label}  {unit}"` (DemiBold 10) at x=70,y=top+15. <2 samples → grey `"Waiting for samples"` at y=top+40. Plot rect left=70,right=w-14, top+24..top+row_h-22; border/gridlines `#DBDCDD` (dashed at 0/0.5/1.0), y labels `f"{v:.2f}"` (font 8 grey) autoscaled min..max (spread 0→1), x labels UTC `HH:MM:SS` at start/mid/end; polyline pen colour width 2. x = `record.received_at.timestamp()`. History = up to 360 wave records.

---------------------------------------------------------------------------
## 8. TIDE tab – `TidePage(sensor_depth)` [V]
- `sensor_depth = settings.tide_wave.head_depth` (m below chart datum; Optional).
- Zero-margin VBox → `QScrollArea` (resizable, NoFrame) → content VBox (margins 12,10,12,12; spacing 10):
  - `_status` QLabel#panelSubtitle (centered) `"Waiting for tide record"` / `f"{source_format} · tide source {state.status}"`.
  - `_panels` QGridLayout(hsp 12, vsp 12) holding two panels: `table_panel` and `gauge_panel`; trailing stretch.
- **TIDE DATA** panel (title replaced on data: `f"TIDE DATA AT {received_at UTC %H:%M:%S %d-%b-%Y} UTC"`): `QTableWidget(8, 3)` headers `["Parameter","Value","Unit"]`; vertical header hidden; no edit; col0 Stretch, cols 1-2 ResizeToContents; vertical scrollbar AlwaysOff; `minimumHeight = 44 + 31*8 = 292`. Rows from `TIDE_PARAMETER_DEFINITIONS`:
  `Mean Water Level (p)`(Depth,p); `Depth Standard Deviation (pd)`(DepthSD,pd); `Mean Temperature (T)`(Temperature,T); `Temperature Standard Deviation (Td)`(TemperatureSD,Td); `Mean Conductivity (C)`(Conductivity,C); `Conductivity Standard Deviation (Cd)`(ConductivitySD,Cd); `Mean Turbidity (O)`(Turbidity,O); `Turbidity Standard Deviation (Od)`(TurbiditySD,Od).
  Value cell: right-aligned `f"{v:.3f}"` or `""` if absent (no N/A text); Unit cell: `display_unit(record, name)` or `""`. (Tests assert exactly this.)
- **WATER LEVEL · TEMPERATURE · CONDUCTIVITY** panel (title string `"WATER LEVEL · TEMPERATURE · CONDUCTIVITY"`): HBox spacing 12 with `WaterLevelGaugeWidget(sensor_depth)` (stretch 3), `ScaledThermometerWidget("TEMPERATURE (°C)", 0, 40, 5)` (stretch 2), `NeedleGaugeWidget("CONDUCTIVITY (mS/cm)", "mS/cm", 0, 60, 10, 2)` (stretch 4).
- Responsive `_resize_grid(width)`: width ≥ 1250 → table col 0 (stretch 2) | gauges col 1 (stretch 5); else gauges row 0, table row 1, single column.
- Update: `record = state.latest_tide` (None → status text, return). `fresh = state.status == "connected"`. Level = field with alias (`Depth`,`p`) → `water_level.set_value(value, unit, fresh)`; temperature aliases (`Temperature`,`T`); conductivity (`Conductivity`,`C`). The LabVIEW reference (image) shows tide gauges labelled "Water Level (m)", "Temperature (°C)", "Conductivity (mS/cm)". [V image]

### PW widgets for Tide
Common: `MARINE_BACKGROUND #FFFFFF, MARINE_BORDER #8C8F93, MARINE_TEXT #397BFF, MARINE_MUTED #6B6D6F, MARINE_GREEN #769231, MARINE_AMBER #FAAB18, MARINE_RED #FA788B`. `status_color(value, fresh)`: None → amber if fresh else `#FA788B`; value → green if fresh else amber. `_draw_title`: font 9 bold muted at y=4 h20 centered. `_draw_readout`: font 15 bold, colour param (default `#397BFF`) rect (0,h-38,w,30).
- **WaterLevelGaugeWidget(sensor_depth)** min 220×300. Title `"WATER LEVEL / CHART DATUM"`. Depth below Chart Datum, positive down. Scale range = floor/ceil to multiples of 5 of `min/max(-5, 15, surface, sensor_depth) ∓/± 1`. `surface = sensor_depth - level` (**[I]** per source comment "TideWave.vi slide is depth below CD (15..-5 m)…inferred"); water fill gradient `#009DD9`→`#0B2D71` from surface down; surface line `#0066B2` 2px. Column rect x=0.30w, y=34, width 34, height h-80, rounded 8, border `#8C8F93` 2. Ticks each metre (major ×5 length 10, labels font 8 `{depth}`). Dashed amber (`#FAAB18`, 1.5) datum line with bold 9 amber label `"Chart Datum"`. Sensor marker: rounded bar `#003653` 12 high (column+8 wide) + status dot (green fresh/amber stale), label `f"Sensor {sensor_depth:.1f} m below CD"` font 9 `#397BFF`. Surface label `f"Surface {abs(surface):.2f} m {'above' if surface<0 else 'below'} CD"` `#0066B2`. Readout `f"Depth {level:.3f} {unit}"` (or `--`), colour `status_color`.
- **ScaledThermometerWidget(title,min,max,step)** min 160×300. Tube width 22, top y=38, bulb radius 20; outline `#8C8F93` 2 white. Ticks each step, labels `{value:g}` font 8, left of tube. Fill gradient `#E5601F`→`#E21836`; value clamped to range; small marker tick `#397BFF`. Readout `f"{v:.2f} °C"`.
- **NeedleGaugeWidget(title, unit, min, max, major_step, minor_step)** min 300×240. Arc 240° (start 210°, sweep -240°), grey track `#DBDCDD` 14 round-cap; value arc gradient `#00B2BD`→`#00708C`. Minor ticks (grey `#8C8F93`, len 6) and major ticks (`#6B6D6F` w2, len 12), major labels `{value:g}` font 8 `#397BFF`. Needle: `#FA788B` triangle; hub `#0B2D71` r7 with white r3 centre. Readout `f"{v:.3f} {unit}"`. Angle = `radians(210 - 240*ratio)`; value clamped; Conductivity 0-60 major 10 minor 2.

---------------------------------------------------------------------------
## 9. CURRENT tab – `CurrentPage(QWidget)` [V]
Docstring: "ADCP / Current profile in the legacy Current Data layout". Reference images: `LabVIEW-Ocean-Current-Profile-Dashboard-Example*.png` [V image: 3 stacked trend charts | 3 stacked roses | 3-col table + footer | depth profile].

### Hierarchy
Zero-margin VBox → `QScrollArea` (resizable, NoFrame) → content VBox (margins 12,10,12,12; spacing 9):
1. `_status` QLabel#panelSubtitle (centered, wrap) initial `"Waiting for Current source"`.
2. `_error` QLabel#waveUnavailable (centered, wrap), hidden unless error.
3. `_grid` QGridLayout (hsp 12, vsp 10; layout stretch 1) with 4 panels in order:
   - `"SPEED AND DIRECTION HISTORY"`: 3 `CurrentTrendWidget(level)` (surface, middle, deepest top→bottom), each stretch 1
   - `"CURRENT (TOWARDS)"`: 3 `CurrentRoseWidget(level)` each stretch 1
   - `"CURRENT PROFILE"`: `QTableWidget(0,3)` + `_footer` QLabel (centered, initial `"Current Profile: no record"`)
   - `"DEPTH PROFILE"`: `CurrentProfileWidget`
4. Responsive `_resize_layouts`: columns = 4 if width ≥ 1200; 2 if ≥ 700; else 1 (via `_place_grid`).

### Table
Headers `["Water Depth","Current Speed","Current Dir (to)"]`; vertical header hidden; no edit; `NoSelection`; header Stretch; min height 320. Rows = `display.grid` list of `(f"{depth:.0f}m", f"{speed:.1f}kts", f"{dir:03d}°")` strings (`build_display`: `DataGridRows` rows from index 0 stepping `DataGridInterval`; grid divisor 26). Cells centered. Row colouring (foreground): first row (0) `#E020E0` (surface), middle row (`last//2`) `#F28C00`, last row `#8A8AC8` (deepest) – `LEVEL_COLORS`.
Footer: `f"Current Profile at {when:%H:%M:%S %d-%b-%Y}{suffix}"` where `when = record.record_time or received_at(UTC)`, suffix `""` if record_time else `" UTC"`.

### `update_snapshot`
- `state = snapshot.current`; if `state is None or state.latest is None`: status `f"Current source: {state.status if state else 'not_started'}"`, `_set_error(state.error if state else None)`, `_clear()` (empty trends, `set_vector(None,None)`, profile `set_profile([], 10.0)`, table rows 0, footer `"Current Profile: no record"`).
- Otherwise status: `f"{record.data_format.value} · source {state.status} · received {received_at UTC %H:%M:%S} UTC"` + optional `f" · Water Temperature {record.temperature:.2f} °C"` (if not None).
- `_set_error(msg)`: text `f"Last frame problem: {msg}"`, visible only when msg truthy (data kept; test `test_error_is_shown_and_data_stays`).
- Common speed axis: `speed_max = speed_axis_max(profile speeds + all history speed columns 1,3,5)`.
- Per level: `depth = display.rose_depth.get(level)`; trend `set_data(history_series(state.history, level), depth, speed_max)`; rose `set_vector(display.rose.get(level), depth, speed_max)` (vector = `(speed_kts, dir_deg_towards)`).
- Profile: `set_profile([(bin.depth, bin.speed_kts, bin.dir_deg) …], depth_axis_max(depths), speed_max)`.

### current_widgets.py constants & helpers [V]
```
LEVELS = ("surface","middle","deepest")                    # top→bottom on screen
LEVEL_COLORS = {"surface":"#E020E0","middle":"#F28C00","deepest":"#8A8AC8"}
SPEED_COLOR="#1F4FD8"  DIRECTION_COLOR="#E21836"  GRID_COLOR="#2E8B2E"  PLOT_BACKGROUND="#D0D0D0"  DEFAULT_SPEED_MAX=2.0
HISTORY_COLUMNS={"deepest":(1,2),"middle":(3,4),"surface":(5,6)}
speed_axis_max(values, floor=2.0): 2.0 unless peak>2.0 → ceil(peak) (whole knots)   # tests: [0.4,None,1.9]→2.0; [2.4]→3.0; []→2.0
depth_axis_max(depths): max(10, ceil(deepest/10)*10)                                 # tests: [3,67]→70; []→10
history_series(history, level) → [(ts, speed, dir)]
depth_caption(depth): "-- below CD" if None else f"{depth:.0f}m below CD"            # test 23.4→"23m below CD"
```
Label font all CW: `QFont("Segoe UI", 8)`. All three widgets Expanding/Expanding, white fill.

**CurrentTrendWidget(level)** min 280×140; margins L46 R46 T8 B38. Plot rect filled `#D0D0D0`. 5 horizontal grid lines (green `#2E8B2E` 1px) at 0,¼,½,¾,1: left labels speed `f"{speed_max*f:.1f}"` in blue `#1F4FD8`; right labels direction `f"{360*f:.0f}"` (0,90,180,270,360) red `#E21836`. Depth caption (level colour) bottom-left and bottom-right: `"{n}m below CD"`. Empty → grey `#6B6D6F` centered `"Waiting for samples"`. Time axis: `start=samples[0].ts`, `end=max(last.ts, start+60)`, 5 UTC `HH:MM:SS` labels navy at plot bottom. Speed: blue 1.5px polyline (clamped 0..speed_max); direction: red 1px hollow white 5×5 squares (0..360 mapped to full height; 0° = bottom, 360 = top). Clip to plot. History is 30 rows max.
**CurrentRoseWidget(level)** min 150×140. `radius = max(20, min(w-56, h-18-30)/2)`; centre `(w/2, 22+radius)`. Blue disc fill `#2F8CFF` outline `#1F4FD8` 1.5; inner ring at radius/2 pen `#1038A0` w2; 8 spokes (N,NE,E,SE,S,SW,W,NW) `#1038A0` with labels navy at radius+13/+11; scale labels `f"{speed_max:g}kts"` (outer ring) and `f"{speed_max/2:g}kt"` (inner), navy, to the right of north. Vector: red `#E21836` 2px line from centre length `radius*speed/speed_max` (clamped), angle `radians(dir-90)` (0°=north, clockwise, **towards**). Bottom caption (18px tall) level colour with `depth_caption`.
**CurrentProfileWidget** min 200×320; margins L52 R14 T34 B34. Plot `#D0D0D0`. Horizontal depth grid every 5 m (depth_max ≤ 60) else 10 m, green; depth labels navy right-aligned `{depth:.0f}` (depth downward from top=0). Vertical grid ×5 with top labels speed (blue, `.1f`) and bottom labels direction (red, `.0f`). Axis titles: top `"Current Speed (kts)"` blue; bottom `"Current Direction To (°)"` red; rotated left `"Depth Below Chart Datum (m)"` navy. Two polylines (clipped): speed blue `#1F4FD8` 1.5 and direction red `#E21836` 1.5 against depth y. Nothing drawn when rows empty (axes remain).

---------------------------------------------------------------------------
## 10. MOTION tab – `MotionPage(QWidget)` [V]

### Constants/stylesheet
`PITCH_COLOR="#E21836"`, `ROLL_COLOR="#3B3D40"`, `HEAVE_COLOR="#1F4FD8"`. Constructor `MotionPage(freshness_seconds=60.0)`. Page-level `STYLE` (applied with `self.setStyleSheet`):
```
#motionCard { background: #FFFFFF; border: 1px solid #DBDCDD; border-radius: 10px; }
#motionCaption { font-size: 11px; font-weight: 600; color: #6B6D6F; }
#motionReadoutName { font-size: 16px; font-weight: 600; color: #0B2D71; }
#motionReadout { font-size: 30px; font-weight: 700; color: #0B2D71; }
#motionMeta { color: #6B6D6F; }
#motionError { color: #B3261E; font-weight: 600; }
QTableWidget { background: #FFFFFF; gridline-color: #E3E5E8; border: none; }
QHeaderView::section { background: #F3F4F6; color: #0B2D71; font-weight: 600; border: none; padding: 4px; }
```

### Hierarchy (QVBoxLayout spacing 10)
1. Header HBox: `_status` QLabel#panelTitle (initial `"Motion source: not_started"`), stretch, then pairs `QLabel#motionMeta "Data age:"` + `values["age"]` (`"N/A"`), `"Last update:"` + `values["updated"]` (`"N/A"`).
2. `_error` QLabel#motionError (hidden unless error).
3. Body HBox (spacing 10, layout stretch 1): `left` VBox (stretch 5), `right` VBox (stretch 4).
   - **left**:
     - card `"PITCH AND ROLL"` → `trends[0] = MotionTrendWidget("°", [("pitch","Pitch",#E21836),("roll","Roll",#3B3D40)], "Previous Sixty Seconds")` (stretch 3)
     - card `"HEAVE"` → `trends[1] = MotionTrendWidget("m", [("heave","Heave",#1F4FD8)], "Previous Sixty Seconds")`, with `leds["settled"]` IndicatorLight inserted at layout index 1 (below the caption, above chart) (stretch 3)
     - HBox (stretch 2): cards `"CURRENT WINDOW"` → `window_table` and `"LAST MINUTE SUMMARY"` → `minute_table`.
   - **right**:
     - card `"INCLINATION"` (stretch 4) → grid: row0 names `"Pitch"`,`"Roll"` (#motionReadoutName, centered); row1 readouts (`#motionReadout`, centered); row2 `ClinometerWidget("Pitch Clinometer", color=#E21836)` / `ClinometerWidget("Roll Clinometer", color=#3B3D40)`.
     - card `"HEAVE AT SENSOR"` (stretch 3) → HBox: `HeaveTankWidget("Heave")` (stretch 1) | VBox (stretch 1): stretch, `"Heave (at sensor)"` (#motionReadoutName), heave readout (#motionReadout), `leds["logging"]`, stretch.
     - card `"CAP437"` (stretch 1) → `cap437_title` QLabel#motionReadoutName (initial `"CAP 437: N/A"`, = `values["cap437"]`) + `cap437_table` QTableWidget(1,5) headers `["ROLL PORT","ROLL STBD","PITCH UP","PITCH DOWN","HEAVE"]`, vertical header hidden, header Stretch, fixed height 70.
- `_card(title, *content)`: QFrame#motionCard, VBox margins (12,8,12,10), caption QLabel#motionCaption (title as given, not uppercased), each content added with stretch 1.
- LEDs: both IndicatorLights min width 200; initial labels `"Sensor Settled: N/A"`, `"Logging Enabled: N/A"`.
- Stats tables `_stats_table()`: QTableWidget(3,3), H headers `["AVG","MIN","MAX"]`, V headers `["Heave (m)","Pitch (°)","Roll (°)"]`, both header sections Stretch, min height 110, no edit.

### `update_snapshot(snapshot)` [V]
`view = motion_view(snapshot.motion, self._freshness_seconds)`.
- Status label: `f"{fmt}Motion source: {status}{stale}"`; `fmt = f"{source_format} "` if known (e.g. `TSS1`); `stale = " (STALE)"` only when view stale **and** latest exists; status = `view["status"]` else `"not_started"`.
- Error: `_error.setText(error or "")`, visible iff truthy.
- Readouts: `pitch` `f"{v:.2f} °"`, `roll` `f"{v:.2f} °"`, `heave` `f"{v:.2f} m"`; else `"N/A"`.
- Clinometers: `set_value(latest.pitch/roll or None, is_stale)`; tank `set_value(latest.heave or None, is_stale)`; `is_stale = bool(view and view["stale"])`.
- Settled LED: label `"Sensor Settled: Yes|No|N/A"`; colour `#BFC2C6` (no latest), `#76B82A` (settled), `#E21836` (not settled).
- Logging LED: `view["logging_enabled"]` is currently always `None` ("Not wired until delivery exists (Motion-04 is formatter only)") → `#BFC2C6`, `"Logging Enabled: N/A"`. Colours Yes `#76B82A`, No `#E21836`.
- CAP437: title = `cap437["text"]` (test: `"CAP 437 (Max over last 1.1 mins)"`) or `"CAP 437: N/A"`; cells in order `roll_min`(`.1f`+"°"), `roll_max`(`.1f°`), `pitch_max`(`.1f°`), `pitch_min`(`.1f°`), `max_heave`(`.2f` + `" m"`); None → `"N/A"`; centered. (LabVIEW image: columns ROLL PORT, ROLL STBD, PITCH UP, PITCH DOWN, HEAVE.)
- Age: `f"{int(age)} s"` or `"N/A"`; Last update: `view["last_update_time"]` (`"%H:%M:%S UTC"`) or `"N/A"`.
- Trends: `set_history(view["history"])` for both.
- Stats tables `_fill(table, summary)`: rows heave (2 decimals), pitch (1), roll (1); columns avg/min/max from `summary[f"{field}_{stat}"]`; `_num` → `"N/A"` if None. `window_table` ← `statistics["window"]` (current accumulating window), `minute_table` ← `statistics["last_minute"]` (None before first minute closes → all N/A; test asserts `minute_table.item(0,0).text()=="N/A"`).

### `motion_view(state, freshness_seconds=60.0, now=None)` (MV) [V]
Returns None if state None. `age = max(0, now - last_update_utc)` (None if no update). `stale = age is None or age > freshness_seconds`. Keys: `status, error, source_format, age_seconds, stale, freshness_threshold_seconds, last_update_time, latest{heave,pitch,roll,sensor_settled,received_at}, logging_enabled(None), cap437{text,entries,minutes,roll_min,roll_max,pitch_max,pitch_min,max_heave}, counts{valid,rejected,unsettled}, statistics{window,last_minute}, history[{time(sec resolution ISO),heave,pitch,roll}]`. Summary dict: `record_time,count,heave_count, {heave,pitch,roll}_{avg,min,max}`. Shared single path with web `/api/state`.

### `MotionTrendWidget(unit, series, axis_label)` [V]
min height 150; margins L52 T28 R12 B26. Legend top-right (font 8): per series a 16px line (pen width 2.5 series colour) + navy label. Unit label top-left `f"({unit})"` navy (e.g. `(°)`, `(m)`). Plot rounded rect (r4) fill `#F7F8FA`, border `#DBDCDD`. No points → grey centered `"N/A"`. Shared Y scale across series: min/max ± 10% pad (±0.5 if flat). X: `t0 = min t`, `t1 = max(max t, t0+60)` (so the trace grows left→right over a 60 s window). 5 horizontal gridlines `#E3E5E8`, Y labels navy `f"{level:.2f}"` right-aligned. X axis caption (grey) = axis_label `"Previous Sixty Seconds"` centred at bottom. Series pens width 1.8; consecutive points joined only if `Δt ≤ 1 s`, else isolated point (gaps stay gaps). Points built from history entries where value not None, x = `datetime.fromisoformat(point["time"]).timestamp()`. Public API: `series_points(key)`, `points`.

### Clinometer / Heave tank (PW) [V]
- `ClinometerWidget(title, limit=20.0, color="#E21836")` min 200×200: lower-half dial semantics – **0 points straight down, minus left, plus right**, ±20° limit mapped to ±90°: `angle = clamp(v/limit,-1,1)*π/2`, direction `(sin, cos)`. Face radial: circle radius `min(w,h)/2 - 8`, linear gradient `#FFFFFF`→`#E6E8EB`, pen `#C9CCD0` 3. Title (font 9 DemiBold navy) at `center.y - 0.62*radius`. 21 ticks (index -10..10, step = limit/10 = 2°); major every 5 index (-20,-10,0,10,20): len 16 (pen `#6B6D6F` w2) else 9 (`#8C8F93` w1); labels `{value:g}` navy font 8 at `radius-30`. Needle polygon half-width 4 to tip `radius-22`, colour = series colour (pitch `#E21836`, roll `#3B3D40`) or amber `#FAAB18` when stale. Hub circle r7 `#6B6D6F` with white 2px border. Exposes `.value` property (tests).
- `HeaveTankWidget(title="Heave", limit=2.0)` min 170×200: tank rect `(36, 8, w-48, h-16)` rounded 8, border `#C9CCD0` 2, fill `#EEF1F8`. Scale ±2 m: `y = bottom - (clamp(v)+limit)/(2*limit)*height`. Water fill from bottom to value level: gradient top `#2F6BFF` (amber `#FAAB18` stale) → bottom `#0B2D71`, rounded 6. Dashed zero line `#0B2D71` 1.5. Ticks each integer -2..2, labels font 8 muted left of the tank. Title `"Heave"` (DemiBold 9 navy) at top inside tank. `.value` property. **Heave readout label** "m" = `f"{v:.2f} m"`.
- Reference (LabVIEW image): Pitch/Roll trends "Previous Sixty Seconds", Heave tank -2…2 m, "Sensor Settled" and "Logging Enabled" green LEDs, CAP 437 table, AVG/MIN/MAX table for HEAVE/PITCH/ROLL.

### Motion states summary
| State | Text/colour |
|---|---|
| No MotionSnapshot/none yet | status `"Motion source: not_started"`; all readouts `N/A`; LEDs grey `#BFC2C6`; trend plots show `N/A`; tables N/A |
| Stale (age > freshness) with data | status ends `" (STALE)"`; needles/tank amber `#FAAB18`; values still shown |
| Unsettled | LED red `#E21836` `"Sensor Settled: No"` |
| Error | red-brown `#B3261E` bold line under header |
Freshness threshold from sensor config `freshness_threshold_seconds` (default 60.0).
Test `test_page_renders_offscreen`: page grab at 1400x850 must be non-null.

---------------------------------------------------------------------------
## 11. Empty / no-data / stale / error text catalogue (exact) [V]
| Where | String |
|---|---|
| Status bar | `COM`, `Weather`, `Age: -- / {n} s`, `Updated: -- / HH:MM:SS`, `RTDataLogger: N/A`, `Buffer: N/A` |
| Meteorology | `Rolling Summary: waiting for data`; `Sensor time: --`; dial readouts `--`; `Port Timeout` LED red when not fresh; `Logging: N/A` |
| Wave | `Waiting for wave record`; `N/A`; `source value`; `source unit unavailable`; `unit not established`; `NO WAVE DIRECTION FROM SOURCE`; `No Wave height or direction available`; `CURRENT VECTOR N/A\nSpeed/direction fields absent`; `Current vector unavailable` (initial) / `Current vector unavailable for this source record`; `Waiting for samples` |
| Tide | `Waiting for tide record`; blank cells for missing fields; gauge `--` |
| Current | `Waiting for Current source`; `Current source: {status}` (e.g. `not_started`); `Last frame problem: {msg}`; `Current Profile: no record`; `Waiting for samples`; `-- below CD` |
| Motion | `Motion source: not_started`; `N/A`; `CAP 437: N/A`; `Sensor Settled: N/A`; `Logging Enabled: N/A`; `(STALE)` |
| Placeholder | `{NAME} DATA`; `Acquisition not implemented for this sensor module.`; `--` cells |
Stale convention across gauges: **value retained, colour → `#FAAB18` amber** (Meteorology uses `freshness_threshold_seconds`; Tide uses `status=="connected"`; Motion uses `view["stale"]`; Wave/Current have no stale colouring, only the status text).

## 12. Refresh mechanism summary [V]
- **One** `QTimer`, 1000 ms, on `OperatorMainWindow`; all pages are repainted from a fresh snapshot every second (Meteorology page skips if `(version, fresh)` unchanged; Pages call `self.update()` inside `set_*`).
- Wave/Tide/Current/Motion pages do **not** dedupe; they re-set widget data each tick (cheap).
- No signals/threads in the GUI layer; no `QThread`; no `QTimer` in individual pages. Reader threads are daemon threads inside `AcquisitionRuntime`.
- Web dashboard (browser) polls `/api/state` every 1000 ms (JS `setInterval(refresh, 1000)` – referenced by Motion test harness) [V from test harness string].

## 13. Resize/responsive summary [V]
| Tab | Behaviour |
|---|---|
| Meteorology | 3 equal columns; no scroll; summary table fixed 88 px high |
| Wave | scroll area; grid columns by width (metrics 2/1 @520; details 4/3/2/1 @1100/780/480; plots 2/1 @860) |
| Tide | scroll area; ≥1250 two columns (2:5) else stacked gauges-above-table |
| Current | scroll area; 4/2/1 columns at ≥1200/≥700 |
| Motion | no scroll; fixed 5:4 left/right split with stretch factors; min sizes from widgets |
Default window 1500×950.

## 14. Direction conventions [V]
- All compass/rose drawings: `angle = radians(deg - 90)` with screen y down ⇒ **0° = north (up), clockwise positive**.
- Wind direction = **from** (needle points toward the from-bearing as drawn; caption "Wind Direction (from)").
- Wave direction (PeakDirection) = **from**; panel title "(FROM)", key "From {dir}°".
- Current direction = **towards** (`derive_current_vector` bearing; panels titled "(TOWARDS)", "Current Dir (to)", "Current Direction To (°)", key "Towards {dir}°").
- Current speed units kts (1.9438444 × m/s); Wave heights m (730D) / converted from dBar for DWR (`10000/(1025*9.8)`).
- Clinometer: 0 down, -left/+right (sign as supplied by sensor; no sign inversion in view).
- Depth values: metres below Chart Datum, positive down.

## 15. Tests touching desktop (headless, `QT_QPA_PLATFORM=offscreen`) [V]
- `test_current_dashboard.py`: helpers (see §9), `CurrentPage` not_started shows `"Current source: not_started"` & 0 rows; record fills 4 rows, first cell `"3m"`, status contains `CONTINENTAL` and `12.34`, footer startswith `"Current Profile at 08:00:01"`, error label hidden; error shown w/ data kept (`"Checksum Error"`).
- `test_wave_tide_dashboard.py`: `WavePage._cards[...]`, `_detail_cards[label].value.text()`, `TidePage._table` formatting (see §7/§8).
- `test_motion_dashboard.py`: `MotionPage.values[...]`, `leds[...]._label`, `window_table/minute_table/cap437_table.item(r,c).text()`, `trends[0].points/series_points`, `clinometers[...].value`, `heave_tank.value`, `"STALE"` in status, 1400x850 grab; tab only when Motion enabled. Tests use `SensorConfig(section="Motion_Source", source_type="file", data_format="TSS1")`.
- No test covers Meteorology page, StatusBar, DirectionalRose, WaterLevel gauge painting.

## 16. Open gaps / INFERRED items
- [I] WaterLevel `surface = sensor_depth - level` formula is flagged as inferred in source.
- [I] `display_unit` for non-730D (MidasDWR) units and `WaveTideRecord` internals were only partially read (wave_tide.py lines beyond `display_unit` 730D branch).
- [I] Config fields (`settings.sensor.freshness_threshold_seconds`, `wind_sensor_names.*`, `wind_sensor.wind_direction_reference`, `tide_wave.head_depth`) come from `config.py` (not read); semantic assumptions only.
- [I] LabVIEW reference "Dashboards_Weather.png": 2 anemometers + barometer 900-1040 mb + thermometer 0-50 °C + humidity 0-100 % + 10-column summary; desktop replicates this layout in three columns.
- [I] Colours for dead `waveRose`, `waveTrendPlaceholder` selectors unused.
- Legacy unused PW classes (`CompassGaugeWidget` etc.) can be skipped in a rebuild.


### 6.B Web dashboard (detailed)


# MetRTNextGen – WEB dashboard implementation spec

Source of truth: `src/web_dashboard.py` (749 lines). Tags: **[V]** = VERIFIED in source, **[I]** = INFERRED.
All paths relative to `C:\#GitHub\MetRTNextGen`.

---------------------------------------------------------------------
## 0. KEY CORRECTION: it is NOT Dash / Plotly / Flask / Streamlit
---------------------------------------------------------------------
* **[V]** The web dashboard (`src\web_dashboard.py`) is a **stdlib-only server**: `http.server.ThreadingHTTPServer` + `BaseHTTPRequestHandler`, serving ONE static HTML page (constant `WEB_DASHBOARD_HTML`, a Python triple-quoted string with inline `<style>` and inline `<script>`), plus ONE JSON endpoint `/api/state`.
* **[V]** No Dash, no Plotly, no Flask, no templates, no external JS/CSS/CDN, no web-font. All "gauges/charts" are **hand-built inline SVG strings generated in vanilla JS** (`compass()`, `speedDial()`, `baroDial()`, `vscale()`, `drawTrend()`, `renderRose()`, `waterLevelGauge()`, `conductivityDial()`, `curTrend()`, `curRose()`, `curProfile()`, `motionTrend()`, `motionDial()`, `motionTank()`).
* **[V]** Plotly/Streamlit exists only in the *legacy POC* `src\dashboard.py` (Streamlit + plotly.graph_objects, dark marine theme). It is NOT the web dashboard served on the port and is not imported by `web_dashboard.py`/`pyside_dashboard.py`. See §12.
* **[V]** `src\met_widgets.py` and `src\current_widgets.py` are **PySide6 QWidget painters** (desktop only; `from PySide6...` imports). The web page re-implements their drawing in SVG; colour constants are shared (see §2). Web does NOT import them.
* **[V]** Python deps for web: only stdlib + project modules `motion_view`, `shared_model`, `wave_tide`.

---------------------------------------------------------------------
## 1. Entry points, runtime and threading
---------------------------------------------------------------------

### 1.1 Launch chain [V]
1. `src\run_dash_with_env.bat` (3 lines):
   ```
   rem Run the dashboard with the conda env
   "C:\ProgramData\Miniconda3\envs\MetRTGen2\python.exe" "C:\#GitHub\MetRTNextGen\src\run_dashboard.py"
   pause
   ```
2. `src\run_dashboard.py`: `PROJECT_ROOT = Path(__file__).resolve().parents[1]`; `DEFAULT_CONFIG_PATH = PROJECT_ROOT/"config"/"metrtgen2.ini"`; `resolve_config_path()` = `Path(os.environ.get("METRTGEN2_CONFIG", DEFAULT_CONFIG_PATH)).expanduser().resolve()`; `main()` lazily imports `pyside_dashboard.main` and calls `launch_operator_dashboard(resolve_config_path())`. **It launches the PySide6 desktop app, which in turn starts the web server.** There is no separate web-only launcher (no `app.run`, no `__main__` in `web_dashboard.py`).
3. `pyside_dashboard.main(config_path)` (`src\pyside_dashboard.py` ~L1357-1372) [V]:
   ```python
   settings = load_settings(config_path)            # ConfigurationError -> SystemExit("Startup configuration error: ...")
   runtime = AcquisitionRuntime(settings); runtime.start()
   web_bind_address = os.environ.get("METRTGEN2_WEB_BIND_ADDRESS", "0.0.0.0")
   web_port = int(os.environ.get("METRTGEN2_WEB_PORT", settings.dashboard.port))
   motion_sensor = next((s for s in settings.sensors if s.section.casefold()=="motion_source"), None)
   motion_freshness = motion_sensor.freshness_threshold_seconds if motion_sensor else 60.0
   web_dashboard = LocalWebDashboard(runtime.model, web_bind_address, web_port,
                                     settings.tide_wave.head_depth, motion_freshness)
   web_dashboard.start()
   app = QApplication(sys.argv); window = OperatorMainWindow(settings, runtime, web_dashboard); window.show()
   ```
   `OperatorMainWindow.closeEvent` calls `web_dashboard.stop()` then `runtime.stop()`.
4. Defaults from `config\metrtgen2.ini`: `[System] DashboardPort = 8501` (line 45) -> web port 8501 (validated 1..65535 in config.py: "dashboard.port must be between 1 and 65535."). `TideWave_Configuration HeadDepth=4.27` (line 306) and another `HeadDepth=6.8` (line 293, other section) – `settings.tide_wave.head_depth` is what is passed as `tide_sensor_depth` **[V call-site; which ini line feeds it = I]**.
5. Env vars: `METRTGEN2_CONFIG`, `METRTGEN2_WEB_BIND_ADDRESS` (default `0.0.0.0` → LAN reachable, read-only), `METRTGEN2_WEB_PORT`.

### 1.2 Server class [V] `LocalWebDashboard`
```python
class LocalWebDashboard:
    def __init__(self, model: SharedInputModel, bind_address: str, port: int,
                 tide_sensor_depth: Optional[float]=None,
                 motion_freshness_seconds: float=DEFAULT_FRESHNESS_SECONDS):   # 60.0
        self._server = ThreadingHTTPServer((bind_address, port), _handler_type(model, tide_sensor_depth, motion_freshness_seconds))
        self._thread = Thread(target=self._server.serve_forever, name="metrtgen2-web-dashboard", daemon=True)
    address -> "http://{host}:{port}"   # host "0.0.0.0" or "::" is displayed as "localhost"
    start()  -> thread.start()
    stop()   -> server.shutdown(); server.server_close(); thread.join(timeout=2)
```
* Port 0 is allowed (tests bind `127.0.0.1:0` and read `.address`).
* Server thread = daemon thread named `metrtgen2-web-dashboard`; each request is handled in its own thread (ThreadingHTTPServer). The handler only calls `model.snapshot()` (lock-protected read) – it performs no acquisition, no writes.

### 1.3 Acquisition runtime used (shared with desktop) [V] `src\acquisition_runtime.py::AcquisitionRuntime`
* `AcquisitionRuntime(settings)` owns `self.model = SharedInputModel()` and ALL sensor readers. `start()` order: `self._reader.start()` (weather/Met reader from `create_input_reader(settings, model, message_logger, self._publish_weather)`, File or Port mode), then each `WaveTideSourceReader` (sections `tidewave_source`, `dwr`, `tide`), each current reader (`create_current_reader`, section `current_source`), each `MotionSourceReader` (section `motion_source`), then optional `RtDataLoggerService.start` (via `_rtdatalogger_call`, errors swallowed/logged).
* Readers are threaded inside their implementations (not visible in web file). **The web server never touches readers**; it reads `runtime.model.snapshot()` only.
* Weather path: raw line -> `RMYoungParser.parse(raw, version)` -> `RMYoungCalibrationEngine.calibrate(...)` -> `model.publish_weather(calibrated)` (sets `_weather` and `_last_weather_update_utc = datetime.now(timezone.utc)`). Raw message logging via `RawLogFile`.
* Wave/Tide: `model.publish_wave_tide(record)` (history cap 360 per kind via `[-360:]`); `model.set_wave_tide_status`. Current: `model.publish_current(record, display, received_at)`, history cap `CURRENT_HISTORY_SIZE = HISTORY_SIZE = 30`. Motion: `model.publish_motion`, history cap `DASHBOARD_HISTORY_SIZE = 60`; `take_motion_minute` closes the 1-min summary.

---------------------------------------------------------------------
## 2. Visual constants (exact)
---------------------------------------------------------------------

### 2.1 Palette (CSS `:root`) [V]
```
color-scheme: light
--bg:#EDEDEE  --panel:#FFFFFF  --line:#DBDCDD  --text:#0B2D71  --muted:#6B6D6F
--accent:#0B2D71  --chevron-red:#E21836  --stale:#FAAB18  --ok:#769231  --bad:#E21836
--speed:#0066B2  --gust:#E21836
```
Other literal colours: header bg `#0B2D71`, header text `#FFFFFF`, eyebrow `#009DD9`, border-bottom of header `4px solid #E21836`; table `th` bg `#0B2D71` text `#FFFFFF`; LED idle `#DBDCDD` (met page) / `#BFC2C6` (motion `.led`), LED on `#76B82A` + `box-shadow:0 0 6px #76B82A`, LED off `var(--bad)`; gauge ring stroke `#8C8F93`; needle hub `#6B6D6F`; motion th bg `#F3F4F6`; body background `linear-gradient(145deg,#EDEDEE,#EDEDEE 60%,#EDEDEE)` (effectively flat `#EDEDEE`).
Panel cards: `.panels .panel` `rgba(255,255,255,.95)`, border `1px solid var(--line)`, radius 10px; `.card` `rgba(255,255,255,.92)`, radius 6px; `.panel` radius 6px; `.wt-panel` `rgba(255,255,255,.95)` radius 10px.

Same palette as desktop `OperatorMainWindow.setStyleSheet` (pyside_dashboard.py) and `met_widgets.py` constants: `BACKGROUND/FACE #FFFFFF, BORDER #8C8F93, TEXT #0B2D71, MUTED #6B6D6F, SPEED_BLUE #0066B2, GUST_RED #E21836, STALE #FAAB18` [V]. Brand: navy `#0B2D71`, red `#E21836`, cyan `#009DD9`, green `#769231`, amber `#FAAB18`, orange `#E5601F`.

Domain colours:
| Use | Hex |
|---|---|
| Fresh wind-direction needle | `#769231`; stale `#FAAB18` |
| Wind speed needle | `#0066B2`; gust needle `#E21836`; stale both `#FAAB18` |
| Baro needle | `#E5601F` (stale `#FAAB18`) |
| Thermometer gradient (met) | top `#E5601F` -> bottom/bulb `#E21836` |
| Humidity scale gradient | top `#009DD9` -> bottom `#0066B2` |
| Wave rose series Hs / Hmax | `#009DD9` / `#FAAB18` (fallback bars `.rose-bar.hs`/`.hmax` same) |
| Wave trend colours | Hs `#009DD9`, Hmax `#FAAB18`, Tp `#769231` |
| Current speed rose arrow | `#E21836` |
| Water column gradient | `#009DD9`->`#0B2D71`; surface line `#0066B2`; Chart Datum `#FAAB18` dashed; sensor body `#003653`; sensor dot fresh `#769231`/stale `#FAAB18` |
| Conductivity arc gradient | `#00B2BD`->`#00708C`, track `#DBDCDD`, needle `#E21836` (stale `#FAAB18`), hub `#0B2D71` |
| Current levels | `CUR_COLORS = {surface:'#E020E0', middle:'#F28C00', deepest:'#8A8AC8'}` |
| Current chart | plot bg `#D0D0D0`, grid `#2E8B2E`, speed axis/line `#1F4FD8`, direction axis/markers `#E21836`, rose disc `#2F8CFF` stroke `#1F4FD8`, inner ring/spokes `#1038A0` |
| Motion | Pitch `#E21836`, Roll `#3B3D40`, Heave `#1F4FD8`; stale needle `#FAAB18`; tank gradient `#2F6BFF`->`#0B2D71` (stale top `#FAAB18`); plot bg `#F7F8FA` stroke `#DBDCDD`, grid `#E3E5E8` |

### 2.2 Typography / sizes [V]
* Font: `body { font:15px/1.4 "Segoe UI",sans-serif; }`. No web font loaded. SVG text uses inherited font; sizes are SVG user units (10-15).
* `h1` `clamp(25px,4vw,38px)`, letter-spacing `.02em`; `.eyebrow` 12px/700, letter-spacing `.14em`; `.panels .panel h2` 16px, `.08em`; `.readout` 26px/700; `.pair` 20px/700; `.caption` 12px muted; `.label` 12px/700 uppercase `.1em`; `.value` `clamp(24px,3.3vw,38px)` / primary `clamp(34px,4vw,50px)` / secondary 17px; `.unit` 14px (secondary 11px) margin-left 5px; `.mo-read` 30px tabular-nums; `.mo-name` 16px/600; `.mo-cap td` 18px/600.
* Layout: `header` padding `22px clamp(18px,5vw,64px) 14px`; `main` max-width 1500px, margin auto, padding `clamp(14px,3vw,32px) clamp(14px,4vw,48px)`; `nav` flex gap 8px, padding `0 clamp(18px,5vw,64px)`, border-bottom `1px solid var(--line)`; nav buttons padding `12px 16px`, muted, bottom border 2px transparent; `.active` -> colour `--accent`, bold, border-bottom-color `--chevron-red`.

### 2.3 Responsive breakpoints [V]
| Query | Effect |
|---|---|
| `@media (max-width:980px)` | `.tide-layout` and `.mo-layout` -> 1 column |
| `@media (max-width:1180px)` | `.cur-layout` -> 2 equal columns |
| `@media (max-width:700px)` | `.cur-layout` -> 1 column |
| `@media (max-width:820px)` | `.wave-layout` -> 1 column |
| `@media (max-width:560px)` | header padding-top 18px; main padding `16px 12px`; nav padding `0 12px`; nav button `10px 11px`; `.card` padding 12px/min-height 96px; `.kpis.primary` 1 column |
Viewport meta: `width=device-width,initial-scale=1`. Met panels use `repeat(auto-fit,minmax(300px,1fr))` gap 14px; SVG max-widths 240px (gauges), 110px (thermo/humid inside `.scales`), 150px base `.scales svg`; summary table `min-width:760px` inside `.table-wrap{overflow-x:auto}`.

---------------------------------------------------------------------
## 3. HTTP surface
---------------------------------------------------------------------
| Method/Path | Response |
|---|---|
| `GET /` | 200 `text/html; charset=utf-8`, body = `WEB_DASHBOARD_HTML` (UTF-8) |
| `GET /api/state` | 200 `application/json; charset=utf-8`, `json.dumps(snapshot_payload(...), separators=(",",":"))` (compact, no spaces) |
| any other (incl. query strings on `/`, `/favicon.ico`, POST etc.) | `GET` -> 404 `text/plain; charset=utf-8` body `Not found`; other verbs -> BaseHTTPRequestHandler default 501 (no do_POST) |
All responses add `Content-Length` and `Cache-Control: no-store`. `log_message` is overridden to silence logs. Matching is exact `self.path == "/"` / `"/api/state"` (so `/?x=1` -> 404) [V]. No auth, no CORS headers, no HTTPS, no websockets/SSE. There are no Dash callbacks and no component ids registered server-side – "ids" are DOM ids (§5).

### 3.1 Client refresh [V]
```js
refresh(); setInterval(refresh, 1000);   // 1000 ms poll via fetch('/api/state',{cache:'no-store'})
```
Same cadence as desktop `QTimer.setInterval(1000)` and legacy streamlit refresh. Failure handling in `refresh()`: `!response.ok` -> `throw new Error('HTTP '+status)`; catch -> `text('notice','<span class="error">Dashboard connection unavailable.</span>')` – only the Meteorology notice changes; other pages keep their last render [V].

---------------------------------------------------------------------
## 4. JSON payload – `snapshot_payload(model, tide_sensor_depth=None, motion_freshness_seconds=DEFAULT_FRESHNESS_SECONDS)` [V]
Reads `snapshot = model.snapshot()` (`InputSnapshot`). `InputSnapshot` fields: `connection_status, last_update_utc, latest_raw_message, last_error, weather, last_weather_update_utc, wave_tide, current, motion`.
**Raw messages are never exposed** (`latest_raw_message`, `WeatherSnapshot.raw_message`, `last_error` are not in payload; tests assert no `"raw"` substring).

```jsonc
{
  "connection_status": "not_started|connected|error|...",   // snapshot.connection_status (string passthrough)
  "data_age_seconds": 3.2 | null,        // _age_seconds(snapshot.last_weather_update_utc)  (NOT raw-message time, NOT sensor clock)
  "last_update_time": "HH:MM:SS UTC" | null,   // last_weather_update_utc, UTC, strftime("%H:%M:%S UTC")
  "weather": null | {
     "wind_speed_1","wind_direction_1","wind_gust_1","wind_speed_2","wind_direction_2","wind_gust_2",
     "temperature","humidity","pressure","rainfall"    // float|null, passthrough from calibrated WeatherSnapshot
     "observed_time": "%H:%M:%S %d-%b-%Y"              // weather.observed_at.strftime
  },
  "wave_tide": null | {
     "status","error","age_seconds"(_age_seconds(last_update_utc)),
     "last_update_time":"HH:MM:SS UTC"|null,
     "latest_wave": REC|null, "latest_tide": REC|null,
     "wave_history":[REC...], "tide_history":[REC...]  // <=360 each
  },
  "current": CURRENT|null,
  "motion": MOTION|null,                 // motion_view(snapshot.motion, motion_freshness_seconds)
  "tide_sensor_depth": float|null,       // pass-through of ctor arg (settings.tide_wave.head_depth)
  "parameter_definitions": {
     "wave":    [{"label":"...","aliases":["..."]}...],   // wave_tide.WAVE_PARAMETER_DEFINITIONS
     "current": [...],                                    // CURRENT_PARAMETER_DEFINITIONS
     "tide":    [...]                                     // TIDE_PARAMETER_DEFINITIONS
  }
}
```
`_age_seconds(ts)`: None->None; naive timestamps are assumed UTC; `max(0.0, now_utc - ts)` in seconds [V].

### 4.1 REC (`_wave_tide_record_payload`) [V]
```jsonc
{ "kind":"wave|tide", "source_format":"730D|MidasDWR",
  "received_at": "<UTC isoformat>",
  "fields":[{"name":"Hs","value":1.422,"unit":"m"|null,"display_unit":"m"|null}, ...],  // display_unit = wave_tide.display_unit(record, field.name)
  "current_vector": null | {"speed": <knots>, "direction": <deg 0-360>} }               // derive_current_vector(record)
```
`derive_current_vector`: needs `Dir` (or `D`), `U`, `V`; `speed = 1.9438444*hypot(U,V)`; `bearing = heading + degrees(atan2(-U, V))`, `+90` for `MidasDWR`; `direction = bearing % 360` [V].
`fields` contains processed fields first (WaterLevel, SigWaveHeight, MaxWaveHeight, ...; tide: Depth, DepthSD, Temperature, ...) then the raw tag fields (`th, Hs, T1, ...`/`p, T, C, ...`) [V in wave_tide._process_wave/_process_tide]. The client resolves a parameter by **first alias that exists** (case-insensitive), so processed names win over raw tags.

### 4.2 Parameter definitions (exact order = table/card order) [V `src\wave_tide.py`]
WAVE: (label -> aliases)
1. `Mean Water Level (h)` -> `WaterLevel, h`
2. `Significant Wave Height (Hs)` -> `SigWaveHeight, Hs`
3. `Maximum Wave Height (Hmax)` -> `MaxWaveHeight, Hmax`
4. `Maximum Elevation Above Mean (ETAMax)` -> `ETAMax, ETAMAX`
5. `Minimum Elevation Below Mean (ETAMin)` -> `ETAMin, ETAMIN`
6. `Mean Period (T1)` -> `MeanWavePeriod, T1`
7. `Mean Zero Up-Crossing Period (Tz)` -> `ZeroUpPeriod, Tz`
8. `Spectral Peak Period (Tp)` -> `SpecPeakPeriod, Tp`
9. `Peak Direction` -> `PeakDirection`
10. `Peak Frequency` -> `PeakFrequency`
11. `Mean Direction` -> `MeanDirection`

CURRENT (raw tide/wave current inputs): `Sensor Heading (Dir)`->`SensorHeading,Dir,D`; `Mean X Velocity (U)`->`VelocityEast,U`; `Mean Y Velocity (V)`->`VelocityNorth,V`; `Current Direction`->`CurrentDirection`; `Current Speed`->`CurrentSpeed`.

TIDE: `Mean Water Level (p)`->`Depth,p`; `Depth Standard Deviation (pd)`->`DepthSD,pd`; `Mean Temperature (T)`->`Temperature,T`; `Temperature Standard Deviation (Td)`->`TemperatureSD,Td`; `Mean Conductivity (C)`->`Conductivity,C`; `Conductivity Standard Deviation (Cd)`->`ConductivitySD,Cd`; `Mean Turbidity (O)`->`Turbidity,O`; `Turbidity Standard Deviation (Od)`->`TurbiditySD,Od`.

### 4.3 `display_unit(record, name)` [V]
`730D`: m for waterlevel/tidalslope/sigwaveheight/maxwaveheight/etamax/etamin/depth/depthsd; `dBar` for th,h,hts,hs,hmax,p,pd; `sec` for t1,tz,tp,t1/3,meanwaveperiod,zeroupperiod,specpeakperiod,sigperiod; `degree` for dir,d,sensorheading,peakdirection,meandirection,currentdirection; `m/s` for u,v,x,y,velocityeast,velocitynorth; `°C` for t,td,temperature,temperaturesd; `mS/cm` for c,cd,conductivity,conductivitysd. `MidasDWR`: source unit mapped `secs/seconds->sec`, `degrees/deg->degree`, `dbar->dbar`, `"dbar abs"->"dbar absolute"`, `"dbar^2.secs"->"dbar² sec"`, else raw unit; None if no unit. Client shows `'unit not established'` when `display_unit` is null/empty [V].

### 4.4 CURRENT block (`_current_payload(snapshot.current)`) [V]
```jsonc
{ "status":"not_started|connected|error", "error":str|null,
  "age_seconds": float|null, "last_update_time":"HH:MM:SS UTC"|null,
  "history": [[epoch_seconds, spdDeepest, dirDeepest, spdMiddle, dirMiddle, spdSurface, dirSurface], ...],  // <=30 rows
  "latest": null | {
     "data_format": record.data_format.value,          // e.g. AWAC / CONTINENTAL (WORKHORSE not supported)
     "received_at": UTC iso,
     "record_time": "%H:%M:%S %d-%b-%Y" | null,
     "temperature": float|null,                         // record.temperature (water temp)
     "bins": [{"depth":m,"speed_kts":..,"dir_deg":..}...],   // record.bins (CurrentBin)
     "rose": {"deepest": null|{"depth","speed","direction"}, "middle":..., "surface":...},
     "grid": [["119m","0.1kts","049°"], ...]             // display.grid: f"{int(round(depth))}m", f"{speed:.1f}kts", f"{int(round(dir)):03d}°"
  } }
```
`history` row format = `(received_at.timestamp(), *history_values(display))` and `history_values` order is **deepest speed, deepest dir, middle speed, middle dir, surface speed, surface dir** (a row is added only if all three rose depths exist) [V current_adcp.history_values + shared_model.publish_current]. Rose rows: Deepest = row `max_grid_bin-1`, Middle = row `mid_grid_bin-1`, Surface = row 0 [V]; `rose_depth` gives each caption depth. `grid` = `data_grid_rows` rows stepping `data_grid_interval`.
Client history column indices: `CUR_COLS = {deepest:[1,2], middle:[3,4], surface:[5,6]}` [V].

### 4.5 MOTION block (`motion_view` in `src\motion_view.py`) [V]
```jsonc
{ "status","error","source_format":latest.source_format|null (default "TSS1"),
  "age_seconds": float|null, "stale": bool (age is None or age > freshness_seconds),
  "freshness_threshold_seconds": <ctor arg, default 60.0>,
  "last_update_time":"HH:MM:SS UTC"|null,
  "latest": null | {"heave","pitch","roll","sensor_settled":bool,"received_at":iso},
  "logging_enabled": null,                  // hard-coded None: "Not wired until delivery exists" -> UI shows N/A
  "cap437": null | {"text":"CAP 437 (Max over last 1.1 mins)","entries","minutes","roll_min","roll_max","pitch_max","pitch_min","max_heave"},
  "counts": {"valid","rejected","unsettled"},
  "statistics": {"window": SUM|null, "last_minute": SUM|null},   // SUM keys: record_time,count,heave_count, {heave|pitch|roll}_{avg|min|max}
  "history": [{"time": iso (microseconds stripped), "heave","pitch","roll"}...]   // <=60, 1 per second
}
```
Returns `null` for the whole `motion` when `snapshot.motion is None` (never happens with SharedInputModel which initializes `MotionSnapshot()` with status `"not_started"`). Likewise `current`/`wave_tide` always non-null from the real model (initialized `CurrentSnapshot()` / `WaveTideSnapshot()` with `status="not_started"`), so the "N/A" strings for source only show when the page has not yet received a state.

---------------------------------------------------------------------
## 5. Page / tab hierarchy and DOM ids (single HTML file) [V]
---------------------------------------------------------------------
```
<body>
 <header><div.eyebrow>"METRTGEN2 / LOCAL READ-ONLY VIEW"</div><h1>"Meteorology"</h1></header>   (<title>MetRTGen2 | Meteorology</title>; h1 does NOT change with tab)
 <nav> buttons[data-page]: meteorology(active) | wave | tide | current | motion   (labels "Meteorology","Wave","Tide","Current","Motion")
 <main id="meteorology" class="page">
 <main id="wave" class="page" hidden>
 <main id="tide" class="page" hidden>
 <main id="current" class="page" hidden>
 <main id="motion" class="page" hidden>
 <script> ... </script>
```
Tab switching `setPage(name)`: toggles `hidden` on `.page` and `.active` on nav buttons. **All pages are rendered on every refresh regardless of visibility** (`renderWave/renderCurrent/renderMotion/render/summarize` all run each tick). The active tab is not persisted (reload -> Meteorology). Helper `text(id, html)` sets `innerHTML` (ignored if element missing). Tab order differs from desktop? Desktop tabs: see §12.

### 5.1 Meteorology page (`#meteorology`)
* Status row `.status`: `#connection` (`<span class="dot [bad]">●</span> {connection_status}` – red dot class `bad` when `connection_status !== 'connected'`), `Age: <strong id="age">`, `Updated: <strong id="updated">`.
* `section.panels` with three `article.panel`:
  1. `ANEMOMETER 1` / sub `Starboard`; ids `compass1`, `direction1`, caption `Wind Direction (from)`, `dial1`, `wind1`, `gust1`.
  2. `ANEMOMETER 2` / sub `Port`; ids `compass2`, `direction2`, `dial2`, `wind2`, `gust2`.
  3. `WEATHER STATION` / sub `Pressure / Temperature / Humidity`; ids `baro`, `pressure` (caption `Barometric Pressure`), `.scales` with `thermo`+`temperature` and `humid`+`humidity`.
* Summary: `.summary-head` `h3#summary-title` (initial `Rolling Summary: waiting for data`) + `.leds`: `<span class="led" id="led-timeout"></span>Port Timeout` and `<span class="led"></span>Logging: N/A`.
* Table (`min-width:760px`) header cells (two lines via `<br>`): `AVG TEMP / °C`, `AVG PRESSURE / hPa`, `AVG HUMIDITY / %`, `RAINFALL / (cum)`, `AVG WIND / SPEED 1`, `AVG WIND / DIR 1`, `WIND / GUST 1`, `AVG WIND / SPEED 2`, `AVG WIND / DIR 2`, `WIND / GUST 2`; body `tr#summary-row` initial `<td colspan="10">--</td>`.
* `#notice.message` initial `Waiting for SharedInputModel...`.

### 5.2 Wave page (`#wave`)
Status: `#wave-status` (`Wave source: N/A`), `#wave-age`, `#wave-updated`. Panels: `SEA STATE` (`#sea-state`, initial `No wave record available`) with `.kpis.primary` cards `Significant Wave Height (Hs)` (`#wave-hs`) and `Maximum Wave Height (Hmax)` (`#wave-hmax`); `.wave-layout` (2 cols): `WAVE HEIGHT AND DIRECTION (FROM)` (`#wave-rose`, `#wave-rose-note`) and `CURRENT SPEED AND DIRECTION (TOWARDS)` (`#current-rose`, `#current-rose-note`, `#current-parameters.current-rows`); `WAVE PARAMETERS` (`#wave-parameters.kpis.secondary`); `WAVE TRENDS` (`#wave-trends`). (Elements `wave-tp` and `wave-direction` are written by JS but do not exist in the DOM -> silently ignored by `text()`.)

### 5.3 Tide page (`#tide`)
Status `#tide-status` (`Tide source: N/A`), `#tide-age`, `#tide-updated`. `.tide-layout` (grid `minmax(280px,2fr) minmax(0,5fr)`): left `.wt-panel` `<h2 id="tide-title">TIDE DATA</h2>` + `table.tide-table` header `Parameter | Value | Unit`, tbody `#tide-rows`; right `.wt-panel.tide-gauges` with three blocks: `WATER LEVEL / CHART DATUM` (`#tide-level`), `TEMPERATURE` (`#tide-temp`, `#tide-temp-value`), `CONDUCTIVITY` (`#tide-cond`, `#tide-cond-value`). Gauges grid `repeat(auto-fit,minmax(170px,1fr))`, svg max-width 280px (temp 120px).

### 5.4 Current page (`#current`)
Status `#current-status` (`Current source: N/A`), `#current-age`, `#current-updated`, `Water Temperature: <strong id="current-temp">N/A`; `#current-error.message.error`; `.cur-layout` columns `minmax(0,2.2fr) minmax(0,1fr) minmax(0,1.1fr) minmax(0,1.2fr)` gap 12px: `SPEED AND DIRECTION HISTORY` (`#current-trends`), `CURRENT (TOWARDS)` (`#current-roses`), `CURRENT PROFILE` (table header `Water Depth | Current Speed | Current Dir (to)`, tbody `#current-rows`, `#current-footer.sub` initial `Current Profile: no record`), `DEPTH PROFILE` (`#current-profile`).

### 5.5 Motion page (`#motion`)
Status `#motion-status` (`Motion source: N/A`), `#motion-age`, `#motion-updated`; `#motion-error.message.error`. `.mo-layout` columns `minmax(0,5fr) minmax(0,4fr)` gap 12:
* Left `.mo-col`: `PITCH AND ROLL` (`#motion-trend-incl`); `HEAVE` with LED `#motion-settled-led` + `Sensor Settled: <strong id="motion-settled">N/A` + `#motion-trend-heave`; `.mo-stats` (2 cols) `CURRENT WINDOW` (`#motion-window-rows`) and `LAST MINUTE SUMMARY` (`#motion-last-rows`), each table header `(blank) | AVG | MIN | MAX`.
* Right `.mo-col`: `INCLINATION` with `.mo-dials` Pitch (`#motion-pitch`, `#motion-dial-pitch`) and Roll (`#motion-roll`, `#motion-dial-roll`); `HEAVE AT SENSOR` (`#motion-tank`, name `Heave (at sensor)`, `#motion-heave`, LED `#motion-logging-led` + `Logging Enabled: <strong id="motion-logging">N/A`); `h2#motion-cap437` (`CAP 437: N/A`) + `table.mo-cap` headers `ROLL PORT | ROLL STBD | PITCH UP | PITCH DOWN | HEAVE`, tbody `#motion-cap437-rows`.

---------------------------------------------------------------------
## 6. Meteorology (Weather/Met) behaviour [V `render`, `summarize`, `refresh`]
---------------------------------------------------------------------
### 6.1 Freshness
`fresh = state.data_age_seconds !== null && state.data_age_seconds <= 10` (constant **10 s**, hard-coded client-side; independent of config `FreshnessThresholdSeconds`). `data_age_seconds` is time since the last **valid published weather** (`last_weather_update_utc`). Not fresh (including no data at all) => `stale` class (`color:var(--stale)!important` = `#FAAB18`) on `#wind1/#gust1/#wind2/#gust2` (classes `speed|gust` + `stale`) and on `#pressure,#temperature,#humidity,#direction1,#direction2` (`readout stale`); needles turn `#FAAB18`; `#led-timeout` background = `#DBDCDD` when fresh else `#E21836`.

### 6.2 Fields -> payload (snapshot attributes of `WeatherSnapshot`)
| Display | Source key | Unit | Format |
|---|---|---|---|
| Direction 1/2 text | `wind_direction_1/2` | `°` | `fmt(dir,0)` + `°`; `--` if not finite |
| `wind1/2` | `wind_speed_1/2` | kts | `Speed ` + `toFixed(1)` + ` kts` (`Speed -- kts` when null) |
| `gust1/2` | `wind_gust_1/2` | kts | `Gust ` + `toFixed(1)` + ` kts` |
| `pressure` | `pressure` | hPa | `toFixed(1)` + ` hPa`, `--` when null |
| `temperature` | `temperature` | °C | `toFixed(1)` + ` °C` |
| `humidity` | `humidity` | % | `toFixed(1)` + ` %` |
`fmt(n,d=1)`: null/undefined -> `'--'` else `Number(n).toFixed(d)`. Note `Number.isFinite(null)` is false so null speed/dir => no needle; but `fmt(null)` for `Speed` prints `--`.

### 6.3 Gauges (SVG, exact geometry)
* **Compass `compass(dir,fresh)`**: viewBox `0 0 300 300`, centre (150,150), r=135; face = white circle stroke `#8C8F93` width 2 (via `face()` radialGradient id `f{r}` white→white). Ticks every 5°: len 12 (multiples of 45), 7 (multiples of 15), else 3; stroke `#0B2D71` w2 for 45° multiples else `#6B6D6F` w1. Labels `N NE E SE S SW W NW` at radius r-28, font 14 bold; `N` fill `#E21836`, others `#0B2D71`. Vessel outline path `M150 108 C173 128 173 192 166 192 L134 192 C127 192 127 128 150 108 Z` fill `rgba(0,102,178,.10)` stroke `#8C8F93`. Needle: `needle(c,c,dir,r-30,5,color,74)` (length 105, half-width 5, tail 74); hub circle r7 `#6B6D6F`. Angle math: `rad = (deg-90)*π/180` => 0° up, clockwise. Direction = wind **from**.
* **Speed dial `speedDial(speed,gust,fresh,max=30)`**: viewBox `0 0 300 235`; centre (150,150), r=120; sweep -120°..+120° (240°) mapped 0..30 kts (clamped); 60 coloured arc segments stroke-width 9 with colour ramp stops `[0,(118,146,49)] [0.3,(118,146,49)] [0.5,(250,171,24)] [0.67,(229,96,31)] [0.83,(226,24,54)] [1,(226,24,54)]` (linear RGB interpolation); ticks every 5 kts from r-10 to r-20, `#0B2D71` w2; numerals at r-34 font 12 `#6B6D6F`; caption `kts` at (150,188) font 12; gust needle first (len r-14=106, w3, `#E21836`) then speed needle (w4, `#0066B2`) on top; hub r6 `#6B6D6F`.
* **Baro dial `baroDial(p,fresh,min=900,max=1040)`**: viewBox `0 0 300 300`, r=130, sweep -135..+135 (270°); minor ticks every 2 hPa (r-4 → r-9, `#6B6D6F` w1), major every 10 (r-4 → r-15, `#0B2D71` w2), labels every 20 at r-32 font 12 `#0B2D71`; needle len r-20, w4, tail 14, `#E5601F`. Range 900-1040 hPa.
* **`vscale(value,min,max,step,top,bottom,bulb)`**: viewBox `0 0 150 270` (bulb) or `0 0 150 265`; tube x=75±10 width 20 rx10 white stroke `#8C8F93` w2; with bulb a circle r20 at bottom and liquid bulb r15; ticks every `step` with labels left (font 11 `#6B6D6F`); liquid rect width 10 rx5 filled with vertical linear gradient `top→bottom`. Thermometer: `vscale(temperature,0,50,10,'#E5601F','#E21836',true)`; Humidity: `vscale(humidity,0,100,20,'#009DD9','#0066B2',false)`. Values clamped to range (display only).
* Ranges summary: wind speed 0-30 kts (dial), pressure 900-1040 hPa, temp 0-50 °C, humidity 0-100 %.

### 6.4 Rolling summary (client-side computation, `summarize(weather)`)
* Client keeps `const history=[]`; appended only when `observed_time` differs from last entry; capped at **360 samples** (`shift()`). Not persisted: page reload resets; **not a 1-minute window** despite desktop naming.
* Columns computed: mean(temperature), mean(pressure), mean(humidity), `weather.rainfall` (latest, "cum"), mean(wind_speed_1), circular-mean(wind_direction_1), max(wind_gust_1), mean(wind_speed_2), circular-mean(wind_direction_2), max(wind_gust_2). Each rendered `fmt(v)` = **1 decimal** (including directions, `--` if null/NaN... note `mean` of empty gives `null` -> `--`).
* `dirMean`: `atan2(Σsin, Σcos)` in degrees, `(x+360)%360`. `mean/maxOf` ignore non-finite.
* Title: `Rolling Summary (${history.length} samples) at ${weather.observed_time}` (observed_time format `HH:MM:SS dd-Mon-YYYY`, e.g. `09:39:41 22-Sep-2026`). `summarize` returns early (no change) if `weather` is null.

### 6.5 Status / notice strings (exact)
* `#connection`: `● {connection_status}` (raw enum string e.g. `connected`, `not_started`).
* `#age`: `N/A` or `${Math.floor(age)} s`; `#updated`: `last_update_time || 'N/A'` (format `HH:MM:SS UTC`).
* `#notice`: `Live values are read from the shared acquisition snapshot.` (weather non-null) | `No valid weather snapshot is available.` | on fetch error: `<span class="error">Dashboard connection unavailable.</span>`. `Logging: N/A` LED is static (web does not show real logging state).
* Initial HTML `#notice`: `Waiting for SharedInputModel...`.

---------------------------------------------------------------------
## 7. Wave page [V `renderWave`]
---------------------------------------------------------------------
Data: `state.wave_tide` (call `ws`), `latest_wave` (`wave`), param definitions from `state.parameter_definitions`. Helpers: `field(record,name)` finds field by case-insensitive name; `parameterField(record,def)` first alias that exists; `renderField(item)` = value `toFixed(3)` with trailing zeros and trailing `.` stripped + `<span class="unit">{display_unit || 'unit not established'}</span>`; `'N/A'` when item undefined (**note: a field object always renders; missing => N/A**).
* Status: `${wave.source_format || latest_tide.source_format || 'Tide/Wave'} source: ${status}`; if no `wave_tide`: `Wave/Tide source: N/A`. Age `${floor} s`/`N/A`, Updated `last_update_time || 'N/A'`.
* `#sea-state`: `Latest ${wave.source_format} wave record at ${wave.received_at.slice(11,19)} UTC` else `No wave record available`.
* KPI primary cards: Hs and Hmax (`renderField`, 3 dp max). Secondary KPI cards (`#wave-parameters`): all WAVE defs EXCEPT those whose aliases (lower-cased) intersect `{'hs','sigwaveheight','hmax','maxwaveheight','peakdirection','meandirection','peakfrequency'}` => shows Mean Water Level, ETAMax, ETAMin, T1, Tz, Tp (6 cards).
* **Wave rose** `renderRose('wave-rose', series, ['Hs','Hmax'], ['#009DD9','#FAAB18'], 'Wave direction unavailable in fixture', 'wave')`; series = per history record `[PeakDirection value, Hs, Hmax]` filtered to rows with any finite height. Rose mechanics (shared with current rose):
  - Only the **latest sample with finite direction** is drawn. Ring max = nice-number ceiling of the max across all direction-bearing rows: `magnitude=10^floor(log10(rawMax))`, choose first of `[1,2,2.5,5,10]*magnitude >= rawMax` (1 if rawMax 0).
  - viewBox `0 0 340 340`, centre (170,170), r=118; white disc; rings at scale 0.33/0.66/1 stroke `#8C8F93` with labels `(max*scale).toFixed(2)` (font 11 `#6B6D6F`); spokes every 45° `#DBDCDD`; compass letters at r+16 font 13 bold, `N` `#E21836`, others `#0B2D71`.
  - Wave mode: wedge polygon ±5° (5 steps) fill-opacity .76, length `r*value/max`. Current mode: line stroke-width 4 round + arrow head (size `min(15,max(8,len*.22))`, ±150°).
  - Legend top-left: `From {dir.toFixed(1)}°` (wave) / `Towards {dir.toFixed(1)}°` (current), bold 12 `#0B2D71`; key rows `{name} {value.toFixed(3)|N/A}`; footer `Ring scale 0 - {max}`.
  - Note under rose (`#wave-rose-note`): `Latest sample of ${n}; ring scale from ${names.join(' / ')} history`.
  - Empty direction fallback: if no direction but heights exist -> HTML bars (`.rose-bar.hs` / `.hmax`, width `max(3, v/maxValue*100)%`, text `{name} {v.toFixed(3)}` + `No wave direction from source`, note `Height values available; directional field unavailable`. If nothing: box with text `Wave direction unavailable in fixture` (note same text). (Thus on 730D sources without PeakDirection the rose shows bars.)
* **Current rose (on wave page)**: `renderRose('current-rose', series, ['Current Speed'], ['#E21836'], 'Current speed/direction unavailable in fixture','current')`, series from `current_vector` of `tide_history` when `wave.source_format==='MidasDWR'` else `wave_history`; rows `[direction, speed]`.
* `#current-parameters` rows (`.current-rows`): source record `current` = wave if `source_format==='730D'`; = latest_tide if `'MidasDWR'`; else null. Rows: `Current Speed <speed kts>` and `Current Direction <deg degree>` from `current_vector` (speed unit `kts`, direction unit `degree`) then first three CURRENT defs (`Sensor Heading (Dir)`, `Mean X Velocity (U)`, `Mean Y Velocity (V)`) via `renderField`.
* **Trends** (`#wave-trends`): three `.trend-row` (grid `minmax(120px,190px) 1fr`): label `definition.label` for Hs/Hmax/Tp (colours `#009DD9`,`#FAAB18`,`#769231`) + `drawTrend`. `drawTrend`: needs ≥2 numeric points else `<span class="message">Waiting for samples</span>`; svg width `W=max(360, clientWidth(#wave-trends)-210 || 800-210)`, height 120; plot L=58,R=W-10,T=8,B=92; y grid at min/mid/max dashed `3 3` `#DBDCDD` with labels `toFixed(2)`; x labels at 0/.5/1 as `HH:MM:SS` **UTC** (`toISOString().slice(11,19)`) at y=B+18; unit text at (4,T+10); polyline stroke-width 2. Time axis = `Date.parse(record.received_at)`.

---------------------------------------------------------------------
## 8. Tide page [V `renderWave` tail, `waterLevelGauge`, `conductivityDial`]
---------------------------------------------------------------------
* Status text: `${latest_tide.source_format} tide source: ${status}` else `Tide source: N/A`; age/updated same pattern (wave_tide-level `age_seconds`/`last_update_time`, shared with wave page).
* Title `#tide-title`: `TIDE DATA AT ${received_at.slice(11,19)} UTC` or `TIDE DATA`.
* Table rows: for each TIDE def: `<td>{label}</td><td>{value.toFixed(3) or ''}</td><td>{display_unit or ''}</td>` (value col right-aligned bold tabular-nums, unit muted left). (Different from wave KPI: fixed 3 dp, blank if missing.)
* `tideFresh = wave_tide.status === 'connected'`.
* **Water level gauge** `waterLevelGauge(depth, sensorDepth, fresh)` viewBox `0 0 300 300`: depth = alias `['Depth','p']`; `sensorDepth` = `state.tide_sensor_depth` (head depth, **"surface = sensor depth - Depth (inferred)"**). Axis `top = floor((min(marks)-1)/5)*5`, `bottom = ceil((max(marks)+1)/5)*5` with marks `[-5,15,surface,sensorDepth]` (so at least -5..15). Column x=70,w=30,y0=10,h=250 rx8; water fill gradient `#009DD9→#0B2D71` below surface; surface line `#0066B2` with label `Surface {abs(surface).toFixed(2)} m {above|below} CD` (above if surface<0); tick each 1 m (major each 5 with label); Chart Datum dashed `#FAAB18` + bold label `Chart Datum`; sensor pill `#003653` with dot (fresh `#769231` / stale `#FAAB18`) and label `Sensor {sensorDepth.toFixed(1)} m below CD`; bottom caption `Depth {depth.toFixed(3)} m` (font 15 bold `#0B2D71`, stale `#FAAB18`) or `--`.
* **Temperature**: `vscale(T,0,40,5,'#E5601F','#E21836',true)`; readout `{T.toFixed(2)} °C` or `--`.
* **Conductivity**: `conductivityDial(C,fresh,0,60)` viewBox `0 0 300 240`, r=120, centre y 150, sweep -120..120, grey track `#DBDCDD` w12 round, value arc gradient `#00B2BD→#00708C`, minor ticks every 2, major every 10 with numerals; needle `#E21836` (stale `#FAAB18`) length r-18; hub `#0B2D71` r7; unit `mS/cm` at y 215. Readout `{C.toFixed(3)} mS/cm` or `--`.
* Reference image `Dashboards_Wave_Exist.png`: LabVIEW "Tide and Wave Data": left tables (Wave & Current Data / Tide Data) with coloured rows (Hs orange, Hmax green, Current Speed red), wave-height-from rose, current-towards blue rose (rings 1 kt / 2 kts), tide: water level (-5 top .. 15 bottom, "Chart Datum", "Sensor"), temperature thermometer 0-40, conductivity dial 0-60 mS/cm. The web re-lays these as separate Wave and Tide tabs **[I: layout deviation, from comparing]**.

---------------------------------------------------------------------
## 9. Current page [V `renderCurrent`, `curTrend`, `curRose`, `curProfile`, `curTable`]
---------------------------------------------------------------------
* `cur = state.current`, `latest = cur.latest`. Status: `${latest ? latest.data_format+' · ' : ''}Current source: ${cur.status}` else `Current source: N/A`. Age/Updated as before.
* Water temp: `${latest.temperature.toFixed(2)} °C` or `N/A`. Error line: `Last frame problem: ${error}` (HTML-escaped) or empty.
* Scale: `peak = max(all bin speeds, history speed cols [1,3,5])`; `smax = peak <= 2 ? 2 : ceil(peak)` (kts); `dmax = max(10, ceil(maxBinDepth/10)*10)` m.
* **Trend charts** (3 stacked SVGs, order `['surface','middle','deepest']`): viewBox `0 0 440 190`, L=46,R=46,T=8,B=44; plot bg `#D0D0D0`; 5 horizontal green lines `#2E8B2E`; left labels speed `(smax*f).toFixed(1)` `#1F4FD8`; right labels direction `Math.round(360*f)` `#E21836`; bottom-left and bottom-right captions `${Math.round(depth)}m below CD` (or `-- below CD`) in level colour; x ticks 5 labels `HH:MM:SS` UTC (epoch seconds → `new Date(t*1000).toISOString().slice(11,19)`); time span `[t0, max(t_last, t0+60)]`; speed polyline `#1F4FD8` w1.5; direction = 5x5 white squares stroke `#E21836`. Empty: `Waiting for samples`. Series built from history cols `CUR_COLS[level]` (rows must have length > col index).
* **Roses** (`#current-roses`, 3 stacked): viewBox `0 0 220 218`, centre (110,100), r=76; disc `#2F8CFF` stroke `#1F4FD8` w1.5; half ring `#1038A0` w2; spokes + letters N..NW; labels `{smax}kts` (outer) and `{smax/2}kt` (inner); arrow = line from centre length `r*clamp(speed/smax)` at `direction` (to), stroke `#E21836` w2; caption bottom `curCaption(depth)` in level colour.
* **Profile table** (`curTable(grid)`): each `grid` row `[depth, speed, dir]` strings; rows coloured: row 0 = surface `#E020E0`, middle row `floor(last/2)` = `#F28C00`, last row = deepest `#8A8AC8`; empty -> `<tr><td colspan="3">--</td></tr>`. Cell text is escaped.
* **Depth profile** (`curProfile(bins,dmax,smax)`): viewBox `0 0 250 420`, L=52,R=12,T=34,B=36; y = depth downward 0..dmax with ticks every 5 m if dmax ≤ 60 else 10; x top axis speed (5 labels `#1F4FD8`), bottom axis direction 0..360 (5 labels `#E21836`); two polylines (speed `#1F4FD8`, direction `#E21836`, w1.5); titles `Current Speed (kts)`, `Current Direction To (°)`, rotated `Depth Below Chart Datum (m)`.
* Footer: `Current Profile at ${latest.record_time || (latest.received_at.slice(11,19)+' UTC')}` else `Current Profile: no record`.
* Units: speed kts (1 dp in grid), direction degrees to (3-digit zero-padded `049°`), depth m below chart datum, temperature °C 2 dp. Reference: `LabVIEW-Ocean-Current-Profile-Dashboard-Example-2.png` – 3 trend charts (23m/95m/175m below CD in magenta/orange/lavender), 3 blue roses with 1kt/2kts rings, table `Water Depth/Current Speed/Current Dir (to)` (`119m 0.1kts 049°`), depth profile panel 0-90 m, footer `Current Profile at 17:15:19 22-Oct-2026`.

---------------------------------------------------------------------
## 10. Motion page [V `renderMotion`, `motionTrend`, `motionDial`, `motionTank`, `motionLed`]
---------------------------------------------------------------------
* `m=state.motion`, `latest=m.latest`, `stale=!!m.stale`.
* Status: `${source_format+' ' or ''}Motion source: ${status}${m.stale && latest ? ' (STALE)' : ''}`; `Motion source: N/A` when no `m`. Age/Updated same. `#motion-error`: escaped `m.error` or empty.
* Readouts: Pitch/Roll `motionNum(v,2)` + ` °` (e.g. `0.50 °`); Heave `motionNum(v,2)` + ` m`; `N/A` if no latest; non-finite -> `N/A`.
* Settled: `Yes`/`No`/`N/A` and LED class `led on` (green `#76B82A` glow) / `led off` (red) / `led` (grey `#BFC2C6`). Logging: `m.logging_enabled == null ? 'N/A' : Yes/No` (currently always `N/A` because `logging_enabled` hard-coded None server-side).
* **Clinometer dials** `motionDial(title,value,stale,color)`: viewBox `0 0 200 200`, centre 100, r=90, white→`#E6E8EB` gradient, stroke `#C9CCD0` w3; title text (`Pitch Clinometer` / `Roll Clinometer`) at y=c-45 font 12 bold `#0B2D71`; **range ±20°** mapped to ±90° of arc (`a = clamp(v/20,-1,1)*π/2`; 0 points DOWN: direction vector `(sin a, cos a)` from centre, i.e. bottom-centre zero like the LabVIEW dial); ticks every 2° (i=-10..10; major every 10° = `i%5===0`, numerals `i*2` => -20,-10,0,10,20); needle polygon len r-22, colours pitch `#E21836`, roll `#3B3D40`, stale `#FAAB18`; hub r7 `#6B6D6F` stroke white w2.
* **Heave tank** `motionTank(value,stale)`: viewBox `0 0 170 220`, range **-2..+2 m** (clamped), fill from value down to bottom with gradient (`#2F6BFF`→`#0B2D71`, stale top `#FAAB18`), ticks -2..2 labelled, zero dashed line `#0B2D71`, caption `Heave` bold 12.
* **Trends** `motionTrend(unit, history, series, 2)`: viewBox `0 0 420 190`, L=50,R=12,T=28,B=30; rounded plot bg `#F7F8FA`; unit label `(°)` / `(m)` at (2,16); legend right-aligned top (`Pitch` red, `Roll` `#3B3D40` / `Heave` `#1F4FD8`); y-scale auto (min/max ± 10 % pad, ±0.5 if flat) 5 grid labels `toFixed(2)`; x caption `Previous Sixty Seconds`; time domain `[t0, max(t_last, t0+60)]` (epoch seconds from `Date.parse(point.time)/1000`); lines split into segments when gap > 1 s (single-point segments drawn as circles r1.5); stroke 1.8. No data -> `N/A` centred.
* **Statistics tables**: rows `Heave (m)` (2 dp), `Pitch (°)` (1 dp), `Roll (°)` (1 dp); columns AVG/MIN/MAX from `statistics.window` (CURRENT WINDOW) and `statistics.last_minute` (LAST MINUTE SUMMARY); missing => `N/A`.
* **CAP 437**: heading `cap.text` (e.g. `CAP 437 (Max over last 1.1 mins)`) else `CAP 437: N/A`; one row of 5 cells, order matches header `ROLL PORT | ROLL STBD | PITCH UP | PITCH DOWN | HEAVE` => `roll_min`, `roll_max`, `pitch_max`, `pitch_min`, `max_heave`; formats `toFixed(1)+'°'` for first four, `toFixed(2)+' m'` for heave, `N/A` if not finite. Port/Stbd/Up/Down sign mapping is explicitly **unverified** in `motion.py` (legacy names kept).
* Freshness: server-side `stale = age is None or age > freshness_threshold_seconds` (default 60.0; from `[Motion_Source] FreshnessThresholdSeconds`, ini line ~101 = 60).
* Reference `LabVIEW-Motion-Dashboards-Example.png`: matches layout (Pitch/Roll trend + legend, Heave trend, clinometer dials ±20, heave tank -2..2, AVG/MIN/MAX table, CAP 437 table); LabVIEW labels "Heave at Helideck"; web uses "Heave (at sensor)"/"HEAVE AT SENSOR".

---------------------------------------------------------------------
## 11. Empty / stale / error state matrix (all exact strings)
---------------------------------------------------------------------
| Condition | Where | String / behaviour |
|---|---|---|
| fetch fails / non-200 | `#notice` (Met page only) | `Dashboard connection unavailable.` (red `.error`) – other tabs frozen |
| no `weather` | Met | `#notice`: `No valid weather snapshot is available.`; readouts `--`; gauges drawn without needles |
| data age > 10 s or null | Met | amber `#FAAB18` needles/readouts; `#led-timeout` red `#E21836` |
| connection not `connected` | Met | red `.dot.bad` + status text |
| rolling summary no data | Met | row `--`; title `Rolling Summary: waiting for data` |
| no wave record | Wave | `No wave record available`; KPI `N/A` |
| no wave direction | Wave | `Wave direction unavailable in fixture` / bars fallback `No wave direction from source` / note `Height values available; directional field unavailable` |
| no current vector | Wave | `Current speed/direction unavailable in fixture` |
| trends < 2 points | Wave | `Waiting for samples` |
| tide missing | Tide | `TIDE DATA`; table values blank; readouts `--`; gauge caption `--` |
| current no record | Current | `Current Profile: no record`; table `--`; charts `Waiting for samples`; temp `N/A` |
| current frame error | Current | `Last frame problem: {error}` |
| motion no data | Motion | `Motion source: N/A` / `N/A` readouts / `(STALE)` suffix when stale and a latest exists |
| motion error | Motion | raw (escaped) `m.error` text |
| `logging_enabled` | Motion | `N/A` (grey LED) |
Status strings for `status`/`connection_status` come straight from model (`not_started`, `connected`, `error`, ...). Note "fixture" wording is literally in the shipped strings.

Escaping: `escapeHtml` replaces `& < > " '`; used for labels/units/errors/grid cells; SVG numeric text is not escaped (numbers only).

---------------------------------------------------------------------
## 12. Differences vs the desktop dashboard(s) [V unless marked]
---------------------------------------------------------------------
| Aspect | Web (`web_dashboard.py`) | Desktop PySide6 (`pyside_dashboard.py` + `met_widgets.py`/`current_widgets.py`) | Legacy Streamlit POC (`dashboard.py`) |
|---|---|---|---|
| Tech | stdlib HTTP + inline HTML/CSS/JS/SVG | PySide6 QMainWindow, QPainter custom widgets, QTimer 1000 ms | Streamlit + Plotly, `<meta http-equiv="refresh" content="1">`, `@st.cache_resource create_runtime` |
| Launch | embedded in desktop process (daemon thread) | `run_dashboard.py` -> `pyside_dashboard.main` | `streamlit run src\dashboard.py` (own `AcquisitionRuntime`; would conflict with a second owner) |
| Title | `MetRTGen2 \| Meteorology`, header eyebrow `METRTGEN2 / LOCAL READ-ONLY VIEW` | window `MetRTGen2 Meteorological Data` 1500x950; banner `METEOROLOGICAL DATA  \|  Marine Operations Weather Monitoring` | page `MetRTGen2 Meteorological Data`; `Geomatic Operations / MetOcean Data Monitoring` |
| Theme | light navy/red `#EDEDEE/#0B2D71/#E21836` (same as desktop) | same palette | dark marine `#071821`, `#0d2833`, `#35c1cd`, `#f3d45b` |
| Tabs | Meteorology, Wave, Tide, Current, Motion (Wave & Tide separate) | `SensorTabs` of pages + status bar `StatusBar(freshness_threshold_seconds)` + hidden Diagnostic Detail dock (raw message) **[I from code skim: tabs for sensors, Placeholder pages]** | single page + st.tabs Wind/Pressure/Temperature/Humidity |
| Freshness | hard-coded 10 s client constant (Met); `status=='connected'` (Tide); server `stale` (Motion 60 s); no stale colour on Current | configurable `freshness_threshold_seconds` per sensor | none |
| Data | `/api/state` JSON from `model.snapshot()`; typed `WeatherSnapshot` (calibrated) – no raw message | `runtime.model.snapshot()` direct, plus raw message in diagnostics | re-parses `snapshot.latest_raw_message` with `parse_rm_young_message` (12 fields) – not calibrated |
| Rolling summary | client JS, 360 samples, includes rainfall(latest), 1 dp | desktop table (see `met_widgets`/pyside) **[I]** | 9 columns, 360 deque, units in cell |
| Raw data / diagnostics | never exposed | docked label `Diagnostic Detail` | expander |
| Writes | none (read-only; no POST) | none | none |
| Wind gauge ranges | speed dial 0-30 kts; baro 900-1040; temp 0-50; RH 0-100 | same legacy ranges (LabVIEW reference `Dashboards_Weather.png`: 0-30 kts, 900-1040 mb, 0-50 °C, 0-100 %) | plotly 0-35 kt, 920-1040 hPa, -10-50 °C |
Model/threads: web and desktop share ONE `AcquisitionRuntime`/`SharedInputModel`; web thread only calls `model.snapshot()`.

---------------------------------------------------------------------
## 13. Tests (`tests\test_web_dashboard.py`, unittest) [V]
---------------------------------------------------------------------
Imports `SharedInputModel`, `WeatherSnapshot`, `LocalWebDashboard`, `snapshot_payload`. Fixture `_weather()` = `WeatherSnapshot(observed_at=now UTC, version=1, wind_speed_1=8.8, wind_direction_1=255.8, wind_gust_1=7.7, wind_speed_2=6.0, wind_direction_2=236.0, wind_gust_2=5.8, temperature=29.5, humidity=67.0, pressure=None, rainfall=0.0, raw_message="raw")`. Tests:
1. `snapshot_payload` returns `weather.wind_speed_1==8.8`, `wind_direction_1==255.8`, `pressure is None`.
2. `json.dumps(payload)` works and contains no `raw`.
3. `data_age_seconds` is None after only `publish_raw_message`; after `publish_weather` with a year-2000 `observed_at` age `< 2` s; raw messages do not bump `last_weather_update_utc`.
4. `LocalWebDashboard(model,"127.0.0.1",0)` serves `/` containing `METRTGEN2 / LOCAL READ-ONLY VIEW` and `/api/state` containing `"wind_speed_1":8.8` (compact JSON) and no `raw`; `stop()` in `finally`.
Rebuilding agent must keep: compact separators, `snapshot_payload` signature, the exact eyebrow string, `address` property, `start/stop`.

---------------------------------------------------------------------
## 14. Rebuild checklist
---------------------------------------------------------------------
1. Module `web_dashboard.py` exporting `WEB_DASHBOARD_HTML`, `snapshot_payload`, `_handler_type`, `LocalWebDashboard` (+ helpers `_age_seconds`, `_current_payload`, `_wave_tide_record_payload`).
2. Handler: `GET /` HTML, `GET /api/state` JSON compact, else 404 `Not found`; headers `Content-Type`, `Content-Length`, `Cache-Control: no-store`; silent logging.
3. Server: `ThreadingHTTPServer((bind,port))`, daemon thread `metrtgen2-web-dashboard`, `stop()` = shutdown+close+join(2).
4. Page: header + 5-tab nav + 5 `<main class="page">`; single script; `refresh()` every 1000 ms; render every page each tick.
5. Implement SVG builders with exact geometry/colours in §6–§10; use `fmt`, `renderField`, `escapeHtml` semantics.
6. Wire from `pyside_dashboard.main` with env overrides (`METRTGEN2_WEB_BIND_ADDRESS` default `0.0.0.0`, `METRTGEN2_WEB_PORT` default `settings.dashboard.port` = 8501), `tide_sensor_depth=settings.tide_wave.head_depth`, `motion_freshness` from `motion_source` section else 60.0.
7. Needs `motion_view.motion_view`, `wave_tide.{*_PARAMETER_DEFINITIONS, WaveTideRecord, derive_current_vector, display_unit}`, `shared_model.SharedInputModel`.
8. Not required / not present: Dash callbacks, Plotly, Flask routes, websockets, auth, CORS, persistence of UI state, i18n.



---

## 7. Sensor datagram and data-format contracts (consolidated)

Byte/field-level detail, examples and golden input/output vectors are in sections 4.1-4.4; this section is the contract checklist an implementer must satisfy.

| Sensor | Encoding / framing | Fields (position) | Scaling / units | Reject rules | Equations | Golden vectors |
|---|---|---|---|---|---|---|
| RM Young | ASCII, line (CRLF); 12 whitespace tokens; no checksum | 0-1 date+time (`%y-%m-%d` or `%d-%m-%y` + `%H:%M:%S`), 2..11 ten floats (4.1.2) | none at parse; calibration (v+c)*f | ≠12 tokens; unparsable date; non-numeric/non-finite token → that field None | 4.1.3 (gust 2-min max, calibration, direction mod 360, pressure reduction), 4.1.4 (minute summary) | 4.1.3 (two records), met payload line 8.3.1 |
| AWAC | binary LE; sync `A5`, id `20`, length byte (words); checksum u16 (seed `B58C`) | 4.2.3 offsets: time@4 (6 BCD), temp@28 (i16), velocities@118 beam-major i16, amps, checksum | mm/s → kt ×0.0019438444; dir = 0.1×round(10×bearing); temp ×0.01; depth = bin×BinSize+Head+Blank | bad checksum (5050), id≠0x20, length mismatch for NumberOfBins, odd length | 4.2.4 | 4.2.4 (30-bin table, header bytes, grid, rose) |
| MidasDWR | ASCII, tab-separated lines, `>` prompt, wave block `th/units/values/Peak/Mean` | 4.3.2/4.3.3 | dBar→m ×10000/(1025×9.8); Hmax recomputed; current vector knots | wrong column count; non-finite values; pending-less Peak/`>` | 4.3.4 | 4.3.4 (BLOCK_A/B, TIDE_A/B), 8.3.3-8.3.4 payload strings |
| TSS1 | ASCII, CRLF, 25 chars | `:`+6 hex, sp, heave(5), status(1), roll(5), sp, pitch(5) | ×0.01; settled='U' | length≠25, regex/number mismatch, partial remainder | 4.4.4 | 4.4.3, 4.4.4 |

Normalized outputs: `WeatherSnapshot` (2.4), `CurrentProfileRecord/CurrentBin/DisplayModel` (4.2.4), `WaveTideRecord` (4.3.4), `MotionRecord/MotionSnapshot` (4.4). Their field names are part of the dashboard JSON contract (6.B section 4).

---

## 8. Data transmission (RTDataLogger)

### 8.1 RTDataLogger4.dll architecture (legacy C#, reused unchanged)
* Assembly `RTDataLogger4.dll` (managed AnyCPU, .NET Framework; folder also holds Chevron.Identity/KeyVault, Azure.*, Microsoft.IdentityModel.* dependencies and `host.config`, a copy of `MetOceanRT.exe.config`; 23 `appSettings` incl. `ida:*` keys with Key-Vault references – values never reproduce here). Public type `Chevron.MetOcean.LogData : IDisposable` (source `15585-meto-WinDT-RTDataLogger/RTDataLogger/RTDataLogger2/LogData.cs`).
* Constructor builds `MetoApiService` (reads `ida:*` through `ConfigurationManager`, resolves Key-Vault secrets, creates the shared HTTP client; token requested on first API call).
* Properties (set in this order by the adapter): `WebSvcURL`, `ClientID` (client-type GUID `F83BE85D-EC56-4FAE-8A01-F78884BAFAD3`, a type marker required by `VerifyClient(MetOceanRT)`, not a credential), `LocationID` (int), `LoggingMode` (nested enum `enumLogMode`: 1 Error, 2 Warning, 3 Concise, 4 Detail, 5 Trace, 6 OutputData), `MetOceanVersion` (string), `LoggingDir` (last; setter creates the folder and writes the version line).
* Data types (`enumDataType`): MetData 1, MotionData 2, PositionData 3, CurrentData 5, WaveData 6, TideData 7, AIS 21/22, Radar 31.
* Methods and what each does with its string argument (version ≥ 4.0.0.0; older versions throw/use legacy decoding):
  * `LogMetData(s)`: `values = LocationID + "," + s.Trim()`.
  * `LogCurrentData(s)`: if `s == "NULL"` flush-only dummy; else split on `;`, each non-empty token → `LocationID + "," + token + ";\r\n"`.
  * `LogWaveData(s)`, `LogTideData(s)`: `"NULL"` dummy else `LocationID + "," + s.Trim()`.
  * `LogMotionData(s)`: `LocationID + "," + s.Trim()` (DataType 2).
  Each starts a **foreground .NET thread** (`TransmitData.ThreadProc`).
* `TransmitData.ThreadProc`: buffer file `<LoggingDir>\Buffer_<DataTypeName>.txt` (`Buffer_MetData.txt`, `Buffer_WaveData.txt`, `Buffer_TideData.txt`, …); if a buffer exists: append the new datagram, read up to `MetOceanMaxNoBufferLines` (server-provided) lines, `InsertRecords(GUID, DataType, Version, datagram with CRLF removed)`, on success delete the sent lines (file deleted when empty); if no buffer: send directly, and on failure append to the buffer (a `;` is added if missing). Caught: `WebException`, `SoapException`, `ArgumentException`, generic `Exception`. HTTP timeout ≈ 12.5 s. Log lines: `Thread started`, `N record(s) successfully sent to web service`, `Record successfully sent to web service` (logged without checking the result for a single unbuffered record – misleading), `Trapped System Error, writing data to buffer`, `Transmit thread completed in x.xx`.
* `MetoApiService.Instance(url)` is a static singleton per process (the URL is fixed by the first call; failure/recovery tests need separate processes). `Dispose()` throws `NullReferenceException` when AIS timers never existed (swallowed by the adapter).
* The wire protocol inside the DLL (HTTP/SOAP, Azure AD auth) was **not re-derived** in this document; reconstruction must reuse the DLL (`ADR`: no Python re-implementation of auth/API/buffer).

### 8.2 Python/pythonnet integration (VERIFIED, Tickets 01-02)
`rtdatalogger_host.load_logdata_type(folder)`: require `RTDataLogger4.dll` and `host.config` in `folder`; `pythonnet.load("netfx")`; `import clr`; `clr.AddReference("System.Configuration")`; `AppDomain.CurrentDomain.SetData("APP_CONFIG_FILE", host.config)` **before** anything uses `System.Configuration`; register an `AssemblyResolve` handler that loads `<folder>\<simple name>.dll` (python.exe ignores `assemblyBinding` redirects; resolves Newtonsoft.Json 6→10); `ServicePointManager.SecurityProtocol = Tls12` (Key Vault rejects defaults); `Assembly.LoadFrom(folder\RTDataLogger4.dll).GetType("Chevron.MetOcean.LogData", True)`. Files must be unblocked (Mark-of-the-Web). Python must be 64-bit with pythonnet 3.x.
`RtDataLoggerAdapter(folder, url, client_id, location_id, version, logging_dir, logging_mode)`: states DISABLED/STOPPED/READY/FAILED; `start()` → `Activator.CreateInstance(type)`, sets properties in the order above (LoggingMode via `Enum.ToObject(nested enumLogMode, int)`), returns bool, never raises; `invoke(method, *args)` → bool, records `last_invoke` monotonic time; `stop(grace=15 s)` sleeps the remaining grace after the last invoke (DLL transmit thread is foreground and dies with the process), then `Dispose()` once (exceptions swallowed).

### 8.3 Exact payload formats (VERIFIED by tests and real legacy output/rows)
All timestamps are `%Y-%m-%d %H:%M:%S` **local time at logging** (`service.now().replace(microsecond=0)`), not sensor time. Formatters refuse `MetOceanVersion < 4.0.0.0` with `ValueError`. No LocationID, no type prefix, no CR/LF; the DLL prepends `LocationID,`.

#### 8.3.1 Meteorology (`format_met_datagram`) → `LogMetData`, DataType 1 → `TBLMETDATA`
`RECORD_TIME,TEMPERATURE,PRESSURE,HUMIDITY,RAIN,SPEED1,DIRECTION1,GUST1,SPEED2,DIRECTION2,GUST2` (11 fields). Each value `"%.1f"`, else `NULL` when disabled/None/non-finite. Enabled flags: temp←Temperature, pressure←Pressure **and** a raw pressure was seen, humidity←Humidity, rain←Rainfall, speed1/direction1←WindSpeed1/WindDirection1, **gust1←WindSpeed1**, speed2/direction2←WindSpeed2/WindDirection2, gust2←WindSpeed2. Real legacy line (`261105_MetData.txt` from MetOceanRT TestMode=1; test `test_matches_the_real_legacy_line`): `2026-11-05 09:36:48,29.5,NULL,NULL,NULL,5.8,264.9,8.7,6.2,235.8,6.7` (pressure missing, humidity and rain disabled). Trigger: every 60 s tick when `sample_count > 0`; empty minutes are skipped.

#### 8.3.2 Current (`format_current_datagram`) → `LogCurrentData`, DataType 5 → `TBLCURRENT`
One row per bin joined and terminated by `;`: `time,depth,sensorType,temperature,speed,direction` = `stamp + ",%.2f"(depth) + ",%d"(type+31) + ",%.2f"(temp) + ",%.2f"(speed_kts) + ",%d"(round(dir))`; value rule: NULL (`,NULL`) when None, NaN or `<0`; one shared `stamp` for all rows; empty profile → `ValueError`. Sensor type: ADCP 0→31, 730D 1→32, DWR 2→33. Golden: `format_current_datagram(profile(bin(depth 10.8, temp 30.17, speed 0.094, dir 264.6)))` → `2026-11-03 14:14:52,10.80,31,30.17,0.09,265;`. Real-frame golden (frame at offset 16,045, stamp `2026-11-03 21:03:24`): `2026-11-03 21:03:24,10.80,31,30.20,0.41,126;2026-11-03 21:03:24,12.80,31,NULL,0.27,131;2026-11-03 21:03:24,14.80,31,NULL,0.32,143;…` (30 rows; only bin 1 has temperature). Trigger: each tick if the model's latest profile `received_at` ≠ last sent (so a FILE replay sends each distinct profile; a first tick sends the current latest).

#### 8.3.3 Wave (`format_wave_datagram`) → `LogWaveData`, DataType 6 → `TBLWAVE`
`time,SensorDepth(%.2f),WaterLevel,SigWaveHeight,MaxWaveHeight,ETAMin,ETAMax,MeanWavePeriod,ZeroUpPeriod,SpecPeakPeriod,SigPeriod,Energy,PeakFrequency` (11 × `%.6f`) `,PeakDirection(%d),MeanDirection(%d)` = 15 comma-separated tokens; `%d` is `round(value)`; NULL for None/NaN/negative (SensorDepth negative → NULL). Wrong record kind → `ValueError`. Golden (BLOCK_A, baro 10.1, WLC 0.25, SensorDepth 5.0, time 2026-11-02 10:22:00): `2026-11-02 10:22:00,5.00,7.046336,0.559877,0.976043,0.466275,0.373821,4.086143,4.011902,4.063492,4.266667,199.161179,0.203125,293,244`. Baro 0/WLC 0/SensorDepth 4.27: `2026-11-02 10:22:00,4.27,16.851090,0.559877,0.976043,0.466275,0.373821,4.086143,4.011902,4.063492,4.266667,199.161179,0.203125,293,244`. Real legacy DB row round-trip (location 4, 2026-12-03 14:28:47, depth 4.88): `2026-12-03 14:28:47,4.88,5.577543,0.954786,1.645076,0.935685,0.679425,4.673647,4.515941,4.923077,5.169231,579.205203,0.187500,62,64`. Trigger: each new wave record that passes `verify_wave`; SensorDepth = `[TideWave_Configuration] HeadDepth`.

#### 8.3.4 Tide (`format_tide_datagram`) → `LogTideData`, DataType 7 → `TBLTIDE`
`time,SensorDepth(%.2f),Depth,DepthSD,Temperature,TemperatureSD,Conductivity,ConductivitySD,Turbidity,TurbiditySD` (`%.6f` each; 10 tokens); NULL for None/NaN/negative **except Depth which keeps negatives**. Golden (TIDE_A, baro 10.1, WLC 0.25): `2026-11-02 10:22:00,5.00,7.016551,0.030861,29.756000,0.006000,NULL,NULL,NULL,NULL`. Baro 0/WLC 0/SD 4.27: `2026-11-02 10:22:00,4.27,16.821304,0.030861,29.756000,0.006000,NULL,NULL,NULL,NULL`. DB row (location 18, 14:29:05): `2026-12-03 14:29:05,4.86,6.119109,0.048780,NULL,0.657000,NULL,NULL,NULL,NULL`. Trigger: each new tide record whose `Depth` is finite (no 600 s timer; OWNER-CONFIRMED).

#### 8.3.5 Motion (`format_motion_datagram`) – formatter only
See 4.4.5; no caller, no schema evidence.

#### 8.3.6 TestMode 1 file output
`<LoggingDir>\<yymmdd>_<MetData|CurrentData|WaveData|TideData>.txt`, ASCII, `newline="\r\n"`, datagram stripped of the trailing `;` and split on `;` (one line per Current bin).

### 8.4 Configuration and safety gates
Service enabled iff `[RTDataLogger] Enabled=1`, `[AMOL]` present and `TestMode ∈ {0,1}`. TestMode 0 passes through `evaluate_gate(opt_in=Enabled, amol, client_id, dll_folder, logging_dir)`; **all** must pass: opt-in; `[AMOL]` present; URL scheme `https`, hostname exactly in `TEST_HOSTS = {"api-test.example.invalid"}`, no user info, port absent or 443, path empty or `/`; `TestMode==0`; `MetOceanVersion >= 4.0.0.0`; `LocationID > 0`; client GUID equals the MetOceanRT type; `<DllFolder>\RTDataLogger4.dll` and `host.config` exist; `LoggingDir` (or its nearest existing parent) is a writable directory. Any failure ⇒ state `BLOCKED`, transport event `rtdatalogger_blocked` with the report, nothing constructed or sent. PROD is never in the allow-list and there is no override. Service states: `OFF, STARTING, RUNNING, BLOCKED, FAILED, STOPPED`.
Service threading: `start()` never blocks (DLL start ≈10 s on the worker); `observe(raw, calibrated)` accepted in STARTING/RUNNING; `stop(25 s)`.

### 8.5 Buffer, retry, recovery (owned by the DLL; VERIFIED Tickets 05/06 and TideWave-02 probes)
* Python keeps no queue. API down: DLL log `Trapped System Error, writing data to buffer` and `Buffer_<Type>.txt` holds `<LocationID>,<payload>;` (e.g. `900,2026-11-05 16:29:40,11.1,NULL,…;`); Wave/Tide buffered as `900,<payload>;` in `Buffer_WaveData.txt`/`Buffer_TideData.txt`, payload unchanged.
* Recovery: the next `Log*Data` of the same type appends then sends up to the server's max lines; success deletes the buffer. Met: VERIFIED with DB confirmation (cases A-F, 5 rows, no duplicates/losses). Authentication failure at first use buffers the record without an exception while logging "successfully sent" (misleading log) – monitor buffer files or DB, not the log text.
* In-flight loss on hard kill (VERIFIED case D) vs 15 s grace (no loss). Duplicate after a lost acknowledgement: UNKNOWN (no idempotency key).
* **Wave recovery attempt 1 (2026-12-03 16:58) FAILED / NOT VERIFIED**: 2 records buffered across an adapter restart, but on recovery the DLL log did not show success, the buffer was not drained and the owner's DB query returned 0 of 3 rows; cause UNKNOWN (logs cleaned). Tide recovery not run.

### 8.6 API and database mapping
Server `RTDataLoggerService.DoMetOceanGeneralAsync` (MetoWebSvcs commit a0956aa, external repo; evidence in SPEC.md §41 and `docs/extracted/tidewave-trace.md` §7) maps `DataType`: 1 → `TBLMETDATA`, 5 → `TBLCURRENT`, 6 → `TBLWAVE`, 7 → `TBLTIDE`, positional insert; `RECORD_TIME` via `CONVERT(datetime,…,120)`.
* TBLMETDATA columns (legacy comment): `FK_LOCATION_ID, RECORD_TIME, TEMPERATURE, PRESSURE, HUMIDITY, RAIN, SPEED1, DIRECTION1, GUST1, SPEED2, DIRECTION2, GUST2`.
* TBLCURRENT (BELQ extract, 7 columns): `FK_LOCATION_ID, RECORD_TIME, DEPTH, SENSOR_TYPE, TEMPERATURE, SPEED, DIRECTION` (type 31 = ADCP).
* TBLWAVE (16, in positional order): `FK_LOCATION_ID, RECORD_TIME, SENSOR_DEPTH, WATER_LEVEL, HEIGHT_SIG, HEIGHT_MAX, ETA_MIN, ETA_MAX, PERIOD_MEAN, PERIOD_ZERO_UPCROSS, PERIOD_PEAK, PERIOD_SIG, ENERGY_TOTAL, FREQUENCY_PEAK, DIRECTION_PEAK, DIRECTION_MEAN` (+ `ROWID uniqueidentifier NOT NULL`, not written by the insert; measures `float NULL`; directions `numeric(3,0) NULL`; PK (FK_LOCATION_ID `numeric(11,0)`, RECORD_TIME `datetime2(0)`)).
* TBLTIDE (11 written): `FK_LOCATION_ID, RECORD_TIME, SENSOR_DEPTH, WATER_LEVEL, WATER_LEVEL_SD, WATER_TEMP, WATER_TEMP_SD, CONDUCTIVITY, CONDUCTIVITY_SD, TURBIDITY, TURBIDITY_SD` (+ `TIDE_CORRECTION float NULL`, constant per location in legacy rows (-0.02, -0.07), not written; `ROWID`).
* Evidence rows: `db_ref/TBLWAVE_top20.txt`, `db_ref/TBLTIDE_top20.txt` (locations 4 and 18, 2026-12-03 12:51-14:29; all 40 rows round-trip through the formatters; Tide CONDUCTIVITY/TURBIDITY always NULL; location 18 Tide WATER_TEMP NULL while SD present – cause unknown). Cadence in legacy rows: Tide ≈ every 600 s, Wave ≈ every 600 s (Gen2 sends per record, owner decision). Server-side TBLMOTION schema: UNKNOWN.
* Collision caveat: (FK_LOCATION_ID, RECORD_TIME) is the primary key at 1-second resolution; two records logged in the same local second collide (UNKNOWN server behavior).

### 8.7 Current implementation and verification status
| Path | Implemented | Offline tests | TEST evidence |
|---|---|---|---|
| Hosting/adapter | yes | `test_rtdatalogger_adapter.py` (12) | real DLL constructed (Ticket 01/02) |
| Gate | yes | `test_rtdatalogger_gate.py` (14) | real gate PASS for TEST config |
| Met | yes | payload (10), service (22 incl. all paths) | rows confirmed 2026-11-05 (Tickets 04/05) |
| Current | yes | payload (7) + BELQ legacy-DB comparison | 30-row profile sent and confirmed 2026-11-09; buffer smoke complete (commit `b029ae7`) |
| Wave/Tide | yes (`_tick_wave_tide`) | payload (19) + `WaveTidePathTests` | Wave 2026-12-03 16:47:53 and Tide 16:49:14 (location 900, fixture values) confirmed by owner queries; buffer recovery Wave FAILED, Tide not run; no live-DWR run |
| Motion | formatter only | in `test_motion.py` | none |
Test harness: `.github/skills/rtdatalogger-test` (`rtl.py` stages `payload, mock, dll-offline, gate, send, db-verify, buffer, smoke`; offline by default; send/recovery need an exact owner approval phrase bound to type and LocationID, e.g. `I APPROVE ONE TEST SEND OF WAVE TO TEST LOCATION 900`; Motion refused; never PROD; reports DLL acceptance separately from DB confirmation). Tests: `tests/test_rtdatalogger_test_skill.py` (18).

---

## 9. Reconstruction and acceptance

### 9.1 Runtime dependencies and environment
Windows 10/11 x64; Python 3.11 (conda env `MetRTGen2`); `pyserial>=3.5,<4`; `PySide6>=6.8,<7` (6.11.2 in use); `pythonnet>=3` (3.2.1; **undeclared** in `pyproject.toml`) + `clr_loader`; .NET Framework 4.x runtime; legacy DLL folder (RTDataLogger4.dll + dependencies + `host.config`); network access to the TEST API only for send tests. Tests use stdlib `unittest` (`PYTHONPATH=src;tests`, offscreen Qt via `QT_QPA_PLATFORM=offscreen`); pytest is not installed. Modules import each other by bare name (`from config import …`), so `src/` must be on `sys.path` (the launcher runs from `src/`; tests insert it).

### 9.2 Component contracts (signatures to reproduce)
* `load_settings(path) -> PocSettings` (5.2). `PocSettings` fields: `application(mode, capture_directory, shared_report_directory)`, `dashboard(bind_address, port, refresh_seconds, debug)`, `input_mode`, `serial`, `file`, `sensor(section,name,model,protocol,freshness_threshold_seconds)`, `sensors: tuple[SensorConfig]`, `wind_sensor`, `wind_sensor_names`, `met_calibration`, `manual_heading`, `heave_display`, `adcp`, `tide_wave`, `met_email_warnings`, `amol|None`, `rtdatalogger|None`; `SensorConfig(section, enabled, source_type, file, serial, name, model, protocol, freshness_threshold_seconds, data_format, log_raw)`.
* `AcquisitionRuntime(settings)`: attributes `model`, `message_logger`; `start()`, `stop()`.
* `RMYoungParser().parse(raw:str, version:int) -> WeatherSnapshot|None`; `RMYoungCalibrationEngine().calibrate(weather, met_calibration, wind_sensor, external_heading=0.0) -> WeatherSnapshot`.
* `MidasDWRParser(water_level_correction=0.0, baro_pressure_dbar: Callable[[],float]|None).parse_line(line, received_at) -> WaveTideRecord|None`.
* `parse_awac(frame, setup, layout) -> CurrentProfileRecord`; `AwacFrameAssembler.feed(bytes)->frame|None`; `extract_frames(fmt, data, setup)`; `build_display(record, setup)`; `history_values(display)`.
* `parse_tss1_line(line, received_at) -> MotionRecord|None`; `LineFramer.feed/flush`.
* `SharedInputModel` (2.4). `motion_view(snapshot, freshness, now)`; `snapshot_payload(model, tide_sensor_depth, motion_freshness)`.
* `format_met_datagram(summary, calibration, version, pressure_available)`, `format_current_datagram(record, observed_at, version)`, `format_wave_datagram/format_tide_datagram(record, observed_at, sensor_depth, version)`, `verify_wave(record)`, `format_motion_datagram(summary)`.
* `RtDataLoggerService(settings, message_logger, *, model, interval_seconds=60.0, adapter_factory, gate_check, now)` with `enabled`, `start`, `observe`, `stop`, `state`, `last_error`.

### 9.3 Startup and deployment procedure
1. Install Python 3.11 env with the packages in 9.1. 2. Place `config/metrtgen2.ini` and ensure every enabled FILE `FilePath` exists (for the shipped INI: `data\RMYoung_2.txt` must be created or the path changed – it is untracked). 3. Optional RTDataLogger: stage the DLL folder (`ticket01_stage.ps1`), unblock files, add `[RTDataLogger]` with `Enabled=1`, `DllFolder=…`, `LoggingDir=…` – only with owner approval and the TEST URL. 4. Run `src\run_dash_with_env.bat` (or `python src\run_dashboard.py`). 5. Verify: window opens; `http://localhost:8501/api/state` returns JSON; `data\capture\raw-messages.ndjson` grows.

### 9.4 Golden vector index
RM Young 4.1.3; AWAC 4.2.4 (+ payload rows 8.3.2); MidasDWR 4.3.4 and payloads 8.3.3/8.3.4; TSS1 4.4.3/4.4.4/4.5; Met payload line 8.3.1; Wave/Tide DB rows 8.3.3/8.3.4; Gate behavior 8.4; Pressure checks 4.1.3.

### 9.5 Offline end-to-end scenarios (no sensors, no network)
| # | Setup | Expected |
|---|---|---|
| S1 | Shipped INI (after creating `data\RMYoung_2.txt` from `data\RMYoung.txt` content or fixing the path) | Desktop tabs: Meteorology, Current, Motion (no Wave/Tide). `/api/state.weather` non-null within 5 s, `connection_status="connected"`; pressure `1018.52…` for the golden record; wind sensor 2 values 0.0 (channels disabled) |
| S2 | Current FILE = `data\AWAC_BELQ_bin_can_run.txt`, 30 bins | After ~1 s (`FileReadDelay`) first frame published; grid first row `('11m','0.4kts','126°')`; one history row per profile; status `connected`; 31 frames loop |
| S3 | Motion FILE `captures\sensor_TTS_DMS-25.bin`, delay 1000 ms/frame | status `connected`; first record heave 0.00, pitch -0.41, roll 1.41, settled; `rejected_count` ≥1 (partial first line) |
| S4 | `[TideWave_Source] DataSource=FILE`, `FilePath=data\MidasDWR_261102102133_SVF.txt`, `FileReadDelay` small | 14 wave + 16 tide records per pass; first wave equals BLOCK_A golden (baro 0, WLC 0 unless weather published, in which case baro = pressure/100) |
| S5 | S1 + `[RTDataLogger] Enabled=1`, `[AMOL] TestMode=1`, `LoggingDir` temp | Within ≈60 s `<yymmdd>_MetData.txt` gets a line `YYYY-MM-DD HH:MM:SS,29.5,…` (11 fields); CurrentData lines (30 rows per profile); no network |
| S6 | Same with TestMode=0 and non-TEST URL | state `BLOCKED`, NDJSON `rtdatalogger_blocked` event, nothing sent, acquisition unaffected |
| S7 | Unreachable `.invalid` host with the real DLL (rtl `dll-offline`) | `Buffer_<Type>.txt` contains `900,<payload>;`; nothing delivered |
| S8 | Kill the weather source file path mid-run | weather status `error` for FILE read failure is not retried; web `/api/state` still answers |

### 9.6 Acceptance criteria for functional equivalence
1. Config loader accepts the shipped INI and the three `congfit` samples, rejects invalid DataSource/serial values and missing required keys (`test_legacy_config.py` behavior).
2. RM Young parse/calibration reproduces 4.1.3 numbers to 1e-9 and pressure checks to 1e-3.
3. AWAC real frame reproduces 4.2.4 (timestamp, temperature, 30 bins, grid, rose); checksum failure code 5050; frame-finder skips the defective frame.
4. MidasDWR reproduces 4.3.4 to 1e-9 and `verify_wave` rules; replay of the real capture yields 14 wave + 16 tide records.
5. TSS1 parser rejects partial/glued records and reproduces the golden values; statistics/history/CAP437 semantics (4.4.4).
6. All four payload formatters reproduce the golden strings exactly (8.3), including NULL rules and version refusal.
7. Service: one Met send per non-empty minute; one Current send per new profile; each new valid Wave/Tide record sent exactly once; gate failures send nothing; every adapter/formatter exception contained.
8. `SharedInputModel` caps (360/30/60/600) and thread-safety; dashboards bind only to the model; `/api/state` has no raw messages.
9. Dashboards match section 6 (colors, geometry, strings) and refresh at 1 s.
10. Shutdown order and 15 s adapter grace; closing the window stops web server and readers.

### 9.7 Conflicts between code and documentation (owner decisions may be needed)
| # | Document statement | Code/evidence | Resolution used here |
|---|---|---|---|
| 1 | `SPEC.md` §2.3/§36/§41: Wave/Tide not wired or sent | `rtdatalogger_service._tick_wave_tide` implemented; TEST rows confirmed (ticket Findings) | Code/ticket findings |
| 2 | `Ticket-TideWave-02` header: "no TEST send yet" | Findings section: Wave 16:47:53 and Tide 16:49:14 confirmed by owner | Findings; header stale. **Owner: close or keep OPEN until buffer recovery is verified?** |
| 3 | `SPEC.md` §12: `MetMinuteCollector.take()` not scheduled | `_tick_met` runs it every 60 s | Code |
| 4 | `decisions.md` ADR-007 (Hmax only for 730D), ADR-008 (RTDataLogger deferred) | Hmax recomputed for MidasDWR (TideWave-01A); RTDataLogger implemented | Code; ADRs historical |
| 5 | INI `[AMOL]` comment "Loaded into settings but not used yet" | consumed by service/gate/adapter | Code |
| 6 | INI `Mode` comment "development=localhost, test_site=LAN" | launcher binds `$METRTGEN2_WEB_BIND_ADDRESS` (default 0.0.0.0); INI bind ignored | Code |
| 7 | INI `Motion_Source` "Disabled until DataSource is set"; SPEC default NONE | shipped `DataSource = FILE` replay | Code |
| 8 | Pressure constant 0.0065 (brief) | 0.00665 in code and tests | Code |
| 9 | SPEC test totals 176/262/290 | 308 discovered at HEAD | Count above |
| 10 | SPEC §10 says RTDataLogger settings live in a separate config | `[RTDataLogger]` section in the Gen2 INI (absent in shipped file) | Code |
| 11 | Dashboard stylistic docs name Streamlit/Plotly (`dashboard.py`) | Active UIs are PySide6 + stdlib HTTP; `dashboard.py` dead | Code |
| 12 | Motion statistics "one-minute window" (SPEC 22.5) | `take_motion_minute` never called | Code; owner decision whether to schedule it (needed for LogMotion) |
| 13 | `.gitignore` ignores `data/`, `captures/`, `db_ref`, tests evidence | Files tracked from earlier commits; `data\RMYoung_2.txt` untracked | Repository hygiene; owner decision |

### 9.8 Genuine unresolved gaps (UNKNOWN; do not guess)
Reconstruction-blocking for *delivery fidelity* only (core acquisition/processing/dashboards are specified):
1. **DLL internals**: the HTTP/auth wire contract of `MetoApiService` and `host.config` values are not documented here; the DLL package itself is required (not reproducible from text).
2. Wave/Tide **buffer recovery** root cause (attempt 1 failed) and Tide recovery; live DWR delivery run.
3. **Motion delivery**: no service wiring, no scheduler for `take_motion_minute`, no `TBLMOTION` schema/TEST evidence; whether local-time stamps are correct for DB (all payload times are local time at logging).
Non-blocking:
4. RM Young hardware/translator identity, field units (`[VERIFY]` in INI), date-format ambiguity, whether real PORT data match the replay record.
5. Barometric source for Wave/Tide (calibrated Gen2 pressure used; LabVIEW source unverified); `WaterLevelCorrection` per site; vertical datum.
6. AWAC: direction frame/toward-from, clock timezone, odd-N fill byte; PORT live validation.
7. MidasDWR live PORT framing; `.dsp` matrices.
8. TSS1: exact rate, axis signs, heave semantics, `Settled=False` behavior; CAP437 Port/Starboard mapping.
9. `%d` rounding vs LabVIEW for directions (DB holds integers only); duplicate behavior after lost acknowledgement; same-second PK collisions.
10. Gen2 minute alignment vs legacy (Gen2 ticks 60 s from worker start; legacy alignment unverified).
11. Dashboard fidelity: reference images for Current/Motion "Example-2/3" and neighbor screens were not all inspected; pixel-level identity is not verified (sections 6.A/6.B list their own gaps).
12. Missing declared dependency (`pythonnet`), untracked fixture `data\RMYoung_2.txt`, unstaged DLL folder.

### 9.9 Ticket traceability
Tickets 00-06 (RTDataLogger baseline → Current) CLOSED; Motion-00..04, 06 CLOSED (06 partial), Motion-05 legacy (EM3000 closed, SPBIN3 blocked/out of scope); TideWave-00 CLOSED; TideWave-01 CLOSED with gaps; 01A/01B/01C CLOSED; TideWave-02 OPEN (implemented, TEST fixture delivery confirmed, recovery unverified).

### 9.10 Reconstruction readiness
| Subsystem | Readiness for an agent using only this document | Basis |
|---|---|---|
| Configuration loader and key semantics | HIGH | Algorithm, defaults, validation, consumers traced |
| RM Young pipeline + minute summary | HIGH | Parser, formulas and golden numbers; units UNKNOWN |
| AWAC pipeline | HIGH | Offsets, checksum, framing, real golden table |
| MidasDWR pipeline | HIGH | State machine, formulas, goldens; live framing unverified |
| TSS1 pipeline and statistics | HIGH | Regex, framing, formulas, goldens |
| SharedInputModel, readers, lifecycle | HIGH | |
| Payload formatters | HIGH | Exact strings, legacy rows |
| RTDataLogger hosting/service/gate | MEDIUM-HIGH | Logic fully specified; requires the legacy DLL package and its config/secrets (outside this text) |
| Dashboards | MEDIUM-HIGH | 6.A/6.B give constants, geometry and strings extracted from code; pixel parity not machine-verified |
| Motion delivery | LOW | Not implemented; schema unknown |
Overall: the active core (acquisition → processing → model → dashboards → formatted payloads) is reconstructable from this document with the stated gaps; end-to-end database delivery depends on the proprietary legacy DLL and is verified only for Met, Current and (fixture) Wave/Tide.
