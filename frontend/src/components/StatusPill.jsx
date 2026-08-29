const HEALTHY = new Set([
  "live",
  "near_real_time",
  "live_reference",
  "live_forecast",
  "live_metadata",
  "mapped_open_data",
  "live_route_service",
  "live_no_active_areas",
  "historical_observation",
  "reference_open_data"
]);

export function StatusPill({ status, label }) {
  const healthy = HEALTHY.has(status);
  const neutral = ["not_applicable", "not_available_for_historical_replay", "stale_cache"].includes(status);
  const tone = neutral ? "neutral" : healthy ? "healthy" : "unavailable";
  const shown = status === "mapped_open_data" ? "MAPPED" :
    status === "reference_open_data" ? "REFERENCE" :
    status === "stale_cache" ? "STALE CACHE" :
    status === "near_real_time" ? "NEAR-REAL" :
    status === "live_metadata" ? "METADATA" :
    status === "live_forecast" ? "FORECAST" :
    status === "live_reference" ? "REFERENCE" :
    status === "unavailable" ? "UNAVAILABLE" :
    status === "live" ? "LIVE" :
    status === "fallback" ? "DEMO" :
    status?.replaceAll("_", " ").toUpperCase() || "UNKNOWN";

  return (
    <span className={`status-pill status-pill--${tone}`}>
      <i />
      <span>{label}</span>
      <strong>{shown}</strong>
    </span>
  );
}
