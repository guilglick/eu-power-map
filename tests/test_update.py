"""End to end: a fake ENTSO-E answers, ``update`` writes the three JSON files."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import polars as pl
import pytest
import respx

from eu_power_map import update
from eu_power_map.entsoe import EntsoeAuthError, EntsoeClient
from eu_power_map.zones import BORDERS, UNIT_AREAS, ZONES
from tests.factories import (
    acknowledgement,
    flow_series,
    gl_document,
    period,
    publication_document,
    type_series,
    unit_series,
)

URL = "https://entsoe.test/api"
TENNET = UNIT_AREAS["DE_LU"].eics[2]


def iso(stamp: str) -> str:
    """ENTSO-E ``YYYYMMDDHHMM`` → the factories' ISO start."""
    return datetime.strptime(stamp, "%Y%m%d%H%M").strftime("%Y-%m-%dT%H:%M")


def fake_entsoe(request: httpx.Request) -> httpx.Response:
    params = request.url.params
    start = iso(params["periodStart"])
    end = datetime.strptime(params["periodEnd"], "%Y%m%d%H%M").replace(tzinfo=UTC)
    published = end < datetime.now(UTC) - timedelta(days=2)  # TenneT runs days late
    match params["documentType"]:
        case "A75" if params["in_Domain"] == ZONES["FR"].eic:
            body = gl_document(type_series("B14", period(start, [900.0] * 3)))
        case "A75" if params["in_Domain"] == ZONES["PL"].eic:
            return httpx.Response(403)
        case "A11" if params["out_Domain"] == ZONES["FR"].eic:
            body = publication_document(flow_series(period(start, [50.0] * 3)))
        case "A73" if params["in_Domain"] == ZONES["FR"].eic:
            body = gl_document(unit_series("U1", "UNIT 1", "B14", period(start, [1000.0] * 3)))
        case "A73" if params["in_Domain"] == TENNET and published:
            body = gl_document(
                unit_series("DE1", "BROKDORF", "B14", period(start, [800.0] * 24), plant="P2")
            )
        case _:
            return httpx.Response(400, content=acknowledgement())
    return httpx.Response(200, content=body)


@pytest.fixture
def reference(tmp_path: Path) -> Path:
    ref = tmp_path / "reference"
    ref.mkdir()
    pl.DataFrame(
        {
            "eic": ["U1", "DE1"],
            "plant_name": ["P", "BROKDORF"],
            "capacity_mw": [1000.0, 1400.0],
            "lat": [47.0, 53.8],
            "lon": [2.0, 9.3],
        }
    ).write_parquet(ref / "plants.parquet")
    pl.DataFrame(
        {"production_eic": ["P1"], "production_name": ["PLANT ONE"], "capacity_mw": [1000.0]}
    ).write_parquet(ref / "production_units.parquet")
    return ref


def read(path: Path) -> list[dict[str, object]]:
    payload = json.loads(path.read_text())
    assert set(payload) == {"generated_utc", "rows"}
    rows: list[dict[str, object]] = payload["rows"]
    return rows


@respx.mock
def test_update_writes_the_three_files(
    client: httpx.Client, tmp_path: Path, reference: Path
) -> None:
    respx.get(URL).mock(side_effect=fake_entsoe)
    out = tmp_path / "data"
    api = EntsoeClient(client, "t", URL, 1e6)
    failures = update.update(api, reference, out, workers=8, lookback_days=5)
    assert failures == ["A75 PL"]

    zones = {z["code"]: z for z in read(out / "zones.json")}
    assert zones["FR"]["mix"] == [{"fuel": "Nuclear", "mw": 900.0}]
    assert zones["DE_LU"]["generation_mw"] is None

    flows = read(out / "flows.json")
    assert {f["from"] for f in flows} == {"FR"}
    assert len(flows) == sum("FR" in b for b in BORDERS)

    plants = {p["eic"]: p for p in read(out / "plants.json")}
    assert plants["P1"]["name"] == "PLANT ONE"
    assert plants["P1"]["mw"] == 1000.0
    late = plants["P2"]  # found by walking back days
    assert late["name"] == "BROKDORF"
    assert isinstance(late["lag_hours"], float)
    assert late["lag_hours"] > 24


@respx.mock
def test_rejected_token_stops_the_run(
    client: httpx.Client, tmp_path: Path, reference: Path
) -> None:
    respx.get(URL).respond(401)
    with pytest.raises(EntsoeAuthError):
        update.update(EntsoeClient(client, "t", URL, 1e6), reference, tmp_path, 4, 2)
