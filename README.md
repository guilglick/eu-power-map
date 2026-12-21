# EU Power Map

Near real-time electricity in Europe, on a web map:
- **Zones:** each bidding zone's generation mix, net import/export and cross-border flows for
  the latest published step. This is usually under an hour old.
- **Plants:** each large unit's (≥100 MW) latest published output, with how late it is. This
  ranges from under an hour (FR, PL, HU) to about 5 days (DE, IT, the Nordics).

An hourly job fetches ENTSO-E once and writes three static JSON files. The React app reads only
those files, so visitors never call ENTSO-E.

**Sources:**
- [ENTSO-E Transparency Platform](https://transparency.entsoe.eu/):
  - A75: generation per production type, per bidding zone.
  - A11: physical cross-border flows.
  - A73: generation per unit.
  - A71: plant names and capacities.
- [JRC Open Power Plants Database](https://doi.org/10.5281/zenodo.3574566): plant locations,
  matched on unit EIC codes.

## Setup

1. Get a free ENTSO-E token. Register on the Transparency Platform, then email
   `transparency@entsoe.eu` with the subject "Restful API access". Once access is granted,
   generate the token under *My Account Settings*.
2. Configure and install:
   ```sh
   cp .env.example .env        # then set EPM_ENTSOE_API_KEY
   uv sync
   ```

## Usage

```sh
uv run epm plants refresh   # yearly: JRC locations + ENTSO-E plant names/capacities
uv run epm update           # hourly: writes web/public/data/{zones,flows,plants}.json (~6 min)
```

To view the map locally:
```sh
cd web && npm install && npm run dev    # http://localhost:5173 (#zones or #plants)
```

`epm update` logs the biggest plants that have no location. Add them to
`reference/plant_overrides.csv` (`eic,plant_name,capacity_mw,lat,lon`), then run
`epm plants refresh`.

## How it works

```
cli → update → entsoe (HTTP + XML parsing) / plants (locations) / build (pure polars)
```

- `update` runs about 260 requests on a thread pool, with the client throttled below ENTSO-E's
  400 requests/minute.
- Each zone, border and plant shows its latest *complete* step: one where as many fuels,
  directions or units reported as usual. That way a half-published step never shows as a drop
  in generation.
- See `CLAUDE.md` for the full JSON contract and the known data quirks, and `docs/JOURNAL.md`
  for the measured lags.

## Deploy (GitHub Pages)

`.github/workflows/deploy.yml` runs every hour at :20. It runs `epm update`, builds `web/`, and
publishes `web/dist` to GitHub Pages. The reference tables are cached and rebuilt only when the
year or the overrides CSV changes. `.github/workflows/ci.yml` runs the checks on every push.

One-time setup on GitHub:
1. **Settings → Secrets and variables → Actions:** add `ENTSOE_API_KEY` (your token).
2. **Settings → Pages → Source:** "GitHub Actions".
3. Push to `main`, or use **Actions → Update and deploy → Run workflow**.

Scheduled workflows run only on the default branch. GitHub may start them a few minutes late,
and pauses them after 60 days without repository activity.

## Exploring the API

- `playground/test_api.py` makes basic ENTSO-E calls and prints polars tables.
- `playground/measure_lag.py` prints how late each zone and area publishes.
- `docs/entsoe_data_catalog.md` lists every dataset the API offers.

## Development

```sh
uv run ruff check --fix . && uv run ruff format . && uv run mypy && uv run pytest
```

Tests run offline, using generated XML and respx mocks.

## Inspiration

The look draws on [Europe Power Grid](https://jasperbernaers.com/europe-power-grid/?m=gen) by
Jasper Bernaers (dark map, drifting flow dots, countries coloured by a chosen metric) and on
[Electricity Maps](https://app.electricitymaps.com/) (filled zones, per-fuel bars in the zone
panel). The unit-level detail is this project's own addition.

## Licence

AGPL-3.0 (see `LICENSE`). The zone outlines in `web/public/zones.geojson` come from
[Electricity Maps](https://github.com/electricitymaps/electricitymaps-contrib) (AGPL-3.0);
regenerate them with `web/scripts/zones-geo.mjs`.
