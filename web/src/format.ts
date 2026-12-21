// Display helpers: power, ages and local times.

/** Data older than this is drawn faded in the plant view. */
export const STALE_HOURS = 24;

/** A rounded number with thousands separators, for columns whose header carries the unit. */
export function count(value: number | null): string {
  return value === null ? "–" : Math.round(value).toLocaleString("en");
}

export function mw(value: number | null): string {
  return value === null ? "–" : `${count(value)} MW`;
}

/** Big figures: "75.7 GW", or MW below 1 GW. */
export function power(value: number | null): string {
  if (value === null) return "–";
  return Math.abs(value) >= 1000 ? `${(value / 1000).toFixed(1)} GW` : mw(value);
}

export function percent(share: number): string {
  return `${Math.round(share * 100)}%`;
}

/**
 * Hours since the data step ended, as seen now: the lag at generation time plus the time the
 * page has been open since then.
 */
export function ageHours(lag: number, generatedUtc: string): number {
  return lag + (Date.now() - Date.parse(generatedUtc)) / 3_600_000;
}

/** "25 min", "3 h", "4.5 days"; `suffix` is appended (e.g. " ago"). */
export function age(hours: number | null, suffix = " ago"): string {
  if (hours === null) return "no data";
  const minutes = Math.round(hours * 60);
  if (minutes < 60) return `${Math.max(1, minutes)} min${suffix}`;
  if (hours < 47.5) return `${Math.round(hours)} h${suffix}`;
  return `${(hours / 24).toFixed(1)} days${suffix}`;
}

export function localTime(isoUtc: string): string {
  return new Date(isoUtc).toLocaleString(undefined, {
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}
