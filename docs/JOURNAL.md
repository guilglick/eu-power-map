# Journal

## Roadmap: React map on GitHub Pages
1. Measure the real publication lag (done, 2026-12-19).
2. Project CLAUDE.md: "keep it simple" rules, module line, JSON contract, Python 3.14 (done, 2026-12-19).
3. Shrink the Python code to `epm update`, which writes `zones.json`, `flows.json` and `plants.json`. Delete Streamlit (done, 2026-12-19).
4. React map (Vite + React + TypeScript + react-leaflet): a live zone view plus a "Plants" view with each unit's lag (done, 2026-12-19).
5. GitHub Actions hourly job, deployed to GitHub Pages (workflows written 2026-12-19; not pushed yet).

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
