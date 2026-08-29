# Data sources, provenance and claim boundaries — V3

## Open-Meteo Forecast API
Used for:
- current Bristol weather;
- hourly precipitation;
- 0–12 hour digital-twin horizon.

Classification: `live forecast/current weather source`.

## Open-Meteo Ensemble Mean API
Used for:
- precipitation ensemble mean;
- precipitation ensemble spread/standard deviation.

Purpose:
- communicate forecast uncertainty rather than showing one deterministic number only.

Classification: `live_forecast`.

## Open-Meteo Historical Weather API
Used for:
- historical weather replay;
- research model features.

The historical product is reanalysis/model-assimilated weather, so it should not be described as a local rain-gauge observation.

Classification: `historical_observation/reanalysis source`.

## Open-Meteo Elevation API / Copernicus DEM GLO-90
Used for:
- real terrain elevation at Bristol zone centres;
- elevation contribution to local vulnerability.

Classification: `reference geospatial data`.

## Environment Agency Real Time flood-monitoring API
Used for:
- current flood warnings/alerts;
- current warning severity/message/timestamps;
- official warning-area GeoJSON;
- nearby river-level stations/latest readings.

Classification:
- warning polygon: `official current hazard-area geometry`;
- station value: `near-real-time public observation`.

Attribution:
`this uses Environment Agency flood and river level data from the real-time data API (Beta)`

## Environment Agency Rainfall API
Used for:
- nearby 15-minute rainfall-gauge totals/latest reading metadata.

Important:
- rainfall stations are location-obfuscated to a 100 m grid;
- data transfer timing can be less frequent than the 15-minute measurement interval.

Classification: `near-real-time public observation`.

Attribution:
`this uses Environment Agency rainfall data from the real-time data API (Beta)`

## Environment Agency Hydrology API
Used by the historical ML experiment for:
- historic/recent river-level time series;
- station/measure metadata.

The experiment target is **future high river-level exceedance**, not official warning issuance.

## OpenStreetMap / Overpass
Used for:
- hospitals;
- fire stations;
- police;
- bridges;
- bus stops;
- mapped bus-route relations.

Classification: `mapped open data`.

Do not describe this layer as live public-transport arrivals.

## OSRM
Used to obtain road-network route candidates.

The project then scores returned route geometries against modelled flood exposure.

Classification:
- road geometry/time: routing-service output;
- flood-exposure score: project model;
- selected route: research decision-support candidate.

Not official emergency navigation.

## Copernicus Data Space Ecosystem
Current STAC base used:
`https://stac.dataspace.copernicus.eu/v1/`

Used for:
- recent Sentinel-1 GRD catalogue product metadata.

Classification: `satellite product metadata`.

Do not claim:
- flood extent;
- inundation confirmation;
- SAR classification

unless actual imagery is processed and independently evaluated.

## Project-generated values

The following are never official public values:
- zone risk score;
- model danger polygon;
- confidence/input-health score;
- lower-risk candidate;
- safety score;
- route exposure;
- scenario effect;
- route-delay estimate.

The UI labels these separately from official evidence.


## Department for Transport NaPTAN
Used in V3.3 as a resilient independent source of Bristol public-transport stop locations.

Bristol ATCO area:
- `010`

Runtime endpoint:
- `https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=CSV&atcoAreaCodes=010`

Classification:
- reference public-transport access-node data;
- not live bus-arrival information.

If Overpass is unavailable, NaPTAN stop data can still populate the nearest-stop workflow.

## Last-success local transport snapshot
After a successful real transport fetch, the backend writes:
- `backend/data/transport_stops_last_success.csv`
- `backend/data/transport_routes_last_success.json`
- `backend/data/transport_cache_meta.json`

If both current Overpass/NaPTAN requests fail later, this snapshot is loaded with status `stale_cache`.

The UI must not label this stale snapshot as live/current.
