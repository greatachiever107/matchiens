// Empty in local dev (Vite proxies /api). On Vercel, set VITE_API_URL to your API URL.
const BASE = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');

async function getJSON(path) {
  let res;
  try {
    res = await fetch(`${BASE}${path}`);
  } catch {
    throw new Error('Can’t reach the server. If it was asleep, it can take up to a minute to wake: try again shortly.');
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || `Request failed (${res.status}).`);
  return body;
}

export const api = {
  status: () => getJSON('/api/status'),
  sports: () => getJSON('/api/sports'),
  modelPerformance: () => getJSON('/api/model-performance'),
  fixtures: (date) => getJSON(`/api/fixtures?date=${date}`),
  match: (id) => getJSON(`/api/match/${id}`),
};
