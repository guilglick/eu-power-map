// Live zone view: each bidding zone filled by the chosen metric (hatched when it published
// nothing), plus one flow per border: a thin curve with dots drifting exporter → importer and a
// small chevron, thicker and faster with MW. With a zone
// selected, the others dim and only its borders' flows stay. Also: which zone each plant is in.

import type { FeatureCollection, MultiPolygon } from "geojson";
import L from "leaflet";
import { Fragment, useMemo } from "react";
import { GeoJSON, Pane, Polyline, Tooltip } from "react-leaflet";
import { age, ageHours, localTime, mw } from "./format";
import { type Metric, type Theme, colorOf } from "./scale";
import { FUEL_COLORS, type Flow, type Plant, type Zone } from "./types";

/** The zone outlines: public/zones.geojson, one MultiPolygon per zone code. */
export type ZoneShapes = FeatureCollection<MultiPolygon, { code: string }>;

const INK: Record<Theme, string> = { light: "#1d2a3a", dark: "#e6ebf2" };

/** Ray casting: does a horizontal ray from the point cross the ring an odd number of times? */
function inRing([x, y]: number[], ring: number[][]): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function inShape(point: number[], shape: MultiPolygon): boolean {
  return shape.coordinates.some(
    ([outer, ...holes]) => inRing(point, outer) && !holes.some((h) => inRing(point, h)),
  );
}

/**
 * Plant EIC → zone code. A plant's publishing area (FR, IT, DE_LU…) narrows it to the zones
 * whose code starts with it; when that leaves several, the plant's point decides, and an
 * offshore point (outside every outline) goes to the nearest zone centre.
 */
export function zoneOfPlants(plants: Plant[], zones: Zone[], shapes: ZoneShapes): Map<string, string> {
  const shapeOf = new Map(shapes.features.map((f) => [f.properties.code, f.geometry]));
  const result = new Map<string, string>();
  for (const p of plants) {
    const candidates = zones.filter((z) => z.code.startsWith(p.area));
    const point = [p.lon, p.lat];
    const shape = (z: Zone) => shapeOf.get(z.code);
    const inside = candidates.length === 1 ? candidates[0] : candidates.find((z) => {
      const s = shape(z);
      return s !== undefined && inShape(point, s);
    });
    const distance = (z: Zone) => Math.hypot((z.lon - p.lon) * Math.cos((p.lat * Math.PI) / 180), z.lat - p.lat);
    const zone = inside ?? candidates.sort((a, b) => distance(a) - distance(b))[0];
    if (zone) result.set(p.eic, zone.code);
  }
  return result;
}

/** Flows below this are left out: they add clutter, not information. */
const MIN_FLOW_MW = 50;

/**
 * A gentle curve from `a` to `b`, bowed to the right of travel so the line clears the zone
 * centres it would cross, plus a chevron at its middle pointing towards `b`.
 */
function flowPath(a: Zone, b: Zone): { curve: L.LatLngTuple[]; chevron: L.LatLngTuple[] } {
  // Work in a locally flat frame: a degree of longitude shrinks with cos(latitude).
  const k = Math.cos((((a.lat + b.lat) / 2) * Math.PI) / 180);
  const [ax, ay, bx, by] = [a.lon * k, a.lat, b.lon * k, b.lat];
  const len = Math.hypot(bx - ax, by - ay) || 1;
  const [ux, uy] = [(bx - ax) / len, (by - ay) / len]; // along the chord
  const [nx, ny] = [uy, -ux]; // to its right
  const [cx, cy] = [(ax + bx) / 2 + nx * len * 0.18, (ay + by) / 2 + ny * len * 0.18];
  const at = (x: number, y: number): L.LatLngTuple => [y, x / k];
  const curve = Array.from({ length: 21 }, (_, i) => {
    const t = i / 20;
    const [p, q, r] = [(1 - t) ** 2, 2 * (1 - t) * t, t ** 2];
    return at(p * ax + q * cx + r * bx, p * ay + q * cy + r * by);
  });
  // The quadratic's middle point, where its tangent is parallel to the chord.
  const [mx, my] = [0.25 * ax + 0.5 * cx + 0.25 * bx, 0.25 * ay + 0.5 * cy + 0.25 * by];
  const size = Math.min(0.22, len / 10);
  const wing = (side: number) => at(mx - ux * size + side * nx * size * 0.7, my - uy * size + side * ny * size * 0.7);
  return { curve, chevron: [wing(1), at(mx + ux * size * 0.3, my + uy * size * 0.3), wing(-1)] };
}

interface Props {
  zones: Zone[];
  flows: Flow[];
  shapes: ZoneShapes;
  metric: Metric;
  theme: Theme;
  generated: string;
  selected: string | null;
  onSelect: (code: string) => void;
}

export default function ZoneLayer(props: Props) {
  const { zones, flows, shapes, metric, theme, generated, selected, onSelect } = props;
  // Zones and flows are SVG (the map's default renderer is canvas): the "no data" fill is a
  // pattern, and the drifting dots are a CSS animation. Flows get a pane above the zones.
  const svg = useMemo(() => L.svg({ padding: 0.5 }), []);
  const flowSvg = useMemo(() => L.svg({ padding: 0.5, pane: "flows" }), []);
  const byCode = new Map(zones.map((z) => [z.code, z]));
  return (
    <>
      {shapes.features.map((feature) => {
        const zone = byCode.get(feature.properties.code);
        if (!zone) return null;
        const value = metric.value(zone);
        const fill = colorOf(metric, theme, value);
        const isSelected = zone.code === selected;
        const dim = selected !== null && !isSelected;
        return (
          <GeoJSON
            key={feature.properties.code}
            data={feature}
            eventHandlers={{ click: () => onSelect(zone.code) }}
            style={{
              renderer: svg, // set before the path is added, so it picks this renderer
              className: isSelected ? "zone selected" : "zone",
              fillColor: fill ?? "url(#no-data)",
              fillOpacity: (fill ? 0.78 : 1) * (dim ? 0.35 : isSelected ? 0.5 : 1),
              color: INK[theme],
              opacity: isSelected ? 1 : 0.55,
              weight: isSelected ? 2.5 : 0.8,
            }}
          >
            <Tooltip sticky>
              <ZoneTip zone={zone} metric={metric} value={value} theme={theme} generated={generated} />
            </Tooltip>
          </GeoJSON>
        );
      })}
      <Pane name="flows" style={{ zIndex: 420 }}>
        {flows.map((f) => {
          const a = byCode.get(f.from);
          const b = byCode.get(f.to);
          if (!a || !b || f.mw < MIN_FLOW_MW) return null;
          if (selected !== null && f.from !== selected && f.to !== selected) return null;
          const { curve, chevron } = flowPath(a, b);
          const weight = Math.min(4, 0.8 + Math.sqrt(f.mw) / 30);
          const speed = f.mw >= 2000 ? "fast" : f.mw >= 500 ? "mid" : "slow";
          const ink = { renderer: flowSvg, color: INK[theme], lineCap: "round" as const };
          const tooltip = (
            <Tooltip sticky>
              {a.name} → {b.name}: <b className="num">{mw(f.mw)}</b>
              <div className="muted">{localTime(f.at_utc)}</div>
            </Tooltip>
          );
          return (
            <Fragment key={`${f.from}-${f.to}`}>
              {/* A faint track, the drifting dots, a chevron, and a wide invisible hit line. */}
              <Polyline positions={curve} pathOptions={{ ...ink, weight, opacity: 0.18, interactive: false }} />
              <Polyline
                positions={curve}
                pathOptions={{ ...ink, weight: weight + 0.6, opacity: 0.85, dashArray: "0.1 9", className: `flow ${speed}`, interactive: false }}
              />
              <Polyline positions={chevron} pathOptions={{ ...ink, weight: 1.4, opacity: 0.7, interactive: false }} />
              <Polyline positions={curve} pathOptions={{ ...ink, weight: 12, opacity: 0 }}>
                {tooltip}
              </Polyline>
            </Fragment>
          );
        })}
      </Pane>
    </>
  );
}

interface TipProps {
  zone: Zone;
  metric: Metric;
  value: number | null;
  theme: Theme;
  generated: string;
}

function ZoneTip({ zone, metric, value, theme, generated }: TipProps) {
  if (!zone.mix || zone.at_utc === null || zone.lag_hours === null) {
    return (
      <>
        <b>{zone.name}</b>
        <div className="muted">No data published on ENTSO-E</div>
      </>
    );
  }
  return (
    <>
      <b>{zone.name}</b>
      <div className="muted">
        {localTime(zone.at_utc)} · {age(ageHours(zone.lag_hours, generated))}
      </div>
      <div>
        {metric.label} <b className="num">{value === null ? "–" : metric.format(value)}</b>
      </div>
      <div>
        Generation <b className="num">{mw(zone.generation_mw)}</b>
      </div>
      <div>
        {zone.net_import_mw === null
          ? "No cross-border data"
          : `${zone.net_import_mw >= 0 ? "Imports" : "Exports"} ${mw(Math.abs(zone.net_import_mw))}`}
      </div>
      <table className="mix">
        <tbody>
          {zone.mix.map(({ fuel, mw: value }) => (
            <tr key={fuel}>
              <td>
                <span className="swatch" style={{ background: FUEL_COLORS[theme][fuel] }} />
                {fuel}
              </td>
              <td className="num">{mw(value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
