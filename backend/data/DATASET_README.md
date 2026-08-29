# Dataset Information

## Overview

This project does not use only one dataset.

It combines several public data sources for the live digital twin and also creates a separate historical dataset for machine-learning experiments.
# Runtime data directory

This folder stores runtime artefacts.

## Transport resilience files

After the first successful public transport fetch, V3.3 writes:

- `transport_stops_last_success.csv`
- `transport_routes_last_success.json`
- `transport_cache_meta.json`

These files are the **last successful real public-data snapshot**. If Overpass and NaPTAN are later unavailable, the application can continue to show the cached stop/route snapshot with status `STALE CACHE`.

The cache is not labelled live and includes the original save timestamp.

## SQLite

The digital twin also creates `snapshots.db` for timestamped project risk snapshots.

Do not describe either transport cache or SQLite model snapshots as official emergency records.

## Main Data Sources

### Open-Meteo

Used for:

- temperature;
- rainfall;
- wind speed;
- weather forecast;
- historical weather;
- forecast uncertainty;
- elevation.

This data is used in the flood-risk calculation and historical ML experiment.

### Environment Agency

Used for:

- flood warnings;
- official flood-area polygons;
- river levels;
- rainfall gauges;
- historical hydrology data.

Environment Agency warnings and polygons are treated as official public evidence.

### OpenStreetMap / Overpass

Used for:

- hospitals;
- fire stations;
- police;
- bridges;
- bus stops;
- bus routes.

This is mapped/reference data and not live operational information.

### DfT NaPTAN

Used as a backup source for Bristol bus-stop information.

It gives stop locations but not live bus arrival times.

### OSRM

Used for:

- road routes;
- route distance;
- travel time.

The project then calculates flood exposure for the route.

### Copernicus

Used for:

- elevation through Copernicus DEM;
- Sentinel-1 satellite catalogue metadata.

The project currently uses Sentinel-1 metadata only and does not detect flooding from satellite images.

## Live Data Flow

The live system works like this:

```text
Public APIs
   ↓
Data cleaning
   ↓
Source status/provenance
   ↓
Flood-risk calculation
   ↓
Map and dashboard
   ↓
Scenario and route analysis
```

## Historical ML Dataset

The historical dataset is created using:

- Environment Agency river-level data;
- Open-Meteo historical weather.

These are matched by time and converted into ML features.

Run:

```bash
python research/train_historical_model.py \
  --start 2023-01-01 \
  --end 2025-12-31
```

## Main ML Features

The historical model uses features such as:

### Rainfall

```text
rain_now
rain_3h
rain_6h
rain_12h
rain_24h
```

### River Level

```text
current_level
level_delta_1h
level_delta_3h
level_delta_6h
level_rolling_mean_6h
```

### Weather

```text
temperature
wind
soil_moisture
```

### Time

```text
hour_sin
hour_cos
```

## Prediction Target

The historical model predicts:

```text
Will the river level exceed a high threshold
within the next 3 hours?
```

This is a binary classification problem.

## Models Used

The experiment compares:

- Persistence
- Rainfall threshold
- Logistic Regression
- Random Forest

## Train/Test Split

The data is split by time:

```text
older data → training
newer data → testing
```

Random shuffling is avoided because it could create time leakage.

## Missing Data

If a live data source fails, the project does not pretend that the missing value is real data.

For example, if weather data is unavailable:

```text
weather_input_available = false
model_status = degraded_missing_weather
```

The application can still continue, but confidence is reduced.

## Project-Generated Data

The following values are created by the project:

- flood-risk score;
- risk category;
- risk polygons;
- scenario risk;
- lower-risk areas;
- route flood exposure;
- route decision score;
- Decision Passport.

These are model outputs and not official observations.

## Main Limitations

- Public APIs can become unavailable.
- River and rainfall stations only cover specific locations.
- Open-Meteo historical weather is not the same as a local rain gauge.
- NaPTAN does not provide live bus arrivals.
- OSRM does not know every real emergency road closure.
- Sentinel-1 is metadata only in this project.
- The historical target is river-level exceedance, not direct flood-depth ground truth.

## Simple Viva Explanation

> My project uses multiple public datasets instead of one fixed dataset. The live digital twin combines weather, flood warnings, river monitoring, terrain, transport and routing data. For the historical machine-learning experiment, I combine Environment Agency river-level data with Open-Meteo historical weather and create rainfall, river-trend and time-based features to predict high river-level exceedance within the next three hours.
