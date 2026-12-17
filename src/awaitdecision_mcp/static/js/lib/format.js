// Dates and times as people read them, and small text helpers. No state, no DOM.

const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });
export function ago(iso) {
  const s = (new Date(iso) - Date.now()) / 1000;
  for (const [unit, sec] of [['year', 31536000], ['month', 2592000], ['week', 604800], ['day', 86400], ['hour', 3600], ['minute', 60]]) {
    if (Math.abs(s) >= sec) return rtf.format(Math.round(s / sec), unit);
  }
  return 'just now';
}
export const fullDate = (iso) => new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

// Due dates are calendar days ("2026-12-20"), read in local time, not as UTC midnight.
export const localDay = (iso) => { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d); };
export function daysFromToday(iso) {
  const t = new Date();
  return Math.round((localDay(iso) - new Date(t.getFullYear(), t.getMonth(), t.getDate())) / 86400000);
}
export function dueText(iso) {
  const d = localDay(iso);
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', ...(sameYear ? {} : { year: 'numeric' }) });
}

export const hostOf = (url) => { try { return new URL(url).host; } catch { return ''; } };
