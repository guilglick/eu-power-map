// Live zone view: one pie per bidding zone (its fuel mix, sized by generation) and one arrow per
// border (net flow, exporter → importer, width by MW).

import L from "leaflet";
import { Fragment } from "react";
import { Marker, Polyline, Tooltip } from "react-leaflet";
import { age, ageHours, localTime, mw } from "./format";
import { FUEL_COLORS, type Flow, type Zone } from "./types";

const FLOW_COLOR = "#666666";

/** A round div filled with a conic gradient: one slice per fuel, biggest first. */
function pieIcon(zone: Zone): L.DivIcon {
  const total = zone.generation_mw ?? 0;
  const size = zone.mix ? 16 + Math.sqrt(total) / 6 : 12;
  let start = 0;
  const slices = (zone.mix ?? []).map(({ fuel, mw }) => {
    const end = start + (total > 0 ? (mw / total) * 100 : 0);
    const slice = `${FUEL_COLORS[fuel]} ${start}% ${end}%`;
    start = end;
    return slice;
  });
  const background = slices.length ? `conic-gradient(${slices.join(",")})` : "transparent";
  return L.divIcon({
    className: "",
    html: `<div class="pie${slices.length ? "" : " no-data"}" style="width:${size}px;height:${size}px;background:${background}"></div>`,
    iconSize: [size, size],
  });
}

/** Two short wings at 60% of the way from `a` to `b`, pointing towards `b`. */
function arrowHead(a: L.LatLngTuple, b: L.LatLngTuple): L.LatLngTuple[] {
  // Work in a locally flat frame: a degree of longitude shrinks with cos(latitude).
  const k = Math.cos((((a[0] + b[0]) / 2) * Math.PI) / 180);
  const [dx, dy] = [(b[1] - a[1]) * k, b[0] - a[0]];
  const len = Math.hypot(dx, dy) || 1;
  const [ux, uy] = [dx / len, dy / len];
  const tip: L.LatLngTuple = [a[0] + 0.6 * (b[0] - a[0]), a[1] + 0.6 * (b[1] - a[1])];
  const wing = (side: number): L.LatLngTuple => {
    const size = Math.min(0.35, len / 4);
    const [wx, wy] = [-ux * size - side * uy * size * 0.6, -uy * size + side * ux * size * 0.6];
    return [tip[0] + wy, tip[1] + wx / k];
  };
  return [wing(1), tip, wing(-1)];
}

interface Props {
  zones: Zone[];
  flows: Flow[];
  generated: string;
}

export default function ZoneLayer({ zones, flows, generated }: Props) {
  const byCode = new Map(zones.map((z) => [z.code, z]));
  return (
    <>
      {flows.map((f) => {
        const a = byCode.get(f.from);
        const b = byCode.get(f.to);
        if (!a || !b || f.mw < 1) return null;
        const from: L.LatLngTuple = [a.lat, a.lon];
        const to: L.LatLngTuple = [b.lat, b.lon];
        const weight = Math.min(8, 1 + f.mw / 600);
        const style = { color: FLOW_COLOR, weight, opacity: 0.8 };
        const tooltip = (
          <Tooltip sticky>
            {a.name} → {b.name}: <b>{mw(f.mw)}</b>
            <br />
            <span className="muted">{localTime(f.at_utc)}</span>
          </Tooltip>
        );
        return (
          <Fragment key={`${f.from}-${f.to}`}>
            <Polyline positions={[from, to]} pathOptions={style}>
              {tooltip}
            </Polyline>
            <Polyline positions={arrowHead(from, to)} pathOptions={style}>
              {tooltip}
            </Polyline>
          </Fragment>
        );
      })}
      {zones.map((z) => (
        <Marker key={z.code} position={[z.lat, z.lon]} icon={pieIcon(z)}>
          <Tooltip direction="top">
            <b>{z.name}</b>
            {z.mix && z.at_utc !== null && z.lag_hours !== null ? (
              <>
                <div className="muted">
                  {localTime(z.at_utc)} · {age(ageHours(z.lag_hours, generated))}
                </div>
                <div>
                  Generation <b>{mw(z.generation_mw)}</b>
                </div>
                <div>
                  {z.net_import_mw === null
                    ? "No cross-border data"
                    : `${z.net_import_mw >= 0 ? "Imports" : "Exports"} ${mw(Math.abs(z.net_import_mw))}`}
                </div>
                <table className="mix">
                  <tbody>
                    {z.mix.map(({ fuel, mw: value }) => (
                      <tr key={fuel}>
                        <td>
                          <span className="swatch" style={{ background: FUEL_COLORS[fuel] }} />
                          {fuel}
                        </td>
                        <td className="num">{mw(value)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            ) : (
              <div className="muted">No data published on ENTSO-E</div>
            )}
          </Tooltip>
        </Marker>
      ))}
    </>
  );
}
