import { useEffect, useMemo, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import {
  BusFront,
  Crosshair,
  Layers3,
  LocateFixed,
  MapPinned,
  ShieldCheck,
  TriangleAlert
} from "lucide-react";

const EMPTY = { type: "FeatureCollection", features: [] };

const MAP_STYLE = {
  version: 8,
  sources: {
    carto: {
      type: "raster",
      tiles: [
        "https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png",
        "https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png",
        "https://c.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png"
      ],
      tileSize: 256,
      attribution: "© OpenStreetMap contributors © CARTO"
    },
    imagery: {
      type: "raster",
      tiles: [
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
      ],
      tileSize: 256,
      attribution: "Esri World Imagery"
    }
  },
  layers: [
    {
      id: "imagery-base",
      type: "raster",
      source: "imagery",
      layout: { visibility: "visible" },
      paint: {
        "raster-brightness-min": 0.06,
        "raster-brightness-max": 0.66,
        "raster-saturation": -0.12,
        "raster-contrast": 0.18
      }
    },
    {
      id: "base",
      type: "raster",
      source: "carto",
      layout: { visibility: "none" },
      paint: {
        "raster-brightness-min": 0.08,
        "raster-brightness-max": 0.74,
        "raster-saturation": 0.02,
        "raster-contrast": 0.20
      }
    }
  ]
};

function circleFeature(lat, lon, radiusKm, properties = {}) {
  const points = 56;
  const coords = [];
  const latRadius = radiusKm / 111.32;
  const lonRadius = radiusKm / (111.32 * Math.max(0.25, Math.cos((lat * Math.PI) / 180)));

  for (let index = 0; index <= points; index += 1) {
    const angle = (index / points) * Math.PI * 2;
    coords.push([
      lon + Math.cos(angle) * lonRadius,
      lat + Math.sin(angle) * latRadius
    ]);
  }

  return {
    type: "Feature",
    properties,
    geometry: { type: "Polygon", coordinates: [coords] }
  };
}

function toRiskGeoJson(safety) {
  return {
    type: "FeatureCollection",
    features: (safety?.danger_zones || []).map((zone) => ({
      type: "Feature",
      properties: {
        id: zone.id,
        name: zone.name,
        score: zone.score,
        label: zone.label
      },
      geometry: {
        type: "Polygon",
        coordinates: [
          zone.coordinates.map(([lat, lon]) => [lon, lat])
        ]
      }
    }))
  };
}

function toZonePoints(zones = []) {
  return {
    type: "FeatureCollection",
    features: zones.map((zone) => ({
      type: "Feature",
      properties: {
        id: zone.id,
        name: zone.name,
        score: zone.score,
        label: zone.label,
        confidence: zone.confidence
      },
      geometry: {
        type: "Point",
        coordinates: [zone.lon, zone.lat]
      }
    }))
  };
}

function toSafeGeoJson(safety) {
  return {
    type: "FeatureCollection",
    features: (safety?.safe_candidates || []).map((candidate) =>
      circleFeature(candidate.lat, candidate.lon, 0.72, {
        id: candidate.id,
        name: candidate.name,
        safety_score: candidate.safety_score,
        risk: candidate.current_zone_risk
      })
    )
  };
}

function toTransportRoutes(transport) {
  const features = [];
  for (const route of transport?.routes || []) {
    for (const segment of route.segments || []) {
      if (segment.length < 2) continue;
      features.push({
        type: "Feature",
        properties: {
          id: route.id,
          ref: route.ref || "Bus",
          name: route.name || "Mapped bus route",
          operator: route.operator || ""
        },
        geometry: {
          type: "LineString",
          coordinates: segment.map(([lat, lon]) => [lon, lat])
        }
      });
    }
  }
  return { type: "FeatureCollection", features };
}

function pointsGeoJson(items, type, latKey = "lat", lonKey = "lon") {
  return {
    type: "FeatureCollection",
    features: (items || [])
      .filter((item) => Number.isFinite(Number(item[latKey])) && Number.isFinite(Number(item[lonKey])))
      .map((item, index) => ({
        type: "Feature",
        properties: {
          id: String(item.id || item.station_reference || `${type}-${index}`),
          name: item.name || item.label || type,
          type,
          asset_type: item.asset_type || "",
          value: item.value ?? item.latest?.value ?? "",
          unit: item.unit || item.latest?.unit || "",
          source: item.source || ""
        },
        geometry: {
          type: "Point",
          coordinates: [Number(item[lonKey]), Number(item[latKey])]
        }
      }))
  };
}

function officialGeoJson(data) {
  return {
    type: "FeatureCollection",
    features: (data?.official_flood_areas?.items || []).map((feature) => ({
      ...feature,
      properties: {
        ...(feature.properties || {}),
        severity_level: Number(feature.properties?.severity_level || 4)
      }
    }))
  };
}

function routeGeoJson(locationRoute, safeRoute) {
  const coordinates =
    locationRoute?.selected?.route?.selected?.geometry?.coordinates ||
    safeRoute?.route?.selected?.geometry?.coordinates ||
    [];

  if (!coordinates.length) return EMPTY;
  return {
    type: "FeatureCollection",
    features: [{
      type: "Feature",
      properties: {
        kind: "lower_exposure_route",
        source:
          locationRoute?.selected?.route?.source ||
          safeRoute?.route?.source ||
          "research route"
      },
      geometry: {
        type: "LineString",
        coordinates
      }
    }]
  };
}

function userGeoJson(location) {
  if (!location?.lat || !location?.lon) return EMPTY;
  return {
    type: "FeatureCollection",
    features: [{
      type: "Feature",
      properties: { name: "Your current location" },
      geometry: {
        type: "Point",
        coordinates: [location.lon, location.lat]
      }
    }]
  };
}

function setSource(map, id, data) {
  const source = map.getSource(id);
  if (source) {
    source.setData(data);
  } else {
    map.addSource(id, { type: "geojson", data });
  }
}

function addLayerIfMissing(map, layer, beforeId) {
  if (!map.getLayer(layer.id)) {
    map.addLayer(layer, beforeId);
  }
}

function riskFillExpression() {
  return [
    "match",
    ["get", "label"],
    "critical", "#dc163d",
    "high", "#ff6a2b",
    "moderate", "#f2b523",
    "low", "#2085b8",
    "#458ca8"
  ];
}

function riskLineExpression() {
  return [
    "match",
    ["get", "label"],
    "critical", "#ff526e",
    "high", "#ff9a57",
    "moderate", "#ffd45f",
    "low", "#44bfff",
    "#73c9e8"
  ];
}

export function CommandCenterMap({
  data,
  safety,
  transport,
  selectedZoneId,
  setSelectedZoneId,
  userLocation,
  locationRoute,
  safeRoute,
  baselineMode,
  layers,
  onUseLocation
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const [mapReady, setMapReady] = useState(false);
  const [mapMode, setMapMode] = useState("3d");
  const [baseMap, setBaseMap] = useState("satellite");

  const riskData = useMemo(() => toRiskGeoJson(safety), [safety]);
  const zonePoints = useMemo(() => toZonePoints(data?.zones), [data?.zones]);
  const safeData = useMemo(() => toSafeGeoJson(safety), [safety]);
  const busRouteData = useMemo(() => toTransportRoutes(transport), [transport]);
  const busStopData = useMemo(
    () => pointsGeoJson(transport?.stops || [], "bus_stop"),
    [transport]
  );
  const infraData = useMemo(
    () => pointsGeoJson(data?.infrastructure?.items || [], "infrastructure"),
    [data?.infrastructure?.items]
  );
  const riverData = useMemo(
    () => pointsGeoJson(data?.stations?.items || [], "river_station"),
    [data?.stations?.items]
  );
  const rainData = useMemo(
    () => pointsGeoJson(data?.rainfall_observations?.items || [], "rain_station"),
    [data?.rainfall_observations?.items]
  );
  const officialData = useMemo(() => officialGeoJson(data), [data]);
  const routeData = useMemo(
    () => routeGeoJson(locationRoute, safeRoute),
    [locationRoute, safeRoute]
  );
  const locationData = useMemo(() => userGeoJson(userLocation), [userLocation]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return undefined;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: MAP_STYLE,
      center: [-2.5879, 51.4545],
      zoom: 12.35,
      pitch: 58,
      bearing: -18,
      antialias: true,
      attributionControl: true
    });

    map.addControl(
      new maplibregl.NavigationControl({ visualizePitch: true }),
      "top-right"
    );

    map.on("load", () => {
      setMapReady(true);
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    setSource(map, "official", officialData);
    setSource(map, "risk", riskData);
    setSource(map, "zones", zonePoints);
    setSource(map, "safe", safeData);
    setSource(map, "bus-routes", busRouteData);
    setSource(map, "bus-stops", busStopData);
    setSource(map, "infra", infraData);
    setSource(map, "river", riverData);
    setSource(map, "rain", rainData);
    setSource(map, "route", routeData);
    setSource(map, "user", locationData);

    addLayerIfMissing(map, {
      id: "official-fill",
      type: "fill",
      source: "official",
      paint: {
        "fill-color": [
          "match",
          ["get", "severity_level"],
          1, "#ff193f",
          2, "#ff4b3e",
          3, "#ffc928",
          "#6c7b8b"
        ],
        "fill-opacity": 0.20
      }
    });

    addLayerIfMissing(map, {
      id: "official-line",
      type: "line",
      source: "official",
      paint: {
        "line-color": "#ff526e",
        "line-width": 3,
        "line-dasharray": [2, 1.5],
        "line-opacity": 0.95
      }
    });

    addLayerIfMissing(map, {
      id: "risk-glow",
      type: "line",
      source: "risk",
      paint: {
        "line-color": riskLineExpression(),
        "line-width": 14,
        "line-blur": 10,
        "line-opacity": 0.26
      }
    });

    addLayerIfMissing(map, {
      id: "risk-fill",
      type: "fill",
      source: "risk",
      paint: {
        "fill-color": riskFillExpression(),
        "fill-opacity": [
          "match",
          ["get", "label"],
          "critical", 0.64,
          "high", 0.50,
          "moderate", 0.36,
          "low", 0.25,
          0.28
        ]
      }
    });

    addLayerIfMissing(map, {
      id: "risk-outline",
      type: "line",
      source: "risk",
      paint: {
        "line-color": riskLineExpression(),
        "line-width": [
          "case",
          ["==", ["get", "id"], selectedZoneId || ""],
          5,
          2.2
        ],
        "line-opacity": 0.95
      }
    });

    addLayerIfMissing(map, {
      id: "safe-fill",
      type: "fill",
      source: "safe",
      paint: {
        "fill-color": "#24e190",
        "fill-opacity": 0.12
      }
    });

    addLayerIfMissing(map, {
      id: "safe-line",
      type: "line",
      source: "safe",
      paint: {
        "line-color": "#46f3aa",
        "line-width": 2.6,
        "line-dasharray": [1.3, 1.4],
        "line-opacity": 0.95
      }
    });

    addLayerIfMissing(map, {
      id: "bus-routes-line",
      type: "line",
      source: "bus-routes",
      paint: {
        "line-color": "#26b9ff",
        "line-width": 2.5,
        "line-opacity": 0.52
      }
    });

    addLayerIfMissing(map, {
      id: "route-glow",
      type: "line",
      source: "route",
      paint: {
        "line-color": "#27ffb0",
        "line-width": 12,
        "line-blur": 8,
        "line-opacity": 0.30
      }
    });

    addLayerIfMissing(map, {
      id: "route-line",
      type: "line",
      source: "route",
      paint: {
        "line-color": "#64ffc4",
        "line-width": 5,
        "line-opacity": 0.95
      }
    });

    addLayerIfMissing(map, {
      id: "zone-circles",
      type: "circle",
      source: "zones",
      paint: {
        "circle-radius": [
          "case",
          ["==", ["get", "id"], selectedZoneId || ""],
          9,
          6
        ],
        "circle-color": riskLineExpression(),
        "circle-stroke-color": "#06111c",
        "circle-stroke-width": 2,
        "circle-opacity": 0.98
      }
    });

    addLayerIfMissing(map, {
      id: "bus-stop-points",
      type: "circle",
      source: "bus-stops",
      paint: {
        "circle-radius": 3,
        "circle-color": "#4cd6ff",
        "circle-stroke-color": "#06111c",
        "circle-stroke-width": 1
      }
    });

    addLayerIfMissing(map, {
      id: "infra-points",
      type: "circle",
      source: "infra",
      paint: {
        "circle-radius": 5,
        "circle-color": [
          "match",
          ["get", "asset_type"],
          "hospital", "#2ff5bd",
          "fire_station", "#ff4d67",
          "police", "#55aaff",
          "#e7be54"
        ],
        "circle-stroke-color": "#07111b",
        "circle-stroke-width": 2
      }
    });

    addLayerIfMissing(map, {
      id: "river-points",
      type: "circle",
      source: "river",
      paint: {
        "circle-radius": 4.5,
        "circle-color": "#4889ff",
        "circle-stroke-color": "#9fc4ff",
        "circle-stroke-width": 1.2
      }
    });

    addLayerIfMissing(map, {
      id: "rain-points",
      type: "circle",
      source: "rain",
      paint: {
        "circle-radius": 4.5,
        "circle-color": "#a06cff",
        "circle-stroke-color": "#d9c4ff",
        "circle-stroke-width": 1.2
      }
    });

    addLayerIfMissing(map, {
      id: "user-glow",
      type: "circle",
      source: "user",
      paint: {
        "circle-radius": 18,
        "circle-color": "#2ce6ff",
        "circle-opacity": 0.16
      }
    });

    addLayerIfMissing(map, {
      id: "user-point",
      type: "circle",
      source: "user",
      paint: {
        "circle-radius": 7,
        "circle-color": "#6ff5ff",
        "circle-stroke-color": "#ffffff",
        "circle-stroke-width": 2
      }
    });

    const visibility = {
      "official-fill": layers.officialWarnings,
      "official-line": layers.officialWarnings,
      "risk-glow": !baselineMode && layers.modelRisk,
      "risk-fill": !baselineMode && layers.modelRisk,
      "risk-outline": !baselineMode && layers.modelRisk,
      "safe-fill": !baselineMode && layers.lowerRisk,
      "safe-line": !baselineMode && layers.lowerRisk,
      "bus-routes-line": !baselineMode && layers.busRoutes,
      "bus-stop-points": !baselineMode && layers.busStops,
      "infra-points": !baselineMode && layers.emergencyAssets,
      "river-points": layers.riverStations,
      "rain-points": !baselineMode && layers.rainfallStations,
      "route-glow": !baselineMode,
      "route-line": !baselineMode,
      "zone-circles": !baselineMode,
      "user-glow": !baselineMode,
      "user-point": !baselineMode
    };

    Object.entries(visibility).forEach(([id, visible]) => {
      if (map.getLayer(id)) {
        map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
      }
    });

    if (map.getLayer("risk-outline")) {
      map.setPaintProperty("risk-outline", "line-width", [
        "case",
        ["==", ["get", "id"], selectedZoneId || ""],
        5,
        2.2
      ]);
    }
  }, [
    mapReady,
    officialData,
    riskData,
    zonePoints,
    safeData,
    busRouteData,
    busStopData,
    infraData,
    riverData,
    rainData,
    routeData,
    locationData,
    selectedZoneId,
    layers,
    baselineMode
  ]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return undefined;

    const clickRisk = (event) => {
      const feature = event.features?.[0];
      if (!feature) return;
      setSelectedZoneId(feature.properties.id);
      new maplibregl.Popup({ closeButton: false, offset: 12 })
        .setLngLat(event.lngLat)
        .setHTML(`
          <div class="maplibre-popup">
            <small>MODEL RISK ZONE</small>
            <strong>${feature.properties.name}</strong>
            <span>${Math.round(Number(feature.properties.score || 0))}/100 · ${feature.properties.label}</span>
          </div>
        `)
        .addTo(map);
    };

    const clickOfficial = (event) => {
      const feature = event.features?.[0];
      if (!feature) return;
      new maplibregl.Popup({ closeButton: false, offset: 12 })
        .setLngLat(event.lngLat)
        .setHTML(`
          <div class="maplibre-popup maplibre-popup--official">
            <small>ENVIRONMENT AGENCY · OFFICIAL</small>
            <strong>${feature.properties.severity || "Flood warning area"}</strong>
            <span>${feature.properties.description || "Official public warning geometry"}</span>
          </div>
        `)
        .addTo(map);
    };

    map.on("click", "risk-fill", clickRisk);
    map.on("click", "official-fill", clickOfficial);
    map.on("mouseenter", "risk-fill", () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", "risk-fill", () => { map.getCanvas().style.cursor = ""; });

    return () => {
      map.off("click", "risk-fill", clickRisk);
      map.off("click", "official-fill", clickOfficial);
    };
  }, [mapReady, setSelectedZoneId]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    if (map.getLayer("imagery-base")) {
      map.setLayoutProperty("imagery-base", "visibility", baseMap === "satellite" ? "visible" : "none");
    }
    if (map.getLayer("base")) {
      map.setLayoutProperty("base", "visibility", baseMap === "dark" ? "visible" : "none");
    }
  }, [baseMap, mapReady]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady || !userLocation?.lat || !userLocation?.lon) return;
    map.flyTo({
      center: [userLocation.lon, userLocation.lat],
      zoom: Math.max(map.getZoom(), 14),
      pitch: mapMode === "3d" ? 58 : 0,
      bearing: mapMode === "3d" ? -18 : 0,
      duration: 1200
    });
  }, [userLocation, mapReady, mapMode]);

  const setMode = (mode) => {
    setMapMode(mode);
    const map = mapRef.current;
    if (!map) return;
    map.easeTo({
      pitch: mode === "3d" ? 58 : 0,
      bearing: mode === "3d" ? -18 : 0,
      duration: 700
    });
  };

  const changeBaseMap = (next) => {
    setBaseMap(next);
    const map = mapRef.current;
    if (!map) return;
    if (map.getLayer("imagery-base")) {
      map.setLayoutProperty("imagery-base", "visibility", next === "satellite" ? "visible" : "none");
    }
    if (map.getLayer("base")) {
      map.setLayoutProperty("base", "visibility", next === "dark" ? "visible" : "none");
    }
  };

  const resetView = () => {
    mapRef.current?.flyTo({
      center: [-2.5879, 51.4545],
      zoom: 12.35,
      pitch: mapMode === "3d" ? 58 : 0,
      bearing: mapMode === "3d" ? -18 : 0,
      duration: 900
    });
  };

  return (
    <section className="cc-map-panel">
      <div className="cc-map-toolbar">
        <div className="cc-map-title">
          <MapPinned size={15} />
          <span>LIVE 3D MAP — BRISTOL</span>
        </div>

        <div className="cc-map-mode">
          <button className={mapMode === "2d" ? "active" : ""} onClick={() => setMode("2d")}>
            2D
          </button>
          <button className={mapMode === "3d" ? "active" : ""} onClick={() => setMode("3d")}>
            3D
          </button>
        </div>

        <div className="cc-map-mode cc-map-basemap">
          <button className={baseMap === "satellite" ? "active" : ""} onClick={() => changeBaseMap("satellite")}>
            SAT
          </button>
          <button className={baseMap === "dark" ? "active" : ""} onClick={() => changeBaseMap("dark")}>
            DARK
          </button>
        </div>

        <button className="cc-map-action" onClick={resetView} title="Reset Bristol view">
          <Crosshair size={15} />
        </button>

        <button className="cc-map-action cc-map-location" onClick={onUseLocation}>
          <LocateFixed size={15} />
          <span>{userLocation ? "MY LOCATION" : "USE MY LOCATION"}</span>
        </button>
      </div>

      <div ref={containerRef} className="cc-map-canvas" />

      <div className="cc-map-fade" />
      <div className="cc-map-grid" />

      <div className="cc-map-legend">
        <strong>FLOOD RISK LEVEL</strong>
        <span><i className="risk-low" /> Lower</span>
        <span><i className="risk-moderate" /> Elevated</span>
        <span><i className="risk-high" /> High</span>
        <span><i className="risk-critical" /> Critical</span>
        <span><i className="risk-official" /> Official EA</span>
      </div>

      <div className="cc-map-provenance">
        <TriangleAlert size={12} />
        <span>Official EA geometry ≠ project model geometry</span>
      </div>

      <div className="cc-map-layer-summary">
        <div><Layers3 size={13} /> Layers</div>
        <span>{layers.modelRisk ? "Risk" : ""}</span>
        <span>{layers.busRoutes ? "Bus" : ""}</span>
        <span>{layers.emergencyAssets ? "Assets" : ""}</span>
        <span>{layers.riverStations ? "River" : ""}</span>
      </div>

      {locationRoute?.selected && (
        <div className="cc-route-map-card">
          <div className="cc-route-map-card__icon"><ShieldCheck size={17} /></div>
          <div>
            <small>LOWER-EXPOSURE ROUTE</small>
            <strong>{locationRoute.selected.destination?.name}</strong>
            <span>
              score {locationRoute.selected.decision_score} ·
              {" "}{locationRoute.selected.route?.selected?.distance_km ?? "—"} km
            </span>
          </div>
        </div>
      )}

      {transport?.status && (
        <div className={`cc-transport-chip cc-transport-chip--${transport.status}`}>
          <BusFront size={12} />
          <span>
            {transport.status === "stale_cache"
              ? "TRANSPORT · STALE CACHE"
              : transport.status === "mapped_open_data"
                ? "TRANSPORT · MAPPED"
                : transport.status === "fallback"
                  ? "TRANSPORT · DEMO"
                  : `TRANSPORT · ${transport.status.toUpperCase()}`}
          </span>
        </div>
      )}
    </section>
  );
}
