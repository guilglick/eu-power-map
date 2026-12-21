// Zone colouring: the three metrics a visitor can pick, each a binned colour ramp per theme.
// Ramps are steps of the dataviz reference blue (and a matching red arm), validated with
// validate_palette.js --ordinal on each theme's surface (light #f4f1ea, dark #0e1520).

import type { Zone } from "./types";

export type Theme = "light" | "dark";
export type MetricKey = "renewable" | "import" | "output";

/** Fuels counted as renewable. Hydro includes pumped storage, which ENTSO-E reports with it. */
const RENEWABLE = new Set(["Hydro", "Wind", "Solar", "Bioenergy"]);

const SEQUENTIAL: Record<Theme, string[]> = {
  light: ["#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"],
  dark: ["#0f4a96", "#1b64be", "#338ced", "#6aabf1", "#b6d5f8"],
};

// Export (blue) ← neutral → import (red); each arm runs from weak to strong.
const DIVERGING: Record<Theme, string[]> = {
  light: ["#0e3d7e", "#2370cd", "#6aabf1", "#dcd8d0", "#ef8a86", "#e04a48", "#a82526"],
  dark: ["#b6d5f8", "#519ced", "#1b64be", "#383838", "#9a2627", "#d84445", "#f39a97"],
};

export interface Metric {
  label: string;
  /** The value behind the colour, or null when the zone published nothing. */
  value: (zone: Zone) => number | null;
  /** Upper bounds of every bin but the last, in the value's unit. */
  breaks: number[];
  colors: Record<Theme, string[]>;
  /** Legend text for each bin. */
  bins: string[];
  format: (value: number) => string;
}

export const METRICS: Record<MetricKey, Metric> = {
  renewable: {
    label: "Renewable share",
    value: (z) =>
      z.mix && z.generation_mw
        ? z.mix.filter((m) => RENEWABLE.has(m.fuel)).reduce((sum, m) => sum + m.mw, 0) /
          z.generation_mw
        : null,
    breaks: [0.2, 0.4, 0.6, 0.8],
    colors: SEQUENTIAL,
    bins: ["< 20%", "20–40%", "40–60%", "60–80%", "≥ 80%"],
    format: (v) => `${Math.round(v * 100)}%`,
  },
  import: {
    label: "Net import",
    value: (z) => z.net_import_mw,
    breaks: [-3000, -1000, -250, 250, 1000, 3000],
    colors: DIVERGING,
    bins: ["export > 3 GW", "1–3 GW", "0.25–1 GW", "balanced", "0.25–1 GW", "1–3 GW", "import > 3 GW"],
    format: (v) => `${v >= 0 ? "+" : "−"}${Math.round(Math.abs(v)).toLocaleString("en")} MW`,
  },
  output: {
    label: "Generation",
    value: (z) => z.generation_mw,
    breaks: [1000, 5000, 15000, 40000],
    colors: SEQUENTIAL,
    bins: ["< 1 GW", "1–5 GW", "5–15 GW", "15–40 GW", "≥ 40 GW"],
    format: (v) => `${(v / 1000).toFixed(1)} GW`,
  },
};

/** The bin's colour, or null when there is no value (drawn hatched). */
export function colorOf(metric: Metric, theme: Theme, value: number | null): string | null {
  if (value === null) return null;
  const bin = metric.breaks.findIndex((b) => value < b);
  return metric.colors[theme][bin === -1 ? metric.breaks.length : bin];
}
