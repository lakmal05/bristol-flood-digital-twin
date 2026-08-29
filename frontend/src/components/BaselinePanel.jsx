import {
  Activity,
  CloudRain,
  Gauge,
  RadioTower,
  TriangleAlert,
  Waves
} from "lucide-react";

export function BaselinePanel({ data }) {
  const current = data?.weather?.current || {};
  const warnings = (data?.flood_warnings?.items || []).filter((item) => item.active !== false);
  const stations = data?.stations?.items || [];

  return (
    <aside className="baseline-panel panel-frame">
      <div className="baseline-heading">
        <span className="micro-label">RESEARCH CONTROL CONDITION</span>
        <h2>CONVENTIONAL ALERT DASHBOARD</h2>
        <p>
          This view intentionally removes model risk, simulation, XAI, lower-risk
          candidates and flood-exposure routing so it can be compared with the
          digital-twin workflow during evaluation.
        </p>
      </div>

      <section className="baseline-card">
        <div className="baseline-card__title"><CloudRain size={15} /> CURRENT WEATHER</div>
        <div className="baseline-metrics">
          <div><span>Precipitation</span><strong>{current.precipitation ?? "—"} mm</strong></div>
          <div><span>Temperature</span><strong>{current.temperature ?? "—"} °C</strong></div>
          <div><span>Wind</span><strong>{current.wind_speed ?? "—"} km/h</strong></div>
        </div>
      </section>

      <section className="baseline-card">
        <div className="baseline-card__title"><RadioTower size={15} /> EA FLOOD WARNINGS</div>
        {warnings.length ? warnings.slice(0, 6).map((warning, index) => (
          <article className="baseline-warning" key={`${warning.flood_area_id}-${index}`}>
            <TriangleAlert size={14} />
            <div>
              <strong>{warning.severity}</strong>
              <span>{warning.description}</span>
              <small>{warning.message || "No additional commentary returned."}</small>
            </div>
          </article>
        )) : (
          <div className="baseline-empty">No active Bristol-area warning returned.</div>
        )}
      </section>

      <section className="baseline-card">
        <div className="baseline-card__title"><Waves size={15} /> RIVER LEVEL READINGS</div>
        <div className="baseline-stations">
          {stations.slice(0, 6).map((station, index) => (
            <div key={`${station.station_reference || station.label}-${index}`}>
              <span>{station.label}</span>
              <strong>{station.latest?.value ?? "—"} {station.latest?.unit || ""}</strong>
            </div>
          ))}
          {!stations.length && <div className="baseline-empty">No station reading available.</div>}
        </div>
      </section>

      <div className="baseline-limit">
        <Gauge size={15} />
        <div>
          <strong>BASELINE LIMITATION</strong>
          <span>
            No future zone-risk estimate, no scenario engine, no explainability,
            no lower-risk destination analysis and no flood-aware route comparison.
          </span>
        </div>
      </div>
    </aside>
  );
}
