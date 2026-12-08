# Windows handover – RTDataLogger → AMOL integration

**Reader:** a coding agent working on the Windows machine.
**Goal:** run and verify the existing MetRTGen2 data-sending path, sensors → `RTDataLogger4.dll` → AMOL TEST web service → TEST database, on Windows. Keep the modernised UI as the baseline.
**Written:** 2026-12-09 on macOS, at commit `d25d3b7` or later. Everything here is built and tested **offline with a fake adapter**. This Gen2 code has never run with the real DLL.

---

## 1. Stop rules (read before anything else)

1. **Never PROD.** The gate allows exactly one TEST host and has no override. Do not add PROD to anything.
2. **No send without approval.** A TEST send (or a buffer-recovery send) needs the owner's exact phrase, bound to type and location, for example `I APPROVE ONE TEST SEND OF WAVE TO TEST LOCATION 900`. One approval = one send of one type. Motion sends are refused.
3. **Reuse the DLL.** Do not re-implement auth, the API, buffering or retry in Python (ADR, SPEC §2.7 and §8.1). Python keeps no queue and never retries; buffering is the DLL's job.
4. **The real TEST host never goes into git.** Use `<REAL_TEST_HOST>` in text. This file is at the repo root, so the `maskurl` filter does **not** protect it. Only `config/*.ini`, `congfit/*.txt` and `docs/*.md` are masked.
5. **Never commit** `PROGRESS_LOG.md`, `tickets/`, `config/local.ini`, `RTDataLogger/`, `RTDataLogger_LogFiles/` or `RawData/`. All of these are git-ignored; keep it that way.
6. Do not override `git config user.name/email`, do not use `--author`, and do not add Co-Authored-By lines.
7. If a step fails and the fix is not obvious, stop and report with evidence. Do not guess at the DLL or the server.

## 2. The modern UI is the baseline (owner goal)

The rebuilt UI is the baseline for all further integration. You build under it and onto it. You do not redesign or replace it.

| Part | Where | Rule |
|---|---|---|
| Web Modern app, `/` | `src/web_modern.py` (Overview, Weather, Waves & Tide, Current, Motion) | Frozen. No layout, look or wording change unless the owner asks; every UI change gets one owner screenshot review |
| Desktop app | `src/pyside_dashboard.py` (tabs embed the web Modern pages through Qt WebEngine) | Same rule |
| Classic web `/classic`, Phase 1 desktop pages | `src/web_dashboard.py` `WEB_DASHBOARD_HTML`, `*_widgets.py` | Legacy. Do not build new features on them |
| HTTP data contract | `/api/modern`, `/api/history/3h\|24h`, `/api/state`; documented in `docs/PHASE3_DESIGN.md` §8.2 | **Add fields only. Never rename or remove fields**, and keep the column order of the history rows |

When integration needs to show status (RTDataLogger state, buffer):
- Add **new** `/api/modern` fields, e.g. an `rtdatalogger` object with `state` and `last_error`.
- Show them in the existing patterns: the `#health` chip row on the Overview, and the desktop status bar slots that now read the fixed text `RTDataLogger: N/A` / `Buffer: N/A` (`src/pyside_dashboard.py:109`).
- **Propose this to the owner before building.**

Regression guard: `tests/test_web_modern.py` and the other UI render tests must stay green.

## 3. Read first

1. `docs/SPEC.md` §8 "Data transmission (RTDataLogger)" (around line 1489): DLL architecture, pythonnet hosting, exact payload formats, gate, buffer and recovery, DB mapping.
2. `docs/WINDOWS_HANDOFF.md` §0 (real host setup and mask filter), §1 (environment), §3 (RTDataLogger checklist).
3. `docs/RECONSTRUCTION_STATUS.md` §5 (open owner decisions), §6 (known gaps).
4. Section 7 of this file: where SPEC §8 and this repo differ.

## 4. Architecture map

```
sensor readers ──► SharedInputModel ──► web/desktop UI (/api/modern …)
        │                 │
        │ observe()       │ snapshot() each 60 s tick
        ▼                 ▼
AcquisitionRuntime ──► RtDataLoggerService ──► gate (TestMode 0) ──► RtDataLoggerAdapter ──► RTDataLogger4.dll ──► AMOL TEST
                                  └── TestMode 1: _TestModeFileSink (Python files, no DLL, no network)
```

| File | Role |
|---|---|
| `src/acquisition_runtime.py` | Builds `RtDataLoggerService` when `[RTDataLogger] Enabled=1` and TestMode ∈ {0,1}. Calls `start`/`stop`/`observe` through `_rtdatalogger_call`, which logs and swallows every error, so sending never breaks acquisition |
| `src/rtdatalogger_service.py` | Worker thread. Runs the gate (TestMode 0 only), starts the adapter, then a 60 s tick: Met (skipped when the minute is empty), Current (new profile only), Wave (only if `verify_wave` passes) and Tide (finite Depth). States `OFF, STARTING, RUNNING, BLOCKED, FAILED, STOPPED`. One invoke per record, no retry |
| `src/rtdatalogger_gate.py` | Fail-closed checks: allowed host from `config/local.ini` `[RTDataLogger] AllowedTestHost` or env `METRTGEN2_RTDL_TEST_HOST`; https only, port 443 or none, no path, query or user info; TestMode 0; version ≥ 4.0.0.0; LocationID > 0; MetOceanRT client GUID; DLL and `host.config` present; LoggingDir writable |
| `src/rtdatalogger_host.py` | pythonnet `netfx`, `APP_CONFIG_FILE` = `host.config` before System.Configuration, `AssemblyResolve` from the DLL folder, TLS 1.2, loads `Chevron.MetOcean.LogData` |
| `src/rtdatalogger_adapter.py` | Never raises. Sets properties in this order: WebSvcURL, ClientID, LocationID, LoggingMode, MetOceanVersion, LoggingDir (last). `invoke` → bool; `stop` waits a 15 s grace after the last invoke, then calls `Dispose` |
| `src/rtdatalogger_{met,current,wavetide,motion}_payload.py`, `rtdatalogger_version.py` | Exact datagrams (SPEC §8.3). Motion is formatter only |
| `src/met_minute_collector.py` | Collects weather records between Met ticks |
| `src/message_logger.py` | `<CaptureDirectory>/raw-messages.ndjson`; transport events `rtdatalogger_blocked` / `rtdatalogger_error` |
| Tests | `tests/test_rtdatalogger_{adapter,gate,payloads,service}.py` (+ runtime tests in `test_acquisition_runtime.py`) |

## 5. Configuration

The shipped INIs have **no** `[RTDataLogger]` section, so sending is off by default. Add it on the Windows machine only.

| File / section | Key | Value for TEST |
|---|---|---|
| `config\metrtgen2.ini` `[AMOL]` | `TestMode` | `0` web service (gated) · `1` Python daily files · `2` off |
| | `LoggingMode` | `5` (Trace) while integrating |
| | `MetOceanVersion` | `4.0.0.0` (lower is refused) |
| | `LocationID` | `900` (TEST location) |
| | `WebSvcURL` | `https://<REAL_TEST_HOST>` (shows as `api-test.example.invalid` until the mask filter is set) |
| `config\metrtgen2.ini` `[RTDataLogger]` | `Enabled` | `1` |
| | `DllFolder` | `RTDataLogger` |
| | `LoggingDir` | `RTDataLogger_LogFiles` |
| `config\local.ini` (git-ignored) `[RTDataLogger]` | `AllowedTestHost` | `<REAL_TEST_HOST>`. Missing or empty ⇒ BLOCKED |

For runs without hardware, set `METRTGEN2_CONFIG=config\metrtgen2_demo.ini`; add the same `[RTDataLogger]` section there.

## 6. Integration steps (in order, each with evidence)

Do `docs/WINDOWS_HANDOFF.md` §0–§1 first (local.ini, mask filter, venv with `pip install -e .[windows]`).

| # | Step | Pass evidence |
|---|---|---|
| a | Offline suite: `set PYTHONPATH=src;tests`, `set QT_QPA_PLATFORM=offscreen`, `.venv\Scripts\python -m unittest discover -s tests -t tests` | All OK, 1 expected failure (spec typo) |
| b | Stage the DLL folder `RTDataLogger\` (`RTDataLogger4.dll`, its dependencies, `host.config`), then `Get-ChildItem RTDataLogger \| Unblock-File` | Files present and unblocked |
| c | In a short script, call `load_logdata_type("RTDataLogger")`, then `RtDataLoggerAdapter(...).start()` | Returns `True`; `LoggingDir` gets its version line; then `stop()` |
| d | Gate: real config → PASS; a non-TEST URL → `BLOCKED` with an `rtdatalogger_blocked` event, acquisition still running (S6) | Gate reasons list, ndjson event |
| e | S5: `TestMode=1` → `RTDataLogger_LogFiles\<yymmdd>_MetData.txt` / `_CurrentData.txt` / `_WaveData.txt` / `_TideData.txt` | Format and CRLF match a legacy `261105_MetData.txt`; one line per Current bin |
| f | S7 dll-offline: drive the adapter directly with an unreachable `https://x.invalid` URL (the app's gate refuses it, by design) | `Buffer_<Type>.txt` holds `900,<payload>;`, nothing delivered |
| g | Security (open from the T10 audit): watch network traffic (Fiddler/netstat) while `LogData` is constructed and its properties are set | Only identity/Key Vault endpoints and `<REAL_TEST_HOST>` |
| h | **With approval only:** one TEST send per type (Met, Current, Wave, Tide) to location 900 | DLL log shows success **and** an owner DB query shows the rows (the DLL log alone is not proof) |
| i | **With approval only:** Wave/Tide buffer recovery (SPEC §8.5; Wave attempt 1 FAILED, Tide never run) | Buffer drained, rows in DB, no duplicates |
| j | Whole app: run `.venv\Scripts\python src\run_dashboard.py` with TestMode 0 | Service reaches `RUNNING`; ticks send; UI unchanged and still live |

## 7. SPEC §8 vs this repo

SPEC §8 is a transcript of the legacy project. Where it and this repo differ, **the code wins**. Do not edit `docs/SPEC.md` to match the code; record the difference here or in `docs/RECONSTRUCTION_STATUS.md`.

| SPEC §8 says | This repo |
|---|---|
| §8.4 gate host is a hard-coded `TEST_HOSTS` set | Since T35 the host comes from `config\local.ini` `AllowedTestHost` or env `METRTGEN2_RTDL_TEST_HOST`; not configured ⇒ BLOCKED |
| §8.7 test counts: adapter 12, gate 14, service 22 | adapter 8, gate 13, payloads 22, service 17 (`def test_` count) |
| §8.7 "TEST evidence": real DLL constructed, rows confirmed 2026-11-05/09, Wave/Tide 2026-12-03 | Produced by the **legacy** code. Gen2 has **no** real-DLL or TEST-send evidence yet. Steps c–j produce it |
| §8.7 harness `.github/skills/rtdatalogger-test` (`rtl.py`), `tests/test_rtdatalogger_test_skill.py` | Not in this repo. Use short scripts around `RtDataLoggerAdapter`; ask the owner if they want the harness ported |
| §8.3.6 TestMode 1 file output | Written by Python (`_TestModeFileSink`); the DLL is not loaded in mode 1, because the DLL has no files-only switch |
| §8.1–8.3, §8.5–8.6: formats, property order, 15 s grace, no retry, states, DB mapping | Match the code |

## 8. Known gaps – ask the owner before fixing

- **Motion delivery:** formatter only. `take_motion_minute` is not scheduled and the TBLMOTION schema is unknown (open decision #12).
- **Status on the UI:** service state and buffer are not shown anywhere (see §2 for how to add them).
- **Primary key collision:** (FK_LOCATION_ID, RECORD_TIME) has 1 s resolution; two records in the same local second collide, and the server's behaviour is unknown.
- **Misleading DLL log:** an auth failure on first use logs "successfully sent" but buffers the record. Check the buffer files or the DB, not the log text.
- **Duplicates after a lost acknowledgement:** unknown; there is no idempotency key.
- **Live ports:** RM Young, AWAC, MidasDWR and TSS1 are untested on real COM ports (`docs/WINDOWS_HANDOFF.md` §4).

## 9. Report back

- Update `docs/RECONSTRUCTION_STATUS.md`: criterion 7, S5 and S7 go from DEFERRED to PASS, or to an open issue with evidence (log excerpts, buffer file lines, DB query result counts; no host names).
- New decisions go to `docs/RECONSTRUCTION_STATUS.md` §5 as open owner items.
- Use small commits, one step or fix per commit, and keep the full suite green.
- If you change code: write the test first, make the smallest change, and do not touch the Modern UI without the owner (§2).
