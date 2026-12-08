# Phase 3 – Modern dashboards and MetOcean Overview (design decisions)

Agreed with the owner on 2026-12-06 (grilling rounds Q1–Q20, Q18 revised); built in T22–T34 (state on 2026-12-08 in §8, which is the handoff for the next agent). Phase 1 behaviour (SPEC) stays intact under `/classic`.

## 1. Scope
| Area | Decision |
|---|---|
| Surface | New **Modern web UI** at `/`. Verified Phase 1 pages move unchanged to `/classic`. Desktop app: "Open web dashboard" button, and (T34) a first, default **Overview** tab that embeds the web Overview (`/#embed`). |
| Users | Offshore operations first ("can we work now, what's the trend?"), shore monitoring second. |
| Screens | 1920×1080 first (Overview fits one screen, no scroll); good on laptop (≈1440×900); usable on tablet. |
| Tech | Zero new runtime dependencies: stdlib HTTP + inline SVG/JS, offline. A small vendored chart library only if a specific chart is too costly to hand-build (owner to approve). |
| Style | Light brand theme by default since T30 (owner), dark theme toggle (remembered in `localStorage`); brand colours as accents (navy `#0B2D71`, red `#E21836`, cyan `#009DD9`, amber `#FAAB18`, green `#769231`). |
| Units / time | Units unchanged (kts, m, hPa, °C, °). UTC first, local time second, e.g. `18:52 UTC (01:52 local)`. |

## 2. URL / API surface (deliberate deviation from SPEC 6.B §3, documented)
| Path | Content |
|---|---|
| `GET /` | Modern app (Overview · Weather · Waves & Tide · Current · Motion) |
| `GET /classic` | Phase 1 `WEB_DASHBOARD_HTML`, unchanged |
| `GET /api/state` | Phase 1 payload, unchanged (Classic depends on it) |
| `GET /api/modern` | Modern payload: `/api/state` content + per-source freshness thresholds and stale flags, location name, limit evaluation, pressure tendency |
| `GET /api/history/3h`, `/api/history/24h` | Weather trend series (and wave Hs/Hmax series) for the window |
Exact path matching, `Cache-Control: no-store`, no raw messages, everything else 404 – same rules as Phase 1.

## 3. Overview page content (priority order, one 1080p screen)
1. Header: `MetOcean Overview · <[AMOL] LocationName>` (fallback `MetRTGen2`), UTC + local clock, data-health chip `n/m sources live`, theme toggle.
2. **Limits strip**: one overall status (worst of all) + each limited value as `Wind 28/35 kts` with its colour.
3. **Wind**: speed, gust, direction for both anemometers; directions tagged **REL** (relative to vessel).
4. **Sea state**: Hs, Hmax, Tp, peak wave direction.
5. **Weather**: pressure + 3 h tendency, temperature, humidity.
6. **Tanker motion**: pitch, roll, heave now + CAP 437 maxima.
7. **Current / tide**: surface current speed + direction, water level.
8. **Trends**: wind speed + gust and Hs + Hmax; 3 h default, 24 h option.
9. **Data health**: status + age per source, greyed when stale.

## 4. Operational limits (one general set – not per operation)
```
[Operational_Limits]
AmberFraction     = 0.8
WindSpeedLimit    = 35    ; kts   [VERIFY]
WindGustLimit     = 40    ; kts   [VERIFY]
HsLimit           = 1.5   ; m     [VERIFY]
HmaxLimit         = 2.5   ; m     [VERIFY]
PitchLimit        = 3     ; deg   [VERIFY] tanker motion, |value|
RollLimit         = 3     ; deg   [VERIFY] tanker motion, |value|
HeaveLimit        = 2     ; m     [VERIFY] tanker motion, |value|
CurrentSpeedLimit = 1.5   ; kts   [VERIFY] surface level (optional key)
```
* Allowed keys: exactly the list above. Unknown key or non-positive limit → `ConfigurationError`. A missing key = that value is not checked. Missing section = no limits strip.
* Values checked: wind = **max of the two anemometers** (speed; gust likewise); Hs = `SigWaveHeight`, Hmax = `MaxWaveHeight` of the latest wave record; pitch/roll/heave = |latest motion|; current = surface rose speed.
* Status: **green** `< AmberFraction × limit`; **amber** `≥ AmberFraction × limit` and `< limit`; **red** `≥ limit`; **unknown (grey)** when the source is stale or the value is missing — never green without fresh data.
* Overall status = worst, ordered red > amber > unknown > green.
* No sound, no pop-ups, no email.

## 5. Freshness
Modern pages use each sensor's `FreshnessThresholdSeconds` (Met 5, Current 900, TideWave 1800, Motion 60 in the shipped INI). Classic keeps its hard-coded 10 s. Demo INI sets Met to 15 s; the shipped Met value (5 s = replay delay) is flagged for owner review.

## 6. History (server-side, in memory, lost on restart)
* Weather: one sample per ≥10 s of observation time, 24 h ring (8,640 samples): time, ws1, ws2, wg1, wg2, wd1, wd2, pressure, temperature, humidity.
* Wave/tide: existing 360-record histories. Current: existing 30 rows. Motion: existing 60 s.
* Pressure tendency over 3 h: Δ > +1.0 hPa rising, Δ < −1.0 hPa falling, else steady; Δ ≤ −3.0 hPa → amber "rapid fall"; < 3 h of data → "building…".
* Persistence to disk: out of scope (later).

## 7. Testing and review
Python unit tests (limits, history, config, API); node-run render tests for the Modern JS (same pattern as `tests/test_web_page.py`); permanent `config/metrtgen2_demo.ini` (all four sensors); one screenshot per ticket for owner review; stop for owner OK after each ticket. Tickets and the progress log are kept on the owner's machine only (not in git).

## 8. Current state and data interface (handoff, 2026-12-08)

### 8.1 What is built
| Part | State |
|---|---|
| Overview (`/`, `src/web_modern.py` `renderOverview`) | Rebuilt from the owner's wall-overview reference: 2 anemometer columns (compass, REL direction, 0–60 kts half dial with 25/30/40 bands, speed/gust boxes), barometer + 24 h pressure trend + 3 h tendency, temperature/humidity tubes + 24 h hourly rain bars, Hs/Hmax 24 h chart with limit lines, tide 24 h chart, current speed-vs-depth profile + rose stepping through depths, four timestamped summary tables, limits strip, per-source health line. Fits 1920×1080 without scroll. Owner: "very huge improvement". |
| Weather, Waves & Tide, Current, Motion tabs (`renderWeather` …) | First-draft layouts (T26–T29), **rejected by the owner**. To be rebuilt one tab at a time from the owner's desktop-tab reference screenshots (kept off git), one screenshot review per tab. |
| Desktop Overview tab (`pyside_dashboard.OverviewPage`) | `QWebEngineView` on `<LocalWebDashboard.address>/#embed`; embed mode hides the web tab bar and Classic link and forces the Overview; zoom = `min(w/1920, h/1080)` clamped 0.5–1.0. `AA_ShareOpenGLContexts` is set in `main()`; WebEngine is imported lazily; tests inject a stub view. |
| Demo | `config/metrtgen2_demo.ini`: all four sensors replay from `data/`, `[Demo] SeedHistoryHours = 24` seeds synthetic history (`src/demo_seed.py`) so every chart is full. Run: `METRTGEN2_CONFIG=config/metrtgen2_demo.ini .venv/bin/python src/run_dashboard.py`. |

### 8.2 HTTP data interface (what the pages read)
All JSON, exact paths, `Cache-Control: no-store`, no raw messages. Server: `src/web_dashboard.py` (`modern_payload`, `history_payload`, `_handler_type`); the Modern page polls `/api/modern` every 1 s and `/api/history/24h` every 10 s (Overview) / 30 s (Weather).

`GET /api/modern` top-level keys:
| Key | Content |
|---|---|
| `connection_status`, `data_age_seconds`, `last_update_time` | Met source status (Phase 1 fields) |
| `weather` | `wind_speed_1/2`, `wind_direction_1/2` (relative to vessel), `wind_gust_1/2`, `temperature`, `humidity`, `pressure`, `rainfall` (cumulative counter), `observed_time` |
| `wave_tide` | `status`, `error`, `age_seconds`, `last_update_time`, `latest_wave`, `latest_tide`, `wave_history`, `tide_history` (≤ 360 records each; parameter names in `parameter_definitions`) |
| `current` | `status`, `error`, `age_seconds`, `last_update_time`, `latest` (`bins` = per-depth profile, `rose` = surface/mid/deep levels), `history` (≤ 30 rows) |
| `motion` | `status`, `error`, `source_format`, `age_seconds`, `stale`, `freshness_threshold_seconds`, `latest` (pitch, roll, heave, sensor_settled), `logging_enabled`, `cap437`, `counts`, `statistics` (`window`, `last_minute`), `history` (60 s) |
| `tide_sensor_depth`, `parameter_definitions` | From config / `wave_tide.py` |
| `location_name` | `[AMOL] LocationName` |
| `freshness_seconds`, `stale` | Per source `met`, `wave_tide`, `current`, `motion` |
| `display` | `current_slice_seconds` (`[Operational_Display] CurrentSliceSeconds`, default 10) |
| `pressure_tendency` | `state` (rising/falling/steady/building), `delta_hpa`, `rapid_fall` |
| `limits` | `overall` + `items[]` (`key`, `label`, `unit`, `value`, `limit`, `status` green/amber/red/unknown); see §4 |

`GET /api/history/3h|24h` → `{"window_s", "weather", "wave"}`:
* `weather` rows (from `src/history.py` `WeatherHistory`, ≥ 10 s sampling, 24 h ring): `[t_epoch_s, ws1, ws2, wg1, wg2, wd1, wd2, pressure_hPa, temperature_C, humidity_pct, rainfall_cum]` – rainfall was appended last (11 columns), keep column order stable.
* `wave` rows: `[t_epoch_s, Hs_m, Hmax_m, Tp_s]` from the wave history.

### 8.3 Configuration added in Phase 3
`[Operational_Limits]` (§4), `[Operational_Display] CurrentSliceSeconds`, `[Demo] SeedHistoryHours` (demo INI only; 0/absent = off). Parsed in `src/config.py` (`OperationalLimits`, `DemoConfig`, display settings); unknown keys are errors.

### 8.4 Known gaps for the data-interface work
* History is in memory only (lost on restart); current history is only 30 rows, so a 24 h current trend needs a new ring like `WeatherHistory`.
* Rainfall hourly bars: a counter reset counts 0 for that step; a delta across a data gap goes to the first row after it.
* Current model keeps old error text after good data returns.
* Overview cosmetics open: pressure-trend and depth-profile axis text ≈ 10 px; last table title truncates at 1440×900.
* Barometer "weather words" and pressure trend arrows from the legacy display are not in the API.

### 8.5 Next steps (owner order)
1. Owner feedback round on the Overview (component by component), one batched change, one screenshot.
2. Rebuild Weather, then Waves & Tide, Current, Motion from the owner's references; reuse `_widgets_js()` instruments and the Overview building blocks (`chart2`, `rose`, depth profile, tables); rewrite the tab's node-render tests in `tests/test_web_modern.py` (`_tab` helper).
