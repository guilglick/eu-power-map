// Plant view: one circle per plant, sized by its latest output and coloured by fuel. Data older
// than STALE_HOURS is drawn faded: those areas publish days late.

import { CircleMarker, Tooltip } from "react-leaflet";
import { STALE_HOURS, age, ageHours, localTime, mw } from "./format";
import type { Theme } from "./scale";
import { FUEL_COLORS, type Plant } from "./types";

const SURFACE: Record<Theme, string> = { light: "#f4f1ea", dark: "#0e1520" };

interface Props {
  plants: Plant[]; // biggest first, so small circles are drawn on top
  generated: string;
  theme: Theme;
}

export default function PlantLayer({ plants, generated, theme }: Props) {
  return (
    <>
      {plants.map((p) => {
        const hours = ageHours(p.lag_hours, generated);
        const stale = hours > STALE_HOURS;
        return (
          <CircleMarker
            key={p.eic}
            center={[p.lat, p.lon]}
            radius={3 + Math.sqrt(p.mw) / 4}
            pathOptions={{
              fillColor: FUEL_COLORS[theme][p.fuel],
              fillOpacity: stale ? 0.25 : 0.85,
              color: SURFACE[theme], // surface ring separates overlapping circles
              weight: 1,
              opacity: stale ? 0.4 : 1,
            }}
          >
            <Tooltip direction="top">
              <b>{p.name}</b>
              <div className="muted">
                {p.fuel} · {p.area}
              </div>
              <div>
                <b>{mw(p.mw)}</b>
                {p.capacity_mw !== null && ` of ${mw(p.capacity_mw)}`}
              </div>
              <div className={stale ? "stale" : "muted"}>
                {localTime(p.at_utc)} · {age(hours)}
              </div>
            </Tooltip>
          </CircleMarker>
        );
      })}
    </>
  );
}
