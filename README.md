# MetOcean Weather View (MetRTGen2)

MetOcean real-time acquisition and dashboards. Four sensors (RM Young weather, AWAC current, MidasDWR wave/tide, TSS1 motion) feed:
- a desktop app (PySide6), and
- a web dashboard at http://localhost:8501 (`/` Modern, `/classic` legacy).

The data path to AMOL goes through the legacy RTDataLogger DLL. It is gated to the TEST host only.

The Modern UI is the baseline for further integration. See `Windows_handover.md`.

## Get the code on another machine

```
git clone https://github.com/BzBar/MetOceanWeatherView.git
cd MetOceanWeatherView
```

Later updates: `git pull`. Run the tests again after each pull.

## Windows setup (target machine)

Requirements: Windows 10/11 x64, 64-bit Python 3.11, .NET Framework 4.x.

1. **Create the environment**
   ```
   py -3.11 -m venv .venv
   .venv\Scripts\pip install -e .[windows]
   ```
2. **Run the tests**
   ```
   set PYTHONPATH=src;tests
   set QT_QPA_PLATFORM=offscreen
   .venv\Scripts\python -m unittest discover -s tests -t tests
   ```
   Expected result: all OK, with 1 expected failure (a known typo in the spec).
3. **Run the demo (no hardware needed)**
   ```
   set METRTGEN2_CONFIG=config\metrtgen2_demo.ini
   .venv\Scripts\python src\run_dashboard.py
   ```
   The desktop window opens and the web dashboard is at http://localhost:8501. To run on real sensors, leave `METRTGEN2_CONFIG` unset; the app then uses `config\metrtgen2.ini`.
4. **If the desktop Overview tab stays blank**, run `set QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu` and start the app again.

## Real TEST host (needed only for RTDataLogger sending)

The repository never contains the real AMOL TEST web-service host. In git, the INIs show the dummy `api-test.example.invalid`, so every send is **blocked** until you complete these steps on the machine. Get the real host from the owner, then:

1. `copy config\local.ini.example config\local.ini` and set `[RTDataLogger] AllowedTestHost = <REAL_TEST_HOST>`. This file is git-ignored.
2. Set up the local mask filter so the INIs show the real host, and so commits mask it again. The filter lives in `.git/config` only and is never pushed. Follow `docs/WINDOWS_HANDOFF.md` §0 exactly.

Never write the real host into code, tests, docs at the repo root, tickets or commit messages.

Sending is off by default. To turn it on, follow `Windows_handover.md` §5–§6. Every TEST send needs the owner's explicit approval, and PROD is never allowed.

## macOS (development)

```
./run_dash.sh                     # desktop + web on :8501
scripts/test.sh                   # test suite
```

## Documents

| File | What it covers |
|---|---|
| `Windows_handover.md` | Brief for the Windows agent: RTDataLogger → AMOL integration, UI baseline rules, steps, SPEC §8 delta |
| `docs/WINDOWS_HANDOFF.md` | Windows checklist: host setup, real captures, DLL staging, live COM ports |
| `docs/SPEC.md` | Full specification (transcript of the legacy project) |
| `docs/PHASE3_DESIGN.md` | Modern dashboards and the HTTP data interface (`/api/modern`, `/api/history/*`) |
| `docs/RECONSTRUCTION_STATUS.md` | Acceptance status and open owner decisions |
