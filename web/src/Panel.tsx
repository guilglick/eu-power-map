// The legends and the side panel. The map legend picks the zone metric and shows its bins; the
// panel holds the fuel legend (clickable filters in the plant view) and a table of what is on
// the map, so every value can also be read without colour or hovering.

import { STALE_HOURS, age, ageHours, count, mw } from "./format";
import { METRICS, type Metric, type MetricKey, type Theme, colorOf } from "./scale";
import { FUELS, FUEL_COLORS, type Fuel, type Plant, type Zone } from "./types";

interface LegendProps {
  metric: MetricKey;
  theme: Theme;
  onPick: (key: MetricKey) => void;
}

/** Floating over the map in the zone view: metric chips, then the bins of the chosen one. */
export function MetricLegend({ metric, theme, onPick }: LegendProps) {
  const { colors, bins } = METRICS[metric];
  return (
    <div className="map-legend">
      <div className="chips" role="radiogroup" aria-label="Colour zones by">
        {(Object.keys(METRICS) as MetricKey[]).map((key) => (
          <button
            key={key}
            role="radio"
            aria-checked={key === metric}
            className={key === metric ? "chip active" : "chip"}
            onClick={() => onPick(key)}
          >
            {METRICS[key].label}
          </button>
        ))}
      </div>
      <ol className="bins">
        {bins.map((bin, i) => (
          <li key={i}>
            <span className="bin" style={{ background: colors[theme][i] }} />
            {bin}
          </li>
        ))}
        <li>
          <span className="bin no-data" />
          no data
        </li>
      </ol>
    </div>
  );
}

interface Props {
  view: "zones" | "plants";
  zones: Zone[];
  plants: Plant[]; // already filtered by fuel
  metric: Metric;
  theme: Theme;
  generated: string;
  hidden: Set<Fuel>;
  onToggle: (fuel: Fuel) => void;
  onSelect: (code: string) => void;
}

const TABLE_ROWS = 30;

export default function Panel(props: Props) {
  const { view, plants, theme, generated, hidden, onToggle } = props;
  return (
    <aside className="panel">
      {view === "zones" ? (
        <>
          <h2>Bidding zones</h2>
          <p className="muted">
            Colour: {props.metric.label.toLowerCase()} in the latest published hour. Drifting dots:
            net flow between zones (50 MW or more), exporter → importer. Hatched: nothing published. Click a zone for its mix and units.
          </p>
          <ZoneTable {...props} />
        </>
      ) : (
        <>
          <h2>Power plants</h2>
          <ul className="legend">
            {FUELS.map((fuel) => (
              <li key={fuel}>
                <label>
                  <input type="checkbox" checked={!hidden.has(fuel)} onChange={() => onToggle(fuel)} />
                  <span className="swatch" style={{ background: FUEL_COLORS[theme][fuel] }} />
                  {fuel}
                </label>
              </li>
            ))}
          </ul>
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

function ZoneTable({ zones, metric, theme, generated, onSelect }: Props) {
  const rows = [...zones].sort((a, b) => (b.generation_mw ?? -1) - (a.generation_mw ?? -1));
  // Generation and net import already have columns; the share needs its own.
  const share = metric === METRICS.renewable;
  return (
    <table className="data">
      <thead>
        <tr>
          <th>Zone</th>
          <th className="num">Gen. MW</th>
          <th className="num">Import MW</th>
          {share && <th className="num">Renew.</th>}
          <th>Age</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((z) => {
          const value = metric.value(z);
          const color = colorOf(metric, theme, value);
          return (
            <tr key={z.code}>
              <td className="name">
                <span className={color ? "bin" : "bin no-data"} style={{ background: color ?? undefined }} />
                <button className="link" onClick={() => onSelect(z.code)}>
                  {z.name}
                </button>
              </td>
              <td className="num">{count(z.generation_mw)}</td>
              <td className="num">{count(z.net_import_mw)}</td>
              {share && <td className="num">{value === null ? "–" : metric.format(value)}</td>}
              <td className="muted nowrap">
                {z.lag_hours === null ? "no data" : age(ageHours(z.lag_hours, generated), "")}
              </td>
            </tr>
          );
        })}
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
