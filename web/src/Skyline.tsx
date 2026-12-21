// The unit skyline: one thin vertical bar per unit of a zone, biggest first. Height is its
// latest output and colour its fuel, so a zone's power plants read at a glance. Stale units
// are drawn hollow. Hover names a bar; a click flies the map to it.

import { useState } from "react";
import { STALE_HOURS, age, ageHours, mw } from "./format";
import type { Theme } from "./scale";
import { FUEL_COLORS, type Plant } from "./types";

const HEIGHT = 72;
const MIN_BAR = 2; // px, so a unit producing almost nothing is still there

interface Props {
  units: Plant[]; // biggest first
  theme: Theme;
  generated: string;
  onPick: (plant: Plant) => void;
}

export default function Skyline({ units, theme, generated, onPick }: Props) {
  const [hover, setHover] = useState<Plant | null>(null);
  const top = Math.max(...units.map((u) => u.mw), 1);
  const slot = 100 / units.length; // % of the width per unit
  const shown = hover ?? units[0];
  return (
    <figure className="skyline">
      <svg viewBox={`0 0 100 ${HEIGHT}`} preserveAspectRatio="none" role="img" aria-label="Units by output">
        {units.map((u, i) => {
          const h = Math.max(MIN_BAR, (u.mw / top) * (HEIGHT - 2));
          const stale = ageHours(u.lag_hours, generated) > STALE_HOURS;
          const color = FUEL_COLORS[theme][u.fuel];
          return (
            <g key={u.eic} onMouseEnter={() => setHover(u)} onMouseLeave={() => setHover(null)} onClick={() => onPick(u)}>
              {/* The hit target spans the full column, wider and taller than the bar. */}
              <rect x={slot * i} y={0} width={slot} height={HEIGHT} fill="transparent" />
              <rect
                x={slot * i + slot * 0.15}
                y={HEIGHT - h}
                width={slot * 0.7}
                height={h}
                fill={stale ? "none" : color}
                stroke={color}
                strokeWidth={stale ? 1 : 0}
                vectorEffect="non-scaling-stroke"
                opacity={hover && hover !== u ? 0.45 : 1}
              />
            </g>
          );
        })}
      </svg>
      {shown && (
        <figcaption>
          <b>{shown.name}</b> <span className="muted">{shown.fuel}</span>
          <span className="num">
            {mw(shown.mw)} · {age(ageHours(shown.lag_hours, generated))}
          </span>
        </figcaption>
      )}
    </figure>
  );
}
