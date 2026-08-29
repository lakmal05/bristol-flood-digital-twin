"""Bristol Flood Twin API.

Research prototype only. Live observations, forecasts and model estimates are kept
separate in every response so the interface cannot silently present simulated risk
as official emergency information.
"""
from __future__ import annotations

import asyncio
import csv
import io
import json
import math
import os
import sqlite3
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .real_data import (
    fetch_ea_official_flood_polygons,
    fetch_ea_rainfall_stations,
    fetch_ensemble_uncertainty,
    fetch_zone_elevations,
    source_health_score,
)

APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
PROJECT_DIR = BACKEND_DIR.parent
FRONTEND_DIR = PROJECT_DIR / "frontend"
DATA_DIR = BACKEND_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

BRISTOL = {"lat": 51.4545, "lon": -2.5879}
API_TIMEOUT = float(os.getenv("API_TIMEOUT_SECONDS", "8"))
CACHE_SECONDS = int(os.getenv("CACHE_SECONDS", "300"))
LIVE_DATA = os.getenv("LIVE_DATA", "true").lower() not in {"0", "false", "no"}
STRICT_REAL_DATA = os.getenv("STRICT_REAL_DATA", "true").lower() not in {"0", "false", "no"}
USER_AGENT = "UWE-MSc-Bristol-Flood-Twin/3.3.2 academic-research-prototype"
OSRM_BASE_URL = os.getenv("OSRM_BASE_URL", "https://router.project-osrm.org").rstrip("/")
OVERPASS_URL = os.getenv("OVERPASS_URL", "https://overpass-api.de/api/interpreter")
OVERPASS_URLS = [
    url.strip()
    for url in os.getenv(
        "OVERPASS_URLS",
        f"{OVERPASS_URL},https://overpass.private.coffee/api/interpreter",
    ).split(",")
    if url.strip()
]
NAPTAN_BRISTOL_URL = os.getenv(
    "NAPTAN_BRISTOL_URL",
    "https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=CSV&atcoAreaCodes=010",
)
TRANSPORT_STOPS_CACHE = DATA_DIR / "transport_stops_last_success.csv"
TRANSPORT_ROUTES_CACHE = DATA_DIR / "transport_routes_last_success.json"
TRANSPORT_CACHE_META = DATA_DIR / "transport_cache_meta.json"

@dataclass(frozen=True)
class Zone:
    id: str
    name: str
    lat: float
    lon: float
    low_lying: float
    drainage_sensitivity: float
    road_criticality: float
    population_exposure: float

ZONES = [
    Zone("harbourside", "Harbourside", 51.4495, -2.5988, 0.92, 0.78, 0.88, 0.78),
    Zone("city_centre", "City Centre", 51.4545, -2.5879, 0.72, 0.82, 0.96, 0.96),
    Zone("temple_meads", "Temple Meads", 51.4490, -2.5813, 0.84, 0.80, 0.98, 0.88),
    Zone("st_philips", "St Philips", 51.4527, -2.5668, 0.91, 0.84, 0.86, 0.70),
    Zone("bedminster", "Bedminster", 51.4404, -2.6028, 0.76, 0.79, 0.80, 0.78),
    Zone("clifton", "Clifton", 51.4584, -2.6208, 0.26, 0.50, 0.72, 0.65),
    Zone("southmead", "Southmead", 51.4960, -2.6010, 0.38, 0.61, 0.92, 0.73),
    Zone("brentry", "Brentry", 51.5051, -2.6205, 0.34, 0.57, 0.64, 0.52),
]

EMERGENCY_HUBS = [
    {"name": "Bristol Royal Infirmary", "lat": 51.4590, "lon": -2.5961, "type": "hospital"},
    {"name": "Southmead Hospital", "lat": 51.4952, "lon": -2.5912, "type": "hospital"},
    {"name": "Temple Back Response Hub", "lat": 51.4521, "lon": -2.5766, "type": "response_hub"},
]

SCENARIOS = {
    "normal": {"label": "Normal day", "rain_multiplier": 1.0, "rain_add": 0.0, "river_add": 0.0, "road_add": 0.0},
    "heavy_storm": {"label": "Heavy storm", "rain_multiplier": 2.6, "rain_add": 4.5, "river_add": 0.18, "road_add": 0.12},
    "river_surge": {"label": "River-level warning", "rain_multiplier": 1.25, "rain_add": 1.0, "river_add": 0.48, "road_add": 0.10},
    "road_disruption": {"label": "Road disruption", "rain_multiplier": 1.10, "rain_add": 0.4, "river_add": 0.05, "road_add": 0.48},
    "compound_event": {"label": "Compound flood emergency", "rain_multiplier": 2.85, "rain_add": 5.5, "river_add": 0.52, "road_add": 0.52},
}

class TTLCache:
    def __init__(self) -> None:
        self._items: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        item = self._items.get(key)
        if not item:
            return None
        expires, value = item
        if expires < time.time():
            self._items.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl: int = CACHE_SECONDS) -> None:
        self._items[key] = (time.time() + ttl, value)

cache = TTLCache()

class ScenarioRequest(BaseModel):
    scenario: Literal["normal", "heavy_storm", "river_surge", "road_disruption", "compound_event"] = "heavy_storm"
    future_hour: int = Field(default=3, ge=0, le=12)

class ReplayRequest(BaseModel):
    replay_date: date
    hour: int = Field(default=12, ge=0, le=23)

def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def safe_float(value: Any, default: float = 0.0) -> float:
    """Convert an external numeric value without allowing malformed data to crash the API."""
    if value is None or value == "":
        return default

    try:
        number = float(value)
    except (TypeError, ValueError):
        return default

    return number if math.isfinite(number) else default


def risk_label(score: float) -> str:
    if score >= 75:
        return "critical"
    if score >= 55:
        return "high"
    if score >= 32:
        return "moderate"
    return "low"

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))

async def get_json(url: str, *, params: dict[str, Any] | None = None, method: str = "GET",
                   payload: dict[str, Any] | None = None) -> dict[str, Any]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    async with httpx.AsyncClient(timeout=API_TIMEOUT, follow_redirects=True, headers=headers) as client:
        if method == "POST":
            response = await client.post(url, json=payload)
        else:
            response = await client.get(url, params=params)
        response.raise_for_status()
        return response.json()

def iso_age_minutes(value: str | None) -> float | None:
    """Return age of an ISO timestamp relative to current UTC time."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        age = (datetime.now(UTC) - parsed.astimezone(UTC)).total_seconds() / 60.0
        return round(max(0.0, age), 1)
    except ValueError:
        return None


def demo_weather() -> dict[str, Any]:
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    hourly = []
    for hour in range(13):
        rain = max(0.0, 0.25 + 0.22 * math.sin(hour / 2) + (0.6 if 4 <= hour <= 7 else 0))
        hourly.append({
            "time": (now + timedelta(hours=hour)).isoformat(),
            "precipitation": round(rain, 2),
            "probability": int(clamp(0.25 + rain / 5) * 100),
        })
    return {
        "current": {"temperature": 16.4, "precipitation": 0.2, "wind_speed": 12.0},
        "hourly": hourly,
        "source": "demo_fallback",
        "status": "fallback",
    }

async def fetch_weather(lat: float = BRISTOL["lat"], lon: float = BRISTOL["lon"]) -> dict[str, Any]:
    key = f"weather:{lat:.4f}:{lon:.4f}"
    if cached := cache.get(key):
        return cached
    if not LIVE_DATA:
        result = demo_weather()
        cache.set(key, result)
        return result
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,precipitation,wind_speed_10m",
        "hourly": "precipitation,precipitation_probability",
        "forecast_days": 2,
        "timezone": "Europe/London",
    }
    try:
        raw = await get_json("https://api.open-meteo.com/v1/forecast", params=params)
        times = raw.get("hourly", {}).get("time", [])
        precipitation = raw.get("hourly", {}).get("precipitation", [])
        probability = raw.get("hourly", {}).get("precipitation_probability", [])
        current_time = raw.get("current", {}).get("time")
        start_index = 0
        if current_time and current_time in times:
            start_index = times.index(current_time)
        hourly = [
            {
                "time": times[i],
                "precipitation": safe_float(precipitation[i]),
                "probability": int(probability[i] or 0) if i < len(probability) else 0,
            }
            for i in range(start_index, min(start_index + 13, len(times)))
        ]
        current = raw.get("current", {})
        required_current = [
            current.get("temperature_2m"),
            current.get("precipitation"),
            current.get("wind_speed_10m"),
        ]
        if not hourly or any(value is None for value in required_current):
            raise ValueError("Open-Meteo response is missing required weather fields")

        result = {
            "current": {
                "temperature": safe_float(current["temperature_2m"]),
                "precipitation": safe_float(current["precipitation"]),
                "wind_speed": safe_float(current["wind_speed_10m"]),
            },
            "hourly": hourly,
            "source": "Open-Meteo",
            "status": "live",
        }
    except Exception as exc:
        if STRICT_REAL_DATA:
            result = {
                "current": {"temperature": None, "precipitation": None, "wind_speed": None},
                "hourly": [],
                "source": "Open-Meteo",
                "status": "unavailable",
                "error": type(exc).__name__,
            }
        else:
            result = demo_weather()
            result["error"] = type(exc).__name__
    cache.set(key, result)
    return result

async def fetch_historical_weather(replay_date: date) -> dict[str, Any]:
    key = f"history:{replay_date.isoformat()}"
    if cached := cache.get(key):
        return cached
    if not LIVE_DATA:
        result = demo_weather()
        result["source"] = "demo_historical_fallback"
        result["status"] = "fallback"
        cache.set(key, result, 3600)
        return result
    params = {
        "latitude": BRISTOL["lat"],
        "longitude": BRISTOL["lon"],
        "start_date": replay_date.isoformat(),
        "end_date": replay_date.isoformat(),
        "hourly": "precipitation,temperature_2m,wind_speed_10m",
        "timezone": "Europe/London",
    }
    try:
        raw = await get_json("https://archive-api.open-meteo.com/v1/archive", params=params)
        h = raw.get("hourly", {})
        result = {
            "times": h.get("time", []),
            "precipitation": [safe_float(x) for x in h.get("precipitation", [])],
            "temperature": [safe_float(x) for x in h.get("temperature_2m", [])],
            "wind_speed": [safe_float(x) for x in h.get("wind_speed_10m", [])],
            "source": "Open-Meteo Historical Weather API",
            "status": "historical_observation",
        }
    except Exception as exc:
        if STRICT_REAL_DATA:
            result = {
                "times": [],
                "precipitation": [],
                "temperature": [],
                "wind_speed": [],
                "source": "Open-Meteo Historical Weather API",
                "status": "unavailable",
                "error": type(exc).__name__,
            }
        else:
            result = {
                "times": [f"{replay_date.isoformat()}T{h:02d}:00" for h in range(24)],
                "precipitation": [0.1 + (2.8 if 14 <= h <= 18 else 0.0) for h in range(24)],
                "temperature": [14.0] * 24,
                "wind_speed": [13.0] * 24,
                "source": "demo_historical_fallback",
                "status": "fallback",
                "error": type(exc).__name__,
            }
    cache.set(key, result, 3600)
    return result

async def fetch_flood_warnings() -> dict[str, Any]:
    key = "floods:bristol"
    if cached := cache.get(key):
        return cached
    if not LIVE_DATA:
        result = {"items": [], "source": "demo_fallback", "status": "fallback"}
        cache.set(key, result)
        return result
    params = {"lat": BRISTOL["lat"], "long": BRISTOL["lon"], "dist": 25}
    try:
        raw = await get_json("https://environment.data.gov.uk/flood-monitoring/id/floods", params=params)
        items = []
        for item in raw.get("items", []):
            flood_area = item.get("floodArea")
            flood_area_details = flood_area if isinstance(flood_area, dict) else {}
            flood_area_id = (
                item.get("floodAreaID")
                or flood_area_details.get("notation")
            )
            polygon_url = flood_area_details.get("polygon")
            if not polygon_url and flood_area_id:
                polygon_url = (
                    "https://environment.data.gov.uk/flood-monitoring/id/"
                    f"floodAreas/{flood_area_id}/polygon"
                )

            items.append({
                "description": item.get("description", "Flood notice"),
                "severity": item.get("severity", "Unknown"),
                "severity_level": int(item.get("severityLevel", 4)),
                "active": int(item.get("severityLevel", 4)) <= 3,
                "message": item.get("message", ""),
                "river_or_sea": flood_area_details.get("riverOrSea"),
                "flood_area_id": flood_area_id,
                "polygon_url": polygon_url,
                "time_raised": item.get("timeRaised"),
                "time_message_changed": item.get("timeMessageChanged"),
                "time_severity_changed": item.get("timeSeverityChanged"),
            })
        result = {"items": items, "source": "Environment Agency", "status": "live"}
    except Exception as exc:
        result = {
            "items": [],
            "source": "Environment Agency",
            "status": "unavailable" if STRICT_REAL_DATA else "fallback",
            "error": type(exc).__name__,
        }
    cache.set(key, result)
    return result

async def fetch_level_stations() -> dict[str, Any]:
    key = "stations:bristol"
    if cached := cache.get(key):
        return cached
    if not LIVE_DATA:
        result = {"items": [], "source": "demo_fallback", "status": "fallback"}
        cache.set(key, result)
        return result
    params = {
        "parameter": "level", "lat": BRISTOL["lat"], "long": BRISTOL["lon"], "dist": 20,
        "_view": "full", "_limit": 20,
    }
    try:
        raw = await get_json("https://environment.data.gov.uk/flood-monitoring/id/stations", params=params)
        stations = []
        for station in raw.get("items", []):
            latest = None
            measures = station.get("measures", [])
            if isinstance(measures, dict):
                measures = [measures]
            for measure in measures:
                reading = measure.get("latestReading") or {}
                if reading.get("value") is not None:
                    parsed_value = safe_float(reading.get("value"), default=math.nan)
                    if not math.isfinite(parsed_value):
                        continue
                    latest = {
                        "value": parsed_value,
                        "date_time": reading.get("dateTime"),
                        "age_minutes": iso_age_minutes(reading.get("dateTime")),
                        "unit": measure.get("unitName"),
                        "qualifier": measure.get("qualifier"),
                    }
                    break
            stations.append({
                "label": station.get("label", "Monitoring station"),
                "lat": station.get("lat"),
                "lon": station.get("long"),
                "river": station.get("riverName"),
                "latest": latest,
                "station_reference": station.get("stationReference"),
            })
        result = {"items": stations, "source": "Environment Agency", "status": "live"}
    except Exception as exc:
        result = {
            "items": [],
            "source": "Environment Agency",
            "status": "unavailable" if STRICT_REAL_DATA else "fallback",
            "error": type(exc).__name__,
        }
    cache.set(key, result)
    return result


async def fetch_infrastructure() -> dict[str, Any]:
    """Fetch a compact set of critical OSM assets via Overpass.

    Public Overpass instances can be overloaded. In strict live mode, failure is
    labelled unavailable; a project fallback is used only in explicit demo mode.
    """
    key = "infrastructure:bristol"
    if cached := cache.get(key):
        return cached
    fallback = [
        {**hub, "asset_type": hub["type"], "source": "project_fallback"}
        for hub in EMERGENCY_HUBS
    ]
    if not LIVE_DATA:
        result = {"items": fallback, "source": "project_fallback", "status": "fallback"}
        cache.set(key, result, 3600)
        return result

    query = """
    [out:json][timeout:20];
    (
      nwr["amenity"~"hospital|fire_station|police"](around:12000,51.4545,-2.5879);
      nwr["bridge"="yes"]["highway"](around:6500,51.4545,-2.5879);
    );
    out center tags 80;
    """
    try:
        raw = await get_json(
            "https://overpass-api.de/api/interpreter",
            params={"data": query},
        )
        items = []
        for element in raw.get("elements", []):
            tags = element.get("tags", {})
            center = element.get("center") or {}
            lat = element.get("lat", center.get("lat"))
            lon = element.get("lon", center.get("lon"))
            if lat is None or lon is None:
                continue
            amenity = tags.get("amenity")
            asset_type = amenity or ("bridge" if tags.get("bridge") == "yes" else "infrastructure")
            items.append({
                "name": tags.get("name") or tags.get("ref") or asset_type.replace("_", " ").title(),
                "lat": float(lat),
                "lon": float(lon),
                "asset_type": asset_type,
                "source": "OpenStreetMap/Overpass",
            })
        result = {
            "items": items[:80],
            "source": "OpenStreetMap Overpass API",
            "status": "mapped_open_data" if items else "unavailable",
        }
    except Exception as exc:
        if STRICT_REAL_DATA:
            result = {
                "items": [],
                "source": "OpenStreetMap Overpass API",
                "status": "unavailable",
                "error": type(exc).__name__,
            }
        else:
            result = {
                "items": fallback,
                "source": "project_fallback",
                "status": "fallback",
                "error": type(exc).__name__,
            }
    cache.set(key, result, 3600)
    return result

async def fetch_satellite(limit: int = 6) -> dict[str, Any]:
    key = f"satellite:{limit}"
    if cached := cache.get(key):
        return cached
    end = datetime.now(UTC)
    start = end - timedelta(days=30)
    payload = {
        "collections": ["sentinel-1-grd"],
        "bbox": [-2.75, 51.35, -2.45, 51.58],
        "datetime": f"{start.isoformat().replace('+00:00', 'Z')}/{end.isoformat().replace('+00:00', 'Z')}",
        "limit": limit,
    }
    if not LIVE_DATA:
        result = {"items": [], "source": "demo_fallback", "status": "fallback"}
        cache.set(key, result, 1800)
        return result
    try:
        raw = await get_json("https://stac.dataspace.copernicus.eu/v1/search", method="POST", payload=payload)
        items = []
        for feature in raw.get("features", [])[:limit]:
            props = feature.get("properties", {})
            items.append({
                "id": feature.get("id"),
                "datetime": props.get("datetime") or props.get("start_datetime"),
                "platform": props.get("platform"),
                "instrument_mode": props.get("sar:instrument_mode"),
                "polarizations": props.get("sar:polarizations", []),
                "collection": feature.get("collection"),
                "metadata_only": True,
            })
        result = {"items": items, "source": "Copernicus Data Space STAC", "status": "live_metadata"}
    except Exception as exc:
        result = {
            "items": [],
            "source": "Copernicus Data Space STAC",
            "status": "unavailable" if STRICT_REAL_DATA else "fallback",
            "error": type(exc).__name__,
        }
    cache.set(key, result, 1800)
    return result

def warning_signal(warnings: list[dict[str, Any]]) -> float:
    if not warnings:
        return 0.0
    severity = min(int(item.get("severity_level", 4)) for item in warnings)
    return {1: 1.0, 2: 0.78, 3: 0.48, 4: 0.0}.get(severity, 0.0)

def river_signal(stations: list[dict[str, Any]]) -> float:
    values = [
        s["latest"]["value"]
        for s in stations
        if s.get("latest") and s["latest"].get("value") is not None
    ]
    if not values:
        return 0.0
    median = sorted(values)[len(values) // 2]
    return clamp((median - 0.3) / 2.2)

def calculate_zone_risk(
    zone: Zone,
    *,
    rain_mm: float,
    rain_6h_mm: float,
    wind_kmh: float,
    warning: float,
    river: float,
    elevation_m: float | None = None,
    scenario: str = "normal",
) -> dict[str, Any]:
    cfg = SCENARIOS[scenario]
    effective_rain = max(0.0, rain_mm * cfg["rain_multiplier"] + cfg["rain_add"])
    effective_6h = max(0.0, rain_6h_mm * cfg["rain_multiplier"] + cfg["rain_add"] * 2.0)
    rain_signal = clamp(0.46 * effective_rain / 8.0 + 0.54 * effective_6h / 28.0)
    elevation_signal = (
        clamp((45.0 - elevation_m) / 45.0)
        if elevation_m is not None
        else zone.low_lying
    )
    vulnerability = clamp(
        0.30 * zone.low_lying
        + 0.35 * zone.drainage_sensitivity
        + 0.35 * elevation_signal
    )
    warning_eff = clamp(warning + cfg["river_add"] * 0.7)
    river_eff = clamp(river + cfg["river_add"])
    roads = clamp(zone.road_criticality * (0.18 + 0.48 * rain_signal) + cfg["road_add"])
    wind = clamp(wind_kmh / 70.0)

    contributions = {
        "rainfall": 0.34 * rain_signal,
        "official_warning": 0.24 * warning_eff,
        "local_sensitivity": 0.19 * vulnerability,
        "river_level_proxy": 0.13 * river_eff,
        "road_disruption": 0.07 * roads,
        "wind": 0.03 * wind,
    }
    score = round(clamp(sum(contributions.values())) * 100, 1)
    coverage = 0.65 + (0.15 if warning > 0 else 0.05) + (0.10 if river > 0 else 0.0)
    confidence = round(clamp(coverage) * 100, 0)
    contribution_points = {
        key: round(value * 100, 1) for key, value in sorted(contributions.items(), key=lambda item: item[1], reverse=True)
    }
    top = list(contribution_points.items())[:3]
    explanation = "; ".join(f"{name.replace('_', ' ')} +{points:.1f}" for name, points in top)
    return {
        "zone_id": zone.id,
        "id": zone.id,
        "name": zone.name,
        "lat": zone.lat,
        "lon": zone.lon,
        "score": score,
        "level": risk_label(score),
        "label": risk_label(score),
        "confidence": confidence,
        "features": {
            "rain_now_mm_h": round(effective_rain, 2),
            "rain_next_6h_mm": round(effective_6h, 2),
            "warning_signal": round(warning_eff, 3),
            "river_signal": round(river_eff, 3),
            "local_sensitivity": round(vulnerability, 3),
            "elevation_m": elevation_m,
            "elevation_sensitivity": round(elevation_signal, 3),
            "road_sensitivity": round(roads, 3),
        },
        "contributions": contribution_points,
        "explanation": explanation,
        "provenance": [
            {"feature": "rainfall", "kind": "forecast_or_observed", "source": "Open-Meteo"},
            {"feature": "official_warning", "kind": "live_observed", "source": "Environment Agency"},
            {"feature": "river_level_proxy", "kind": "live_observed_or_proxy", "source": "Environment Agency"},
            {
                "feature": "local_sensitivity",
                "kind": "hybrid_reference",
                "source": "project sensitivity configuration + Copernicus DEM GLO-90 when available",
            },
            {
                "feature": "elevation",
                "kind": "reference_geospatial_data" if elevation_m is not None else "unavailable",
                "source": "Open-Meteo Elevation API / Copernicus DEM GLO-90",
            },
            {"feature": "risk_score", "kind": "model_estimate", "source": "transparent hybrid risk model v3"},
        ],
    }

def route_estimates(zones: list[dict[str, Any]], scenario: str) -> list[dict[str, Any]]:
    routes = []
    for zone in sorted(zones, key=lambda x: x["score"], reverse=True)[:5]:
        z = next(item for item in ZONES if item.id == zone["zone_id"])
        hub = min(EMERGENCY_HUBS, key=lambda h: haversine_km(h["lat"], h["lon"], z.lat, z.lon))
        distance = haversine_km(hub["lat"], hub["lon"], z.lat, z.lon)
        baseline = max(4.0, distance / 24.0 * 60.0 + 3.0)
        scenario_penalty = SCENARIOS[scenario]["road_add"] * 12.0
        delay = baseline * (0.05 + zone["score"] / 120.0) + scenario_penalty
        routes.append({
            "from": hub["name"],
            "to": zone["name"],
            "distance_km_proxy": round(distance, 2),
            "baseline_minutes": round(baseline, 1),
            "estimated_delay_minutes": round(delay, 1),
            "estimated_total_minutes": round(baseline + delay, 1),
            "status": "estimated_not_navigation",
        })
    return routes

def init_db() -> None:
    connection = sqlite3.connect(DATA_DIR / "snapshots.db")
    connection.execute(
        """CREATE TABLE IF NOT EXISTS snapshots (
            captured_at TEXT NOT NULL,
            mode TEXT NOT NULL,
            zone_id TEXT NOT NULL,
            risk_score REAL NOT NULL,
            risk_level TEXT NOT NULL,
            payload TEXT NOT NULL
        )"""
    )
    connection.commit()
    connection.close()

def persist_snapshot(mode: str, zones: list[dict[str, Any]]) -> None:
    try:
        connection = sqlite3.connect(DATA_DIR / "snapshots.db")
        captured_at = datetime.now(UTC).isoformat()
        connection.executemany(
            "INSERT INTO snapshots VALUES (?, ?, ?, ?, ?, ?)",
            [
                (captured_at, mode, z["zone_id"], z["score"], z["level"], json.dumps(z, separators=(",", ":")))
                for z in zones
            ],
        )
        connection.commit()
        connection.close()
    except sqlite3.Error:
        pass

async def build_dashboard(
    *,
    mode: Literal["live", "scenario", "replay"] = "live",
    scenario: str = "normal",
    future_hour: int = 0,
    replay_date: date | None = None,
    replay_hour: int = 12,
) -> dict[str, Any]:
    if scenario not in SCENARIOS:
        raise HTTPException(400, "Unknown scenario")
    if not 0 <= future_hour <= 12:
        raise HTTPException(400, "future_hour must be between 0 and 12")

    zone_coordinates = [(zone.id, zone.lat, zone.lon) for zone in ZONES]
    offline_demo = not LIVE_DATA

    if mode == "replay":
        if replay_date is None:
            raise HTTPException(400, "replay_date is required for replay mode")

        if offline_demo:
            history, infrastructure = await asyncio.gather(
                fetch_historical_weather(replay_date),
                fetch_infrastructure(),
            )
            elevations = {
                "status": "fallback",
                "source": "offline demo mode",
                "items": {},
            }
        else:
            history, elevations, infrastructure = await asyncio.gather(
                fetch_historical_weather(replay_date),
                fetch_zone_elevations(zone_coordinates),
                fetch_infrastructure(),
            )

        precipitation = history.get("precipitation", [])
        idx = min(replay_hour, max(0, len(precipitation) - 1))
        rain_now = precipitation[idx] if precipitation else 0.0
        rain_6h = sum(precipitation[idx:min(idx + 6, len(precipitation))]) if precipitation else 0.0
        wind_values = history.get("wind_speed", [])
        wind = wind_values[idx] if wind_values else 0.0
        temperature_values = history.get("temperature", [])

        warnings = {
            "items": [],
            "source": "not_replayed",
            "status": "not_available_for_historical_replay",
        }
        stations = {
            "items": [],
            "source": "not_replayed",
            "status": "not_available_for_historical_replay",
        }
        rainfall_observations = {
            "items": [],
            "source": "not_replayed",
            "status": "not_available_for_historical_replay",
        }
        ensemble = {
            "items": [],
            "source": "not_applicable",
            "status": "not_applicable",
        }
        official_flood_areas = {
            "items": [],
            "source": "not_replayed",
            "status": "not_available_for_historical_replay",
        }
        weather = {
            "current": {
                "temperature": temperature_values[idx] if temperature_values else 0.0,
                "precipitation": rain_now,
                "wind_speed": wind,
            },
            "hourly": [
                {"time": timestamp, "precipitation": value, "probability": None}
                for timestamp, value in zip(history.get("times", []), precipitation)
            ],
            "source": history.get("source"),
            "status": history.get("status"),
        }
        scenario = "normal"
        if offline_demo:
            model_status = "offline_demo"
            confidence_cap = 35
        else:
            model_status = (
                "ready_weather_only_replay"
                if history.get("status") == "historical_observation"
                else "degraded_missing_historical_weather"
            )
            confidence_cap = 62 if model_status.startswith("ready") else 10
    else:
        if offline_demo:
            weather, warnings, stations, infrastructure = await asyncio.gather(
                fetch_weather(),
                fetch_flood_warnings(),
                fetch_level_stations(),
                fetch_infrastructure(),
            )
            rainfall_observations = {
                "items": [],
                "source": "offline demo mode",
                "status": "fallback",
            }
            elevations = {
                "items": {},
                "source": "offline demo mode",
                "status": "fallback",
            }
            ensemble = {
                "items": [],
                "source": "offline demo mode",
                "status": "fallback",
            }
            official_flood_areas = {
                "items": [],
                "source": "offline demo mode",
                "status": "fallback",
            }
        else:
            (
                weather,
                warnings,
                stations,
                rainfall_observations,
                elevations,
                ensemble,
                infrastructure,
            ) = await asyncio.gather(
                fetch_weather(),
                fetch_flood_warnings(),
                fetch_level_stations(),
                fetch_ea_rainfall_stations(),
                fetch_zone_elevations(zone_coordinates),
                fetch_ensemble_uncertainty(),
                fetch_infrastructure(),
            )
            official_flood_areas = await fetch_ea_official_flood_polygons(
                warnings.get("items", [])
            )

        hourly = weather.get("hourly") or []
        idx = min(future_hour, max(0, len(hourly) - 1))
        current = weather.get("current") or {}

        selected_precipitation = (
            (hourly[idx] or {}).get("precipitation")
            if hourly
            else current.get("precipitation")
        )
        rain_now = safe_float(selected_precipitation)
        rain_6h = sum(
            safe_float((item or {}).get("precipitation"))
            for item in hourly[idx:idx + 6]
        )
        wind = safe_float(current.get("wind_speed"))

        weather_inputs_available = (
            weather.get("status") == "live"
            and selected_precipitation is not None
            and current.get("wind_speed") is not None
        )

        if mode == "live":
            scenario = "normal"

        if offline_demo:
            model_status = "offline_demo"
            confidence_cap = 35
        else:
            essential_sources = [weather, warnings, stations, elevations]
            source_score = source_health_score(essential_sources)
            if not weather_inputs_available:
                model_status = "degraded_missing_weather"
                confidence_cap = min(source_score, 10)
            elif source_score >= 75:
                model_status = "ready"
                confidence_cap = source_score
            else:
                model_status = "ready_partial_sources"
                confidence_cap = source_score

    warning = warning_signal(warnings.get("items", []))
    river = river_signal(stations.get("items", []))
    elevation_items = elevations.get("items", {})

    zones = []
    for zone in ZONES:
        result = calculate_zone_risk(
            zone,
            rain_mm=rain_now,
            rain_6h_mm=rain_6h,
            wind_kmh=wind,
            warning=warning,
            river=river,
            elevation_m=elevation_items.get(zone.id),
            scenario=scenario,
        )
        result["confidence"] = min(float(result["confidence"]), float(confidence_cap))
        result["model_status"] = model_status
        result["input_health_score"] = confidence_cap
        zones.append(result)

    max_risk = max((zone["score"] for zone in zones), default=0.0)
    high_count = sum(zone["score"] >= 55 for zone in zones)
    critical_count = sum(zone["score"] >= 75 for zone in zones)
    top_zone = max(zones, key=lambda item: item["score"]) if zones else None

    timeline = []
    hourly = weather.get("hourly", [])
    city = next(zone for zone in ZONES if zone.id == "city_centre")
    for hour in range(min(13, len(hourly))):
        precipitation_now = safe_float((hourly[hour] or {}).get("precipitation"))
        precipitation_6h = sum(
            safe_float((item or {}).get("precipitation"))
            for item in hourly[hour:hour + 6]
        )
        point = calculate_zone_risk(
            city,
            rain_mm=precipitation_now,
            rain_6h_mm=precipitation_6h,
            wind_kmh=wind,
            warning=warning,
            river=river,
            elevation_m=elevation_items.get(city.id),
            scenario=scenario,
        )
        timeline.append({
            "hour": hour,
            "time": hourly[hour].get("time"),
            "risk": point["score"],
            "rain": precipitation_now,
            "rain_probability": hourly[hour].get("probability"),
        })

    routes = route_estimates(zones, scenario)
    persist_snapshot(mode, zones)

    quality_sources = [
        weather,
        warnings,
        stations,
        rainfall_observations,
        elevations,
        ensemble,
        infrastructure,
        official_flood_areas,
    ]
    data_health = 0 if offline_demo else source_health_score(quality_sources)
    fallback_active = any(
        source.get("status") == "fallback" for source in quality_sources
    )

    return {
        "meta": {
            "project": "Bristol AI Geospatial Flood Digital Twin",
            "version": "3.3.2",
            "captured_at": datetime.now(UTC).isoformat(),
            "mode": mode,
            "scenario": scenario,
            "future_hour": future_hour,
            "replay_date": replay_date.isoformat() if replay_date else None,
            "prototype_notice": (
                "Academic research prototype. Not an official warning, evacuation, "
                "or emergency-navigation system."
            ),
            "model": "Transparent hybrid risk model v3 + Copernicus DEM + route exposure",
            "model_status": model_status,
            "max_risk": max_risk,
            "data_health_score": data_health,
            "offline_demo": offline_demo,
        },
        "weather": weather,
        "forecast_uncertainty": ensemble,
        "flood_warnings": warnings,
        "official_flood_areas": official_flood_areas,
        "stations": stations,
        "rainfall_observations": rainfall_observations,
        "elevation": elevations,
        "infrastructure": infrastructure,
        "zones": zones,
        "timeline": timeline,
        "routes": routes,
        "decision_summary": {
            "highest_risk_zone": {
                "id": top_zone["id"],
                "name": top_zone["name"],
                "score": top_zone["score"],
                "label": top_zone["label"],
            } if top_zone else None,
            "high_or_critical_zones": high_count,
            "critical_zones": critical_count,
            "active_ea_warnings": sum(
                1 for item in warnings.get("items", []) if item.get("active", False)
            ),
            "official_warning_polygons": len(official_flood_areas.get("items", [])),
            "nearby_ea_level_stations": len(stations.get("items", [])),
            "nearby_ea_rainfall_stations": len(rainfall_observations.get("items", [])),
        },
        "model_inputs": {
            "rain_now_mm": round(rain_now, 3),
            "rain_next_6h_mm": round(rain_6h, 3),
            "wind_kmh": round(wind, 2),
            "warning_signal": round(warning, 3),
            "river_signal": round(river, 3),
            "weather_input_available": (
                weather.get("status") in {"live", "historical_observation", "fallback"}
                and (
                    mode == "replay"
                    or (weather.get("current") or {}).get("precipitation") is not None
                    or bool(weather.get("hourly"))
                )
            ),
        },
        "data_quality": {
            "score": data_health,
            "weather": weather.get("status"),
            "flood_warnings": warnings.get("status"),
            "river_stations": stations.get("status"),
            "rainfall_stations": rainfall_observations.get("status"),
            "elevation": elevations.get("status"),
            "forecast_uncertainty": ensemble.get("status"),
            "infrastructure": infrastructure.get("status"),
            "official_flood_areas": official_flood_areas.get("status"),
            "strict_real_data": STRICT_REAL_DATA,
            "offline_demo_mode": offline_demo,
            "fallback_active": fallback_active,
            "synthetic_live_fallback_allowed": bool(LIVE_DATA and not STRICT_REAL_DATA),
        },
        "claim_boundaries": [
            "Environment Agency warning polygons are official public hazard-area geometry.",
            "Project risk polygons are model visualisations and are not official flood extents.",
            "Lower-risk candidate areas are model outputs and are not official evacuation sites.",
            "OpenStreetMap bus routes/stops are mapped open data, not live arrival predictions.",
            "Sentinel catalogue metadata indicates scene availability, not detected flooding.",
            "Route exposure is a research score and is not official emergency navigation.",
        ],
    }


BRISTOL_BBOX = (51.40, -2.70, 51.55, -2.50)

DEMO_BUS_STOPS = [
    {"id": "demo-bs-1", "name": "Demo Stop — City Centre", "lat": 51.4546, "lon": -2.5879},
    {"id": "demo-bs-2", "name": "Demo Stop — Temple Meads", "lat": 51.4492, "lon": -2.5810},
    {"id": "demo-bs-3", "name": "Demo Stop — Harbourside", "lat": 51.4490, "lon": -2.5985},
    {"id": "demo-bs-4", "name": "Demo Stop — Clifton", "lat": 51.4588, "lon": -2.6200},
    {"id": "demo-bs-5", "name": "Demo Stop — Southmead", "lat": 51.4950, "lon": -2.5980},
    {"id": "demo-bs-6", "name": "Demo Stop — Bedminster", "lat": 51.4406, "lon": -2.6030},
]

DEMO_BUS_ROUTES = [
    {
        "id": "demo-route-A",
        "ref": "DEMO A",
        "name": "Demonstration city corridor",
        "operator": "offline fallback",
        "segments": [[
            [51.4406, -2.6030], [51.4490, -2.5985], [51.4546, -2.5879],
            [51.4492, -2.5810], [51.4527, -2.5668],
        ]],
    },
    {
        "id": "demo-route-B",
        "ref": "DEMO B",
        "name": "Demonstration north corridor",
        "operator": "offline fallback",
        "segments": [[
            [51.4546, -2.5879], [51.4588, -2.6200], [51.4750, -2.6120],
            [51.4950, -2.5980],
        ]],
    },
]

def _parse_overpass_transport(raw: dict[str, Any]) -> dict[str, Any]:
    stops: list[dict[str, Any]] = []
    routes: list[dict[str, Any]] = []
    seen_stops: set[tuple[float, float]] = set()

    for element in raw.get("elements", []):
        tags = element.get("tags") or {}
        element_type = element.get("type")

        if element_type == "node" and (
            tags.get("highway") == "bus_stop"
            or (tags.get("public_transport") == "platform" and tags.get("bus") in {"yes", None})
        ):
            lat = element.get("lat")
            lon = element.get("lon")
            if lat is None or lon is None:
                continue
            key = (round(float(lat), 5), round(float(lon), 5))
            if key in seen_stops:
                continue
            seen_stops.add(key)
            stops.append({
                "id": f"osm-{element.get('id')}",
                "name": tags.get("name") or tags.get("local_ref") or "Bus stop",
                "lat": float(lat),
                "lon": float(lon),
                "shelter": tags.get("shelter"),
                "source": "OpenStreetMap / Overpass",
            })

        if element_type == "relation" and tags.get("route") == "bus":
            segments: list[list[list[float]]] = []
            total_points = 0
            for member in element.get("members", []):
                geometry = member.get("geometry")
                if not geometry:
                    continue
                segment = []
                for point in geometry:
                    if point.get("lat") is None or point.get("lon") is None:
                        continue
                    segment.append([float(point["lat"]), float(point["lon"])])
                    total_points += 1
                    if total_points >= 1400:
                        break
                if len(segment) >= 2:
                    segments.append(segment)
                if total_points >= 1400:
                    break
            if segments:
                routes.append({
                    "id": f"osm-route-{element.get('id')}",
                    "ref": tags.get("ref") or "Bus",
                    "name": tags.get("name") or tags.get("from") or "Bristol bus route",
                    "operator": tags.get("operator"),
                    "from": tags.get("from"),
                    "to": tags.get("to"),
                    "segments": segments,
                    "source": "OpenStreetMap / Overpass",
                })

    return {
        "stops": stops[:450],
        "routes": routes[:14],
        "source": "OpenStreetMap / Overpass",
        "status": "mapped_open_data",
    }


def _normalise_csv_key(row: dict[str, Any], *names: str) -> Any:
    lookup = {str(key).strip().lower(): value for key, value in row.items()}
    for name in names:
        value = lookup.get(name.lower())
        if value not in (None, ""):
            return value
    return None


def _persist_transport_snapshot(payload: dict[str, Any]) -> None:
    """Persist the last successful real transport snapshot for resilient fallback."""
    stops = payload.get("stops", [])
    routes = payload.get("routes", [])
    if not stops:
        return

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with TRANSPORT_STOPS_CACHE.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "id",
                "name",
                "lat",
                "lon",
                "shelter",
                "naptan_code",
                "atco_code",
                "source",
            ],
        )
        writer.writeheader()
        for stop in stops:
            writer.writerow({
                "id": stop.get("id"),
                "name": stop.get("name"),
                "lat": stop.get("lat"),
                "lon": stop.get("lon"),
                "shelter": stop.get("shelter"),
                "naptan_code": stop.get("naptan_code"),
                "atco_code": stop.get("atco_code"),
                "source": stop.get("source") or payload.get("source"),
            })

    TRANSPORT_ROUTES_CACHE.write_text(
        json.dumps(routes, indent=2),
        encoding="utf-8",
    )
    TRANSPORT_CACHE_META.write_text(
        json.dumps({
            "saved_at": datetime.now(UTC).isoformat(),
            "source": payload.get("source"),
            "status": payload.get("status"),
            "stop_count": len(stops),
            "route_count": len(routes),
        }, indent=2),
        encoding="utf-8",
    )


def _load_transport_snapshot() -> dict[str, Any] | None:
    """Load the most recent real stop/route snapshot when upstream services fail."""
    if not TRANSPORT_STOPS_CACHE.exists():
        return None

    stops: list[dict[str, Any]] = []
    with TRANSPORT_STOPS_CACHE.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                lat = float(row["lat"])
                lon = float(row["lon"])
            except (TypeError, ValueError, KeyError):
                continue
            stops.append({
                "id": row.get("id") or row.get("atco_code") or row.get("naptan_code"),
                "name": row.get("name") or "Bus stop",
                "lat": lat,
                "lon": lon,
                "shelter": row.get("shelter") or None,
                "naptan_code": row.get("naptan_code") or None,
                "atco_code": row.get("atco_code") or None,
                "source": row.get("source") or "last successful transport snapshot",
            })

    routes: list[dict[str, Any]] = []
    if TRANSPORT_ROUTES_CACHE.exists():
        try:
            routes = json.loads(TRANSPORT_ROUTES_CACHE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            routes = []

    metadata: dict[str, Any] = {}
    if TRANSPORT_CACHE_META.exists():
        try:
            metadata = json.loads(TRANSPORT_CACHE_META.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            metadata = {}

    if not stops:
        return None

    return {
        "stops": stops,
        "routes": routes,
        "source": "last successful real transport snapshot",
        "status": "stale_cache",
        "cached_at": metadata.get("saved_at"),
        "original_source": metadata.get("source"),
        "notice": (
            "Live transport-map providers are unavailable. Showing the last successful "
            "locally cached public-data snapshot; it may be stale."
        ),
    }


def _parse_naptan_csv(content: str) -> dict[str, Any]:
    """Parse Bristol NaPTAN CSV into the transport stop schema."""
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
    stops: list[dict[str, Any]] = []

    for row in reader:
        lat_raw = _normalise_csv_key(row, "Latitude", "Lat")
        lon_raw = _normalise_csv_key(row, "Longitude", "Lon", "Long")
        if lat_raw in (None, "") or lon_raw in (None, ""):
            continue
        try:
            lat = float(lat_raw)
            lon = float(lon_raw)
        except (TypeError, ValueError):
            continue

        # Bristol authority data can contain different access-node types.
        # Keep points in the Bristol study extent and retain source fields.
        south, west, north, east = BRISTOL_BBOX
        if not (south <= lat <= north and west <= lon <= east):
            continue

        atco = _normalise_csv_key(row, "ATCOCode", "AtcoCode")
        naptan = _normalise_csv_key(row, "NaptanCode")
        name = _normalise_csv_key(row, "CommonName", "Name", "StopName") or "Public transport stop"
        indicator = _normalise_csv_key(row, "Indicator")
        if indicator:
            name = f"{name} · {indicator}"

        stops.append({
            "id": f"naptan-{atco or naptan or len(stops)}",
            "name": name,
            "lat": lat,
            "lon": lon,
            "shelter": None,
            "naptan_code": naptan,
            "atco_code": atco,
            "source": "Department for Transport NaPTAN",
        })

    if not stops:
        raise ValueError("NaPTAN returned no Bristol stops")

    return {
        "stops": stops,
        "routes": [],
        "source": "Department for Transport NaPTAN",
        "status": "reference_open_data",
        "notice": (
            "Bus-stop locations from the Department for Transport NaPTAN dataset. "
            "This is reference stop data, not live vehicle-arrival information."
        ),
    }


async def _fetch_naptan_bristol() -> dict[str, Any]:
    """Fetch Bristol authority public-transport access nodes from DfT NaPTAN CSV."""
    async with httpx.AsyncClient(
        timeout=max(API_TIMEOUT, 25),
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT, "Accept": "text/csv,*/*"},
    ) as client:
        response = await client.get(NAPTAN_BRISTOL_URL)
        response.raise_for_status()
        return _parse_naptan_csv(response.text)


def nearest_transport_from_point(
    *,
    lat: float,
    lon: float,
    transport: dict[str, Any],
    stop_limit: int = 5,
    route_limit: int = 3,
) -> dict[str, Any]:
    """Return nearest mapped/cached transport access around an arbitrary point."""
    stops = []
    for stop in transport.get("stops", []):
        if stop.get("lat") is None or stop.get("lon") is None:
            continue
        stops.append({
            **stop,
            "distance_km": round(
                haversine_km(lat, lon, float(stop["lat"]), float(stop["lon"])),
                3,
            ),
        })
    stops.sort(key=lambda item: item["distance_km"])

    route_matches = []
    for route in transport.get("routes", []):
        points = [
            point
            for segment in route.get("segments", [])
            for point in segment
            if len(point) >= 2
        ]
        if not points:
            continue
        step = max(1, len(points) // 250)
        distance = min(
            haversine_km(lat, lon, float(point[0]), float(point[1]))
            for point in points[::step]
        )
        route_matches.append({
            "id": route.get("id"),
            "ref": route.get("ref"),
            "name": route.get("name"),
            "operator": route.get("operator"),
            "from": route.get("from"),
            "to": route.get("to"),
            "distance_km": round(distance, 3),
            "source": route.get("source") or transport.get("source"),
        })
    route_matches.sort(key=lambda item: item["distance_km"])

    return {
        "nearest_stops": stops[:stop_limit],
        "nearest_routes": route_matches[:route_limit],
        "transport_status": transport.get("status"),
        "transport_source": transport.get("source"),
        "cached_at": transport.get("cached_at"),
    }


def demo_transport() -> dict[str, Any]:
    return {
        "stops": [dict(item, source="demo_fallback") for item in DEMO_BUS_STOPS],
        "routes": [dict(item, source="demo_fallback") for item in DEMO_BUS_ROUTES],
        "source": "demo_fallback",
        "status": "fallback",
        "notice": "Demonstration transport overlay only; not current public-transport information.",
    }

async def fetch_transport() -> dict[str, Any]:
    """Fetch transport data with resilient last-success snapshot fallback.

    Priority:
    1. OpenStreetMap/Overpass stops + route geometry.
    2. Department for Transport NaPTAN Bristol stop CSV.
    3. Last successful locally cached real-data snapshot.
    4. Explicit demo data only when LIVE_DATA=false.
    """
    key = "transport:bristol:v3.1"
    if cached := cache.get(key):
        return cached

    if not LIVE_DATA:
        result = _load_transport_snapshot() or demo_transport()
        cache.set(key, result, 300)
        return result

    errors: list[str] = []
    south, west, north, east = BRISTOL_BBOX
    query = f"""
    [out:json][timeout:25];
    (
      node["highway"="bus_stop"]({south},{west},{north},{east});
      node["public_transport"="platform"]["bus"="yes"]({south},{west},{north},{east});
      relation["type"="route"]["route"="bus"]({south},{west},{north},{east});
    );
    out tags geom 520;
    """

    for overpass_url in OVERPASS_URLS:
        try:
            async with httpx.AsyncClient(
                timeout=max(API_TIMEOUT, 25),
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            ) as client:
                response = await client.post(overpass_url, content=query)
                response.raise_for_status()
                result = _parse_overpass_transport(response.json())
                if not result.get("stops"):
                    raise ValueError("No bus stops returned")
                result["status"] = "mapped_open_data"
                result["source"] = "OpenStreetMap / Overpass"
                result["provider_url"] = overpass_url
                result["notice"] = (
                    "Mapped Bristol bus stops/routes from OpenStreetMap. "
                    "This is not a live vehicle-arrival feed."
                )
                _persist_transport_snapshot(result)
                cache.set(key, result, 900)
                return result
        except Exception as exc:
            errors.append(
                f"Overpass[{overpass_url}]:{type(exc).__name__}"
            )

    try:
        naptan = await _fetch_naptan_bristol()
        # Preserve stale OSM route geometry if available while refreshing stop
        # locations from the authoritative national NaPTAN stop dataset.
        stale = _load_transport_snapshot()
        if stale and stale.get("routes"):
            naptan["routes"] = stale["routes"]
            naptan["route_geometry_source"] = (
                "last successful OpenStreetMap route snapshot"
            )
            naptan["route_geometry_cached_at"] = stale.get("cached_at")
        naptan["errors_before_success"] = errors
        _persist_transport_snapshot(naptan)
        cache.set(key, naptan, 1800)
        return naptan
    except Exception as exc:
        errors.append(f"NaPTAN:{type(exc).__name__}")

    stale = _load_transport_snapshot()
    if stale:
        stale["provider_errors"] = errors
        cache.set(key, stale, 300)
        return stale

    result = {
        "stops": [],
        "routes": [],
        "source": "OpenStreetMap / Overpass + Department for Transport NaPTAN",
        "status": "unavailable",
        "notice": (
            "No transport provider is currently reachable and no last-success "
            "local snapshot exists yet. Run once with internet access to seed the cache."
        ),
        "provider_errors": errors,
    }
    cache.set(key, result, 120)
    return result

def build_zone_polygons(zones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    polygons = []
    for zone in zones:
        score = float(zone["score"])
        radius_lat = 0.0065 + score / 10000
        radius_lon = 0.0100 + score / 7000
        lat, lon = float(zone["lat"]), float(zone["lon"])
        ring = [
            [lat + radius_lat, lon],
            [lat + radius_lat * 0.55, lon + radius_lon * 0.85],
            [lat - radius_lat * 0.45, lon + radius_lon],
            [lat - radius_lat, lon],
            [lat - radius_lat * 0.45, lon - radius_lon],
            [lat + radius_lat * 0.55, lon - radius_lon * 0.85],
            [lat + radius_lat, lon],
        ]
        polygons.append({
            "id": zone["id"],
            "name": zone["name"],
            "score": score,
            "label": zone["label"],
            "coordinates": ring,
            "provenance": "model_estimated_zone",
        })
    return polygons

def build_safe_candidates(zones: list[dict[str, Any]], transport: dict[str, Any]) -> list[dict[str, Any]]:
    ranked = sorted(zones, key=lambda item: float(item["score"]))
    stops = transport.get("stops", [])
    routes = transport.get("routes", [])
    candidates = []

    for zone in ranked[:4]:
        zone_score = float(zone["score"])
        zone_lat = float(zone["lat"])
        zone_lon = float(zone["lon"])

        nearest_stops = sorted(
            (
                {
                    **stop,
                    "distance_km": round(
                        haversine_km(
                            zone_lat,
                            zone_lon,
                            float(stop["lat"]),
                            float(stop["lon"]),
                        ),
                        2,
                    ),
                }
                for stop in stops
            ),
            key=lambda item: item["distance_km"],
        )[:3]

        route_distances = []
        for route in routes:
            points = [
                point
                for segment in route.get("segments", [])
                for point in segment
                if len(point) >= 2
            ]
            if not points:
                continue
            distance = min(
                haversine_km(zone_lat, zone_lon, float(lat), float(lon))
                for lat, lon in points[::max(1, len(points) // 250)]
            )
            route_distances.append({
                "id": route.get("id"),
                "ref": route.get("ref") or "Bus",
                "name": route.get("name") or "Mapped bus route",
                "operator": route.get("operator"),
                "from": route.get("from"),
                "to": route.get("to"),
                "distance_km": round(distance, 2),
                "source": route.get("source", transport.get("source")),
            })
        nearest_routes = sorted(
            route_distances,
            key=lambda item: item["distance_km"],
        )[:3]

        safety_score = round(clamp(1.0 - zone_score / 100.0) * 100, 1)
        candidates.append({
            "id": f"candidate-{zone['id']}",
            "name": f"{zone['name']} lower-risk candidate area",
            "lat": zone["lat"],
            "lon": zone["lon"],
            "safety_score": safety_score,
            "current_zone_risk": zone_score,
            "risk_label": zone["label"],
            "status": "preferred" if zone_score < 32 else "best_available",
            "nearest_bus_stops": nearest_stops,
            "nearest_bus_routes": nearest_routes,
            "provenance": "model_estimated_candidate",
            "notice": (
                "Model-estimated lower-risk candidate area, not an official evacuation centre. "
                "Validate locally before any operational use."
            ),
        })
    return candidates

def _route_exposure(route_coordinates: list[list[float]], zones: list[dict[str, Any]]) -> dict[str, Any]:
    if not route_coordinates:
        return {"score": 100.0, "critical_hits": 0, "high_hits": 0}

    sample_step = max(1, len(route_coordinates) // 70)
    samples = route_coordinates[::sample_step]
    exposure = 0.0
    critical_hits = 0
    high_hits = 0

    for lon, lat in samples:
        nearest = min(
            zones,
            key=lambda z: haversine_km(lat, lon, float(z["lat"]), float(z["lon"])),
        )
        distance = haversine_km(lat, lon, float(nearest["lat"]), float(nearest["lon"]))
        if distance <= 2.0:
            zone_score = float(nearest["score"])
            exposure += zone_score * max(0.1, 1.0 - distance / 2.0)
            if zone_score >= 75:
                critical_hits += 1
            elif zone_score >= 55:
                high_hits += 1

    normalizer = max(1, len(samples))
    return {
        "score": round(min(100.0, exposure / normalizer), 1),
        "critical_hits": critical_hits,
        "high_hits": high_hits,
    }

async def fetch_safe_route(
    *,
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    zones: list[dict[str, Any]],
) -> dict[str, Any]:
    key = (
        f"route:{start_lat:.4f}:{start_lon:.4f}:"
        f"{end_lat:.4f}:{end_lon:.4f}:"
        + ":".join(f"{z['id']}={round(float(z['score']))}" for z in zones)
    )
    if cached := cache.get(key):
        return cached

    if not LIVE_DATA:
        geometry = {
            "type": "LineString",
            "coordinates": [[start_lon, start_lat], [end_lon, end_lat]],
        }
        result = {
            "status": "fallback",
            "source": "straight_line_demo",
            "selected": {
                "distance_km": round(haversine_km(start_lat, start_lon, end_lat, end_lon), 2),
                "duration_min": None,
                "exposure": _route_exposure(geometry["coordinates"], zones),
                "geometry": geometry,
            },
            "alternatives": [],
            "notice": "Offline straight-line demonstration; not a navigable road route.",
        }
        cache.set(key, result, 300)
        return result

    coordinates = f"{start_lon},{start_lat};{end_lon},{end_lat}"
    url = f"{OSRM_BASE_URL}/route/v1/driving/{coordinates}"
    params = {
        "alternatives": "2",
        "steps": "false",
        "geometries": "geojson",
        "overview": "full",
    }
    try:
        raw = await get_json(url, params=params)
        candidates = []
        for route in raw.get("routes", []):
            geometry = route.get("geometry") or {}
            coords = geometry.get("coordinates") or []
            candidates.append({
                "distance_km": round(float(route.get("distance", 0)) / 1000.0, 2),
                "duration_min": round(float(route.get("duration", 0)) / 60.0, 1),
                "exposure": _route_exposure(coords, zones),
                "geometry": geometry,
            })

        if not candidates:
            raise ValueError("OSRM returned no routes")

        candidates.sort(
            key=lambda item: (
                item["exposure"]["score"],
                item["duration_min"] or 99999,
            )
        )
        selected = candidates[0]
        result = {
            "status": "live_route_service",
            "source": "OSRM road-network route candidates",
            "selected": selected,
            "alternatives": candidates[1:],
            "notice": (
                "Lowest modelled flood-exposure route among returned route candidates. "
                "This is not official emergency navigation."
            ),
        }
    except Exception as exc:
        if STRICT_REAL_DATA:
            result = {
                "status": "unavailable",
                "source": "OSRM road-network route service",
                "selected": None,
                "alternatives": [],
                "notice": (
                    "The road-network provider is unavailable. V3 live mode does not "
                    "substitute a synthetic route."
                ),
                "error": type(exc).__name__,
            }
        else:
            geometry = {
                "type": "LineString",
                "coordinates": [[start_lon, start_lat], [end_lon, end_lat]],
            }
            result = {
                "status": "fallback",
                "source": "straight_line_demo",
                "selected": {
                    "distance_km": round(
                        haversine_km(start_lat, start_lon, end_lat, end_lon), 2
                    ),
                    "duration_min": None,
                    "exposure": _route_exposure(geometry["coordinates"], zones),
                    "geometry": geometry,
                },
                "alternatives": [],
                "notice": "Offline non-navigable demonstration geometry.",
                "error": type(exc).__name__,
            }

    cache.set(key, result, 300)
    return result


async def build_safest_route_from_location(
    *,
    start_lat: float,
    start_lon: float,
    scenario: str = "normal",
    future_hour: int = 0,
) -> dict[str, Any]:
    """Compare routes from a user-supplied location to lower-risk Bristol candidates.

    The supplied coordinates are used only for this request and are not persisted.
    """
    distance_from_bristol = haversine_km(
        start_lat,
        start_lon,
        BRISTOL["lat"],
        BRISTOL["lon"],
    )
    if distance_from_bristol > 60:
        raise HTTPException(
            400,
            "Current location is outside the Bristol study region (60 km limit).",
        )

    dashboard_data, transport_data = await asyncio.gather(
        build_dashboard(
            mode="scenario" if scenario != "normal" else "live",
            scenario=scenario,
            future_hour=future_hour,
        ),
        fetch_transport(),
    )
    zones = dashboard_data["zones"]
    candidates = build_safe_candidates(zones, transport_data)
    candidate_pool = sorted(
        candidates,
        key=lambda item: (
            float(item["current_zone_risk"]),
            -float(item["safety_score"]),
        ),
    )[:4]

    route_results = await asyncio.gather(
        *[
            fetch_safe_route(
                start_lat=start_lat,
                start_lon=start_lon,
                end_lat=float(candidate["lat"]),
                end_lon=float(candidate["lon"]),
                zones=zones,
            )
            for candidate in candidate_pool
        ]
    )

    ranked: list[dict[str, Any]] = []
    for destination, route_payload in zip(candidate_pool, route_results):
        selected = route_payload.get("selected")
        if not selected:
            ranked.append({
                "destination": destination,
                "route": route_payload,
                "decision_score": None,
                "eligible": False,
                "reason": "road-network route unavailable",
            })
            continue

        exposure = float((selected.get("exposure") or {}).get("score") or 0)
        destination_risk = float(destination["current_zone_risk"])
        duration = selected.get("duration_min")
        duration_penalty = (
            min(100.0, float(duration) / 45.0 * 100.0)
            if duration is not None
            else 50.0
        )
        decision_score = round(
            0.50 * destination_risk
            + 0.40 * exposure
            + 0.10 * duration_penalty,
            2,
        )
        ranked.append({
            "destination": destination,
            "route": route_payload,
            "decision_score": decision_score,
            "eligible": True,
            "score_components": {
                "destination_risk_weight": 0.50,
                "route_flood_exposure_weight": 0.40,
                "travel_time_penalty_weight": 0.10,
                "destination_risk": destination_risk,
                "route_exposure": exposure,
                "duration_penalty": round(duration_penalty, 2),
            },
        })

    eligible = [item for item in ranked if item["eligible"]]
    eligible.sort(key=lambda item: item["decision_score"])
    selected = eligible[0] if eligible else None

    return {
        "status": "route_selected" if selected else "route_unavailable",
        "user_location": {
            "lat": start_lat,
            "lon": start_lon,
            "distance_from_bristol_centre_km": round(distance_from_bristol, 2),
            "privacy": "Used for this request only; not persisted by the application.",
        },
        "scenario": scenario,
        "future_hour": future_hour,
        "selected": selected,
        "alternatives": eligible[1:],
        "unavailable_candidates": [item for item in ranked if not item["eligible"]],
        "nearby_transport": nearest_transport_from_point(
            lat=start_lat,
            lon=start_lon,
            transport=transport_data,
        ),
        "transport_provenance": {
            "status": transport_data.get("status"),
            "source": transport_data.get("source"),
            "cached_at": transport_data.get("cached_at"),
            "notice": transport_data.get("notice"),
        },
        "decision_method": {
            "objective": "minimise modelled flood exposure while favouring lower-risk destinations and reasonable travel time",
            "formula": "0.50*destination_risk + 0.40*route_exposure + 0.10*travel_time_penalty",
            "lower_score_is_better": True,
        },
        "notice": (
            "Research decision-support output only. It is not an official evacuation "
            "instruction or emergency-navigation service."
        ),
    }


async def build_decision_passport(
    *,
    start_lat: float,
    start_lon: float,
    scenario: str = "normal",
    future_hour: int = 0,
) -> dict[str, Any]:
    """Build a reproducible evidence trace for a personalised route decision.

    The passport is intended for dissertation/viva inspection. It records which
    evidence was official/observed, forecast, mapped, modelled or unavailable.
    Coordinates are returned to the caller but are not persisted by this function.
    """
    dashboard_data, route_data = await asyncio.gather(
        build_dashboard(
            mode="scenario" if scenario != "normal" else "live",
            scenario=scenario,
            future_hour=future_hour,
        ),
        build_safest_route_from_location(
            start_lat=start_lat,
            start_lon=start_lon,
            scenario=scenario,
            future_hour=future_hour,
        ),
    )

    selected = route_data.get("selected")
    highest = dashboard_data.get("decision_summary", {}).get("highest_risk_zone")
    quality = dashboard_data.get("data_quality", {})

    evidence_chain = [
        {
            "stage": "weather",
            "classification": "forecast/current public source",
            "status": quality.get("weather"),
            "source": dashboard_data.get("weather", {}).get("source"),
        },
        {
            "stage": "official_flood_warning",
            "classification": "official public evidence",
            "status": quality.get("flood_warnings"),
            "source": dashboard_data.get("flood_warnings", {}).get("source"),
            "active_count": dashboard_data.get("decision_summary", {}).get("active_ea_warnings", 0),
        },
        {
            "stage": "river_monitoring",
            "classification": "near-real-time public observation",
            "status": quality.get("river_stations"),
            "source": dashboard_data.get("stations", {}).get("source"),
        },
        {
            "stage": "rainfall_monitoring",
            "classification": "near-real-time public observation",
            "status": quality.get("rainfall_stations"),
            "source": dashboard_data.get("rainfall_observations", {}).get("source"),
        },
        {
            "stage": "terrain",
            "classification": "reference geospatial data",
            "status": quality.get("elevation"),
            "source": dashboard_data.get("elevation", {}).get("source"),
        },
        {
            "stage": "transport",
            "classification": "mapped/reference transport",
            "status": route_data.get("transport_provenance", {}).get("status"),
            "source": route_data.get("transport_provenance", {}).get("source"),
            "cached_at": route_data.get("transport_provenance", {}).get("cached_at"),
        },
        {
            "stage": "risk_reasoning",
            "classification": "project model estimate",
            "status": dashboard_data.get("meta", {}).get("model_status"),
            "source": dashboard_data.get("meta", {}).get("model"),
        },
        {
            "stage": "route_decision",
            "classification": "project decision-support output",
            "status": route_data.get("status"),
            "source": (
                selected.get("route", {}).get("selected", {}).get("source")
                if selected else None
            ),
        },
    ]

    return {
        "passport_version": "1.0",
        "application_version": "3.3.2",
        "captured_at": datetime.now(UTC).isoformat(),
        "purpose": (
            "Audit trail for a research lower-flood-exposure route decision. "
            "Designed to make provenance, model reasoning and limitations inspectable."
        ),
        "request": {
            "location": {
                "lat": start_lat,
                "lon": start_lon,
                "privacy": "Request-scoped; not intentionally persisted by the application.",
            },
            "scenario": scenario,
            "future_hour": future_hour,
        },
        "city_state": {
            "highest_model_risk_zone": highest,
            "max_model_risk": dashboard_data.get("meta", {}).get("max_risk"),
            "source_health_score": dashboard_data.get("meta", {}).get("data_health_score"),
            "active_ea_warnings": dashboard_data.get("decision_summary", {}).get("active_ea_warnings", 0),
            "official_warning_polygons": dashboard_data.get("decision_summary", {}).get("official_warning_polygons", 0),
        },
        "decision": {
            "status": route_data.get("status"),
            "selected": selected,
            "alternatives": route_data.get("alternatives", []),
            "method": route_data.get("decision_method"),
        },
        "evidence_chain": evidence_chain,
        "model_interpretation": {
            "live_risk_formula": (
                "100 * clamp(0.34*rainfall + 0.24*official_warning + "
                "0.19*local_sensitivity + 0.13*river_signal + "
                "0.07*road_disruption + 0.03*wind)"
            ),
            "route_formula": route_data.get("decision_method", {}).get("formula"),
            "lower_route_score_is_better": True,
            "not_a_probability": True,
        },
        "claim_boundaries": dashboard_data.get("claim_boundaries", []),
        "notice": (
            "Research evidence passport only. It is not an Environment Agency warning, "
            "an evacuation instruction, a guaranteed safest route, or operational emergency navigation."
        ),
    }

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield

app = FastAPI(
    title="Bristol Flood Twin API",
    version="3.3.2",
    description="UWE MSc Data Science research prototype for explainable urban flood-risk simulation.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "version": "3.3.2",
        "live_data_enabled": LIVE_DATA,
        "strict_real_data": STRICT_REAL_DATA,
        "time": datetime.now(UTC).isoformat(),
    }

@app.get("/api/dashboard")
async def dashboard(
    mode: Literal["live", "scenario", "replay"] = "live",
    scenario: Literal["normal", "heavy_storm", "river_surge", "road_disruption", "compound_event"] = "normal",
    future_hour: int = Query(0, ge=0, le=12),
    replay_date: date | None = None,
    replay_hour: int = Query(12, ge=0, le=23),
) -> dict[str, Any]:
    return await build_dashboard(
        mode=mode, scenario=scenario, future_hour=future_hour,
        replay_date=replay_date, replay_hour=replay_hour
    )

@app.get("/api/infrastructure")
async def infrastructure() -> dict[str, Any]:
    return await fetch_infrastructure()

@app.get("/api/satellite")
async def satellite(limit: int = Query(6, ge=1, le=12)) -> dict[str, Any]:
    return await fetch_satellite(limit)


@app.get("/api/transport")
async def transport() -> dict[str, Any]:
    """Return Bristol bus stops and bus-route geometry from OpenStreetMap/Overpass."""
    return await fetch_transport()

@app.get("/api/safety-map")
async def safety_map(
    mode: Literal["live", "scenario", "replay"] = "live",
    scenario: Literal["normal", "heavy_storm", "river_surge", "road_disruption", "compound_event"] = "normal",
    future_hour: int = Query(0, ge=0, le=12),
    replay_date: date | None = None,
    replay_hour: int = Query(12, ge=0, le=23),
) -> dict[str, Any]:
    dashboard_data, transport_data = await asyncio.gather(
        build_dashboard(
            mode=mode,
            scenario=scenario,
            future_hour=future_hour,
            replay_date=replay_date,
            replay_hour=replay_hour,
        ),
        fetch_transport(),
    )
    zones = dashboard_data["zones"]
    return {
        "danger_zones": build_zone_polygons(zones),
        "safe_candidates": build_safe_candidates(zones, transport_data),
        "transport_status": transport_data.get("status"),
        "notice": (
            "Danger polygons and lower-risk areas are model outputs. "
            "They are not official Environment Agency flood extents or evacuation sites."
        ),
    }

@app.get("/api/safe-route")
async def safe_route(
    from_zone: str,
    safe_area_id: str,
    scenario: Literal["normal", "heavy_storm", "river_surge", "road_disruption", "compound_event"] = "normal",
    future_hour: int = Query(0, ge=0, le=12),
) -> dict[str, Any]:
    dashboard_data, transport_data = await asyncio.gather(
        build_dashboard(mode="scenario" if scenario != "normal" else "live",
                        scenario=scenario, future_hour=future_hour),
        fetch_transport(),
    )
    zones = dashboard_data["zones"]
    zone = next((item for item in zones if item["id"] == from_zone), None)
    if not zone:
        raise HTTPException(404, "Unknown from_zone")

    candidates = build_safe_candidates(zones, transport_data)
    destination = next((item for item in candidates if item["id"] == safe_area_id), None)
    if not destination:
        raise HTTPException(404, "Unknown safe_area_id")

    route = await fetch_safe_route(
        start_lat=float(zone["lat"]),
        start_lon=float(zone["lon"]),
        end_lat=float(destination["lat"]),
        end_lon=float(destination["lon"]),
        zones=zones,
    )
    return {
        "from_zone": {"id": zone["id"], "name": zone["name"], "score": zone["score"]},
        "destination": destination,
        "route": route,
    }



@app.get("/api/safest-route-from-location")
async def safest_route_from_location(
    lat: float = Query(..., ge=49.0, le=61.0),
    lon: float = Query(..., ge=-9.0, le=3.0),
    scenario: Literal[
        "normal",
        "heavy_storm",
        "river_surge",
        "road_disruption",
        "compound_event",
    ] = "normal",
    future_hour: int = Query(0, ge=0, le=12),
) -> dict[str, Any]:
    """Choose the lowest-scoring research route from a browser-provided location."""
    return await build_safest_route_from_location(
        start_lat=lat,
        start_lon=lon,
        scenario=scenario,
        future_hour=future_hour,
    )



@app.get("/api/decision-passport")
async def decision_passport(
    lat: float = Query(..., ge=49.0, le=61.0),
    lon: float = Query(..., ge=-9.0, le=3.0),
    scenario: Literal[
        "normal",
        "heavy_storm",
        "river_surge",
        "road_disruption",
        "compound_event",
    ] = "normal",
    future_hour: int = Query(0, ge=0, le=12),
) -> dict[str, Any]:
    """Return an auditable provenance/model/route evidence chain for viva use."""
    return await build_decision_passport(
        start_lat=lat,
        start_lon=lon,
        scenario=scenario,
        future_hour=future_hour,
    )


@app.get("/api/official-flood-areas")
async def official_flood_areas() -> dict[str, Any]:
    """Return current EA warning-area GeoJSON for warnings near Bristol."""
    warnings = await fetch_flood_warnings()
    return await fetch_ea_official_flood_polygons(warnings.get("items", []))


@app.get("/api/rainfall-observations")
async def rainfall_observations() -> dict[str, Any]:
    """Return nearby Environment Agency observed rainfall readings."""
    return await fetch_ea_rainfall_stations()


@app.get("/api/forecast-uncertainty")
async def forecast_uncertainty() -> dict[str, Any]:
    """Return DWD ICON EPS precipitation ensemble mean/spread."""
    return await fetch_ensemble_uncertainty()


@app.get("/api/system-health")
async def system_health() -> dict[str, Any]:
    """Return provider availability without manufacturing replacement data."""
    if not LIVE_DATA:
        weather, warnings, stations, infrastructure_data, transport_data, satellite_data = await asyncio.gather(
            fetch_weather(),
            fetch_flood_warnings(),
            fetch_level_stations(),
            fetch_infrastructure(),
            fetch_transport(),
            fetch_satellite(3),
        )
        sources = {
            "weather": weather,
            "flood_warnings": warnings,
            "river_levels": stations,
            "ea_rainfall": {
                "status": "fallback",
                "source": "offline demo mode",
            },
            "elevation": {
                "status": "fallback",
                "source": "offline demo mode",
            },
            "forecast_uncertainty": {
                "status": "fallback",
                "source": "offline demo mode",
            },
            "infrastructure": infrastructure_data,
            "transport": transport_data,
            "satellite": satellite_data,
        }
        return {
            "status": "offline_demo",
            "strict_real_data": STRICT_REAL_DATA,
            "live_data_enabled": False,
            "health_score": 0,
            "sources": {
                name: {
                    "status": value.get("status"),
                    "source": value.get("source"),
                    "error": value.get("error"),
                }
                for name, value in sources.items()
            },
            "captured_at": datetime.now(UTC).isoformat(),
        }

    (
        weather,
        warnings,
        stations,
        rainfall,
        elevations,
        ensemble,
        infrastructure_data,
        transport_data,
        satellite_data,
    ) = await asyncio.gather(
        fetch_weather(),
        fetch_flood_warnings(),
        fetch_level_stations(),
        fetch_ea_rainfall_stations(),
        fetch_zone_elevations([(z.id, z.lat, z.lon) for z in ZONES]),
        fetch_ensemble_uncertainty(),
        fetch_infrastructure(),
        fetch_transport(),
        fetch_satellite(3),
    )
    sources = {
        "weather": weather,
        "flood_warnings": warnings,
        "river_levels": stations,
        "ea_rainfall": rainfall,
        "elevation": elevations,
        "forecast_uncertainty": ensemble,
        "infrastructure": infrastructure_data,
        "transport": transport_data,
        "satellite": satellite_data,
    }
    return {
        "status": "ok",
        "strict_real_data": STRICT_REAL_DATA,
        "live_data_enabled": True,
        "health_score": source_health_score(list(sources.values())),
        "sources": {
            name: {
                "status": value.get("status"),
                "source": value.get("source"),
                "error": value.get("error"),
            }
            for name, value in sources.items()
        },
        "captured_at": datetime.now(UTC).isoformat(),
    }


@app.get("/api/model-card")
async def model_card() -> dict[str, Any]:
    """Return explicit model scope and claim boundaries for dissertation/viva use."""
    trained_model_path = PROJECT_DIR / "research" / "outputs" / "flood_model.joblib"
    metrics_path = PROJECT_DIR / "research" / "outputs" / "metrics.json"
    return {
        "name": "Bristol Flood Twin Hybrid Risk Model V3.3",
        "status": "research_prototype",
        "transparent_model": "available",
        "trained_historical_model": "available" if trained_model_path.exists() else "not_yet_trained",
        "evaluation_metrics": "available" if metrics_path.exists() else "not_yet_generated",
        "prediction_claim": (
            "Zone-level short-horizon research risk score integrating rainfall, "
            "official warning signals, river-level context, local sensitivity, "
            "real DEM elevation and road sensitivity."
        ),
        "not_claimed": [
            "official Environment Agency flood forecast",
            "hydrodynamic flood-depth simulation",
            "official evacuation recommendation",
            "official emergency navigation",
            "satellite-confirmed inundation from catalogue metadata",
        ],
        "required_before_submission": [
            "run historical ML experiment on justified dates",
            "report temporal holdout and baseline comparison",
            "report calibration and ablation results",
            "document failure cases",
            "complete approved usability evaluation if included in dissertation",
        ],
    }



@app.get("/api/evaluation-results")
async def evaluation_results() -> dict[str, Any]:
    """Return generated historical evaluation artefacts if the experiment has been run."""
    outputs = PROJECT_DIR / "research" / "outputs"
    metrics_path = outputs / "metrics.json"
    baseline_path = outputs / "baseline_metrics.csv"
    ablation_path = outputs / "ablation_metrics.csv"
    calibration_path = outputs / "calibration.csv"
    importance_path = outputs / "feature_importance.csv"

    if not metrics_path.exists():
        return {
            "status": "not_generated",
            "message": (
                "Run research/train_historical_model.py on an internet-connected "
                "machine before claiming historical predictive validation."
            ),
            "required_command": (
                "python research/train_historical_model.py "
                "--start 2023-01-01 --end 2025-12-31"
            ),
        }

    import csv
    import json

    def read_csv(path: Path) -> list[dict[str, str]]:
        if not path.exists():
            return []
        with path.open("r", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    with metrics_path.open("r", encoding="utf-8") as handle:
        metrics = json.load(handle)

    return {
        "status": "generated",
        "metrics": metrics,
        "baselines": read_csv(baseline_path),
        "ablations": read_csv(ablation_path),
        "calibration": read_csv(calibration_path),
        "feature_importance": read_csv(importance_path)[:15],
        "artifacts": {
            "metrics_json": str(metrics_path.relative_to(PROJECT_DIR)),
            "baseline_metrics_csv": str(baseline_path.relative_to(PROJECT_DIR)),
            "ablation_metrics_csv": str(ablation_path.relative_to(PROJECT_DIR)),
            "calibration_csv": str(calibration_path.relative_to(PROJECT_DIR)),
            "feature_importance_csv": str(importance_path.relative_to(PROJECT_DIR)),
        },
    }


@app.get("/api/methodology")
async def methodology() -> dict[str, Any]:
    return {
        "research_question": (
            "Can an explainable geospatial risk model integrating rainfall forecasts, official flood signals, "
            "local sensitivity and response-network exposure provide more decision-useful short-horizon "
            "situational awareness than an alert-only dashboard?"
        ),
        "risk_model": {
            "type": "transparent hybrid weighted model",
            "weights": {
                "rainfall": 0.34, "official_warning": 0.24, "local_sensitivity": 0.19,
                "river_level_proxy": 0.13, "road_disruption": 0.07, "wind": 0.03
            },
            "caveat": "Weights are research assumptions and require calibration/validation before any operational use.",
        },
        "evaluation_plan": [
            "API response validation against source payloads",
            "historical replay with held-out storm periods",
            "scenario consistency and sensitivity testing",
            "baseline comparison against warning-only and rainfall-threshold dashboards",
            "usability study with anonymous participants after ethics approval",
        ],
    }

FRONTEND_DIST = FRONTEND_DIR / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="frontend-assets")

@app.get("/")
async def index() -> FileResponse:
    index_path = FRONTEND_DIST / "index.html"
    if not index_path.exists():
        raise HTTPException(
            404,
            "Frontend build not found. Run `cd frontend && npm install && npm run build`, "
            "or use `npm run dev` and open http://127.0.0.1:5173.",
        )
    return FileResponse(index_path)
