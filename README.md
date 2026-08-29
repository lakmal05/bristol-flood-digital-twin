# Bristol AI Geospatial Flood Digital Twin — V3.3.2 Hardened

MSc Data Science research prototype for Bristol urban-flood situational awareness, simulation and lower-flood-exposure decision support.

## Fastest way to run it

From the project root:

```bash
python launch.py
```

That single launcher:

1. creates the lightweight backend virtual environment if needed;
2. installs only FastAPI runtime packages on first run;
3. starts FastAPI on `127.0.0.1:8000`;
4. waits until `/api/health` returns HTTP 200;
5. installs frontend packages only if needed;
6. starts Vite on `127.0.0.1:5173`;
7. opens the browser.

This fixes the recurring Vite error:

```text
ECONNREFUSED 127.0.0.1:8000
```

because the frontend is no longer allowed to start before FastAPI is healthy.

Windows double-click/Command Prompt:

```bat
run_windows.bat
```

Git Bash:

```bash
./run_project_gitbash.sh
```


## V3.3.2 missing-weather hardening

V3.3.2 fixes a backend 500 that could occur when a live weather provider failed and strict-real-data mode correctly returned `null` values.

The old failure path was:

```text
Open-Meteo unavailable
        ↓
precipitation = null
        ↓
float(None)
        ↓
HTTP 500
```

V3.3.2 now separates **numerical defaults** from **data availability**:

```text
weather unavailable
        ↓
safe numeric boundary conversion
        ↓
model_status = degraded_missing_weather
confidence <= 10
weather_input_available = false
        ↓
dashboard remains available
```

A missing live observation is therefore not presented as a genuine zero-rain observation.

The regression suite includes both:
- the exact missing-weather case;
- a complete public-provider failure case.

## Important: stop old backend versions

V3.3.2 verifies the backend version before the frontend starts. If an old V3.3/V3.3.1 backend is still running on port `8000`, the launcher stops with a clear instruction rather than silently connecting the new frontend to old backend code.

## Why V3.3 is leaner

The normal application no longer installs the full ML research stack.

### Backend runtime

`backend/requirements.txt` contains only:

- FastAPI;
- Uvicorn;
- HTTPX;
- Pydantic.

### Research environment

Heavy research packages are isolated in:

```text
research/requirements.txt
```

Install them only when running the historical ML experiment:

```bash
python -m pip install -r research/requirements.txt
```

The V3.2 Leaflet/React-Leaflet dependencies and unused old UI components were also removed because the main map is now MapLibre GL.

## Research status

This is an **academic research artefact**, not an operational warning, evacuation or emergency-navigation service.

Default live configuration:

```text
LIVE_DATA=true
STRICT_REAL_DATA=true
```

A failed live provider is labelled unavailable. The application does not silently manufacture live observations.

Explicit offline/demo mode:

```text
LIVE_DATA=false
```

Demo/fallback values are labelled accordingly.

## Main V3.3 contribution

V3.3 frames the artefact as an:

> **evidence-aware, failure-aware geospatial digital twin**

The distinctive workflow is:

```text
official / observed / forecast / mapped public evidence
                         ↓
               provenance-aware state
                         ↓
             explainable Bristol risk
                         ↓
         scenario + uncertainty analysis
                         ↓
          lower-risk destination ranking
                         ↓
          road-route exposure comparison
                         ↓
            personalised decision support
                         ↓
              Decision Passport export
```

The contribution is the auditable integration, not a claim that a new flood equation has been invented.

## Decision Passport

After using **USE MY CURRENT LOCATION**, the user can export a JSON Decision Passport.

API:

```text
GET /api/decision-passport
```

The passport records:

- scenario and future horizon;
- request-scoped location;
- city risk state;
- selected route and alternatives;
- route score components;
- source-health state;
- official/observed/forecast/mapped/modelled evidence classes;
- model formulas;
- claim boundaries.

This gives a reproducible explanation of **why** a route/destination was recommended.

## V3.3 feature set

### Geospatial command centre

- MapLibre GL Bristol map;
- 2D / tilted 3D-style view;
- satellite-imagery / dark basemap switching;
- official Environment Agency warning geometry;
- separate project model-risk polygons;
- lower-risk candidate areas;
- current-location marker;
- road-route overlay;
- mapped bus routes/stops;
- hospitals, fire stations, police;
- river-level and rainfall monitoring points.

### Data integration

- Open-Meteo current/forecast weather;
- Open-Meteo historical weather;
- Open-Meteo ensemble precipitation uncertainty;
- Open-Meteo elevation / Copernicus DEM GLO-90;
- Environment Agency warnings and official flood areas;
- Environment Agency river levels;
- Environment Agency rainfall observations;
- OpenStreetMap / Overpass infrastructure and transport;
- DfT NaPTAN Bristol transport reference fallback;
- Copernicus Data Space Sentinel-1 catalogue metadata;
- OSRM road-network candidates.

### Transport resilience

Transport attempts:

1. OpenStreetMap Overpass primary;
2. secondary Overpass provider;
3. DfT NaPTAN Bristol bus-stop reference;
4. last-success real-data CSV/JSON cache;
5. explicit unavailable state in strict live mode.

Stale real data is shown as `STALE CACHE`, not live.

### Data Science

- transparent 0–100 hybrid zone-risk model;
- exact contribution-level explainability;
- normal/heavy-storm/river-surge/road-disruption/compound scenarios;
- 0–12 hour horizon;
- historical replay;
- ensemble rainfall uncertainty;
- persistence baseline;
- rainfall-threshold baseline;
- logistic-regression baseline;
- Random Forest;
- chronological temporal holdout;
- ROC-AUC;
- PR-AUC;
- precision/recall/F1;
- Brier score;
- calibration;
- confusion matrix;
- feature importance;
- ablation study.

### Evaluation

- automated pytest suite;
- deterministic scenario benchmark;
- alert-only baseline comparator;
- live-provider validation script;
- historical predictive experiment;
- usability-evaluation template;
- Research/Viva model card and claim boundaries.

## Manual backend/frontend workflow

You normally do **not** need this because `python launch.py` is safer.

Backend first:

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Confirm:

```text
http://127.0.0.1:8000/api/health
```

Only after that succeeds:

```bash
cd frontend
npm install
npm run dev
```

`npm run dev` now performs its own backend health check and refuses to start if FastAPI is unavailable, rather than producing repeated proxy errors.

Frontend:

```text
http://127.0.0.1:5173
```

Swagger:

```text
http://127.0.0.1:8000/docs
```

## Automated tests

Install test dependencies:

```bash
cd backend
source .venv/Scripts/activate
python -m pip install -r requirements-dev.txt
cd ..
```

Run:

```bash
PYTHONPATH=backend LIVE_DATA=false STRICT_REAL_DATA=true pytest -q
python research/evaluate_scenarios.py
```

## Historical predictive evaluation

Install research packages:

```bash
python -m pip install -r research/requirements.txt
```

Run:

```bash
python research/train_historical_model.py \
  --start 2023-01-01 \
  --end 2025-12-31
```

Do not claim predictive accuracy until the generated temporal-holdout outputs have been inspected and reported.

## Live-source validation

Run the backend in strict live mode, then:

```bash
python research/validate_live_apis.py
```

Preserve the timestamped evidence in `research/outputs`.

## Principal API endpoints

```text
GET /api/health
GET /api/dashboard
GET /api/infrastructure
GET /api/transport
GET /api/safety-map
GET /api/safe-route
GET /api/safest-route-from-location
GET /api/decision-passport
GET /api/satellite
GET /api/official-flood-areas
GET /api/rainfall-observations
GET /api/forecast-uncertainty
GET /api/system-health
GET /api/model-card
GET /api/evaluation-results
GET /api/methodology
```

## Claim boundaries

### Official evidence
Environment Agency warning geometry/warning information is official public-source evidence.

### Forecast
Open-Meteo forecast and ensemble values are forecast products.

### Mapped/reference
OpenStreetMap and NaPTAN transport/infrastructure are mapped/reference data, not live vehicle tracking.

### Modelled
Risk polygons, lower-risk candidates, scenario outputs and route-exposure scores are project model outputs.

### Satellite
Sentinel-1 catalogue metadata shows scene availability. It is not satellite-confirmed flooding.

### Routing
The route is a **lower-modelled-flood-exposure candidate**, not guaranteed safe emergency navigation.

## Dissertation and viva guides

Read:

- `docs/UNIQUENESS_AND_VIVA_DEFENCE.md`
- `docs/LITERATURE_REVIEW_POSITIONING_V3_3.md`
- `docs/CONCLUSION_POSITIONING_V3_3.md`
- `docs/MARKING_STRATEGY.md`
- `docs/SUBMISSION_CHECKLIST.md`
- `docs/VIVA_DEMO_SCRIPT.md`
- `docs/PROPOSAL_ALIGNMENT.md`

## Before submission

The strongest remaining work is research evidence, not more decorative features:

1. run the historical ML experiment;
2. interpret baseline vs Random Forest performance;
3. report calibration and ablation;
4. run live-provider validation;
5. record failure cases;
6. conduct usability testing only under the approved ethical process if included;
7. update the dissertation screenshots/version to V3.3;
8. rehearse the viva and understand every important technical choice.


## V3.3.2 Windows Node fix

If V3.3 previously showed:

```text
Error: spawn EINVAL
```

after:

```text
FastAPI health check passed
Starting Vite...
```

that was a Windows/Node child-process wrapper issue, not a backend failure.

V3.3.2 removes the nested `npm.cmd` spawn. `npm run dev` now starts Vite directly through Vite's JavaScript API.

Recommended:

```bash
python launch.py
```

Manual two-terminal workflow still works:

```bash
# Terminal 1
cd backend
source .venv/Scripts/activate
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2, only after /api/health works
cd frontend
npm install
npm run dev
```
