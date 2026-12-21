// The side panel for one selected zone: headline figures, its mix as one bar per fuel, its
// trade per neighbour, then the units behind it (the skyline, then a list grouped by fuel).
// Zone figures are the zone's latest hour; each unit carries its own, often later, age.

import { STALE_HOURS, age, ageHours, localTime, mw, percent, power } from "./format";
import { METRICS, type Theme } from "./scale";
import Skyline from "./Skyline";
import { FUELS, FUEL_COLORS, type Flow, type Plant, type Zone } from "./types";

interface Props {
  zone: Zone;
  zones: Zone[];
  flows: Flow[];
  units: Plant[]; // the zone's plants, biggest first
  theme: Theme;
  generated: string;
  onBack: () => void;
  onPlant: (plant: Plant) => void;
}

export default function ZoneDetail({ zone, zones, flows, units, theme, generated, onBack, onPlant }: Props) {
  const share = METRICS.renewable.value(zone);
  const unitsMw = units.reduce((sum, u) => sum + u.mw, 0);
  return (
    <aside className="panel detail">
      <button className="back" onClick={onBack}>
        ← All zones
      </button>
      <h2 className="zone-name">{zone.name}</h2>
      {zone.at_utc === null || zone.lag_hours === null || !zone.mix ? (
        <p className="muted">No generation published on ENTSO-E for this zone.</p>
      ) : (
        <>
          <p className="muted num-left">
            {localTime(zone.at_utc)} · {age(ageHours(zone.lag_hours, generated))}
          </p>
          <div className="hero">
            <div>
              <span className="hero-value">{share === null ? "–" : percent(share)}</span>
              <span className="hero-label">renewable</span>
            </div>
            <div>
              <span className="hero-value small">{power(zone.generation_mw)}</span>
              <span className="hero-label">generation</span>
            </div>
            <div>
              <span className="hero-value small">
                {zone.net_import_mw === null ? "–" : power(Math.abs(zone.net_import_mw))}
              </span>
              <span className="hero-label">
                {zone.net_import_mw === null ? "trade" : zone.net_import_mw >= 0 ? "net import" : "net export"}
              </span>
            </div>
          </div>
          <h3>Mix</h3>
          <MixBars zone={zone} theme={theme} />
        </>
      )}
      <Trade zone={zone} zones={zones} flows={flows} theme={theme} />
      <h3>Units</h3>
      {units.length === 0 ? (
        <p className="muted">No located unit publishes output here.</p>
      ) : (
        <>
          <p className="muted">
            {units.length} units of 100 MW or more, {power(unitsMw)} in their latest published hour.
            Hollow: data older than {STALE_HOURS} h.
          </p>
          <Skyline units={units} theme={theme} generated={generated} onPick={onPlant} />
          <UnitList units={units} theme={theme} generated={generated} onPlant={onPlant} />
        </>
      )}
    </aside>
  );
}

function MixBars({ zone, theme }: { zone: Zone; theme: Theme }) {
  const mix = zone.mix ?? [];
  const total = zone.generation_mw ?? 0;
  const top = Math.max(...mix.map((m) => m.mw), 1);
  return (
    <ul className="bars">
      {mix.map(({ fuel, mw: value }) => (
        <li key={fuel}>
          <span className="bar-label">{fuel}</span>
          <span className="track">
            <span className="fill" style={{ width: `${(value / top) * 100}%`, background: FUEL_COLORS[theme][fuel] }} />
          </span>
          <span className="num">{mw(value)}</span>
          <span className="num muted">{total > 0 ? percent(value / total) : "–"}</span>
        </li>
      ))}
    </ul>
  );
}

/** One row per neighbour: export to the left of the zero line, import to the right. */
function Trade({ zone, zones, flows, theme }: { zone: Zone; zones: Zone[]; flows: Flow[]; theme: Theme }) {
  const names = new Map(zones.map((z) => [z.code, z.name]));
  const rows = flows
    .filter((f) => f.from === zone.code || f.to === zone.code)
    .map((f) => ({
      neighbour: f.from === zone.code ? f.to : f.from,
      mw: f.to === zone.code ? f.mw : -f.mw, // + import, − export
    }))
    .sort((a, b) => Math.abs(b.mw) - Math.abs(a.mw));
  if (rows.length === 0) return null;
  const top = Math.max(...rows.map((r) => Math.abs(r.mw)), 1);
  const colors = METRICS.import.colors[theme];
  const [exportColor, importColor] = [colors[1], colors[5]];
  return (
    <>
      <h3>
        Trade <span className="muted legend-inline">← export · import →</span>
      </h3>
      <ul className="bars trade">
        {rows.map((r) => (
          <li key={r.neighbour}>
            <span className="bar-label">{names.get(r.neighbour) ?? r.neighbour}</span>
            <span className="track split">
              <span
                className="fill"
                style={{
                  width: `${(Math.abs(r.mw) / top) * 50}%`,
                  [r.mw >= 0 ? "left" : "right"]: "50%",
                  background: r.mw >= 0 ? importColor : exportColor,
                }}
              />
            </span>
            <span className="num">{r.mw >= 0 ? "+" : "−"}{mw(Math.abs(r.mw))}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

interface ListProps {
  units: Plant[];
  theme: Theme;
  generated: string;
  onPlant: (plant: Plant) => void;
}

/** Units grouped by fuel (biggest group first), each with output against capacity and its age. */
function UnitList({ units, theme, generated, onPlant }: ListProps) {
  const groups = FUELS.map((fuel) => {
    const group = units.filter((u) => u.fuel === fuel);
    return { fuel, group, total: group.reduce((s, u) => s + u.mw, 0) };
  })
    .filter(({ group }) => group.length > 0)
    .sort((a, b) => b.total - a.total);
  return (
    <>
      {groups.map(({ fuel, group, total }) => {
        return (
          <section key={fuel} className="unit-group">
            <h4>
              <span className="swatch" style={{ background: FUEL_COLORS[theme][fuel] }} />
              {fuel} <span className="muted">· {power(total)}</span>
            </h4>
            <ul className="units">
              {group.map((u) => {
                const hours = ageHours(u.lag_hours, generated);
                const load = u.capacity_mw ? Math.min(1, u.mw / u.capacity_mw) : null;
                return (
                  <li key={u.eic}>
                    <button onClick={() => onPlant(u)} title="Show on the map">
                      <span className="unit-name">{u.name}</span>
                      <span className="num">
                        {mw(u.mw)}
                        {u.capacity_mw !== null && <span className="muted"> / {mw(u.capacity_mw)}</span>}
                      </span>
                      <span className="track thin">
                        {load !== null && (
                          <span className="fill" style={{ width: `${load * 100}%`, background: FUEL_COLORS[theme][fuel] }} />
                        )}
                      </span>
                      <span className={hours > STALE_HOURS ? "stale age" : "muted age"}>{age(hours)}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
    </>
  );
}
