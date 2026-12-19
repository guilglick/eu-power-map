// The page: header with the two views, one shared map, and the side panel. The JSON files are
// reloaded every 10 minutes; the hourly job rewrites them.

import { useEffect, useState } from "react";
import { MapContainer, TileLayer } from "react-leaflet";
import Panel from "./Panel";
import PlantLayer from "./PlantLayer";
import ZoneLayer from "./ZoneLayer";
import { localTime } from "./format";
import type { Flow, Fuel, Payload, Plant, Zone } from "./types";

const REFRESH_MS = 10 * 60 * 1000;

type View = "zones" | "plants";

interface Data {
  zones: Payload<Zone>;
  flows: Payload<Flow>;
  plants: Payload<Plant>;
}

async function load<T>(name: string): Promise<Payload<T>> {
  const response = await fetch(`data/${name}.json`, { cache: "no-cache" });
  if (!response.ok) throw new Error(`data/${name}.json: HTTP ${response.status}`);
  return response.json();
}

export default function App() {
  // The view lives in the URL hash, so "#plants" can be shared as a link.
  const [view, setViewState] = useState<View>(location.hash === "#plants" ? "plants" : "zones");
  const setView = (next: View) => {
    history.replaceState(null, "", `#${next}`);
    setViewState(next);
  };
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hidden, setHidden] = useState<Set<Fuel>>(new Set());

  useEffect(() => {
    const refresh = () =>
      Promise.all([load<Zone>("zones"), load<Flow>("flows"), load<Plant>("plants")])
        .then(([zones, flows, plants]) => {
          setData({ zones, flows, plants });
          setError(null);
        })
        .catch((e: unknown) => setError(String(e)));
    refresh();
    const id = setInterval(refresh, REFRESH_MS);
    return () => clearInterval(id);
  }, []);

  const toggle = (fuel: Fuel) =>
    setHidden((prev) => {
      const next = new Set(prev);
      if (!next.delete(fuel)) next.add(fuel);
      return next;
    });

  const generated = data?.zones.generated_utc ?? "";
  const plants = data?.plants.rows.filter((p) => !hidden.has(p.fuel)) ?? [];

  return (
    <div className="app">
      <header>
        <h1>EU Power Map</h1>
        <nav>
          <button className={view === "zones" ? "active" : ""} onClick={() => setView("zones")}>
            Zones · live
          </button>
          <button className={view === "plants" ? "active" : ""} onClick={() => setView("plants")}>
            Plants · delayed
          </button>
        </nav>
        <span className="muted">
          {error ? <span className="stale">{error}</span> : generated && `Updated ${localTime(generated)}`}
        </span>
      </header>
      <main>
        <MapContainer center={[50, 12]} zoom={5} className="map" preferCanvas>
          <TileLayer
            url="https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
            maxZoom={16}
            attribution='Data: <a href="https://transparency.entsoe.eu/">ENTSO-E</a>, <a href="https://doi.org/10.5281/zenodo.3574566">JRC</a> · Tiles &copy; Esri — Esri, HERE, Garmin, &copy; OpenStreetMap contributors'
          />
          {data &&
            (view === "zones" ? (
              <ZoneLayer zones={data.zones.rows} flows={data.flows.rows} generated={generated} />
            ) : (
              <PlantLayer plants={plants} generated={generated} />
            ))}
        </MapContainer>
        {data && (
          <Panel
            view={view}
            zones={data.zones.rows}
            plants={plants}
            generated={generated}
            hidden={hidden}
            onToggle={toggle}
          />
        )}
      </main>
    </div>
  );
}
