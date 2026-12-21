// The JSON contract written by `epm update` (see CLAUDE.md), plus the fuel colours.

export type Fuel =
  | "Hydro"
  | "Gas"
  | "Wind"
  | "Solar"
  | "Other"
  | "Bioenergy"
  | "Nuclear"
  | "Coal";

export interface Payload<T> {
  generated_utc: string;
  rows: T[];
}

export interface Zone {
  code: string;
  name: string;
  lat: number;
  lon: number;
  at_utc: string | null;
  lag_hours: number | null;
  generation_mw: number | null;
  net_import_mw: number | null;
  mix: { fuel: Fuel; mw: number }[] | null;
}

export interface Flow {
  from: string;
  to: string;
  mw: number;
  at_utc: string;
}

export interface Plant {
  eic: string;
  name: string;
  fuel: Fuel;
  area: string;
  lat: number;
  lon: number;
  capacity_mw: number | null;
  mw: number;
  at_utc: string;
  lag_hours: number;
}

// Validated categorical palette (dataviz skill reference), light and dark steps of the same hues;
// each fuel takes the slot whose hue suits it. The order is the legend order: adjacent pairs are
// CVD-checked.
export const FUEL_COLORS: Record<"light" | "dark", Record<Fuel, string>> = {
  light: {
    Hydro: "#257de0",
    Gas: "#f47230",
    Wind: "#00b894",
    Solar: "#f2a600",
    Other: "#ee7fac",
    Bioenergy: "#008a17",
    Nuclear: "#6a4ce2",
    Coal: "#ec4647",
  },
  dark: {
    Hydro: "#338ced",
    Gas: "#e76624",
    Wind: "#00a888",
    Solar: "#d28e05",
    Other: "#e24d8b",
    Bioenergy: "#0aac23",
    Nuclear: "#9887ef",
    Coal: "#eb6263",
  },
};

export const FUELS = Object.keys(FUEL_COLORS.light) as Fuel[];
