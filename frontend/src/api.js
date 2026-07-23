const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

export async function getLive(hours = 3) {
  const res = await fetch(`${API_BASE}/api/live?hours_ahead=${hours}`);
  if (!res.ok) throw new Error("Failed to load live digital twin data");
  return res.json();
}

export async function simulate({ scenario, hours_ahead, rainfall_multiplier }) {
  const res = await fetch(`${API_BASE}/api/simulate`, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({ scenario, hours_ahead, rainfall_multiplier, road_blockage_factor: 0.2 })
  });
  if (!res.ok) throw new Error("Simulation failed");
  return res.json();
}

export async function route(start_zone_id, end_zone_id) {
  const res = await fetch(`${API_BASE}/api/route`, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({ start_zone_id, end_zone_id, avoid_high_risk: true })
  });
  if (!res.ok) throw new Error("Route optimisation failed");
  return res.json();
}
