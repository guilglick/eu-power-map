# Journal

## Roadmap: React map on GitHub Pages
1. Measure the real publication lag (done, 2026-12-19).
2. Project CLAUDE.md: "keep it simple" rules, module line, JSON contract, Python 3.14 (done, 2026-12-19).
3. Shrink the Python code to `epm update`, which writes `zones.json`, `flows.json` and `plants.json`. Delete Streamlit (done, 2026-12-19).
4. React map (Vite + React + TypeScript + react-leaflet): a live zone view plus a "Plants" view with each unit's lag (done, 2026-12-19).
5. GitHub Actions hourly job, deployed to GitHub Pages (live 2026-12-19: https://guilglick.github.io/eu-power-map/).
6. A more visual map, inspired by Electricity Maps and Jasper Bernaers' grid map, with its own
   look (unit skyline, breathing plants, blueprint/night themes):
   - 6a. Filled zones, metric chips, light/dark themes (done, 2026-12-21).
   - 6b. Zone detail panel: mix bars, trade per neighbour, the zone's units (done, 2026-12-21).
   - 6c. Motion: flow dots, breathing plants, polish.

## 2026-12-19: Phase 1, publication lag
**Built:** `playground/measure_lag.py` prints the end of the latest published step per bidding
zone (A75) and per unit area (A73), with its age in hours.

**Measured at 11:12 UTC:**
- Zone mix (A75) is within about 1 h for almost every zone. The exceptions are XK (2 h), BG (8 h)
  and AL/MK (about 12 h). DK1 and DK2 returned nothing for yesterday and today, so this needs a
  follow-up.
- Plant output (A73) splits into groups:
  - Within about 1 h: FR, EE, MD, HU, PL.
  - Within about 1–2 h: BA, BG, ME, XK.
  - About half a day: PT, AL, CZ, MK, SK, CY, GR, LV.
  - About 1 day: LT, DK.
  - 1.5–5.5 days: ES, NL, DE, BE, RO, AT, CH, SE, NO, FI, SI, IT.

**Decisions:** the main view is the zone map, which is truly near real time. The plant view shows
each area's latest hour together with its lag. Visitors never call ENTSO-E. An hourly job writes
static JSON instead, because of the token, the 400 requests/minute limit and the ~20 s answers.

**Open questions:** why does DK1/DK2 A75 come back empty? Should the plant view hide areas older
than N days, or only grey them out?

## 2026-12-19: Phase 2, rules and Python 3.14
**Built:** the project `CLAUDE.md` (simplicity rules, module line, JSON contract, measured data
facts). Python is pinned to 3.14 in `.python-version` and `pyproject.toml`, with ruff and mypy
targets to match. All 79 tests pass on 3.14.

**Decisions:**
- Orchestration lives in `update.py`, not `build.py`. That keeps `build` pure, so it can be
  tested with plain frames.
- The plan's line therefore becomes `cli → update → entsoe / plants / build`.
- The four ENTSO-E files (http, client, parse, psr) merge into one `entsoe.py`.
- Ruff's `TC` rules are off. With lazy annotations
  ([PEP 649](https://peps.python.org/pep-0649/)), Python 3.14 doesn't evaluate annotations at
  import time. The rule then only asks to move imports into `if TYPE_CHECKING:` blocks, which is
  clutter for no real gain in a small app.

**Concept: lazy annotations.** Since Python 3.14, an annotation such as `def f(p: Path)` is
stored as code and evaluated only when something asks for it (`typing.get_type_hints`). Forward
references work without quotes, and `from __future__ import annotations` is no longer needed.
Docs: https://docs.python.org/3.14/whatsnew/3.14.html#pep-649-pep-749-deferred-evaluation-of-annotations

## 2026-12-19: Phase 3, `epm update` → JSON
**Built:**
- `entsoe.py` merges http, client, parse and psr.
- `build.py` is pure polars, with three output tables. `update.py` holds the orchestration.
- `cli.py` is down to two commands.
- Deleted: the Streamlit app, `dashboard.py`, `storage.py` (gold Parquet + pruning),
  `pipeline.py`, `transforms.py`, outages (A80), `epm plants missing` (now a log line in
  `update`), and the streamlit, altair and pydeck dependencies.
- `src/` went from about 1,680 to about 1,070 lines. 44 tests pass.
- A live run takes about 6 minutes: 48 zones, 88 borders, 670 located plants, with 169 more
  that have no location.

**Bugs found on live data, fixed test-first:**
- *Zones stuck 10–18 h back (BE, IT_NORD, SK).*
  - The first rule ("latest step where every fuel reported") failed because pumped storage
    (B10) appears only in the hours it generates.
  - Fix: compare with the *usual* number of parts (the mode, the smaller one on a tie), not
    the maximum.
- *NL showing 0 MW.*
  - NL publishes 0.0 for every fuel about 22 h ahead of the real values.
  - Fix: an all-zero zone step counts as unpublished.

**Decisions:**
- `flows.json` has one row per border, net of both directions and oriented exporter →
  importer. That makes one arrow per border on the map.
- `mix` is a list of `{fuel, mw}` instead of a dict, so React maps over it in order.
- `plants.json` uses `area` (the A73 publishing area) instead of `zone`, because units are
  published per country or TSO, not per bidding zone.
- Unit output: each source walks back day by day to its latest day with data. Each plant then
  shows its own latest complete step. That removes the old "days all German TSOs published"
  logic.
- A few failed requests don't fail the run, because the JSON is still written. Only a rejected
  token stops it.

**Concept: window expressions** (`.over()`). `pl.col("mw").sum().over("zone", "ts_utc")`
computes a sum per group but keeps every row, like SQL's `OVER (PARTITION BY ...)`. It's used
to drop the all-zero steps without a group_by + join.
Docs: https://docs.pola.rs/user-guide/expressions/window-functions/

**Open questions:** DK1/DK2 publish no A75 at all. Should we fall back to the sum of Danish
units (A73, about 1 day late), or keep "no data"? Should we fill the 169 unlocated plants
(Cernavoda, Simmering, Flémalle, …) in the overrides CSV?

## 2026-12-19: Phase 4, React map
**Built:**
- `web/` with Vite 8, React 19, TypeScript 7 and react-leaflet 5. That's six source files and
  four runtime dependencies (react, react-dom, leaflet, react-leaflet). The build is about
  115 kB gzipped.
- The zone view shows one pie per zone (fuel mix, sized by generation) and one grey arrow per
  border (net flow, width by MW). Tooltips give the local time, age, mix table and net import.
- The plant view shows circles sized by output and coloured by fuel, faded when the data is over
  24 h old. Fuel checkboxes filter the map.
- The side panel always shows a data table (zones by generation, or the top 30 plants).
- `reference/plant_overrides.csv`: 104 units across about 60 of the biggest unlocated plants
  (Cernavoda, Simmering, Spanish and Austrian pumped storage, Belgian, French and Danish
  offshore wind, …). Coordinates come from general knowledge and are accurate to a few km.
  Cryptic Italian and Spanish codes I couldn't identify were left out.

**Decisions:**
- *Fuel colours:* the dataviz skill's validated 8-colour palette, with each fuel on the slot whose
  hue fits it (hydro blue, solar yellow, wind aqua, bioenergy green). The validator passes;
  4 slots are under 3:1 contrast, so every value also appears as text (tooltips + table).
  8 categories exceed the 3 recommended for a map, which is why the fuel filters exist.
- *Basemap:* Esri World Light Gray, because CARTO tiles now answer "API key required".
- *One shared map* for both views, so the zoom and position survive switching. The view lives in
  the URL hash, so `#plants` is a shareable link.
- *Pies as CSS* (`conic-gradient` in a Leaflet divIcon) rather than a charting library.
- *Light mode only:* the basemap is light, and a dark mode would need dark tiles and a second,
  validated palette.

**Concept: Leaflet divIcon.** A marker whose icon is any HTML element instead of an image. Here
it's a round `<div>` whose `conic-gradient` background draws the pie, which is cheap and needs
no SVG code. Docs: https://leafletjs.com/reference.html#divicon

**Open questions:**
- French "plants" are single reactors (CHOOZ 1, CIVAUX 1/2), because ENTSO-E's production unit
  is the reactor in France. Should units at the same site be merged?
- Should there be a dark mode?

## 2026-12-19: Phase 5, hourly deploy (workflows)
**Built:**
- `.github/workflows/deploy.yml`: hourly at :20, plus manual runs and pushes to main. It runs
  `epm update`, then `npm ci && npm run build`, then deploys to Pages.
- `.github/workflows/ci.yml`: ruff, mypy, pytest and the web build on every push.
- README deploy section. The action versions are the current majors (checkout v7, setup-uv
  v10, cache v6, setup-node v7, Pages v5/v6).

**Decisions:**
- No server and no database: the Pages artifact *is* the database. Each run publishes a fresh
  snapshot, and if a run fails, the previous site stays up.
- `data/reference` is cached and keyed on the year plus a hash of the overrides CSV. That saves
  the JRC download and about 35 A71 requests per hour.
- The generated JSON is never committed (no hourly commits bloating git history). It lives only
  in the deployed artifact.
- Runs at :20 because most zones have published the previous quarter-hours by then.

**Concept: GitHub Pages from Actions.** Instead of serving a branch, a workflow uploads a folder
as a "Pages artifact" and `deploy-pages` publishes it. That needs the `pages: write` and
`id-token: write` permissions. Docs:
https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages

**Open questions:** the repository name and account. Should the email in `pyproject.toml`
`authors` stay public?

**Update, 2026-12-19 18:30 UTC:** deployed. The repo is guilglick/eu-power-map (public), and
commits use the account's noreply email (repo-local git config). The first runs failed on
`astral-sh/setup-uv@v10`, which doesn't exist because setup-uv publishes no moving major tag;
pinned to `v10.4.2`. Pages was enabled through the API (`build_type=workflow`). The first
successful deploy took about 7 minutes: 48 zones, 88 flows and 734 plants, with most zones
17–60 min old.

## 2026-12-21: Phase 6a, filled zones and themes
**Built:**
- `web/scripts/zones-geo.mjs`, a one-off with no dependencies. It cuts Electricity Maps'
  `world.geojson` (2.5 MB, 362 zones) down to our 48 zones, renamed to our codes. `DE_LU` is
  DE + LU, and `IE_SEM` is IE + Northern Ireland. It simplifies the outlines with
  Douglas–Peucker at 0.01° (about 1 km) and rounds to 3 decimals, giving
  `web/public/zones.geojson` at 67 KB (21 KB gzipped).
- The zone pies are replaced by filled zones. Chips over the map pick the metric: renewable
  share (the default), net import, or generation. Each metric has a binned legend, and zones
  with no data are hatched.
- Light ("blueprint paper") and dark ("night grid") themes, with a header toggle. The choice
  is saved in localStorage and defaults to the system setting. The basemap switches between
  Esri Light and Dark Gray, tinted by a CSS filter.
- The zone table shows each zone's colour bin plus a renewable-share column. The number
  columns no longer repeat "MW".
- The repo is now licensed AGPL-3.0 (`LICENSE`, `pyproject.toml`), and the map footer credits
  Electricity Maps.

**Decisions:**
- **Binned ramps instead of continuous ones**, five or seven steps. A reader can match a bin
  to its legend, and each step can be validated. Steps come from the reference blue, plus a
  red arm for imports. Each ramp passes `validate_palette.js --ordinal` on its own surface. On
  dark the ramp runs dark→light, so low values sink into the night.
- **Renewable share** counts hydro, wind, solar and bioenergy. It includes pumped storage,
  because ENTSO-E's B10 sits in our Hydro fuel. Geothermal and "other renewable" are left out,
  because they are folded into Other.
- **Zones on SVG, plants on canvas.** The "no data" hatch is an SVG `<pattern>` referenced as
  `url(#no-data)`, which canvas cannot draw. 48 paths are cheap in SVG. The renderer is passed
  through `style`, because react-leaflet's `GeoJSON` props don't type `renderer`. Leaflet
  applies the style before adding the path, so the path picks that renderer.

**Concept: choropleth.** A map where each area is filled with a colour that encodes a value.
It needs areas whose sizes don't mislead, and a ramp with one hue that runs light→dark (here
binned). Big zones dominate visually, which is why the table repeats every value. Docs:
https://leafletjs.com/examples/choropleth/

**Open questions:**
- The flow arrows clutter the filled map (all the German borders meet at one point). 6c
  replaces them with curved lines with moving dots. Should flows be hidden below some MW?
- Is the renewable share the right default, or should it be "low-carbon" (adding nuclear), as
  Electricity Maps does?

## 2026-12-21: Phase 6b, zone detail down to each unit
**Built:**
- Clicking a zone, or its name in the table, selects it. The selection goes into the URL
  (`#zone=FR`), and Escape or "← All zones" clears it.
- On the map, the camera flies to the zone and the other zones dim. Only the selected zone's
  border flows stay, and its units are drawn on top in their own pane.
- `ZoneDetail.tsx` builds the panel:
  - headline figures: renewable share, generation, and net import or export;
  - one bar per fuel, with MW and %;
  - trade per neighbour on a split bar, exports to the left and imports to the right, in the
    blue and red of the net import ramp;
  - the units.
- `Skyline.tsx` is our own element: every unit is a thin vertical bar, with height for output
  and colour for fuel, biggest first. Stale units are drawn hollow. Hovering a bar names it,
  and clicking it flies the map to the unit.
- The unit list groups units by fuel, biggest group first. Each row shows output against
  capacity on a thin bar, plus its own age, red when stale. Clicking a row flies to the unit.

**Decisions:**
- **Plant → zone in the browser, in three steps.** First, only zones whose code starts with
  the plant's A73 area (`IT` → `IT_*`, `DK` → `DK1/DK2`) are candidates. One candidate settles
  it. Otherwise a ray-casting test checks which outline holds the point. An offshore wind farm
  lies outside every outline, so it goes to the nearest candidate's centre. The JSON stays as
  it is, with no Python change.
- **Zone figures and unit figures are not summed against each other.** The units' hour is
  often days older than the zone's (DE units are about 2–7 days late). The panel says so ("in
  their latest published hour") instead of showing a misleading coverage %.
- The flight to the zone fires only when the selection changes, not on the 10-minute data
  refresh. Otherwise the map would jump back while you browse.

**Concept: ray casting (point in polygon).** Draw a ray from the point to the right and count
how many polygon edges it crosses. An odd count means the point is inside. Holes are rings
too, so a point inside a hole is outside the shape. Docs:
https://en.wikipedia.org/wiki/Point_in_polygon#Ray_casting_algorithm

**Open questions:**
- Should the unit list also group French reactors into their site (e.g. Gravelines 1–6)? The
  skyline would be less of a comb.
- Should a unit click also open its tooltip on the map?
- **Flows redesigned (same day, before the push):** the straight arrows are now gentle curves.
  Each curve bows to the right of travel, has a faint track, carries round dots that drift from
  exporter to importer (a CSS `stroke-dashoffset` animation, faster for bigger flows), and has a
  small chevron, so direction still reads with reduced motion. Flows under 50 MW are hidden. A
  wide invisible line keeps the tooltip easy to hit. The flows sit on their own SVG pane,
  between the zones and the units.
- **Found while testing (not fixed):** France's zone mix is stuck at 2026-12-20 23:30 UTC.
  France stopped publishing hard coal (B05) after that step, so the newer steps have 12 parts.
  The day before has 13, which makes 13 the most common count, so every newer step looks
  incomplete. Proposed fix: take the mode over only the last ~6 h of each zone's steps.
- **Found while testing:** GitHub runs the hourly cron only every 4–10 h (it fired at 19:10,
  09:11 and 02:17 UTC on Dec 21). Scheduled workflows are best-effort.
