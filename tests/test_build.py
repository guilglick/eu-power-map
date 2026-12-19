from datetime import UTC, datetime, timedelta

import polars as pl

from eu_power_map import build
from eu_power_map.entsoe import FLOW_SCHEMA, TYPE_SCHEMA, UNIT_SCHEMA
from eu_power_map.zones import ZONES

T0 = datetime(2024, 1, 15, 10, tzinfo=UTC)
NOW = T0 + timedelta(hours=2)
MIX = pl.Schema({**TYPE_SCHEMA, "zone": pl.String()})
FLOWS = pl.Schema({**FLOW_SCHEMA, "from_zone": pl.String(), "to_zone": pl.String()})
UNITS = pl.Schema({**UNIT_SCHEMA, "area": pl.String()})
LOCATIONS = pl.Schema(
    {
        "eic": pl.String(),
        "plant_name": pl.String(),
        "capacity_mw": pl.Float64(),
        "lat": pl.Float64(),
        "lon": pl.Float64(),
    }
)
PRODUCTION = pl.Schema(
    {"production_eic": pl.String(), "production_name": pl.String(), "capacity_mw": pl.Float64()}
)


def at(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


def mix(*rows: tuple[str, str, int, float | None]) -> pl.LazyFrame:
    """Rows of (zone, psr_type, minutes after T0, mw), 15-minute steps."""
    data = [(psr, at(m), 15, mw, zone) for zone, psr, m, mw in rows]
    return pl.DataFrame(data, schema=MIX, orient="row").lazy()


def flow_steps(*rows: tuple[str, str, float]) -> pl.LazyFrame:
    """Rows of (from, to, mw) at T0, 60-minute steps."""
    data = [(T0, 60, mw, src, dst) for src, dst, mw in rows]
    return pl.DataFrame(data, schema=FLOWS, orient="row").lazy()


def unit_steps(*rows: tuple[str, str | None, str, float]) -> pl.LazyFrame:
    """Rows of (unit_eic, production_eic, psr_type, mw) at T0, area FR, 60-minute steps."""
    data = [(u, f"NAME {u}", p, psr, T0, 60, mw, "FR") for u, p, psr, mw in rows]
    return pl.DataFrame(data, schema=UNITS, orient="row").lazy()


def test_latest_complete_skips_a_partly_published_step() -> None:
    steps = mix(
        *(("FR", psr, m, 100) for psr in ("B04", "B14") for m in (0, 15, 30)),
        ("FR", "B04", 45, 110),  # B14 not published yet for 10:45
    )
    out = build.latest_complete(steps, ["zone"], "psr_type").collect()
    assert out.get_column("ts_utc").unique().to_list() == [at(30)]
    assert out.height == 2


def test_latest_complete_ignores_null_values() -> None:
    steps = mix(("FR", "B04", 0, 100), ("FR", "B04", 15, None))
    out = build.latest_complete(steps, ["zone"], "psr_type").collect()
    assert out.get_column("ts_utc").to_list() == [T0]


def test_latest_complete_ignores_a_part_that_reports_only_sometimes() -> None:
    # Pumped storage (B10) generates only some hours: its absence must not freeze the zone.
    steps = mix(
        ("BE", "B10", 0, 40),
        *(("BE", psr, m, 100) for psr in ("B04", "B14") for m in (0, 15, 30)),
    )
    out = build.latest_complete(steps, ["zone"], "psr_type").collect()
    assert out.get_column("ts_utc").unique().to_list() == [at(30)]


def test_latest_complete_breaks_ties_towards_the_smaller_count() -> None:
    # Slovakia: B10 reported in exactly half the steps, then stopped.
    steps = mix(
        *(("SK", "B10", m, 5) for m in (0, 15)),
        *(("SK", psr, m, 100) for psr in ("B04", "B14") for m in (0, 15, 30, 45)),
    )
    out = build.latest_complete(steps, ["zone"], "psr_type").collect()
    assert out.get_column("ts_utc").unique().to_list() == [at(45)]


def test_zones_skip_all_zero_placeholder_steps() -> None:
    # The Netherlands publishes 0.0 for every fuel ahead of the real values.
    steps = mix(
        ("NL", "B04", 0, 5000), ("NL", "B19", 0, 2000), ("NL", "B04", 15, 0), ("NL", "B19", 15, 0)
    )
    out = build.zones(steps, build.flows(FLOWS.to_frame().lazy()), NOW)
    nl = out.filter(code="NL").row(0, named=True)
    assert (nl["at_utc"], nl["generation_mw"]) == ("2024-01-15T10:00:00Z", 7000.0)


def test_flows_net_both_directions_from_exporter_to_importer() -> None:
    out = build.flows(flow_steps(("FR", "ES", 1000), ("ES", "FR", 300), ("BE", "FR", 500)))
    assert out.select("from", "to", "mw").rows() == [("BE", "FR", 500.0), ("FR", "ES", 700.0)]
    assert out.get_column("at_utc").to_list() == ["2024-01-15T10:00:00Z"] * 2


def test_zones_mix_generation_and_lag() -> None:
    steps = mix(("FR", "B14", 0, 900), ("FR", "B11", 0, 50), ("FR", "B12", 0, 30))
    flow_table = build.flows(flow_steps(("FR", "ES", 700), ("BE", "FR", 500)))
    out = build.zones(steps, flow_table, NOW)
    fr = out.filter(code="FR").row(0, named=True)
    assert fr["generation_mw"] == 980.0
    assert fr["mix"] == [{"fuel": "Nuclear", "mw": 900.0}, {"fuel": "Hydro", "mw": 80.0}]
    assert (fr["at_utc"], fr["lag_hours"]) == ("2024-01-15T10:00:00Z", 1.8)  # step ends 10:15
    assert fr["net_import_mw"] == -200.0  # 500 in from BE, 700 out to ES
    assert out.height == len(ZONES)


def test_zone_without_data_keeps_a_null_row() -> None:
    out = build.zones(MIX.to_frame().lazy(), build.flows(FLOWS.to_frame().lazy()), NOW)
    de = out.filter(code="DE_LU").row(0, named=True)
    assert (de["generation_mw"], de["mix"], de["net_import_mw"]) == (None, None, None)


def test_plants_sum_units_and_prefer_official_names() -> None:
    steps = unit_steps(("U1", "P1", "B14", 900), ("U2", "P1", "B14", 800), ("U3", None, "B04", -5))
    locations = pl.DataFrame(
        [("U1", "JRC P1", 900.0, 47.5, 2.9), ("U2", None, 900.0, None, None)],
        schema=LOCATIONS,
        orient="row",
    ).lazy()
    production = pl.DataFrame([("P1", "OFFICIAL P1", 2000.0)], schema=PRODUCTION, orient="row")
    out = build.plants(steps, locations, production.lazy(), NOW)
    p1, u3 = out.rows(named=True)
    assert (p1["eic"], p1["name"], p1["fuel"], p1["area"]) == ("P1", "OFFICIAL P1", "Nuclear", "FR")
    assert (p1["mw"], p1["capacity_mw"], p1["lat"], p1["lon"]) == (1700.0, 2000.0, 47.5, 2.9)
    assert p1["lag_hours"] == 1.0
    # No plant EIC, no reference: the unit stands alone, without location or capacity.
    assert (u3["eic"], u3["name"], u3["mw"], u3["capacity_mw"], u3["lat"]) == (
        "U3",
        "NAME U3",
        0.0,  # negative output (own consumption) is clipped
        None,
        None,
    )


def test_plant_capacity_falls_back_to_its_units() -> None:
    steps = unit_steps(("U1", "P1", "B19", 50), ("U2", "P1", "B19", 60))
    locations = pl.DataFrame(
        [("U1", "WIND FARM", 100.0, 50.0, 3.0), ("U2", "WIND FARM", 100.0, 50.0, 3.0)],
        schema=LOCATIONS,
        orient="row",
    ).lazy()
    out = build.plants(steps, locations, PRODUCTION.to_frame().lazy(), NOW)
    assert out.select("name", "capacity_mw", "mw").rows() == [("WIND FARM", 200.0, 110.0)]
