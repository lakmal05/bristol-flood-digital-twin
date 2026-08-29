"""Verified public-data adapters used by the V3 research artefact.

Live mode never manufactures replacement observations. Provider failures are
returned as explicit ``unavailable`` states so the UI can degrade honestly.
"""
from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime
from typing import Any

import httpx

BRISTOL = {"lat": 51.4545, "lon": -2.5879}
USER_AGENT = "UWE-MSc-Bristol-Flood-Twin/3.0 academic-research-prototype"
API_TIMEOUT = float(os.getenv("API_TIMEOUT_SECONDS", "10"))

OPEN_METEO_ENSEMBLE = "https://ensemble-api.open-meteo.com/v1/ensemble"
OPEN_METEO_ELEVATION = "https://api.open-meteo.com/v1/elevation"
EA_BASE = "https://environment.data.gov.uk/flood-monitoring"


async def _get_json(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: float | None = None,
) -> Any:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    async with httpx.AsyncClient(
        timeout=timeout or API_TIMEOUT,
        follow_redirects=True,
        headers=headers,
    ) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        return response.json()


def _iso_age_minutes(value: str | None) -> float | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return round(max(0.0, (datetime.now(UTC) - parsed.astimezone(UTC)).total_seconds() / 60), 1)
    except ValueError:
        return None


async def fetch_ensemble_uncertainty(
    lat: float = BRISTOL["lat"],
    lon: float = BRISTOL["lon"],
) -> dict[str, Any]:
    """Return precipitation ensemble mean/spread for forecast uncertainty."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "precipitation,precipitation_spread",
        "models": "dwd_icon_eps_ensemble_mean_seamless",
        "forecast_days": 2,
        "timezone": "Europe/London",
    }
    try:
        raw = await _get_json(OPEN_METEO_ENSEMBLE, params=params)
        hourly = raw.get("hourly", {})
        times = hourly.get("time", [])
        mean = hourly.get("precipitation", [])
        spread = hourly.get("precipitation_spread", [])
        points = [
            {
                "time": times[index],
                "mean_mm": round(float(mean[index] or 0), 3),
                "spread_mm": round(float(spread[index] or 0), 3),
            }
            for index in range(min(len(times), len(mean), len(spread)))
        ]
        return {
            "status": "live_forecast",
            "source": "Open-Meteo DWD ICON EPS ensemble mean",
            "model": "dwd_icon_eps_ensemble_mean_seamless",
            "items": points,
            "captured_at": datetime.now(UTC).isoformat(),
        }
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "Open-Meteo ensemble API",
            "items": [],
            "error": type(exc).__name__,
            "captured_at": datetime.now(UTC).isoformat(),
        }


async def fetch_zone_elevations(
    coordinates: list[tuple[str, float, float]],
) -> dict[str, Any]:
    """Return real DEM elevation for project zone centres."""
    if not coordinates:
        return {"status": "unavailable", "source": "Open-Meteo Elevation API", "items": {}}
    params = {
        "latitude": ",".join(str(item[1]) for item in coordinates),
        "longitude": ",".join(str(item[2]) for item in coordinates),
    }
    try:
        raw = await _get_json(OPEN_METEO_ELEVATION, params=params)
        elevations = raw.get("elevation", [])
        items = {
            zone_id: round(float(elevations[index]), 1)
            for index, (zone_id, _, _) in enumerate(coordinates)
            if index < len(elevations) and elevations[index] is not None
        }
        return {
            "status": "live_reference",
            "source": "Open-Meteo Elevation API / Copernicus DEM GLO-90",
            "items": items,
            "captured_at": datetime.now(UTC).isoformat(),
        }
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "Open-Meteo Elevation API / Copernicus DEM GLO-90",
            "items": {},
            "error": type(exc).__name__,
            "captured_at": datetime.now(UTC).isoformat(),
        }


async def fetch_ea_rainfall_stations(
    lat: float = BRISTOL["lat"],
    lon: float = BRISTOL["lon"],
    distance_km: int = 25,
) -> dict[str, Any]:
    """Return nearby Environment Agency rainfall-station latest readings."""
    params = {
        "parameter": "rainfall",
        "lat": lat,
        "long": lon,
        "dist": distance_km,
        "_view": "full",
        "_limit": 30,
    }
    try:
        raw = await _get_json(f"{EA_BASE}/id/stations", params=params)
        items: list[dict[str, Any]] = []
        for station in raw.get("items", []):
            measures = station.get("measures") or []
            if isinstance(measures, dict):
                measures = [measures]
            for measure in measures:
                reading = measure.get("latestReading") or {}
                if reading.get("value") is None:
                    continue
                items.append({
                    "station_reference": station.get("stationReference"),
                    "label": station.get("label") or "EA rainfall station",
                    "lat": station.get("lat"),
                    "lon": station.get("long"),
                    "value": float(reading["value"]),
                    "date_time": reading.get("dateTime"),
                    "age_minutes": _iso_age_minutes(reading.get("dateTime")),
                    "unit": measure.get("unitName") or measure.get("unit"),
                    "period_seconds": measure.get("period"),
                    "source": "Environment Agency rainfall monitoring",
                })
                break
        items.sort(key=lambda item: item.get("age_minutes") if item.get("age_minutes") is not None else 10**9)
        return {
            "status": "near_real_time",
            "source": "Environment Agency rainfall monitoring API",
            "items": items,
            "captured_at": datetime.now(UTC).isoformat(),
        }
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "Environment Agency rainfall monitoring API",
            "items": [],
            "error": type(exc).__name__,
            "captured_at": datetime.now(UTC).isoformat(),
        }


async def _fetch_polygon(url: str) -> dict[str, Any] | None:
    try:
        value = await _get_json(url.replace("http://", "https://"), timeout=15)
        if isinstance(value, dict) and value.get("type") == "Feature":
            return value
        if isinstance(value, dict) and value.get("type") == "FeatureCollection":
            features = value.get("features") or []
            return features[0] if features else None
        if isinstance(value, dict) and value.get("coordinates"):
            return {"type": "Feature", "properties": {}, "geometry": value}
    except Exception:
        return None
    return None


async def fetch_ea_official_flood_polygons(
    warnings: list[dict[str, Any]],
    *,
    limit: int = 10,
) -> dict[str, Any]:
    """Fetch official GeoJSON boundaries for currently returned EA warnings."""
    requests: list[tuple[dict[str, Any], str]] = []
    seen: set[str] = set()
    for warning in warnings:
        if warning.get("active") is False:
            continue
        url = warning.get("polygon_url")
        if not url or url in seen:
            continue
        seen.add(url)
        requests.append((warning, url))
        if len(requests) >= limit:
            break

    if not requests:
        return {
            "status": "live_no_active_areas",
            "source": "Environment Agency flood-monitoring API",
            "items": [],
            "captured_at": datetime.now(UTC).isoformat(),
        }

    polygons = await asyncio.gather(*(_fetch_polygon(url) for _, url in requests))
    items = []
    for (warning, _), feature in zip(requests, polygons):
        if not feature:
            continue
        properties = dict(feature.get("properties") or {})
        properties.update({
            "description": warning.get("description"),
            "severity": warning.get("severity"),
            "severity_level": warning.get("severity_level"),
            "flood_area_id": warning.get("flood_area_id"),
            "source": "Environment Agency official flood-area polygon",
        })
        items.append({
            "type": "Feature",
            "properties": properties,
            "geometry": feature.get("geometry"),
        })

    return {
        "status": "near_real_time" if items else "unavailable",
        "source": "Environment Agency official flood-area polygons",
        "items": items,
        "captured_at": datetime.now(UTC).isoformat(),
    }


def source_health_score(sources: list[dict[str, Any]]) -> int:
    """Create a transparent source-availability score; not a hazard probability."""
    healthy = {
        "live",
        "live_reference",
        "live_forecast",
        "live_metadata",
        "near_real_time",
        "mapped_open_data",
        "live_route_service",
        "live_no_active_areas",
        "historical_observation",
        "reference_open_data",
    }
    if not sources:
        return 0
    available = sum(1 for source in sources if source.get("status") in healthy)
    return round(available / len(sources) * 100)
