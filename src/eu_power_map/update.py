"""Orchestration: fetch ENTSO-E once, build the tables, write ``zones/flows/plants.json``.

Also rebuilds the yearly reference tables (JRC locations, A71 plant names and capacities).
Each JSON file is ``{"generated_utc": "...", "rows": [...]}``; see :mod:`build` for the rows.
"""

import json
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from functools import partial
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import polars as pl

from eu_power_map import build
from eu_power_map import plants as plants_mod
from eu_power_map.entsoe import (
    CAPACITY_SCHEMA,
    FLOW_SCHEMA,
    TYPE_SCHEMA,
    UNIT_SCHEMA,
    EntsoeClient,
    EntsoeError,
    get,
    parse_flows,
    parse_generation_by_type,
    parse_generation_per_unit,
    parse_unit_capacity,
    unit_windows,
)
from eu_power_map.zones import BORDERS, MARKET_TZ, UNIT_AREAS, ZONES

log = logging.getLogger(__name__)

type Job = Callable[[], pl.DataFrame]


def run_jobs(jobs: dict[str, Job], workers: int) -> tuple[list[pl.DataFrame], list[str]]:
    """Run labelled jobs on a thread pool; return the non-empty frames and the failed labels.

    Threads fit here: each job mostly waits ~20 s for ENTSO-E, and the client keeps the overall
    request rate. A failed request is logged and skipped. A rejected token (EntsoeAuthError)
    is not caught, so it stops the run.
    """
    failures: list[str] = []

    def one(label: str) -> pl.DataFrame | None:
        try:
            return jobs[label]()
        except (EntsoeError, httpx.HTTPError) as exc:
            log.warning("%s failed: %s", label, exc)
            failures.append(label)  # list.append is thread-safe
            return None

    with ThreadPoolExecutor(workers, thread_name_prefix="entsoe") as pool:
        results = list(pool.map(one, jobs))
    return [df for df in results if df is not None and df.height], failures


def stack(frames: list[pl.DataFrame], schema: pl.Schema) -> pl.LazyFrame:
    """Concatenate frames into ``schema``; a typed empty frame when there are none."""
    return pl.concat([schema.to_frame(), *(f.select(schema.names()) for f in frames)]).lazy()


def write_json(path: Path, generated: datetime, rows: pl.DataFrame) -> None:
    """Write ``{"generated_utc", "rows"}``. Nulls become ``null``; NaN is refused."""
    payload = {"generated_utc": generated.strftime(build.ISO), "rows": rows.to_dicts()}
    path.write_text(json.dumps(payload, separators=(",", ":"), allow_nan=False))


# --- ENTSO-E fetches -----------------------------------------------------------------------------


def fetch_mix(api: EntsoeClient, zone: str, start: date, end: date) -> pl.DataFrame:
    xml = api.generation_by_type(ZONES[zone].eic, start, end)
    return parse_generation_by_type(xml).with_columns(zone=pl.lit(zone))


def fetch_flow(api: EntsoeClient, src: str, dst: str, start: date, end: date) -> pl.DataFrame:
    xml = api.physical_flows(ZONES[src].eic, ZONES[dst].eic, start, end)
    return parse_flows(xml).with_columns(from_zone=pl.lit(src), to_zone=pl.lit(dst))


def fetch_units(api: EntsoeClient, area: str, eic: str, today: date, days: int) -> pl.DataFrame:
    """The latest market day with unit output for one source, walking back up to ``days``."""
    for back in range(days):
        day = today - timedelta(days=back)
        frames = [
            parse_generation_per_unit(api.generation_per_unit(eic, w)) for w in unit_windows(day)
        ]
        if (df := pl.concat(frames)).height:
            return df.with_columns(area=pl.lit(area))
    return UNIT_SCHEMA.to_frame()


def fetch_capacity(api: EntsoeClient, eic: str, year: int) -> pl.DataFrame:
    return parse_unit_capacity(api.installed_capacity_per_unit(eic, year))


# --- Commands ------------------------------------------------------------------------------------


def refresh_reference(
    api: EntsoeClient, jrc_url: str, overrides: Path, reference_dir: Path, workers: int
) -> None:
    """Rebuild ``plants.parquet`` (JRC + overrides) and ``production_units.parquet`` (A71)."""
    response = get(api.http, jrc_url)
    response.raise_for_status()
    locations = plants_mod.build_plants(
        plants_mod.load_jrc(response.content), plants_mod.load_overrides(overrides)
    )
    year = datetime.now(UTC).year
    jobs: dict[str, Job] = {
        f"A71 {eic}": partial(fetch_capacity, api, eic, year)
        for area in UNIT_AREAS.values()
        for eic in area.eics
    }
    frames, _ = run_jobs(jobs, workers)
    production = (
        stack(frames, CAPACITY_SCHEMA)
        .filter(pl.col("production_eic").is_not_null())
        .unique(subset="production_eic", keep="any")
        .collect()
    )
    reference_dir.mkdir(parents=True, exist_ok=True)
    locations.write_parquet(reference_dir / "plants.parquet")
    production.write_parquet(reference_dir / "production_units.parquet")
    log.info("Wrote %d unit locations and %d plants", locations.height, production.height)


def update(
    api: EntsoeClient, reference_dir: Path, out_dir: Path, workers: int, lookback_days: int
) -> list[str]:
    """Fetch the latest data, write the three JSON files; return the failed request labels."""
    now = datetime.now(UTC)
    today = now.astimezone(ZoneInfo(MARKET_TZ)).date()
    start = today - timedelta(days=1)  # some zones run hours late, past midnight

    mix_jobs: dict[str, Job] = {f"A75 {z}": partial(fetch_mix, api, z, start, today) for z in ZONES}
    flow_jobs: dict[str, Job] = {
        f"A11 {s}→{d}": partial(fetch_flow, api, s, d, start, today)
        for a, b in BORDERS
        for s, d in ((a, b), (b, a))
    }
    unit_jobs: dict[str, Job] = {
        f"A73 {area.code} {eic}": partial(fetch_units, api, area.code, eic, today, lookback_days)
        for area in UNIT_AREAS.values()
        for eic in area.eics
    }
    log.info(
        "Fetching %d zones, %d flows, %d unit sources", *map(len, (mix_jobs, flow_jobs, unit_jobs))
    )
    mix, mix_failed = run_jobs(mix_jobs, workers)
    flows, flow_failed = run_jobs(flow_jobs, workers)
    units, unit_failed = run_jobs(unit_jobs, workers)

    flow_table = build.flows(
        stack(flows, pl.Schema({**FLOW_SCHEMA, "from_zone": pl.String(), "to_zone": pl.String()}))
    )
    zone_table = build.zones(
        stack(mix, pl.Schema({**TYPE_SCHEMA, "zone": pl.String()})), flow_table, now
    )
    plant_table = build.plants(
        stack(units, pl.Schema({**UNIT_SCHEMA, "area": pl.String()})),
        pl.scan_parquet(reference_dir / "plants.parquet"),
        pl.scan_parquet(reference_dir / "production_units.parquet"),
        now,
    )
    located = plant_table.filter(pl.col("lat").is_not_null())
    if missing := plant_table.filter(pl.col("lat").is_null()).head(5).get_column("name").to_list():
        log.info(
            "%d plants have no location (biggest: %s); add them to the overrides CSV",
            plant_table.height - located.height,
            ", ".join(map(str, missing)),
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in (("zones", zone_table), ("flows", flow_table), ("plants", located)):
        write_json(out_dir / f"{name}.json", now, rows)
        log.info("%s.json: %d rows", name, rows.height)
    return mix_failed + flow_failed + unit_failed
