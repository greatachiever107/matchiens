export const pct = (p) => (p == null || Number.isNaN(p) ? '–' : `${Math.round(p * 100)}%`);
export const num = (x, d = 2) => (x == null || Number.isNaN(x) ? '–' : x.toFixed(d));

export const time = (iso) =>
  new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });

export const shortDate = (iso) =>
  new Date(iso).toLocaleDateString([], { day: 'numeric', month: 'short', year: '2-digit' });

export const longDate = (iso) =>
  new Date(iso).toLocaleDateString([], { weekday: 'long', day: 'numeric', month: 'long' });

export const localISO = (d = new Date()) => d.toLocaleDateString('en-CA');

export function addDays(iso, n) {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() + n);
  return localISO(d);
}

export const LIVE = new Set(['1H', 'HT', '2H', 'ET', 'BT', 'P', 'LIVE', 'INT']);
export const FINISHED = new Set(['FT', 'AET', 'PEN']);
