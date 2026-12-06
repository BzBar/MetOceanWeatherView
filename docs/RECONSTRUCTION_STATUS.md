# MetRTGen2 reconstruction – status (T20)

Built on macOS from `docs/SPEC.md` (transcribed from the 55 photos in `current_spec/`), tickets T01–T19.
Suite: `scripts/test.sh` → **333 tests, OK, 1 expected failure, 0 skipped** (Python 3.11, PySide6 offscreen).
Run: `./run_dash.sh` (desktop window + web on http://localhost:8501).

Legend: **PASS** = verified against SPEC goldens/behaviour · **PASS-synthetic** = verified, but fixtures were built from SPEC goldens instead of the real captures · **DEFERRED** = needs Windows, the real DLL or real captures (see `WINDOWS_HANDOFF.md`).

## 1. Acceptance criteria (SPEC 9.6)

| # | Criterion | Result | Evidence |
|---|---|---|---|
| 1 | Config loader: shipped INI + 3 `congfit` samples; rejects invalid values | PASS | `test_config.py` (32), `test_legacy_config.py` (5). Legacy sample has no `[System]` → loaded with one added; raw file rejection asserted |
| 2 | RM Young parse/calibration 1e-9, pressure 1e-3 | PASS (1 spec typo) | `test_rm_young_*`, `test_met_minute.py`. `1006→1002.1238` is inconsistent in the spec itself (formula gives that for 1000); kept as `expectedFailure` |
| 3 | AWAC real frame (time, temp, 30 bins, grid, rose), checksum 5050, skip defective frame | PASS-synthetic | `test_current_adcp.py` (22). Frame solved from the golden table; cells-start bytes equal the spec's real bytes |
| 4 | MidasDWR to 1e-9, `verify_wave`, 14 wave + 16 tide per real pass | PASS-synthetic / count DEFERRED | `test_wave_tide.py` (21). 14+16 needs the real 7,652-line capture |
| 5 | TSS1 goldens, statistics/history/CAP 437 | PASS-synthetic | `test_motion.py`, `test_motion_view.py`. Regex space after the hex field restored (lost at a line wrap in the photo) |
| 6 | Four payload formatters exact, NULL rules, version refusal | PASS | `test_rtdatalogger_payloads.py` (22) incl. legacy Met line and real Wave/Tide DB rows |
| 7 | Service cadence and containment; gate failures send nothing | PASS (fake adapter) | `test_rtdatalogger_service.py` (17), `test_rtdatalogger_gate.py`; security audit passed |
| 8 | Model caps 360/30/60/600, thread safety, no raw in `/api/state` | PASS | `test_shared_model.py`, `test_motion.py`, `test_web_dashboard.py` |
| 9 | Dashboards match section 6, 1 s refresh | PASS (visual, not pixel) | `test_web_page.py` (node-executed render tests), desktop `test_*_dashboard.py`; screenshots reviewed per page |
| 10 | Shutdown order and 15 s adapter grace | PASS | `test_start_and_stop_order`, window close order test, adapter grace test, T19 whole-app smoke run |

## 2. Offline scenarios (SPEC 9.5)

| # | Scenario | Result | Test |
|---|---|---|---|
| S1 | Shipped INI, weather golden, pressure 1018.52…, ws2 0.0; tabs Met/Current/Motion | PASS-synthetic | `test_s1_weather_golden_record`; tab list confirmed in the T15/T19 smoke runs |
| S2 | AWAC replay first grid row `('11m','0.4kts','126°')` | PASS-synthetic | `test_s2_current_first_grid_row` |
| S3 | TSS1 replay first record + rejected ≥1 | PASS-synthetic | `test_s3_motion_first_record` |
| S4 | MidasDWR replay, first wave = BLOCK_A | PASS-synthetic (14+16 count DEFERRED) | `test_s4_wave_without_weather_uses_zero_baro` |
| S5 | TestMode 1 daily files | PASS (Python sink) / legacy format check DEFERRED | `test_s5_default_factory_writes_daily_files_without_gate_or_network` |
| S6 | Non-TEST URL → BLOCKED, event, acquisition unaffected | PASS | `test_s6_*` (service + runtime) |
| S7 | Unreachable host with the real DLL → `Buffer_<Type>.txt` | DEFERRED | needs RTDataLogger4.dll on Windows |
| S8 | Weather file removed → status error, no retry, web still answers | PASS | `test_s8_missing_weather_file_errors_without_retry` |

## 3. Deviations from the original and choices where the spec was silent

* **TestMode 1** is a Python file writer (no DLL, no network, no gate). The DLL has no "files only" switch, so loading it in mode 1 would send without the gate (hard constraint 4). Owner can override.
* **Replay pacing** uses interruptible `Event.wait` instead of `sleep` (stop is immediate); degenerate replay files no longer spin the CPU (T08 audit fix).
* **Gate** turns malformed URLs and gate exceptions into BLOCKED + `rtdatalogger_blocked` (T10 audit fix).
* **Spec text fixes:** pressure golden `1006→1002.1238` (kept as expectedFailure); TSS1 regex missing space; DepthSD golden extra digit (2e-18, harmless).
* **Unspecified geometry** (label/tick positions, needle tails, rose draw order, heave-tank size) chosen by the implementer; pixel parity with the original is not verified.
* **Fonts:** Segoe UI is kept in code; macOS substitutes a fallback font.
* **Web routes (Phase 3, T22):** `/` now serves the Modern app shell and the verified Phase 1 page moved unchanged to `/classic`; new `/api/modern` added. This deliberately deviates from SPEC 6.B §3 (`/` = Classic). `/api/state` is unchanged. See `docs/PHASE3_DESIGN.md` §2.
* **Extra:** `pythonnet` declared as optional extra `.[windows]` (undeclared in the original).

## 4. Open low issues (not fixed by design of the review rules)

* Reader timing tests have ~150 ms margins (may flake on slow CI) – T08.
* TestMode 1 file date uses a separate `now()` (midnight edge) – T10.
* Web: `stop()` before `start()` hangs; no handler socket timeout; reader error text (may include paths) shown on the LAN page per spec; `//api/state` folds to `/api/state`; payload exception → empty reply – T11.
* Current model keeps an old error text after good data returns – T08 note.
* Desktop cosmetics: tide gauge surface label overlaps "Chart Datum" near 0; current rose "S" overlaps caption; Motion card labels show grey strips (inherit window background per spec stylesheet).
* Desktop "Updated" in the status bar is local time (spec: `.astimezone()`), while page headers show UTC – as specified.

## 5. Owner decisions still open (SPEC 9.7)

* #2 TideWave-02: close, or keep open until Wave/Tide buffer recovery is verified on Windows?
* #12 Schedule `take_motion_minute` (needed before any Motion delivery)?
* #13 Repository hygiene: here `data/`, `captures/` are tracked (synthetic fixtures); real captures should replace them on Windows.
* TestMode 1 design (section 3 above).

## 6. Known gaps (SPEC 9.8, unchanged)

DLL wire/auth contract; Wave/Tide buffer recovery; Motion delivery (no wiring, no TBLMOTION schema); RM Young units and hardware; Wave/Tide barometric source and datum; AWAC frame/timezone; MidasDWR live PORT framing; TSS1 axis signs; `%d` rounding vs LabVIEW (Python `round()` used; no golden distinguishes); minute alignment; pixel-level dashboard fidelity.
