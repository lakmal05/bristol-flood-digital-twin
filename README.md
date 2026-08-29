# Bristol AI Geospatial Flood Digital Twin — V3.3.2 Hardened

## Project summary

This project is a Bristol-focused **AI-driven geospatial digital twin research prototype** for urban flood situational awareness, short-horizon scenario simulation and lower-flood-exposure decision support.

It integrates heterogeneous public data from weather, flood monitoring, terrain, infrastructure, transport, routing and satellite catalogue services. The system keeps source provenance visible so users can distinguish official evidence, observations, forecasts, mapped/reference data, stale cached data, project-model outputs and explicit demo data.

The project is **not** an official warning, evacuation or emergency-navigation service.

## Main contribution

The contribution is not one API or one machine-learning algorithm. It is the integrated, auditable workflow:

```text
public / official / observed / forecast / mapped evidence
                         ↓
              provenance-aware twin state
                         ↓
                explainable flood risk
                         ↓
         scenario + uncertainty exploration
                         ↓
          lower-risk destination ranking
                         ↓
         route flood-exposure comparison
                         ↓
             transport accessibility
                         ↓
              Decision Passport export
```

V3.3.2 is therefore best described as an **evidence-aware and failure-aware geospatial digital twin**.

## Technology stack

### Backend

- Python
- FastAPI
- Uvicorn
- HTTPX
- Pydantic

### Frontend

- React
- Vite
- MapLibre GL
- Recharts
- Lucide React

### Research / Data Science

- pandas
- NumPy
- scikit-learn
- matplotlib
- joblib

## Project structure

```text
bristol_ai_flood_digital_twin_v3_3_2_hardened/
│
├── backend/
│   ├── app/
│   ├── data/
│   ├── requirements.txt
│   └── requirements-dev.txt
├── frontend/
│   ├── src/
│   ├── scripts/
│   └── package.json
├── research/
│   ├── train_historical_model.py
│   ├── evaluate_scenarios.py
│   ├── validate_live_apis.py
│   └── refresh_transport_cache.py
├── tests/
├── docs/
├── launch.py
├── README.md
├── RUN_REPORT.md
└── .env.example
```

# Running the project

## Recommended

From the project root:

```bash
python launch.py
```

The launcher:

1. creates/checks the backend virtual environment;
2. installs backend runtime dependencies if required;
3. starts FastAPI;
4. waits for `/api/health`;
5. checks that the backend version matches V3.3.2;
6. installs frontend dependencies if required;
7. starts Vite;
8. opens the frontend.

Frontend:

```text
http://127.0.0.1:5173
```

Backend:

```text
http://127.0.0.1:8000
```

Swagger/OpenAPI:

```text
http://127.0.0.1:8000/docs
```

Health endpoint:

```text
http://127.0.0.1:8000/api/health
```

Expected response:

```json
{
  "status": "ok",
  "version": "3.3.2"
}
```

## Manual backend

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Manual frontend

Only after the backend is healthy:

```bash
cd frontend
npm install
npm run dev
```

# Live and offline modes

Strict live mode:

```text
LIVE_DATA=true
STRICT_REAL_DATA=true
```

When a real provider fails, the source remains unavailable or stale; synthetic live observations are not silently substituted.

Offline/demo mode:

```text
LIVE_DATA=false
```

Use this only for demonstration when external APIs are unavailable.

# Public data sources

The system uses:

- Open-Meteo current weather;
- Open-Meteo hourly forecast;
- Open-Meteo historical weather;
- Open-Meteo ensemble precipitation uncertainty;
- Open-Meteo elevation / Copernicus DEM GLO-90;
- Environment Agency flood warnings;
- Environment Agency flood-area polygons;
- Environment Agency river-level monitoring;
- Environment Agency rainfall gauges;
- Environment Agency Hydrology API;
- OpenStreetMap / Overpass infrastructure and transport;
- DfT NaPTAN Bristol stop-reference fallback;
- Copernicus Data Space Sentinel-1 catalogue metadata;
- OSRM road-network routing;
- browser geolocation for opt-in current-location analysis.

Detailed data documentation is in:

```text
docs/DATASET_README.md
```

# Live flood-risk model

The command-centre uses an interpretable weighted risk index:

```text
Risk =
100 × clamp(
    0.34 × rainfall
  + 0.24 × official warning
  + 0.19 × local sensitivity
  + 0.13 × river signal
  + 0.07 × road disruption
  + 0.03 × wind
)
```

| Component         | Weight |
| ----------------- | -----: |
| Rainfall          |   0.34 |
| Official warning  |   0.24 |
| Local sensitivity |   0.19 |
| River signal      |   0.13 |
| Road disruption   |   0.07 |
| Wind              |   0.03 |

This output is a **risk index**, not a calibrated probability of flooding.

For example:

```text
72/100 risk ≠ 72% probability of flooding
```

The frontend exposes exact additive contributions so the user can see why the score changed.

# Historical machine-learning workflow

The historical ML experiment is separate from the live risk model.

Implemented comparison:

1. Persistence baseline
2. Rainfall-threshold baseline
3. Logistic Regression
4. Random Forest

# Historical prediction target

The historical target is:

```text
Will the selected Bristol-area river level exceed
a high-level threshold within the next 3 hours?
```

This is a river-level exceedance proxy, not direct ground-truth urban inundation.

# Feature engineering

Features include:

```text
rain_now
rain_3h
rain_6h
rain_12h
rain_24h
temperature
wind
soil_moisture
current_level
level_delta_1h
level_delta_3h
level_delta_6h
level_rolling_mean_6h
hour_sin
hour_cos
```

# Historical validation

The experiment uses a chronological temporal split rather than random shuffling.

Metrics include:

- ROC-AUC
- PR-AUC / Average Precision
- precision
- recall
- F1
- Brier score
- confusion matrix
- calibration
- feature importance
- ablation

# Scenario modes

- normal
- heavy storm
- river surge
- road disruption
- compound event

The simulation horizon is 0–12 hours.

Scenario outputs are project-model estimates, not official forecasts.

# Current-location routing

When the user selects **USE MY CURRENT LOCATION**, the system:

1. requests browser permission;
2. evaluates lower-risk destination candidates;
3. obtains road-network routes;
4. calculates route flood exposure;
5. compares travel time;
6. ranks alternatives;
7. returns provenance and transport context.

Decision score:

```text
0.50 × destination risk
+ 0.40 × route exposure
+ 0.10 × travel-time penalty
```

Lower is better.

The output is a **lower-flood-exposure route candidate**, not guaranteed safe emergency navigation.

# Transport resilience

```text
Overpass primary
      ↓
Overpass secondary
      ↓
DfT NaPTAN Bristol
      ↓
last-success real-data cache
      ↓
UNAVAILABLE
```

Possible states include:

- mapped_open_data
- reference_open_data
- stale_cache
- unavailable
- fallback

NaPTAN/OSM transport information is reference/mapped data, not live bus arrival data.

# Decision Passport

Endpoint:

```text
GET /api/decision-passport
```

It records:

- scenario and future horizon;
- request-scoped location;
- source-health state;
- evidence classifications;
- selected destination;
- alternatives;
- route score components;
- model formula;
- route formula;
- claim boundaries.

# Main API endpoints

```text
GET /api/health
GET /api/dashboard
GET /api/transport
GET /api/safety-map
GET /api/safe-route
GET /api/safest-route-from-location
GET /api/decision-passport
GET /api/satellite
GET /api/model-card
GET /api/evaluation-results
GET /api/system-health
GET /api/official-flood-areas
GET /api/rainfall-observations
GET /api/forecast-uncertainty
```

# Testing

```bash
PYTHONPATH=backend LIVE_DATA=false STRICT_REAL_DATA=true pytest -q
```

Latest V3.3.2 package verification:

```text
19/19 automated tests
```

Scenario benchmark:

```bash
python research/evaluate_scenarios.py
```

Latest packaged result:

```text
720 cases
rainfall monotonicity = 1.0
```

This demonstrates internal consistency, not real-world predictive accuracy.

# Historical model training

Install research dependencies:

```bash
python -m pip install -r research/requirements.txt
```

Run:

```bash
python research/train_historical_model.py \
  --start 2023-01-01 \
  --end 2025-12-31
```

Possible outputs:

```text
historical_ml_dataset.csv
metrics.json
baseline_metrics.csv
ablation_metrics.csv
calibration.csv
feature_importance.csv
holdout_predictions.csv
flood_model.joblib
logistic_baseline.joblib
```

Only real generated results should be reported.
