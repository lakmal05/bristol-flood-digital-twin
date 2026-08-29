import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { api } from "./services/api.js";
import { CommandCenterMap } from "./components/CommandCenterMap.jsx";
import {
  LeftAnalyticsPanel,
  RightIntelligencePanel,
  SimulationTimeline,
  SourceStrip,
  TopCommandBar
} from "./components/CommandCenterPanels.jsx";
import { BaselinePanel } from "./components/BaselinePanel.jsx";
import { ResearchDrawer } from "./components/ResearchDrawer.jsx";

const DEFAULT_LAYERS = {
  officialWarnings: true,
  modelRisk: true,
  lowerRisk: true,
  busRoutes: true,
  busStops: false,
  emergencyAssets: true,
  riverStations: true,
  rainfallStations: false
};

function dateDaysAgo(days) {
  const value = new Date();
  value.setDate(value.getDate() - days);
  return value.toISOString().slice(0, 10);
}

function localClock() {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/London",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit"
  }).format(new Date());
}

export default function App() {
  const [mode, setMode] = useState("live");
  const [scenario, setScenario] = useState("compound_event");
  const [futureHour, setFutureHour] = useState(0);
  const [replayDate, setReplayDate] = useState(dateDaysAgo(30));
  const [replayHour, setReplayHour] = useState(12);
  const [layers, setLayers] = useState(DEFAULT_LAYERS);
  const [baselineMode, setBaselineMode] = useState(false);

  const [data, setData] = useState(null);
  const [safety, setSafety] = useState(null);
  const [transport, setTransport] = useState(null);
  const [satellite, setSatellite] = useState(null);
  const [methodology, setMethodology] = useState(null);
  const [modelCard, setModelCard] = useState(null);
  const [systemHealth, setSystemHealth] = useState(null);
  const [evaluation, setEvaluation] = useState(null);

  const [selectedZoneId, setSelectedZoneId] = useState("harbourside");
  const [safeRoute, setSafeRoute] = useState(null);
  const [routeLoading, setRouteLoading] = useState(false);

  const [userLocation, setUserLocation] = useState(null);
  const [locationRoute, setLocationRoute] = useState(null);
  const [locationStatus, setLocationStatus] = useState("idle");
  const [locationRouteLoading, setLocationRouteLoading] = useState(false);

  const [loading, setLoading] = useState(true);
  const [refreshNonce, setRefreshNonce] = useState(0);
  const [error, setError] = useState("");
  const [researchOpen, setResearchOpen] = useState(false);
  const [clock, setClock] = useState(localClock());

  const queryState = useMemo(() => ({
    mode,
    scenario,
    futureHour,
    replayDate,
    replayHour
  }), [mode, scenario, futureHour, replayDate, replayHour]);

  const refreshAll = useCallback(() => {
    setRefreshNonce((value) => value + 1);
  }, []);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const [dashboard, safetyMap] = await Promise.all([
        api.dashboard(queryState),
        api.safetyMap(queryState)
      ]);

      setData(dashboard);
      setSafety(safetyMap);
      setSafeRoute(null);

      setSelectedZoneId((current) =>
        dashboard.zones.some((zone) => zone.id === current)
          ? current
          : dashboard.zones[0]?.id || ""
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [queryState, refreshNonce]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    Promise.allSettled([
      api.transport(),
      api.satellite(),
      api.methodology(),
      api.systemHealth(),
      api.modelCard(),
      api.evaluationResults()
    ]).then(([
      transportResult,
      satelliteResult,
      methodologyResult,
      healthResult,
      modelResult,
      evaluationResult
    ]) => {
      if (transportResult.status === "fulfilled") setTransport(transportResult.value);
      if (satelliteResult.status === "fulfilled") setSatellite(satelliteResult.value);
      if (methodologyResult.status === "fulfilled") setMethodology(methodologyResult.value);
      if (healthResult.status === "fulfilled") setSystemHealth(healthResult.value);
      if (modelResult.status === "fulfilled") setModelCard(modelResult.value);
      if (evaluationResult.status === "fulfilled") setEvaluation(evaluationResult.value);
    });
  }, [refreshNonce]);

  useEffect(() => {
    const timer = window.setInterval(() => setClock(localClock()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (mode !== "live") return undefined;
    const timer = window.setInterval(refreshAll, 300000);
    return () => window.clearInterval(timer);
  }, [mode, refreshAll]);

  useEffect(() => {
    if (!userLocation || !locationRoute || locationRouteLoading) return;
    if (mode === "replay") return;

    const recalculate = async () => {
      setLocationRouteLoading(true);
      try {
        const result = await api.safestRouteFromLocation({
          lat: userLocation.lat,
          lon: userLocation.lon,
          scenario: mode === "scenario" ? scenario : "normal",
          futureHour
        });
        setLocationRoute(result);
        setLocationStatus(
          result.status === "route_selected"
            ? "route_ready"
            : "route_unavailable"
        );
      } catch (err) {
        setLocationStatus("route_error");
      } finally {
        setLocationRouteLoading(false);
      }
    };

    recalculate();
  }, [mode, scenario, futureHour]);

  const buildZoneRoute = async (zone, candidate) => {
    if (!zone || !candidate) return;
    setRouteLoading(true);
    setError("");

    try {
      const result = await api.safeRoute({
        fromZone: zone.id,
        safeAreaId: candidate.id,
        scenario: mode === "scenario" ? scenario : "normal",
        futureHour
      });
      setSafeRoute(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setRouteLoading(false);
    }
  };

  const useMyLocation = () => {
    if (!navigator.geolocation) {
      setLocationStatus("unsupported");
      setError("This browser does not support geolocation.");
      return;
    }

    if (mode === "replay") {
      setError("Current-location routing is disabled during historical replay. Switch to Live or Scenario mode.");
      return;
    }

    setLocationStatus("requesting_permission");
    setLocationRouteLoading(true);
    setError("");

    navigator.geolocation.getCurrentPosition(
      async (position) => {
        const location = {
          lat: position.coords.latitude,
          lon: position.coords.longitude,
          accuracyM: position.coords.accuracy
        };

        setUserLocation(location);
        setLocationStatus("located");

        try {
          const result = await api.safestRouteFromLocation({
            lat: location.lat,
            lon: location.lon,
            scenario: mode === "scenario" ? scenario : "normal",
            futureHour
          });
          setLocationRoute(result);
          setLocationStatus(
            result.status === "route_selected"
              ? "route_ready"
              : "route_unavailable"
          );
        } catch (err) {
          setLocationStatus("route_error");
          setError(err.message);
        } finally {
          setLocationRouteLoading(false);
        }
      },
      (geoError) => {
        const messages = {
          1: "Location permission was denied.",
          2: "Your current location could not be determined.",
          3: "Location request timed out."
        };
        setLocationStatus("location_error");
        setLocationRouteLoading(false);
        setError(messages[geoError.code] || "Unable to obtain current location.");
      },
      {
        enableHighAccuracy: true,
        timeout: 12000,
        maximumAge: 60000
      }
    );
  };

  const exportDecisionPassport = async () => {
    if (!userLocation) {
      setError("Use your current location first, then export the decision passport.");
      return;
    }

    setError("");
    try {
      const payload = await api.decisionPassport({
        lat: userLocation.lat,
        lon: userLocation.lon,
        scenario: mode === "scenario" ? scenario : "normal",
        futureHour
      });

      const blob = new Blob([JSON.stringify(payload, null, 2)], {
        type: "application/json"
      });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `bristol-decision-passport-${new Date()
        .toISOString()
        .replaceAll(":", "-")}.json`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    }
  };


  return (
    <main className="cc-app">
      <TopCommandBar
        data={data}
        clock={clock}
        transport={transport}
        satellite={satellite}
        loading={loading}
        onRefresh={refreshAll}
        userLocation={userLocation}
        onUseLocation={useMyLocation}
        onResearch={() => setResearchOpen(true)}
      />

      <SourceStrip data={data} transport={transport} satellite={satellite} />

      {error && (
        <div className="cc-global-error">
          <AlertTriangle size={15} />
          <span>{error}</span>
          <button onClick={refreshAll}><RefreshCw size={12} /> RETRY</button>
        </div>
      )}

      <section className="cc-main-grid">
        <LeftAnalyticsPanel
          data={data}
          transport={transport}
          mode={mode}
          setMode={setMode}
          scenario={scenario}
          setScenario={setScenario}
          replayDate={replayDate}
          setReplayDate={setReplayDate}
          replayHour={replayHour}
          setReplayHour={setReplayHour}
          layers={layers}
          setLayers={setLayers}
          baselineMode={baselineMode}
          setBaselineMode={setBaselineMode}
        />

        <section className="cc-center-column">
          <CommandCenterMap
            data={data}
            safety={safety}
            transport={transport}
            selectedZoneId={selectedZoneId}
            setSelectedZoneId={setSelectedZoneId}
            userLocation={userLocation}
            locationRoute={locationRoute}
            safeRoute={safeRoute}
            baselineMode={baselineMode}
            layers={layers}
            onUseLocation={useMyLocation}
          />

          <SimulationTimeline
            data={data}
            futureHour={futureHour}
            setFutureHour={setFutureHour}
            mode={mode}
            scenario={scenario}
          />
        </section>

        {baselineMode ? (
          <BaselinePanel data={data} />
        ) : (
          <RightIntelligencePanel
            data={data}
            safety={safety}
            transport={transport}
            selectedZoneId={selectedZoneId}
            setSelectedZoneId={setSelectedZoneId}
            userLocation={userLocation}
            locationStatus={locationStatus}
            locationRoute={locationRoute}
            locationRouteLoading={locationRouteLoading}
            onUseLocation={useMyLocation}
            onBuildZoneRoute={buildZoneRoute}
            onExportDecisionPassport={exportDecisionPassport}
            safeRoute={safeRoute}
            routeLoading={routeLoading}
          />
        )}
      </section>

      <footer className="cc-footer">
        <span>RESEARCH PROTOTYPE · NOT AN OFFICIAL WARNING OR EMERGENCY-NAVIGATION SERVICE</span>
        <strong>V3.3.2 HARDENED COMMAND CENTRE</strong>
        <span>
          Official evidence · model estimates · mapped reference · stale cache are kept distinct
        </span>
      </footer>

      <ResearchDrawer
        open={researchOpen}
        onClose={() => setResearchOpen(false)}
        methodology={methodology}
        modelCard={modelCard}
        systemHealth={systemHealth}
        satellite={satellite}
        evaluation={evaluation}
        data={data}
      />
    </main>
  );
}
