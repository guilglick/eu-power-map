// Side panel: the fuel legend (clickable filters in the plant view) and a table of what is on
// the map, so every value can also be read without colour or hovering.

import { STALE_HOURS, age, ageHours, mw } from "./format";
import { FUELS, FUEL_COLORS, type Fuel, type Plant, type Zone } from "./types";

interface Props {
  view: "zones" | "plants";
  zones: Zone[];
  plants: Plant[]; // already filtered by fuel
  generated: string;
  hidden: Set<Fuel>;
  onToggle: (fuel: Fuel) => void;
}

const TABLE_ROWS = 30;

export default function Panel({ view, zones, plants, generated, hidden, onToggle }: Props) {
  return (
    <aside className="panel">
      <ul className="legend">
        {FUELS.map((fuel) => (
          <li key={fuel}>
            {view === "plants" ? (
              <label>
                <input type="checkbox" checked={!hidden.has(fuel)} onChange={() => onToggle(fuel)} />
                <span className="swatch" style={{ background: FUEL_COLORS[fuel] }} />
                {fuel}
              </label>
            ) : (
              <>
                <span className="swatch" style={{ background: FUEL_COLORS[fuel] }} />
                {fuel}
              </>
            )}
          </li>
        ))}
      </ul>
      {view === "zones" ? (
        <>
          <p className="muted">
            Pie: fuel mix, sized by generation. Arrows: net flow between zones. Hollow circle: no
            data published.
          </p>
          <ZoneTable zones={zones} generated={generated} />
        </>
      ) : (
        <>
          <p className="muted">
            Circle size: latest output. Faded: data older than {STALE_HOURS} h (some countries
            publish plant data days late). Units of 100 MW or more only.
          </p>
          <PlantTable plants={plants} generated={generated} />
        </>
      )}
    </aside>
  );
}

function ZoneTable({ zones, generated }: { zones: Zone[]; generated: string }) {
  const rows = [...zones].sort((a, b) => (b.generation_mw ?? -1) - (a.generation_mw ?? -1));
  return (
    <table className="data">
      <thead>
        <tr>
          <th>Zone</th>
          <th className="num">Generation</th>
          <th className="num">Net import</th>
          <th>Age</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((z) => (
          <tr key={z.code}>
            <td>{z.name}</td>
            <td className="num">{mw(z.generation_mw)}</td>
            <td className="num">{mw(z.net_import_mw)}</td>
            <td className="muted nowrap">
              {z.lag_hours === null ? "no data" : age(ageHours(z.lag_hours, generated), "")}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function PlantTable({ plants, generated }: { plants: Plant[]; generated: string }) {
  return (
    <table className="data">
      <caption>
        Top {Math.min(TABLE_ROWS, plants.length)} of {plants.length} plants
      </caption>
      <thead>
        <tr>
          <th>Plant</th>
          <th>Fuel</th>
          <th className="num">Output</th>
          <th>Age</th>
        </tr>
      </thead>
      <tbody>
        {plants.slice(0, TABLE_ROWS).map((p) => (
          <tr key={p.eic}>
            <td>
              {p.name} <span className="muted">{p.area}</span>
            </td>
            <td>{p.fuel}</td>
            <td className="num">{mw(p.mw)}</td>
            <td className="muted nowrap">{age(ageHours(p.lag_hours, generated), "")}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
