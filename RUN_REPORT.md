# V3.3.2 verification report

V3.3.2 is the hardened continuation of the V3.3 command-centre artefact.

## Exact crash fixed

The reported backend traceback ended in `build_dashboard()` while converting precipitation:

```text
rain_now = float(...)
```

When strict live mode returned missing Open-Meteo values as `None`, `float(None)` raised `TypeError`.

V3.3.2 fixes that boundary condition and explicitly marks the model degraded when weather inputs are absent.

## Verification completed in the packaging environment

- Python compilation: **PASS**
- Automated pytest suite: **19/19 passed**
- Exact unavailable-weather regression test: **PASS**
- Complete live-provider failure resilience test: **PASS**
- Scenario benchmark: **720 cases**
- Rainfall monotonicity consistency: **1.0**
- Frontend JavaScript/JSX parser validation: **PASS**
- Frontend source files parsed: **8**
- `start-dev.mjs` Node syntax: **PASS**
- Frontend backend-health guard: **PASS**
- Offline FastAPI smoke endpoints: **14 HTTP 200**
- Application/API version: **3.3.2**
- Dashboard zones: **8**
- Decision Passport evidence stages: **8**
- Current-location route workflow in explicit demo verification: **route_selected**

## Smoke-tested API endpoints

- `/api/health`
- `/api/dashboard`
- `/api/transport`
- `/api/safety-map`
- `/api/safest-route-from-location`
- `/api/decision-passport`
- `/api/satellite`
- `/api/methodology`
- `/api/model-card`
- `/api/evaluation-results`
- `/api/system-health`
- `/api/official-flood-areas`
- `/api/rainfall-observations`
- `/api/forecast-uncertainty`

## Startup hardening

V3.3.2 prevents two previous Windows failure modes.

### Vite before FastAPI
The launcher waits for a healthy compatible backend before starting the frontend.

### Old backend still on port 8000
Both `launch.py` and `frontend/scripts/start-dev.mjs` require API version `3.3.2`.

If an older V3.3/V3.3.1 backend is still running, the project gives a clear version-mismatch instruction instead of silently connecting new frontend code to old backend code.

### Node `spawn EINVAL`
The frontend helper starts Vite directly using Vite's JavaScript API. It does not spawn a nested `npm.cmd`.

## Missing-data behaviour

When current weather is unavailable:

```text
weather status              unavailable
rain numerical input        neutral internal value
wind numerical input        neutral internal value
weather_input_available     false
model_status                degraded_missing_weather
confidence cap              <= 10
```

This keeps the application responsive without pretending that missing live weather is an observed zero.

## External-service limitation

No project using public web APIs can guarantee that Open-Meteo, Environment Agency, Overpass, Copernicus, NaPTAN or OSRM will always be reachable.

The software requirement is therefore graceful degradation:

- provider failure must not crash the application;
- unavailable data must remain labelled unavailable;
- stale transport data must remain labelled stale;
- synthetic/demo values must not be presented as live.

The automated tests verify those application behaviours.

## Predictive validity is separate

These software tests do not prove flood-prediction accuracy.

Before predictive-performance claims, run the historical temporal-holdout experiment and use its real outputs.

Before live-integration claims, run the live API validation script on the student's internet-connected machine.
