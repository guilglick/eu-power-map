# EU Power Map: project rules

A static web map of European electricity: a **live zone view** (mix, net import/export and flows
for the latest hour) and a **plant view** (each unit's latest published hour, with its lag).
An hourly GitHub Actions job fetches ENTSO-E once and writes JSON. GitHub Pages serves the React
app and the JSON. Visitors never call ENTSO-E.

These rules add to my global CLAUDE.md, and override it where they differ.

## Keep it simple (most important rule)
- Code must be easy to read top to bottom. Prefer one obvious function over a clever abstraction.
- No layers, base classes, registries, plugin systems or config options without a current use.
- Few files, each with one job named in its first line. Don't split a file just because it's long.
- A plain function beats a class. Use a class only when it holds state that several functions
  share (the throttled ENTSO-E client).
- Nothing stored between runs except the reference tables. Each run rebuilds the JSON from
  scratch: no history, no pruning, no caches.
- Before adding a dependency, a file or a concept, say why in one line and wait for my OK.

## Architecture
```
cli → update → entsoe / plants / build
web (React) reads web/public/data/*.json only
```
- `zones.py`: static tables (zones, borders, unit areas, coordinates). Pure data.
- `entsoe.py`: the only module that calls ENTSO-E. It holds the throttled HTTP client with
  retries, plus the pure XML → polars parsers and the PSR code → fuel mapping.
- `plants.py`: JRC locations + `reference/plant_overrides.csv` → plant table. Pure; the JRC
  download happens in `update`.
- `build.py`: pure polars. Raw frames → the three JSON-ready tables. Never does I/O.
- `update.py`: the one orchestration module. It fetches everything, calls `build`, and writes
  the JSON and reference files.
- `settings.py`: environment settings (`EPM_` prefix, `.env`).
- `cli.py`: thin typer commands, `epm update` (hourly) and `epm plants refresh` (yearly).
- `web/`: Vite + React + TypeScript + react-leaflet, with no router, state library or CSS
  framework. One shared map, and the view (`#zones` / `#plants` / `#zone=FR`) kept in the URL
  hash.
  - `App.tsx`: loads the JSON every 10 min and holds the map, the view switch and the theme
    (light "blueprint paper" / dark "night grid", saved in localStorage, system default).
  - `ZoneLayer.tsx`: zones filled by the chosen metric (SVG, hatched when no data) plus flows
    (curves with CSS-animated dots and a chevron, 50 MW or more); a selected zone lifts and the rest dim. Also `zoneOfPlants`: the plant's area, then
    a ray-casting point-in-zone test, then the nearest zone centre (offshore units).
  - `ZoneDetail.tsx`: one zone's panel: headline figures, mix bars, trade per neighbour, and
    its units grouped by fuel (each with its own age).
  - `Skyline.tsx`: the zone's units as thin vertical bars (height = output, colour = fuel).
  - `scale.ts`: the zone metrics (renewable share, net import, generation) and their binned
    ramps per theme, validated with the dataviz validator.
  - `PlantLayer.tsx`: plant circles, faded when older than 24 h.
  - `Panel.tsx`: the map legend (metric chips and bins), the fuel legend (filters in the plant
    view) plus a data table, so values never depend on colour alone.
  - `types.ts`: the JSON contract plus the fuel colours (validated palette, light and dark).
  - `format.ts`: MW, ages and local times.
  - `public/zones.geojson` (committed): the 48 zone outlines, cut from Electricity Maps'
    `world.geojson` (AGPL-3.0, hence the repo licence and the map credit) by the one-off
    `scripts/zones-geo.mjs`.
  - Basemap: Esri World Light Gray / Dark Gray (no API key; CARTO now requires one), tinted by
    a CSS filter per theme.

What each module never does: `build`, `plants` and the parsers never touch the network or disk,
`entsoe` never writes files, and `web` never calls an external API except the map tiles.

## Data contract
- **Source of truth:** the ENTSO-E API (not stored) and `reference/plant_overrides.csv`
  (hand-kept, columns `eic,plant_name,capacity_mw,lat,lon`).
- **Reference tables (derived, rebuilt yearly):** `data/reference/plants.parquet` (JRC + overrides)
  and `data/reference/production_units.parquet` (A71 names and capacities).
- **Output (derived, rebuilt every hour, never committed):** `web/public/data/`:
  - `zones.json`: one object per bidding zone (all 48, nulls when there is no data): `code, name,
    lat, lon, at_utc, lag_hours, generation_mw, net_import_mw, mix [{fuel, mw}]` (biggest first).
  - `flows.json`: one object per border, net of both directions, oriented exporter → importer:
    `from, to, mw, at_utc`.
  - `plants.json`: one object per production unit (plant) with a location: `eic, name, fuel,
    area, lat, lon, capacity_mw, mw, at_utc, lag_hours`. `area` is the A73 publishing area
    (a country, or `DE_LU`), not always a bidding zone.
  - Each file is wrapped as `{"generated_utc": ..., "rows": [...]}`.
- **Units and time:** power in MW (the average over the step), timestamps ISO 8601 UTC.
  Convert to local time only in the browser. Missing values are `null`, never 0.
- **Latest step:** for each zone, border or plant, the latest *complete* step. That is a step
  with at least as many parts (fuels, directions, units) as the group's usual step.
  `lag_hours` = generated time minus the end of that step.

## Known data facts (measured 2026-12-19, see docs/JOURNAL.md)
- Zone mix (A75): the median lag is about 1 h. AL and MK run about 13 h late, and NL about
  22 h. DK1 and DK2 publish no A75 at all (empty back to 40 days), so the map shows them as
  "no data".
- NL publishes 0.0 for every fuel ahead of the real values: an all-zero zone step counts as
  unpublished. Pumped storage (B10) reports only in the hours it generates.
- Unit output (A73) is within about 1 h in FR, PL, HU, EE and MD, and 1–5 days late in DE, ES,
  NL, BE, AT, CH, IT and the Nordics. The plant view greys out stale areas instead of hiding them.
- A73 refuses windows over 24 h, and a clock-change day has 25 h. ENTSO-E reports "no data" as
  an HTTP 400 acknowledgement. The token limit is 400 requests/minute, and an answer takes
  about 20 s.

## Commands
```sh
uv run epm plants refresh      # yearly: reference tables
uv run epm update              # hourly: writes web/public/data/*.json
cd web && npm run dev          # local map
uv run ruff check --fix . && uv run ruff format . && uv run mypy && uv run pytest
```

## Workflow
Phased, from the roadmap in `docs/JOURNAL.md`. Stop for my review after each phase and add a
journal entry.

Python 3.14. Ruff's `TC` rules are off: with lazy annotations, moving imports into
`TYPE_CHECKING` blocks only adds clutter.
