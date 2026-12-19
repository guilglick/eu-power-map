"""Measure how far behind real time ENTSO-E data is, per bidding zone (A75) and unit area (A73).

    uv run python playground/measure_lag.py

Prints, per zone/area, the end of the latest published step and its age in hours. A73 areas are
searched back day by day (up to 6 days) until a day with data is found.
"""

# %% Setup
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

import polars as pl

from eu_power_map.entsoe import (
    EntsoeClient,
    make_http,
    parse_generation_by_type,
    parse_generation_per_unit,
    unit_windows,
)
from eu_power_map.settings import get_settings
from eu_power_map.zones import UNIT_AREAS, ZONES

logging.basicConfig(level=logging.WARNING)
settings = get_settings()
assert settings.entsoe_api_key, "Set EPM_ENTSOE_API_KEY in .env"
api = EntsoeClient(
    make_http(settings.http_timeout),
    settings.entsoe_api_key.get_secret_value(),
    settings.entsoe_url,
    settings.max_requests_per_second,
)
NOW = datetime.now(UTC)
TODAY = date.today()


def latest_end(df: pl.DataFrame) -> datetime | None:
    """End of the last step with a non-null value, or None when the frame has no data."""
    df = df.filter(pl.col("mw").is_not_null())
    if df.is_empty():
        return None
    end: datetime = (
        df.select(pl.col("ts_utc") + pl.duration(minutes=pl.col("minutes"))).max().item()
    )
    return end


def zone_lag(code: str) -> tuple[str, str, datetime | None]:
    xml = api.generation_by_type(ZONES[code].eic, TODAY - timedelta(days=1), TODAY)
    return "zone A75", code, latest_end(parse_generation_by_type(xml))


def area_lag(code: str) -> tuple[str, str, datetime | None]:
    for back in range(7):
        day = TODAY - timedelta(days=back)
        frames = [
            parse_generation_per_unit(api.generation_per_unit(eic, window))
            for eic in UNIT_AREAS[code].eics
            for window in unit_windows(day)
        ]
        if (end := latest_end(pl.concat(frames))) is not None:
            return "unit A73", code, end
    return "unit A73", code, None


# %% Run (~2-5 min: ENTSO-E answers are slow)
jobs = [(zone_lag, c) for c in ZONES] + [(area_lag, c) for c in UNIT_AREAS]
with ThreadPoolExecutor(settings.max_concurrent_requests) as pool:
    results = list(pool.map(lambda job: job[0](job[1]), jobs))

lag = (
    pl.DataFrame(
        results,
        schema={"dataset": pl.String, "code": pl.String, "latest_utc": pl.Datetime("us", "UTC")},
        orient="row",
    )
    .with_columns(lag_hours=((pl.lit(NOW) - pl.col("latest_utc")).dt.total_minutes() / 60).round(1))
    .sort("dataset", "lag_hours", nulls_last=True)
)
with pl.Config(tbl_rows=-1):
    print(f"Now: {NOW:%Y-%m-%d %H:%M} UTC")
    print(lag)
