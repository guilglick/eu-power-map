"""Pure polars: parsed ENTSO-E rows → the three tables written as JSON. No I/O here.

Output tables, one row each:
- ``zones``: a bidding zone at its latest complete step: ``code, name, lat, lon, at_utc,
  lag_hours, generation_mw, net_import_mw, mix`` (list of ``{fuel, mw}``, biggest first).
  Zones without data keep their row with nulls.
- ``flows``: a border at its latest complete step, oriented exporter → importer:
  ``from, to, mw, at_utc``.
- ``plants``: a production unit (plant): ``eic, name, fuel, area, lat, lon, capacity_mw, mw,
  at_utc, lag_hours``. ``lat``/``lon`` are null when no location is known.

MW are averages over the step, rounded to 0.1. ``at_utc`` is the step start as an ISO 8601 UTC
string. ``lag_hours`` is the time from the end of that step to ``now``.
"""

from datetime import datetime

import polars as pl

from eu_power_map.entsoe import PSR_TO_FUEL, Fuel
from eu_power_map.zones import ZONES

ISO = "%Y-%m-%dT%H:%M:%SZ"
FUEL = pl.col("psr_type").replace_strict(
    {k: str(v) for k, v in PSR_TO_FUEL.items()}, default=str(Fuel.OTHER), return_dtype=pl.String
)
ZONE_FRAME = pl.DataFrame(
    [(z.code, z.name, z.lat, z.lon) for z in ZONES.values()],
    schema={"code": pl.String, "name": pl.String, "lat": pl.Float64, "lon": pl.Float64},
    orient="row",
)


def latest_complete(steps: pl.LazyFrame, by: list[str], part: str) -> pl.LazyFrame:
    """Keep each group's rows at its latest complete step.

    A zone's newest step often holds only some fuels while the rest is still being published.
    Summing it would understate generation, so a step counts only when it has at least as many
    parts (fuels, units, directions) as the group's usual step: the most common count, the
    smaller one on a tie. "Usual" rather than "most ever" matters because some parts report
    only sometimes: pumped storage appears only in the hours it generates.
    """
    steps = steps.filter(pl.col("mw").is_not_null()).unique(
        subset=[*by, part, "ts_utc"], keep="any"
    )
    latest = (
        steps.group_by([*by, "ts_utc"])
        .agg(parts=pl.col(part).n_unique())
        .filter(pl.col("parts") >= pl.col("parts").mode().min().over(by))
        .group_by(by)
        .agg(pl.col("ts_utc").max())
    )
    return steps.join(latest, on=[*by, "ts_utc"], how="semi")


def _stamp(now: datetime) -> list[pl.Expr]:
    """``at_utc`` as text and ``lag_hours`` from the step end, given ``ts_utc`` and ``minutes``."""
    end = pl.col("ts_utc") + pl.duration(minutes=pl.col("minutes"))
    return [
        pl.col("ts_utc").dt.strftime(ISO).alias("at_utc"),
        ((pl.lit(now) - end).dt.total_minutes() / 60).round(1).alias("lag_hours"),
    ]


def flows(steps: pl.LazyFrame) -> pl.DataFrame:
    """Net flow per border from parsed A11 rows with ``from_zone`` and ``to_zone`` columns."""
    a = pl.min_horizontal("from_zone", "to_zone")
    b = pl.max_horizontal("from_zone", "to_zone")
    signed = pl.when(pl.col("from_zone") == pl.col("a")).then("mw").otherwise(-pl.col("mw"))
    net = (
        latest_complete(steps.with_columns(a=a, b=b), ["a", "b"], "from_zone")
        .group_by("a", "b")
        .agg(net=signed.sum(), ts_utc=pl.col("ts_utc").first())
    )
    exports = pl.col("net") >= 0
    return (
        net.select(
            pl.when(exports).then("a").otherwise("b").alias("from"),
            pl.when(exports).then("b").otherwise("a").alias("to"),
            pl.col("net").abs().round(1).alias("mw"),
            pl.col("ts_utc").dt.strftime(ISO).alias("at_utc"),
        )
        .sort("from", "to")
        .collect()
    )


def zones(steps: pl.LazyFrame, flow_table: pl.DataFrame, now: datetime) -> pl.DataFrame:
    """Latest mix per zone from parsed A75 rows with a ``zone`` column, plus net imports.

    Args:
        steps: Parsed A75 rows with an added ``zone`` column.
        flow_table: Output of :func:`flows`; net import counts only the borders it holds.
        now: Generation time, for ``lag_hours``.
    """
    # Some zones (NL) publish 0.0 for every fuel ahead of the real values: no zone really
    # generates nothing, so such steps are not published yet.
    published = steps.filter(pl.col("mw").sum().over("zone", "ts_utc") > 0)
    mix = (
        latest_complete(published, ["zone"], "psr_type")
        .with_columns(fuel=FUEL)
        .group_by("zone", "fuel")
        .agg(
            pl.col("mw").clip(lower_bound=0).sum(),
            pl.col("ts_utc").first(),
            pl.col("minutes").max(),
        )
        .group_by("zone")
        .agg(
            pl.col("ts_utc").first(),
            pl.col("minutes").max(),
            generation_mw=pl.col("mw").sum().round(1),
            mix=pl.struct("fuel", pl.col("mw").round(1)).sort_by("mw", descending=True),
        )
        .with_columns(_stamp(now))
    )
    net_import = (
        pl.concat(
            [
                flow_table.select(zone="to", mw="mw"),
                flow_table.select(zone="from", mw=-pl.col("mw")),
            ]
        )
        .group_by("zone")
        .agg(net_import_mw=pl.col("mw").sum().round(1))
    )
    return (
        ZONE_FRAME.lazy()
        .join(mix, left_on="code", right_on="zone", how="left")
        .join(net_import.lazy(), left_on="code", right_on="zone", how="left")
        .select(
            "code",
            "name",
            "lat",
            "lon",
            "at_utc",
            "lag_hours",
            "generation_mw",
            "net_import_mw",
            "mix",
        )
        .sort("code")
        .collect()
    )


def plants(
    steps: pl.LazyFrame, locations: pl.LazyFrame, production: pl.LazyFrame, now: datetime
) -> pl.DataFrame:
    """Latest output per plant, summed over its units.

    Args:
        steps: Parsed A73 rows with an added ``area`` column.
        locations: Unit reference from :mod:`plants` (``eic, plant_name, capacity_mw, lat, lon``).
        production: A71 plant reference (``production_eic, production_name, capacity_mw``).
        now: Generation time, for ``lag_hours``.
    """
    units = steps.with_columns(production_eic=pl.coalesce("production_eic", "unit_eic"))
    by_plant = (
        latest_complete(units, ["production_eic"], "unit_eic")
        .join(locations, left_on="unit_eic", right_on="eic", how="left")
        .with_columns(fuel=FUEL, mw=pl.col("mw").clip(lower_bound=0))  # negative = own use
        .group_by("production_eic")
        .agg(
            pl.col("area").first(),
            pl.col("unit_name").first(),
            pl.col("plant_name").drop_nulls().first(),
            pl.col("lat").drop_nulls().first(),
            pl.col("lon").drop_nulls().first(),
            pl.col("fuel").sort_by("mw", descending=True).first(),  # the biggest unit's fuel
            pl.col("mw").sum(),
            pl.col("ts_utc").first(),
            pl.col("minutes").max(),
            # sum() of only nulls is 0: keep null when no unit capacity is known.
            units_mw=pl.when(pl.col("capacity_mw").count() > 0).then(pl.col("capacity_mw").sum()),
        )
    )
    official = production.select("production_eic", "production_name", plant_mw="capacity_mw")
    return (
        by_plant.join(official, on="production_eic", how="left")
        .with_columns(_stamp(now))
        .select(
            pl.col("production_eic").alias("eic"),
            pl.coalesce("production_name", "plant_name", "unit_name").alias("name"),
            "fuel",
            "area",
            "lat",
            "lon",
            pl.coalesce("plant_mw", "units_mw").alias("capacity_mw"),
            pl.col("mw").round(1),
            "at_utc",
            "lag_hours",
        )
        .sort("mw", "eic", descending=[True, False])
        .collect()
    )
