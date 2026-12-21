// One-off: cut Electricity Maps' world.geojson down to our 48 bidding zones, renamed to our codes
// and simplified, and write web/public/zones.geojson. Rerun only when a zone changes.
//
//   curl -LO https://raw.githubusercontent.com/electricitymaps/electricitymaps-contrib/master/geo/world.geojson
//   node web/scripts/zones-geo.mjs world.geojson web/public/zones.geojson
//
// The geometry is © Electricity Maps, AGPL-3.0 (https://github.com/electricitymaps/electricitymaps-contrib).

import { readFileSync, writeFileSync } from "node:fs";

// Our zone code (src/eu_power_map/zones.py) → their zoneName(s). Unlisted codes are the same.
const RENAME = {
  DE_LU: ["DE", "LU"],
  IE_SEM: ["IE", "GB-NIR"],
  DK1: ["DK-DK1"],
  DK2: ["DK-DK2"],
  IT_NORD: ["IT-NO"],
  IT_CNOR: ["IT-CNO"],
  IT_CSUD: ["IT-CSO"],
  IT_SUD: ["IT-SO"],
  IT_CALA: ["IT-CA"],
  IT_SICI: ["IT-SIC"],
  IT_SARD: ["IT-SAR"],
  ...Object.fromEntries([1, 2, 3, 4, 5].map((n) => [`NO${n}`, [`NO-NO${n}`]])),
  ...Object.fromEntries([1, 2, 3, 4].map((n) => [`SE${n}`, [`SE-SE${n}`]])),
};
const SAME = "AL AT BA BE BG CH CY CZ EE ES FI FR GR HR HU LT LV MD ME MK NL PL PT RO RS SI SK XK";
const CODES = { ...Object.fromEntries(SAME.split(" ").map((c) => [c, [c]])), ...RENAME };

const TOLERANCE = 0.01; // degrees, about 1 km: invisible at country zoom
const DECIMALS = 3; // about 100 m

/** Douglas–Peucker: keep the points that stray more than TOLERANCE from the simplified line. */
function simplify(points) {
  if (points.length < 3) return points;
  const [a, b] = [points[0], points.at(-1)];
  const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
  const len = Math.hypot(dx, dy);
  let [worst, index] = [0, 0];
  for (let i = 1; i < points.length - 1; i++) {
    const [px, py] = [points[i][0] - a[0], points[i][1] - a[1]];
    const d = len ? Math.abs(dx * py - dy * px) / len : Math.hypot(px, py);
    if (d > worst) [worst, index] = [d, i];
  }
  if (worst <= TOLERANCE) return [a, b];
  return [...simplify(points.slice(0, index + 1)).slice(0, -1), ...simplify(points.slice(index))];
}

function ring(points) {
  // A closed ring starts and ends on the same point: split it in two so both halves keep a shape.
  const mid = Math.floor(points.length / 2);
  const kept = [...simplify(points.slice(0, mid + 1)).slice(0, -1), ...simplify(points.slice(mid))];
  return kept.map(([x, y]) => [+x.toFixed(DECIMALS), +y.toFixed(DECIMALS)]);
}

const [source, target] = process.argv.slice(2);
const byName = new Map(
  JSON.parse(readFileSync(source, "utf8")).features.map((f) => [f.properties.zoneName, f]),
);

const features = Object.entries(CODES).map(([code, names]) => {
  const polygons = names.flatMap((name) => {
    const feature = byName.get(name);
    if (!feature) throw new Error(`${name} (for ${code}) is not in ${source}`);
    return feature.geometry.coordinates;
  });
  const coordinates = polygons
    .map((polygon) => polygon.map(ring).filter((r) => r.length >= 4))
    .filter((polygon) => polygon.length > 0);
  return { type: "Feature", properties: { code }, geometry: { type: "MultiPolygon", coordinates } };
});

writeFileSync(target, JSON.stringify({ type: "FeatureCollection", features }));
console.log(`${features.length} zones → ${target}`);
