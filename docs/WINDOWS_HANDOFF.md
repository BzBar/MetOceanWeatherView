# Windows handoff checklist

> RTDataLogger → AMOL integration brief for the Windows agent (stop rules, UI baseline, steps, SPEC §8 delta): `Windows_handover.md` at the repo root.

Everything below needs the original Windows machine, the legacy DLL package or the real captures. Do the steps in order; stop and record results in `docs/RECONSTRUCTION_STATUS.md`.

## 0. Real TEST host (kept out of git)
The repository never contains the real RTDataLogger TEST web-service host. In git, `config/*.ini`, `congfit/*.txt` and `docs/*.md` show the dummy `api-test.example.invalid`; the safety gate allows only the host named in the git-ignored `config/local.ini`. Ask the owner for the real host (`<REAL_TEST_HOST>` below). After cloning:
1. `copy config\local.ini.example config\local.ini` and set `[RTDataLogger] AllowedTestHost = <REAL_TEST_HOST>` (or set env `METRTGEN2_RTDL_TEST_HOST`). Missing/empty → the gate stays BLOCKED (fail closed).
2. Set up the local mask filter (stored in `.git/config` only, never pushed), then re-checkout so the INIs show the real host:
   ```
   git config filter.maskurl.clean  "sed 's/<REAL_TEST_HOST_ESCAPED>/api-test.example.invalid/g'"
   git config filter.maskurl.smudge "sed 's/api-test\.example\.invalid/<REAL_TEST_HOST>/g'"
   git config filter.maskurl.required true
   git rm --cached -r -q config congfit docs && git reset -q --hard
   ```
   (`<REAL_TEST_HOST_ESCAPED>` = the host with each `.` written as `\.`; Git for Windows ships `sed`.) Never commit the real host anywhere else, e.g. in code, tests, tickets or commit messages.

## 1. Environment
1. Windows 10/11 x64, 64-bit Python 3.11, .NET Framework 4.x.
2. `py -3.11 -m venv .venv` then `.venv\Scripts\pip install -e .[windows]` (pyserial, PySide6, pythonnet ≥3).
3. Run the suite: `set PYTHONPATH=src;tests` and `set QT_QPA_PLATFORM=offscreen`, then `.venv\Scripts\python -m unittest discover -s tests -t tests`. Expect all tests OK with 1 expected failure (spec typo); the count grows with each ticket.
4. Check fonts (Segoe UI present) and that `run_dash.sh`'s equivalent works: `.venv\Scripts\python src\run_dashboard.py`.
5. Desktop **Overview** tab (first tab) embeds the web Overview with Qt WebEngine (part of the PySide6 wheel). Check it renders on the Windows GPU/driver; if it stays blank, try `set QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu`. The web dashboard itself is at http://localhost:8501 (`/` Modern, `/classic` Phase 1).
6. All-sensors demo without hardware: `set METRTGEN2_CONFIG=config\metrtgen2_demo.ini` then run as above (replays `data\`, seeds 24 h synthetic history).

## 2. Replace synthetic fixtures with real captures, re-run goldens
| File | Real content expected | Check |
|---|---|---|
| `data\RMYoung_2.txt` | real replay (create from `data\RMYoung.txt` if untracked) | S1 pressure 1018.52…, ws2 0.0 |
| `data\AWAC_BELQ_bin_can_run.txt` | 54,419 bytes, 31 valid frames; golden frame at offset 16,045, second at 37,972 | 30-bin table, grid, rose, 5050 skip |
| `data\MidasDWR_261102102133_SVF.txt` | 7,652 lines | 14 wave + 16 tide per pass; BLOCK_A/TIDE_A goldens |
| `captures\sensor_TTS_DMS-25.bin` | 1,999,750 bytes, 74,062 valid records | first-40-lines statistics golden |
| `db_ref\TBLWAVE_top20.txt`, `TBLTIDE_top20.txt` | legacy DB rows | all 40 rows round-trip through the formatters |

Keep the synthetic fixtures under a different name if the Mac tests should keep running.

## 3. RTDataLogger (TEST only, owner approval required for any send)
1. Stage the DLL folder (`ticket01_stage.ps1` steps): `RTDataLogger4.dll`, dependencies and `host.config` into `RTDataLogger\`; `Get-ChildItem RTDataLogger | Unblock-File`.
2. Add to `config\metrtgen2.ini`: `[RTDataLogger]` `Enabled=1`, `DllFolder=RTDataLogger`, `LoggingDir=RTDataLogger_LogFiles`. Keep `[AMOL] WebSvcURL` = `https://<REAL_TEST_HOST>` only, and the same host in `config\local.ini` (§0).
3. Verify `load_logdata_type`: AssemblyResolve redirects, `APP_CONFIG_FILE` set before `System.Configuration`, TLS 1.2, nested `enumLogMode`; `RtDataLoggerAdapter.start()` returns True and properties are set in order.
4. **Security check (open from T10 audit):** watch network traffic (e.g. Fiddler/netstat) while the `LogData` constructor runs and properties are set; confirm the DLL and `host.config` (ida:* settings, Key Vault) contact nothing except identity/Key Vault endpoints and the gated `WebSvcURL`.
5. **S5:** `[AMOL] TestMode=1` → `<LoggingDir>\<yymmdd>_MetData.txt` / `_CurrentData.txt` lines; compare with a legacy `261105_MetData.txt` file (format, CRLF, one line per Current bin). Note: Gen2 writes these files in Python, not through the DLL.
6. **S7 (dll-offline):** the gate correctly refuses any non-TEST host, so the app itself cannot run S7. Drive the adapter directly (the legacy rtl `dll-offline` stage, or a short script calling `RtDataLoggerAdapter` with an unreachable `.invalid` URL) and confirm `Buffer_<Type>.txt` contains `900,<payload>;` and nothing is delivered.
7. Only with the owner's exact approval phrase: one TEST send per type to location 900, then confirm rows in the TEST DB.
8. Re-try Wave/Tide buffer recovery (SPEC 8.5, attempt 1 failed).

## 4. Live ports
1. RM Young COM3 9600 8N1, AWAC COM3 115200, MidasDWR COM4 19200, TSS1 COM5 9600: switch one section at a time to `DataSource=PORT`; confirm status `connected`, data on both dashboards, and raw logs under `RawData\`.
2. Check whether a second app instance can bind port 8501 (`allow_reuse_address` on Windows; T11 audit).

## 5. Data interface for later work
The HTTP API the pages use (`/api/state`, `/api/modern`, `/api/history/3h|24h`), its fields and the Phase 3 config sections are documented in `docs/PHASE3_DESIGN.md` §8. Re-check them on Windows with real ports (field values, freshness, stale flags) before building on them.

## 6. Sign-off
Update the status table: every DEFERRED item becomes PASS or an open issue with evidence.
