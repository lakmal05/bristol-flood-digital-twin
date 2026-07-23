import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import { AlertTriangle, Activity, Satellite, Route, Brain, CloudRain, Radio, Shield } from "lucide-react";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, BarChart, Bar } from "recharts";
import { getLive, simulate, route } from "./api";
import "./styles.css";

const demoFallback = {
  city: "Bristol",
  overall_status: "DEMO",
  hours_ahead: 3,
  generated_at: new Date().toISOString(),
  weather: { rainfall_mm_next_6h: 18.5, max_hourly_rain_mm: 5.2, wind_kmh: 31, temperature_c: 11.5, source: "Offline demo" },
  alerts: [{ severity: "warning", title: "Demo mode", message: "Backend not connected. Start FastAPI server to use live APIs." }],
  zones: []
};

function riskClass(level) {
  return level === "HIGH" ? "high" : level === "MEDIUM" ? "medium" : "low";
}

function Header({ data }) {
  return <header className="topbar">
    <div>
      <h1>AI Digital Twin of Bristol</h1>
      <p>Disaster simulation · satellite verification · emergency response optimisation</p>
    </div>
    <div className="status-pill">
      <Radio size={16} />
      <span>{data?.overall_status || "Loading"}</span>
    </div>
  </header>;
}

function MetricCard({ icon, title, value, sub }) {
  return <div className="metric-card">
    <div className="metric-icon">{icon}</div>
    <div>
      <p>{title}</p>
      <strong>{value}</strong>
      <small>{sub}</small>
    </div>
  </div>;
}

function DigitalTwinMap({ zones, selected, setSelected, satelliteEnabled }) {
  const safeZones = zones?.length ? zones : [
    { zone: { id: "z01", name:"City Centre", lat:51.4545, lon:-2.5879 }, flood_probability:.58, traffic_collapse_probability:.52, risk_level:"MEDIUM", satellite:{change_detection_score:.46}},
    { zone: { id: "z04", name:"St Philip's Marsh", lat:51.449, lon:-2.565 }, flood_probability:.82, traffic_collapse_probability:.70, risk_level:"HIGH", satellite:{change_detection_score:.75}},
    { zone: { id: "z05", name:"Clifton", lat:51.4619, lon:-2.6198 }, flood_probability:.25, traffic_collapse_probability:.31, risk_level:"LOW", satellite:{change_detection_score:.22}},
    { zone: { id: "z06", name:"Avonmouth", lat:51.5, lon:-2.699 }, flood_probability:.79, traffic_collapse_probability:.62, risk_level:"HIGH", satellite:{change_detection_score:.71}},
  ];

  return <section className="map-panel">
    <div className="map-toolbar">
      <span>Bristol spatial risk map</span>
      <span className={satelliteEnabled ? "sat-on" : "sat-off"}>
        <Satellite size={14}/> Satellite layer {satelliteEnabled ? "ON" : "OFF"}
      </span>
    </div>
    <div className="fake-map">
      <svg viewBox="0 0 900 560" className="city-svg">
        <defs>
          <filter id="glow"><feGaussianBlur stdDeviation="4" result="coloredBlur"/><feMerge><feMergeNode in="coloredBlur"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
          <linearGradient id="river" x1="0" x2="1"><stop offset="0%" stopColor="#37b7ff"/><stop offset="100%" stopColor="#1b6cff"/></linearGradient>
        </defs>
        <path d="M60,350 C200,240 290,420 430,300 C560,180 640,370 830,230" fill="none" stroke="url(#river)" strokeWidth="18" opacity="0.65"/>
        <path d="M120,80 L820,480 M90,430 L760,110 M240,40 L410,520 M520,60 L500,510 M50,250 L850,270" stroke="#40506d" strokeWidth="6" opacity="0.75"/>
        <path d="M110,120 L780,430 M170,520 L690,60 M90,330 L840,155" stroke="#24314a" strokeWidth="3" opacity="0.9"/>
        {satelliteEnabled && <g opacity="0.35">
          <ellipse cx="420" cy="320" rx="190" ry="70" fill="#38bdf8" filter="url(#glow)" />
          <ellipse cx="705" cy="245" rx="120" ry="55" fill="#38bdf8" filter="url(#glow)" />
        </g>}
        {safeZones.map((r, idx) => {
          const x = 110 + idx * 105 + (idx % 3) * 60;
          const y = 130 + (idx % 4) * 82;
          const cls = riskClass(r.risk_level);
          const radius = 28 + Math.round((r.flood_probability || 0.2) * 28);
          return <g key={r.zone.id} onClick={() => setSelected(r)} className="zone-dot" transform={`translate(${x}, ${y})`}>
            <circle r={radius} className={`risk-circle ${cls}`} />
            <circle r="8" fill="#fff" />
            <text x="0" y={radius + 22} textAnchor="middle">{r.zone.name}</text>
          </g>
        })}
      </svg>
      <div className="map-legend">
        <span><b className="dot low"></b> Safe</span>
        <span><b className="dot medium"></b> Moderate</span>
        <span><b className="dot high"></b> High danger</span>
      </div>
    </div>
    {selected && <div className="map-popup">
      <strong>{selected.zone.name}</strong>
      <span>Flood: {Math.round(selected.flood_probability * 100)}%</span>
      <span>Traffic collapse: {Math.round(selected.traffic_collapse_probability * 100)}%</span>
      <span>Satellite evidence: {Math.round(selected.satellite.change_detection_score * 100)}%</span>
    </div>}
  </section>;
}

function LeftPanel({ data, hours, setHours, scenario, setScenario, runSimulation }) {
  const chart = [
    { t: "Now", risk: 20 },
    { t: "1h", risk: Math.round((data?.zones?.[0]?.flood_probability || .3) * 70) },
    { t: "3h", risk: Math.round((data?.zones?.[0]?.flood_probability || .45) * 90) },
    { t: "6h", risk: Math.round((data?.zones?.[0]?.flood_probability || .55) * 100) },
  ];
  return <aside className="side-panel">
    <h2><Brain size={18}/> AI Analytics</h2>
    <MetricCard icon={<CloudRain />} title="Rainfall next 6h" value={`${data.weather.rainfall_mm_next_6h} mm`} sub={data.weather.source} />
    <MetricCard icon={<Activity />} title="Max hourly rain" value={`${data.weather.max_hourly_rain_mm} mm`} sub="Flood pressure variable" />
    <MetricCard icon={<Shield />} title="Highest risk zone" value={data.zones?.[0]?.zone?.name || "Loading"} sub={data.zones?.[0]?.risk_level || "—"} />

    <div className="control-block">
      <label>Future simulation: {hours}h</label>
      <input type="range" min="1" max="24" value={hours} onChange={(e)=>setHours(Number(e.target.value))}/>
    </div>

    <div className="control-block">
      <label>Scenario generator</label>
      <select value={scenario} onChange={(e)=>setScenario(e.target.value)}>
        <option value="normal">Normal monitoring</option>
        <option value="heavy_storm">Heavy storm</option>
        <option value="extreme_rainfall">Extreme rainfall</option>
        <option value="river_overflow">River overflow</option>
        <option value="infrastructure_failure">Infrastructure failure</option>
      </select>
      <button onClick={runSimulation}>Run AI simulation</button>
    </div>

    <div className="chart-card">
      <p>Projected risk curve</p>
      <ResponsiveContainer width="100%" height={150}>
        <LineChart data={chart}>
          <XAxis dataKey="t" stroke="#8aa0c7" />
          <YAxis stroke="#8aa0c7" />
          <Tooltip />
          <Line type="monotone" dataKey="risk" strokeWidth={3} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  </aside>
}

function RightPanel({ data, selected, routePlan, runRoute }) {
  const riskBars = (data.zones || []).slice(0, 5).map(z => ({ name: z.zone.name.split(" ")[0], flood: Math.round(z.flood_probability*100), traffic: Math.round(z.traffic_collapse_probability*100) }));
  return <aside className="side-panel">
    <h2><AlertTriangle size={18}/> Live Alerts</h2>
    <div className="alerts">
      {(data.alerts || []).map((a, i) => <div key={i} className={`alert ${a.severity}`}>
        <strong>{a.title}</strong>
        <p>{a.message}</p>
      </div>)}
    </div>

    <div className="chart-card">
      <p>Risk comparison</p>
      <ResponsiveContainer width="100%" height={160}>
        <BarChart data={riskBars}>
          <XAxis dataKey="name" stroke="#8aa0c7" />
          <YAxis stroke="#8aa0c7" />
          <Tooltip />
          <Bar dataKey="flood" />
          <Bar dataKey="traffic" />
        </BarChart>
      </ResponsiveContainer>
    </div>

    <div className="explain-card">
      <h3>Explainable AI</h3>
      {selected ? selected.explanation?.map((x, i) => <p key={i}>• {x}</p>) : <p>Click a map zone to see why the AI classified its risk.</p>}
    </div>

    <div className="route-card">
      <h3><Route size={16}/> Emergency route</h3>
      <button onClick={runRoute}>Optimise Avonmouth → City Centre</button>
      {routePlan && <>
        <strong>{routePlan.estimated_delay_minutes} min estimated delay</strong>
        <p>{routePlan.route.join(" → ")}</p>
      </>}
    </div>
  </aside>
}

function App() {
  const [data, setData] = useState(demoFallback);
  const [selected, setSelected] = useState(null);
  const [hours, setHours] = useState(3);
  const [scenario, setScenario] = useState("heavy_storm");
  const [satelliteEnabled, setSatelliteEnabled] = useState(true);
  const [routePlan, setRoutePlan] = useState(null);
  const [error, setError] = useState("");

  async function loadLive(h = hours) {
    try {
      setError("");
      const live = await getLive(h);
      setData(live);
      setSelected(live.zones?.[0]);
    } catch (e) {
      setError("Backend not connected. Showing demo mode.");
    }
  }

  async function runSimulation() {
    try {
      const sim = await simulate({ scenario, hours_ahead: hours, rainfall_multiplier: 1 });
      setData(sim);
      setSelected(sim.zones?.[0]);
    } catch(e) {
      setError("Simulation failed. Check backend server.");
    }
  }

  async function runRoute() {
    try {
      const r = await route("z06", "z01");
      setRoutePlan(r);
    } catch(e) {
      setError("Route optimisation failed. Check backend server.");
    }
  }

  useEffect(() => { loadLive(3); }, []);
  useEffect(() => { const t = setTimeout(()=>loadLive(hours), 400); return () => clearTimeout(t); }, [hours]);

  return <div className="app">
    <Header data={data}/>
    {error && <div className="error-banner">{error}</div>}
    <main className="dashboard">
      <LeftPanel data={data} hours={hours} setHours={setHours} scenario={scenario} setScenario={setScenario} runSimulation={runSimulation}/>
      <div className="center-stack">
        <div className="mode-row">
          <button className={satelliteEnabled ? "active" : ""} onClick={()=>setSatelliteEnabled(!satelliteEnabled)}>
            <Satellite size={16}/> Toggle Satellite Verification
          </button>
          <button onClick={()=>loadLive(hours)}>Refresh live data</button>
        </div>
        <DigitalTwinMap zones={data.zones} selected={selected} setSelected={setSelected} satelliteEnabled={satelliteEnabled}/>
      </div>
      <RightPanel data={data} selected={selected} routePlan={routePlan} runRoute={runRoute}/>
    </main>
  </div>
}

createRoot(document.getElementById("root")).render(<App />);
