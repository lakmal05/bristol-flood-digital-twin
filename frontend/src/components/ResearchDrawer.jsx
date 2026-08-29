import {
  BookOpenCheck,
  CheckCircle2,
  Database,
  ExternalLink,
  FlaskConical,
  Satellite,
  ShieldCheck,
  TriangleAlert,
  X
} from "lucide-react";
import { StatusPill } from "./StatusPill.jsx";

function ReadinessItem({ ok, children }) {
  return (
    <div className={ok ? "readiness-item readiness-item--ok" : "readiness-item readiness-item--todo"}>
      {ok ? <CheckCircle2 size={15} /> : <TriangleAlert size={15} />}
      <span>{children}</span>
    </div>
  );
}

export function ResearchDrawer({
  open,
  onClose,
  methodology,
  modelCard,
  systemHealth,
  satellite,
  evaluation,
  data
}) {
  if (!open) return null;

  const trained = modelCard?.trained_historical_model === "available";
  const metrics = modelCard?.evaluation_metrics === "available";
  const strict = systemHealth?.strict_real_data === true;
  const healthSources = Object.entries(systemHealth?.sources || {});

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside className="research-drawer" onClick={(event) => event.stopPropagation()}>
        <div className="drawer-header">
          <div>
            <span className="micro-label">RESEARCH TRANSPARENCY · VIVA MODE</span>
            <h2>MODEL, DATA & CLAIM BOUNDARIES</h2>
          </div>
          <button onClick={onClose}><X size={18} /></button>
        </div>

        <section className="drawer-section">
          <div className="drawer-section__title"><BookOpenCheck size={16} /> RESEARCH QUESTION</div>
          <p>{methodology?.research_question}</p>
        </section>

        <section className="drawer-section">
          <div className="drawer-section__title"><Database size={16} /> REAL-DATA PROVIDERS</div>
          <div className="provider-grid">
            {healthSources.map(([name, source]) => (
              <div className="provider-row" key={name}>
                <div>
                  <strong>{name.replaceAll("_", " ")}</strong>
                  <span>{source.source}</span>
                </div>
                <StatusPill status={source.status} label="" />
              </div>
            ))}
          </div>
          <p className="drawer-note">
            Live mode is configured with <code>STRICT_REAL_DATA=true</code>. A failed provider is shown as unavailable rather than silently replaced with synthetic observations.
          </p>
        </section>

        <section className="drawer-section">
          <div className="drawer-section__title"><FlaskConical size={16} /> MODEL CARD</div>
          <div className="model-summary">
            <div><span>Transparent model</span><strong>{modelCard?.transparent_model || "—"}</strong></div>
            <div><span>Historical ML model</span><strong>{modelCard?.trained_historical_model || "—"}</strong></div>
            <div><span>Evaluation metrics</span><strong>{modelCard?.evaluation_metrics || "—"}</strong></div>
          </div>
          <p>{modelCard?.prediction_claim}</p>
          <div className="weight-matrix">
            {Object.entries(methodology?.risk_model?.weights || {}).map(([feature, weight]) => (
              <div key={feature}>
                <span>{feature.replaceAll("_", " ")}</span>
                <strong>{Math.round(weight * 100)}%</strong>
              </div>
            ))}
          </div>
          <p className="drawer-warning">{methodology?.risk_model?.caveat}</p>
        </section>


        <section className="drawer-section">
          <div className="drawer-section__title"><FlaskConical size={16} /> HISTORICAL EVALUATION</div>
          {evaluation?.status === "generated" ? (
            <>
              <div className="evaluation-metrics">
                <div><span>ROC-AUC</span><strong>{evaluation.metrics?.random_forest?.roc_auc?.toFixed?.(3) ?? "—"}</strong></div>
                <div><span>PR-AUC</span><strong>{evaluation.metrics?.random_forest?.average_precision?.toFixed?.(3) ?? "—"}</strong></div>
                <div><span>F1</span><strong>{evaluation.metrics?.random_forest?.f1?.toFixed?.(3) ?? "—"}</strong></div>
                <div><span>Brier</span><strong>{evaluation.metrics?.random_forest?.brier_score?.toFixed?.(3) ?? "—"}</strong></div>
              </div>
              <p className="drawer-note">
                These values come from the generated temporal holdout experiment files in <code>research/outputs</code>.
              </p>
            </>
          ) : (
            <div className="submission-stop">
              <TriangleAlert size={16} />
              <div>
                <strong>HISTORICAL EVALUATION NOT GENERATED</strong>
                <span>{evaluation?.message || "Run the included experiment before using predictive-performance claims."}</span>
              </div>
            </div>
          )}
        </section>

        <section className="drawer-section">
          <div className="drawer-section__title"><Satellite size={16} /> SENTINEL-1 EVIDENCE</div>
          <div className="satellite-list">
            {(satellite?.items || []).slice(0, 5).map((scene) => (
              <div key={scene.id}>
                <strong>{scene.platform || "Sentinel-1"}</strong>
                <span>{scene.datetime || "time unavailable"}</span>
                <small>{scene.instrument_mode || "SAR"} · metadata only</small>
              </div>
            ))}
          </div>
          <p className="drawer-note">Catalogue discovery proves scene availability only. It does not prove that a location is flooded.</p>
        </section>

        <section className="drawer-section">
          <div className="drawer-section__title"><ShieldCheck size={16} /> CLAIM BOUNDARIES</div>
          <ul className="claim-list">
            {(data?.claim_boundaries || modelCard?.not_claimed || []).map((item) => <li key={item}>{item}</li>)}
          </ul>
        </section>

        <section className="drawer-section">
          <div className="drawer-section__title"><CheckCircle2 size={16} /> SUBMISSION READINESS</div>
          <div className="readiness-list">
            <ReadinessItem ok={strict}>Live mode rejects disguised synthetic fallback data</ReadinessItem>
            <ReadinessItem ok={Boolean(data?.official_flood_areas)}>Official EA warning polygons integrated</ReadinessItem>
            <ReadinessItem ok={Boolean(data?.forecast_uncertainty)}>Forecast uncertainty integrated</ReadinessItem>
            <ReadinessItem ok={trained}>Historical ML model has been trained and saved</ReadinessItem>
            <ReadinessItem ok={metrics}>Historical evaluation metrics have been generated</ReadinessItem>
          </div>
          {!trained || !metrics ? (
            <div className="submission-stop">
              <TriangleAlert size={16} />
              <div>
                <strong>DO NOT CLAIM “FULLY VALIDATED” YET</strong>
                <span>Run the included historical evaluation pipeline and use its real outputs in the dissertation before submission.</span>
              </div>
            </div>
          ) : (
            <div className="submission-go">
              <CheckCircle2 size={16} />
              <span>Historical model artefacts are present. Still verify your dissertation, ethics and viva evidence.</span>
            </div>
          )}
        </section>
      </aside>
    </div>
  );
}
