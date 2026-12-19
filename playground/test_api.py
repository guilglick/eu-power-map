"""Practice calls to the ENTSO-E Transparency Platform API.

Run it cell by cell (``# %%`` markers: PyCharm "Run cell" / VS Code "Run Cell"), or all at once:

    uv run python playground/test_api.py

Each section shows the raw request (so you learn the API's parameters), then turns the XML answer
into a polars DataFrame with the project's parsers. Raw answers are saved in ``data/samples/`` so
you can open them. Every request takes ~20 s: that is ENTSO-E's latency, not your code.

See ``docs/entsoe_data_catalog.md`` for every documentType you can try here.
"""

# %% Setup
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import polars as pl

import eu_power_map
from eu_power_map.entsoe import (
    PSR_TO_FUEL,
    day_bounds_utc,
    parse_flows,
    parse_generation_by_type,
    parse_generation_per_unit,
)
from eu_power_map.settings import get_settings
from eu_power_map.zones import ZONES

# Settings read `.env` and `data/` relative to the working directory, and an IDE "Run" starts in
# playground/. Move to the project root, found from the installed package (src/eu_power_map/).
os.chdir(Path(eu_power_map.__file__).resolve().parents[2])
settings = get_settings()
assert settings.entsoe_api_key, "Set EPM_ENTSOE_API_KEY in .env"
TOKEN = settings.entsoe_api_key.get_secret_value()  # never print or log it
SAMPLES = Path("data/samples")
SAMPLES.mkdir(parents=True, exist_ok=True)

DAY = date.today() - timedelta(days=2)  # recent, but late enough for data to be published
FR, ES = ZONES["FR"].eic, ZONES["ES"].eic
period_start, period_end = day_bounds_utc(DAY, DAY)  # Brussels day as UTC "YYYYMMDDHHMM"
pl.Config.set_tbl_rows(12)


def query(name: str, **params: str) -> bytes:
    """Send one request, print what happened, save the XML, and return it."""
    began = time.monotonic()
    response = httpx.get(
        settings.entsoe_url,
        params={"securityToken": TOKEN, "periodStart": period_start, "periodEnd": period_end}
        | params,
        timeout=settings.http_timeout,
    )
    print(
        f"{name}: HTTP {response.status_code}, {len(response.content):,} bytes, "
        f"{time.monotonic() - began:.1f} s  params={params}"
    )
    (SAMPLES / f"{name}.xml").write_bytes(response.content)
    return response.content


# %% 1. A75: generation per production type (what the "mix" chart uses)
xml = query("A75_FR", documentType="A75", processType="A16", in_Domain=FR)
print(xml[:800].decode())  # look at the raw XML structure: TimeSeries > Period > Point

mix = parse_generation_by_type(xml)
print(mix.head())  # one row per 15/60-min step: psr_type, ts_utc, minutes, mw

print(
    mix.with_columns(
        fuel=pl.col("psr_type").replace_strict({k: str(v) for k, v in PSR_TO_FUEL.items()}),
        mwh=pl.col("mw") * pl.col("minutes") / 60,  # energy = power x duration
    )
    .group_by("fuel")
    .agg(gwh=pl.col("mwh").sum() / 1000)
    .sort("gwh", descending=True)
)

# %% 2. A73: generation per unit (the map's bubbles). One day per request, the API maximum.
xml = query("A73_FR", documentType="A73", processType="A16", in_Domain=FR)
units = parse_generation_per_unit(xml)
print(units.select(pl.n_unique("unit_eic").alias("units"), pl.len().alias("rows")))

print(
    units.group_by("unit_name", "psr_type")
    .agg(gwh=(pl.col("mw") * pl.col("minutes") / 60).sum() / 1000)
    .sort("gwh", descending=True)
    .head(10)
)

# %% 3. A11: physical cross-border flows, one direction per request (out_Domain -> in_Domain)
fr_to_es = parse_flows(query("A11_FR_ES", documentType="A11", out_Domain=FR, in_Domain=ES))
es_to_fr = parse_flows(query("A11_ES_FR", documentType="A11", out_Domain=ES, in_Domain=FR))
daily = {
    name: float((df["mw"] * df["minutes"] / 60).sum())
    for name, df in {"FR→ES": fr_to_es, "ES→FR": es_to_fr}.items()
}
print(daily, f"net FR→ES: {(daily['FR→ES'] - daily['ES→FR']) / 1000:+.1f} GWh")

# %% 4. Beyond the project: A65 actual total load (consumption)
# A load document has a single series of "quantity" points, the same shape as a flow document,
# so the flow parser reads it too.
load = parse_flows(query("A65_FR", documentType="A65", processType="A16", outBiddingZone_Domain=FR))
print(
    load.select(
        peak_mw=pl.col("mw").max(),
        low_mw=pl.col("mw").min(),
        gwh=(pl.col("mw") * pl.col("minutes") / 60).sum() / 1000,
    )
)


# %% 5. Beyond the project: A44 day-ahead prices
# Prices use <price.amount> instead of <quantity>, so here is a small parser written from scratch.
def parse_prices(xml: bytes) -> pl.DataFrame:
    """One row per step: ts_utc, minutes, eur_mwh (practice version: ignores omitted points)."""
    root = ET.fromstring(xml)
    ns = {"ns": root.tag[1:].split("}")[0]}  # the document's XML namespace
    rows = []
    for period in root.iterfind(".//ns:Period", ns):
        start = datetime.fromisoformat(period.findtext("ns:timeInterval/ns:start", "", ns))
        found = re.fullmatch(r"PT(\d+)M", period.findtext("ns:resolution", "", ns))
        minutes = int(found.group(1)) if found else 60
        for point in period.iterfind("ns:Point", ns):
            position = int(point.findtext("ns:position", "1", ns))
            price = float(point.findtext("ns:price.amount", "nan", ns))
            rows.append((start + (position - 1) * timedelta(minutes=minutes), minutes, price))
    return pl.DataFrame(rows, schema=["ts_utc", "minutes", "eur_mwh"], orient="row")


prices = parse_prices(
    query(
        "A44_FR",
        documentType="A44",
        in_Domain=FR,
        out_Domain=FR,
        **{"contract_MarketAgreement.type": "A01"},  # A01 = day-ahead market
    )
)
print(
    prices.select(
        pl.col("eur_mwh").mean().round(2).alias("avg"),
        pl.col("eur_mwh").min().alias("min"),
        pl.col("eur_mwh").max().alias("max"),
    )
)

# %% 6. What an error looks like: a "no data" acknowledgement (HTTP 200 or 400, never an exception)
xml = query("A75_bad_zone", documentType="A75", processType="A16", in_Domain="10YXX-NOT-REAL-X")
print(xml.decode()[:600])  # <Acknowledgement_MarketDocument> ... <Reason><code>999</code><text>...

# %% Ideas to try next
# - Another zone: ZONES["DE_LU"].eic, ZONES["PL"].eic ... (print(ZONES) to see them all)
# - Only wind onshore from A75: add psrType="B19"
# - Day-ahead load forecast: documentType="A65", processType="A01", outBiddingZone_Domain=FR
# - Wind & solar forecast: documentType="A69", processType="A01", in_Domain=FR
# - Installed capacity per type for the year: documentType="A68", processType="A33", in_Domain=FR
