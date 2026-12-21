// The page: header with the two views and the theme switch, one shared map, and the side panel
// (the zone table, or one zone's detail). The JSON files are reloaded every 10 minutes (the
// hourly job rewrites them); the zone outlines are static and loaded once.

import L from "leaflet";
import { useEffect, useMemo, useState } from "react";
import { MapContainer, Pane, TileLayer } from "react-leaflet";
import Panel, { MetricLegend } from "./Panel";
import PlantLayer from "./PlantLayer";
import ZoneDetail from "./ZoneDetail";
import ZoneLayer, { type ZoneShapes, zoneOfPlants } from "./ZoneLayer";
import { localTime } from "./format";
import { METRICS, type MetricKey, type Theme } from "./scale";
import type { Flow, Fuel, Payload, Plant, Zone } from "./types";

const REFRESH_MS = 10 * 60 * 1000;

const BASEMAP: Record<Theme, string> = {
  light: "World_Light_Gray_Base",
  dark: "World_Dark_Gray_Base",
};

type View = "zones" | "plants";

/** The URL hash: "#plants", "#zones", or "#zone=FR" for the zone view with FR selected. */
function parseHash(): { view: View; selected: string | null } {
  const hash = location.hash.slice(1);
  if (hash === "plants") return { view: "plants", selected: null };
  return { view: "zones", selected: hash.startsWith("zone=") ? hash.slice(5) : null };
}

interface Data {
  zones: Payload<Zone>;
  flows: Payload<Flow>;
  plants: Payload<Plant>;
}

async function load<T>(path: string): Promise<T> {
  const response = await fetch(path, { cache: "no-cache" });
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return response.json();
}

/** The saved choice, else the system setting. */
function initialTheme(): Theme {
  const saved = localStorage.getItem("theme");
  if (saved === "light" || saved === "dark") return saved;
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export default function App() {
  // The view and the selected zone live in the URL hash, so they can be shared as a link.
  const [{ view, selected }, setRoute] = useState(parseHash);
  const go = (next: View, zone: string | null = null) => {
    history.replaceState(null, "", zone ? `#zone=${zone}` : `#${next}`);
    setRoute({ view: next, selected: zone });
  };
  const [map, setMap] = useState<L.Map | null>(null);
  const [theme, setTheme] = useState<Theme>(initialTheme);
  const [metric, setMetric] = useState<MetricKey>("renewable");
  const [data, setData] = useState<Data | null>(null);
  const [shapes, setShapes] = useState<ZoneShapes | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hidden, setHidden] = useState<Set<Fuel>>(new Set());

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  // Escape closes the zone detail.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && parseHash().selected) go("zones");
    };
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  }, []);

  // Fly to the selected zone once, when it is picked (not on every data refresh).
  const feature = shapes?.features.find((f) => f.properties.code === selected);
  useEffect(() => {
    if (map && feature) map.flyToBounds(L.geoJSON(feature).getBounds(), { padding: [30, 30], maxZoom: 7, duration: 0.8 });
  }, [map, feature]);

  useEffect(() => {
    load<ZoneShapes>("zones.geojson")
      .then(setShapes)
      .catch((e: unknown) => setError(String(e)));
    const refresh = () =>
      Promise.all([
        load<Payload<Zone>>("data/zones.json"),
        load<Payload<Flow>>("data/flows.json"),
        load<Payload<Plant>>("data/plants.json"),
      ])
        .then(([zones, flows, plants]) => {
          setData({ zones, flows, plants });
          setError(null);
        })
        .catch((e: unknown) => setError(String(e)));
    refresh();
    const id = setInterval(refresh, REFRESH_MS);
    return () => clearInterval(id);
  }, []);

  const switchTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    localStorage.setItem("theme", next);
    setTheme(next);
  };

  const toggle = (fuel: Fuel) =>
    setHidden((prev) => {
      const next = new Set(prev);
      if (!next.delete(fuel)) next.add(fuel);
      return next;
    });

  const generated = data?.zones.generated_utc ?? "";
  const plants = data?.plants.rows.filter((p) => !hidden.has(p.fuel)) ?? [];
  const plantZone = useMemo(
    () => (data && shapes ? zoneOfPlants(data.plants.rows, data.zones.rows, shapes) : new Map<string, string>()),
    [data, shapes],
  );
  const zone = data?.zones.rows.find((z) => z.code === selected);
  const units = data?.plants.rows.filter((p) => plantZone.get(p.eic) === selected) ?? [];
  const flyToPlant = (p: Plant) => map?.flyTo([p.lat, p.lon], 9, { duration: 0.8 });

  return (
    <div className="app">
      <header>
        <h1>
          <span className="pulse" aria-hidden /> EU Power Map
        </h1>
        <nav>
          <button className={view === "zones" ? "active" : ""} onClick={() => go("zones")}>
            Zones · live
          </button>
          <button className={view === "plants" ? "active" : ""} onClick={() => go("plants")}>
            Plants · delayed
          </button>
        </nav>
        <span className="muted">
          {error ? <span className="stale">{error}</span> : generated && `Updated ${localTime(generated)}`}
        </span>
        <button className="theme" onClick={switchTheme} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}>
          {theme === "dark" ? "☀ Light" : "☾ Dark"}
        </button>
      </header>
      <main>
        <div className="map-wrap">
          <MapContainer center={[52, 12]} zoom={5} className="map" preferCanvas ref={setMap}>
            <TileLayer
              key={theme}
              url={`https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/${BASEMAP[theme]}/MapServer/tile/{z}/{y}/{x}`}
              maxZoom={16}
              attribution='Inspired by <a href="https://jasperbernaers.com/europe-power-grid/?m=gen">Europe Power Grid</a> (Jasper Bernaers) and <a href="https://app.electricitymaps.com/">Electricity Maps</a> · Data: <a href="https://transparency.entsoe.eu/">ENTSO-E</a>, <a href="https://doi.org/10.5281/zenodo.3574566">JRC</a> · Zones: <a href="https://github.com/electricitymaps/electricitymaps-contrib">Electricity Maps</a> (AGPL-3.0) · Tiles &copy; Esri — Esri, HERE, Garmin, &copy; OpenStreetMap contributors'
            />
            {data &&
              (view === "zones" ? (
                shapes && (
                  <>
                    <ZoneLayer
                      zones={data.zones.rows}
                      flows={data.flows.rows}
                      shapes={shapes}
                      metric={METRICS[metric]}
                      theme={theme}
                      generated={generated}
                      selected={selected}
                      onSelect={(code) => go("zones", code)}
                    />
                    {/* The selected zone's units, in a pane above the zone fills. */}
                    <Pane name="units" style={{ zIndex: 450 }}>
                      <PlantLayer plants={units} generated={generated} theme={theme} />
                    </Pane>
                  </>
                )
              ) : (
                <PlantLayer plants={plants} generated={generated} theme={theme} />
              ))}
          </MapContainer>
          {view === "zones" && <MetricLegend metric={metric} theme={theme} onPick={setMetric} />}
        </div>
        {data && zone && view === "zones" && (
          <ZoneDetail
            zone={zone}
            zones={data.zones.rows}
            flows={data.flows.rows}
            units={units}
            theme={theme}
            generated={generated}
            onBack={() => go("zones")}
            onPlant={flyToPlant}
          />
        )}
        {data && !(zone && view === "zones") && (
          <Panel
            view={view}
            zones={data.zones.rows}
            plants={plants}
            metric={METRICS[metric]}
            theme={theme}
            generated={generated}
            hidden={hidden}
            onToggle={toggle}
            onSelect={(code) => go("zones", code)}
          />
        )}
      </main>
      {/* The "no data" fill: thin diagonal lines, referenced by the zone paths as url(#no-data). */}
      <svg width="0" height="0" aria-hidden style={{ position: "absolute" }}>
        <pattern id="no-data" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <line x1="0" y1="0" x2="0" y2="6" style={{ stroke: "var(--hatch)", strokeWidth: 1.5 }} />
        </pattern>
      </svg>
    </div>
  );
}
