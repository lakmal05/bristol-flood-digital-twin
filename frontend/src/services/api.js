const requestJson = async (url) => {
  const response = await fetch(url);
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      message = body.detail || message;
    } catch {
      // Preserve the HTTP status for non-JSON failures.
    }
    throw new Error(message);
  }
  return response.json();
};

const dashboardParams = ({
  mode,
  scenario,
  futureHour,
  replayDate,
  replayHour
}) => {
  const params = new URLSearchParams({
    mode,
    scenario: mode === "scenario" ? scenario : "normal",
    future_hour: String(futureHour),
    replay_hour: String(replayHour)
  });
  if (mode === "replay" && replayDate) {
    params.set("replay_date", replayDate);
  }
  return params;
};

export const api = {
  dashboard: (state) => requestJson(`/api/dashboard?${dashboardParams(state)}`),
  safetyMap: (state) => requestJson(`/api/safety-map?${dashboardParams(state)}`),
  transport: () => requestJson("/api/transport"),
  satellite: () => requestJson("/api/satellite?limit=6"),
  methodology: () => requestJson("/api/methodology"),
  systemHealth: () => requestJson("/api/system-health"),
  modelCard: () => requestJson("/api/model-card"),
  evaluationResults: () => requestJson("/api/evaluation-results"),
  safeRoute: ({ fromZone, safeAreaId, scenario, futureHour }) => {
    const params = new URLSearchParams({
      from_zone: fromZone,
      safe_area_id: safeAreaId,
      scenario,
      future_hour: String(futureHour)
    });
    return requestJson(`/api/safe-route?${params}`);
  },
  safestRouteFromLocation: ({ lat, lon, scenario, futureHour }) => {
    const params = new URLSearchParams({
      lat: String(lat),
      lon: String(lon),
      scenario,
      future_hour: String(futureHour)
    });
    return requestJson(`/api/safest-route-from-location?${params}`);
  },
  decisionPassport: ({ lat, lon, scenario, futureHour }) => {
    const params = new URLSearchParams({
      lat: String(lat),
      lon: String(lon),
      scenario,
      future_hour: String(futureHour)
    });
    return requestJson(`/api/decision-passport?${params}`);
  }
};
