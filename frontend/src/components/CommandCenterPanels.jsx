import {
  Activity,
  AlertTriangle,
  Ambulance,
  BarChart3,
  BusFront,
  CloudRain,
  Crosshair,
  Database,
  Flame,
  Gauge,
  HeartPulse,
  History,
  LocateFixed,
  MapPin,
  Navigation,
  Play,
  Radio,
  RefreshCw,
  Route,
  Satellite,
  ShieldCheck,
  ShieldPlus,
  Siren,
  Sparkles,
  Thermometer,
  TrafficCone,
  TriangleAlert,
  Users,
  Waves,
  Wind
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";

const riskTone = (score = 0) => (
  score >= 75 ? "critical" : score >= 55 ? "high" : score >= 32 ? "moderate" : "low"
);

const sourceLabel = (status) => {
  const map = {
    live: "LIVE",
    near_real_time: "NEAR-REAL",
    mapped_open_data: "MAPPED",
    stale_cache: "STALE CACHE",
    live_metadata: "METADATA",
    live_forecast: "FORECAST",
    live_reference: "REFERENCE",
    unavailable: "UNAVAILABLE",
    fallback: "DEMO",
    offline_demo: "DEMO"
  };
  return map[status] || String(status || "UNKNOWN").replaceAll("_", " ").toUpperCase();
};

function MiniSpark({ data, dataKey = "risk", tone = "critical" }) {
  return (
    <div className="cc-mini-spark">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data}>
          <defs>
            <linearGradient id={`spark-${tone}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="currentColor" stopOpacity={0.48} />
              <stop offset="100%" stopColor="currentColor" stopOpacity={0.01} />
            </linearGradient>
          </defs>
          <Area
            type="monotone"
            dataKey={dataKey}
            stroke="currentColor"
            fill={`url(#spark-${tone})`}
            strokeWidth={1.6}
            dot={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

function RiskMetric({ icon: Icon, label, value, suffix, note, tone, spark }) {
  return (
    <article className={`cc-risk-card cc-risk-card--${tone}`}>
      <div className="cc-risk-card__icon"><Icon size={23} /></div>
      <div className="cc-risk-card__copy">
        <span>{label}</span>
        <div><strong>{value}</strong><b>{suffix}</b></div>
        <small>{note}</small>
      </div>
      <MiniSpark data={spark} tone={tone} />
    </article>
  );
}

export function TopCommandBar({
  data,
  clock,
  transport,
  satellite,
  loading,
  onRefresh,
  userLocation,
  onUseLocation,
  onResearch
}) {
  const weather = data?.weather?.current || {};
  const activeWarnings = data?.decision_summary?.active_ea_warnings || 0;
  const maxRisk = Math.round(data?.meta?.max_risk || 0);
  const alertTone = maxRisk >= 75 ? "critical" : maxRisk >= 55 ? "high" : "normal";

  return (
    <header className="cc-topbar">
      <div className="cc-brand">
        <div className="cc-crest"><Waves size={25} /></div>
        <div>
          <h1>AI DIGITAL TWIN <span>— BRISTOL</span></h1>
          <p>Flood Simulation & Emergency Response Decision-Support System</p>
        </div>
      </div>

      <div className="cc-top-stat cc-top-stat--clock">
        <Activity size={18} />
        <div>
          <strong>{clock}</strong>
          <span>{new Date().toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" })}</span>
        </div>
      </div>

      <div className="cc-top-stat">
        <CloudRain size={23} />
        <div>
          <strong>{weather.temperature ?? "—"}°C</strong>
          <span>{weather.precipitation ?? "—"} mm rain</span>
        </div>
      </div>

      <div className={`cc-alert-head cc-alert-head--${alertTone}`}>
        <AlertTriangle size={23} />
        <div>
          <strong>{activeWarnings ? "OFFICIAL ALERT" : `${riskTone(maxRisk).toUpperCase()} MODEL RISK`}</strong>
          <span>{activeWarnings ? `${activeWarnings} active EA warning(s)` : `City max ${maxRisk}/100`}</span>
        </div>
      </div>

      <div className="cc-live-stream">
        <i className={data?.data_quality?.score > 0 ? "online" : "offline"} />
        <div>
          <strong>Data Stream</strong>
          <span>{data?.data_quality?.score ?? 0}% source health</span>
        </div>
      </div>

      <button className="cc-top-action" onClick={onRefresh} title="Refresh all sources">
        <RefreshCw size={17} className={loading ? "spin" : ""} />
      </button>

      <button className="cc-location-head" onClick={onUseLocation}>
        <LocateFixed size={18} />
        <div>
          <strong>{userLocation ? "Location Ready" : "Use Location"}</strong>
          <span>{userLocation ? `±${Math.round(userLocation.accuracyM || 0)} m` : "Permission based"}</span>
        </div>
      </button>

      <button className="cc-research-head" onClick={onResearch}>
        <Sparkles size={17} />
        Research
      </button>
    </header>
  );
}

export function LeftAnalyticsPanel({
  data,
  transport,
  mode,
  setMode,
  scenario,
  setScenario,
  replayDate,
  setReplayDate,
  replayHour,
  setReplayHour,
  layers,
  setLayers,
  baselineMode,
  setBaselineMode
}) {
  const timeline = data?.timeline || [];
  const maxRisk = Math.round(data?.meta?.max_risk || 0);
  const inputs = data?.model_inputs || {};
  const rainPressure = Math.min(100, Math.round((Number(inputs.rain_next_6h_mm || 0) / 30) * 100));
  const riverPressure = Math.round(Number(inputs.river_signal || 0) * 100);
  const sourceHealth = Math.round(data?.data_quality?.score || 0);

  const rainBars = timeline.map((point) => ({
    hour: `+${point.hour}`,
    rain: Number(point.rain || 0)
  }));

  const toggleLayer = (key) => {
    setLayers((current) => ({ ...current, [key]: !current[key] }));
  };

  return (
    <aside className="cc-left-panel">
      <div className="cc-panel-title">AI RISK ANALYTICS</div>

      <RiskMetric
        icon={Waves}
        label="FLOOD RISK INDEX"
        value={maxRisk}
        suffix="%"
        note={`${data?.decision_summary?.highest_risk_zone?.name || "Bristol"} · ${riskTone(maxRisk)}`}
        tone={riskTone(maxRisk)}
        spark={timeline}
      />

      <RiskMetric
        icon={CloudRain}
        label="RAINFALL PRESSURE"
        value={rainPressure}
        suffix="%"
        note={`${inputs.rain_next_6h_mm ?? "—"} mm projected over 6h`}
        tone={rainPressure >= 70 ? "critical" : rainPressure >= 45 ? "moderate" : "low"}
        spark={timeline.map((item) => ({ risk: Math.min(100, Number(item.rain || 0) * 10) }))}
      />

      <RiskMetric
        icon={Gauge}
        label="RIVER SIGNAL"
        value={riverPressure}
        suffix="%"
        note={`${data?.decision_summary?.nearby_ea_level_stations ?? 0} EA stations nearby`}
        tone={riverPressure >= 70 ? "critical" : riverPressure >= 45 ? "moderate" : "low"}
        spark={timeline.map((item, index) => ({ risk: Math.min(100, riverPressure + index * 1.4) }))}
      />

      <RiskMetric
        icon={Database}
        label="SOURCE HEALTH"
        value={sourceHealth}
        suffix="%"
        note={transport?.status === "stale_cache" ? "Transport using stale real cache" : "Live/public source availability"}
        tone={sourceHealth >= 75 ? "low" : sourceHealth >= 45 ? "moderate" : "critical"}
        spark={timeline.map((_, index) => ({ risk: Math.max(0, sourceHealth - 8 + index) }))}
      />

      <section className="cc-left-block">
        <div className="cc-block-heading">
          <span>WEATHER OVERVIEW</span>
          <CloudRain size={14} />
        </div>

        <div className="cc-weather-grid">
          <div><CloudRain size={16} /><span>Rainfall</span><strong>{inputs.rain_next_6h_mm ?? "—"} mm</strong><small>next 6 hours</small></div>
          <div><Wind size={16} /><span>Wind</span><strong>{inputs.wind_kmh ?? "—"} km/h</strong><small>current</small></div>
          <div><Thermometer size={16} /><span>Temp</span><strong>{data?.weather?.current?.temperature ?? "—"}°C</strong><small>current</small></div>
        </div>

        <div className="cc-rain-chart">
          <div className="cc-chart-label"><span>RAINFALL FORECAST</span><small>mm</small></div>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rainBars}>
              <XAxis dataKey="hour" tick={{ fill: "#66788a", fontSize: 7 }} axisLine={false} tickLine={false} />
              <YAxis hide />
              <Tooltip
                cursor={{ fill: "rgba(255,255,255,.03)" }}
                contentStyle={{ background: "#07131f", border: "1px solid #1a3b50", borderRadius: 8, fontSize: 9 }}
              />
              <Bar dataKey="rain" fill="#159df2" radius={[2, 2, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="cc-left-block">
        <div className="cc-block-heading"><span>DIGITAL TWIN CONTROLS</span><Crosshair size={14} /></div>

        <div className="cc-mode-tabs">
          {["live", "scenario", "replay"].map((item) => (
            <button key={item} className={mode === item ? "active" : ""} onClick={() => setMode(item)}>
              {item === "live" && <Radio size={12} />}
              {item === "scenario" && <TriangleAlert size={12} />}
              {item === "replay" && <History size={12} />}
              {item.toUpperCase()}
            </button>
          ))}
        </div>

        {mode === "scenario" && (
          <div className="cc-scenario-list">
            {[
              ["heavy_storm", "Heavy Storm"],
              ["river_surge", "River Surge"],
              ["road_disruption", "Road Disruption"],
              ["compound_event", "Compound Event"]
            ].map(([id, label]) => (
              <button key={id} className={scenario === id ? "active" : ""} onClick={() => setScenario(id)}>
                {label}
              </button>
            ))}
          </div>
        )}

        {mode === "replay" && (
          <div className="cc-replay-controls">
            <label>DATE<input type="date" value={replayDate} onChange={(event) => setReplayDate(event.target.value)} /></label>
            <label>HOUR <strong>{String(replayHour).padStart(2, "0")}:00</strong>
              <input type="range" min="0" max="23" value={replayHour} onChange={(event) => setReplayHour(Number(event.target.value))} />
            </label>
          </div>
        )}

        <button className={baselineMode ? "cc-baseline-btn active" : "cc-baseline-btn"} onClick={() => setBaselineMode((value) => !value)}>
          <BarChart3 size={13} />
          {baselineMode ? "RETURN TO DIGITAL TWIN" : "OPEN ALERT-ONLY BASELINE"}
        </button>
      </section>

      <section className="cc-left-block">
        <div className="cc-block-heading"><span>MAP LAYERS</span><MapPin size={14} /></div>
        <div className="cc-layer-grid">
          {[
            ["officialWarnings", "EA"],
            ["modelRisk", "Risk"],
            ["lowerRisk", "Lower-risk"],
            ["busRoutes", "Bus routes"],
            ["busStops", "Stops"],
            ["emergencyAssets", "Services"],
            ["riverStations", "River"],
            ["rainfallStations", "Rain gauges"]
          ].map(([key, label]) => (
            <button key={key} className={layers[key] ? "active" : ""} onClick={() => toggleLayer(key)}>
              <i />{label}
            </button>
          ))}
        </div>
      </section>
    </aside>
  );
}

function statusCount(items, assetType) {
  return (items || []).filter((item) => item.asset_type === assetType).length;
}

export function RightIntelligencePanel({
  data,
  safety,
  transport,
  selectedZoneId,
  setSelectedZoneId,
  userLocation,
  locationStatus,
  locationRoute,
  locationRouteLoading,
  onUseLocation,
  onBuildZoneRoute,
  onExportDecisionPassport,
  safeRoute,
  routeLoading
}) {
  const zones = data?.zones || [];
  const selectedZone = zones.find((zone) => zone.id === selectedZoneId) || zones[0];
  const warnings = (data?.flood_warnings?.items || []).filter((warning) => warning.active !== false);
  const infrastructure = data?.infrastructure?.items || [];
  const safeCandidate = (safety?.safe_candidates || [])[0];
  const routeSelection = locationRoute?.selected;
  const nearestStop = locationRoute?.nearby_transport?.nearest_stops?.[0];

  const modelAlerts = [
    selectedZone && selectedZone.score >= 55
      ? {
          tone: "red",
          title: `${selectedZone.name} model risk is ${Math.round(selectedZone.score)}/100`,
          detail: selectedZone.explanation || "Model-estimated elevated risk"
        }
      : null,
    data?.model_inputs?.rain_next_6h_mm > 10
      ? {
          tone: "amber",
          title: "Heavy short-horizon rainfall signal",
          detail: `${data.model_inputs.rain_next_6h_mm} mm projected over six hours`
        }
      : null,
    transport?.status === "stale_cache"
      ? {
          tone: "amber",
          title: "Transport layer is using stale real cache",
          detail: "Mapped stop data is available, but freshness is reduced"
        }
      : null
  ].filter(Boolean);

  const services = [
    {
      icon: HeartPulse,
      name: "Hospitals",
      count: statusCount(infrastructure, "hospital"),
      note: "mapped OSM facilities",
      tone: "green"
    },
    {
      icon: Flame,
      name: "Fire Stations",
      count: statusCount(infrastructure, "fire_station"),
      note: "mapped OSM facilities",
      tone: "red"
    },
    {
      icon: ShieldPlus,
      name: "Police",
      count: statusCount(infrastructure, "police"),
      note: "mapped OSM facilities",
      tone: "blue"
    }
  ];

  const recommendations = [
    selectedZone
      ? {
          title: `Monitor ${selectedZone.name}`,
          detail: `${Math.round(selectedZone.score)}/100 model risk · inspect XAI drivers`
        }
      : null,
    routeSelection
      ? {
          title: `Lower-exposure destination: ${routeSelection.destination?.name}`,
          detail: `Decision score ${routeSelection.decision_score} · research route candidate`
        }
      : safeCandidate
        ? {
            title: `Candidate lower-risk area: ${safeCandidate.name}`,
            detail: `${Math.round(safeCandidate.safety_score)} safety score · not an official shelter`
          }
        : null,
    nearestStop
      ? {
          title: `Nearest mapped stop: ${nearestStop.name}`,
          detail: `${nearestStop.distance_km} km from your current location`
        }
      : {
          title: "Transport context",
          detail: `${transport?.stops?.length || 0} stops · ${sourceLabel(transport?.status)} provenance`
        }
  ].filter(Boolean);

  return (
    <aside className="cc-right-panel">
      <section className="cc-right-section">
        <div className="cc-right-heading">
          <span>LIVE ALERTS</span>
          <small>{warnings.length} official · {modelAlerts.length} model/system</small>
        </div>

        <div className="cc-alert-list">
          {warnings.slice(0, 3).map((warning, index) => (
            <article className="cc-alert-item cc-alert-item--red" key={`${warning.flood_area_id}-${index}`}>
              <AlertTriangle size={18} />
              <div>
                <strong>{warning.severity}</strong>
                <span>{warning.description}</span>
                <small>Environment Agency · official</small>
              </div>
            </article>
          ))}

          {modelAlerts.slice(0, Math.max(1, 4 - warnings.length)).map((item, index) => (
            <article className={`cc-alert-item cc-alert-item--${item.tone}`} key={`${item.title}-${index}`}>
              <TriangleAlert size={18} />
              <div>
                <strong>{item.title}</strong>
                <span>{item.detail}</span>
                <small>Project model/system status</small>
              </div>
            </article>
          ))}

          {!warnings.length && !modelAlerts.length && (
            <article className="cc-alert-item cc-alert-item--green">
              <ShieldCheck size={18} />
              <div>
                <strong>No current alert returned</strong>
                <span>Continue monitoring public sources and model state.</span>
                <small>No zero-risk claim is implied</small>
              </div>
            </article>
          )}
        </div>
      </section>

      <section className="cc-right-section">
        <div className="cc-right-heading">
          <span>EMERGENCY SERVICES CONTEXT</span>
          <small>mapped facilities</small>
        </div>
        <div className="cc-service-list">
          {services.map(({ icon: Icon, name, count, note, tone }) => (
            <article className={`cc-service-item cc-service-item--${tone}`} key={name}>
              <Icon size={19} />
              <div><strong>{name}</strong><span>{count} mapped</span><small>{note}</small></div>
              <i style={{ width: `${Math.min(100, 25 + count * 12)}%` }} />
            </article>
          ))}
        </div>
      </section>

      <section className="cc-right-section cc-location-section">
        <div className="cc-right-heading">
          <span>PERSONALISED RESILIENCE</span>
          <small>permission based</small>
        </div>

        <button className="cc-location-button" onClick={onUseLocation} disabled={locationRouteLoading}>
          <LocateFixed size={17} />
          <div>
            <strong>{locationRouteLoading ? "ANALYSING…" : userLocation ? "RE-CALCULATE FROM MY LOCATION" : "USE MY CURRENT LOCATION"}</strong>
            <span>{userLocation ? `Accuracy ±${Math.round(userLocation.accuracyM || 0)} m` : "Location is not intentionally persisted"}</span>
          </div>
        </button>

        {routeSelection && (
          <div className="cc-location-result">
            <div className="cc-location-result__head">
              <Navigation size={19} />
              <div>
                <span>LOWER-EXPOSURE ROUTE</span>
                <strong>{routeSelection.destination?.name}</strong>
              </div>
              <b>{routeSelection.decision_score}</b>
            </div>
            <div className="cc-location-metrics">
              <div><span>Distance</span><strong>{routeSelection.route?.selected?.distance_km ?? "—"} km</strong></div>
              <div><span>Exposure</span><strong>{routeSelection.score_components?.route_exposure ?? "—"}/100</strong></div>
              <div><span>Time</span><strong>{routeSelection.route?.selected?.duration_min ? `${routeSelection.route.selected.duration_min} min` : "—"}</strong></div>
            </div>
            {nearestStop && (
              <div className="cc-nearest-stop">
                <BusFront size={14} />
                <div><span>Nearest mapped bus stop</span><strong>{nearestStop.name}</strong><small>{nearestStop.distance_km} km · {sourceLabel(transport?.status)}</small></div>
              </div>
            )}

            <button className="cc-passport-btn" onClick={onExportDecisionPassport}>
              <Database size={14} />
              <div>
                <strong>EXPORT DECISION PASSPORT</strong>
                <span>Provenance + model reasoning + route evidence</span>
              </div>
            </button>
          </div>
        )}

        {!routeSelection && locationStatus && locationStatus !== "idle" && (
          <div className="cc-location-status">{String(locationStatus).replaceAll("_", " ")}</div>
        )}
      </section>

      <section className="cc-right-section">
        <div className="cc-right-heading">
          <span>AI RECOMMENDATIONS</span>
          <small>decision support</small>
        </div>

        <div className="cc-recommendations">
          {recommendations.map((item, index) => (
            <article key={item.title}>
              <b>{index + 1}</b>
              <div><strong>{item.title}</strong><span>{item.detail}</span></div>
            </article>
          ))}
        </div>

        {selectedZone && safeCandidate && (
          <button
            className="cc-zone-route-btn"
            onClick={() => onBuildZoneRoute(selectedZone, safeCandidate)}
            disabled={routeLoading}
          >
            <Route size={14} />
            {routeLoading ? "ANALYSING…" : "COMPARE ZONE → LOWER-RISK ROUTE"}
          </button>
        )}
      </section>
    </aside>
  );
}

function timelineIndexData(data, hour) {
  const point = (data?.timeline || []).find((item) => Number(item.hour) === Number(hour));
  if (point) return point;
  const timeline = data?.timeline || [];
  if (!timeline.length) return { risk: 0, rain: 0 };
  return timeline[Math.min(timeline.length - 1, hour)] || timeline[0];
}

export function SimulationTimeline({
  data,
  futureHour,
  setFutureHour,
  mode,
  scenario
}) {
  const hours = [0, 1, 3, 6, 9, 12];

  return (
    <section className="cc-bottom-timeline">
      <div className="cc-timeline-heading">
        <div>
          <span>SIMULATION TIMELINE</span>
          <small>{mode === "scenario" ? scenario.replaceAll("_", " ") : mode}</small>
        </div>
        <div className="cc-timeline-play"><Play size={15} fill="currentColor" /></div>
      </div>

      <div className="cc-timeline-track">
        {hours.map((hour) => (
          <button key={hour} className={futureHour === hour ? "active" : ""} onClick={() => setFutureHour(hour)}>
            <i />
            <strong>{hour === 0 ? "NOW" : `${hour} HOUR${hour === 1 ? "" : "S"}`}</strong>
          </button>
        ))}
      </div>

      <div className="cc-timeline-cards">
        {hours.map((hour) => {
          const point = timelineIndexData(data, hour);
          const tone = riskTone(point.risk);
          return (
            <button
              key={`card-${hour}`}
              className={`cc-time-card cc-time-card--${tone} ${futureHour === hour ? "active" : ""}`}
              onClick={() => setFutureHour(hour)}
            >
              <div className="cc-time-card__map">
                <span className="cc-time-river" />
                <span className="cc-time-hotspot cc-time-hotspot--one" />
                <span className="cc-time-hotspot cc-time-hotspot--two" />
                <span className="cc-time-hotspot cc-time-hotspot--three" />
                <b>{Math.round(point.risk || 0)}</b>
              </div>
              <div className="cc-time-card__label">
                <strong>{hour === 0 ? "NOW" : `+${hour}H`}</strong>
                <span>{Number(point.rain || 0).toFixed(1)} mm</span>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}

export function SourceStrip({ data, transport, satellite }) {
  const quality = data?.data_quality || {};
  const items = [
    ["Weather", quality.weather],
    ["EA Flood", quality.flood_warnings],
    ["River", quality.river_stations],
    ["Rain gauges", quality.rainfall_stations],
    ["Transport", transport?.status],
    ["Sentinel-1", satellite?.status]
  ];

  return (
    <div className="cc-source-strip">
      {items.map(([label, status]) => (
        <span key={label} className={`cc-source-badge cc-source-badge--${status || "unknown"}`}>
          <i />{label}<b>{sourceLabel(status)}</b>
        </span>
      ))}
    </div>
  );
}
