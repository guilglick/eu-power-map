"""Plant reference table: generation-unit EIC → location and capacity.

Locations come from the JRC Open Power Plants Database, which was built from ENTSO-E unit
lists and so shares its EIC codes. A hand-kept overrides CSV fixes or adds units and wins.
"""

import io
import zipfile
from pathlib import Path

import polars as pl

JRC_UNITS_FILE = "JRC_OPEN_UNITS.csv"

PLANTS = pl.Schema(
    {
        "eic": pl.String(),
        "plant_name": pl.String(),
        "capacity_mw": pl.Float64(),
        "lat": pl.Float64(),
        "lon": pl.Float64(),
    }
)


def load_jrc(archive: bytes) -> pl.DataFrame:
    """Read the units table out of the JRC-PPDB-OPEN zip archive."""
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        raw = zf.read(JRC_UNITS_FILE)
    return (
        pl.read_csv(
            raw,
            columns=["eic_g", "name_p", "capacity_g", "lat", "lon"],
            schema_overrides={"capacity_g": pl.Float64, "lat": pl.Float64, "lon": pl.Float64},
        )
        .rename({"eic_g": "eic", "name_p": "plant_name", "capacity_g": "capacity_mw"})
        .filter(pl.col("eic").is_not_null())
        # ~300 EICs repeat; merge them so a row without coordinates cannot hide one with them.
        .group_by("eic", maintain_order=True)
        .agg(pl.all().drop_nulls().first())
        .select(PLANTS.names())
    )


def load_overrides(path: Path) -> pl.DataFrame:
    """Read the overrides CSV (same columns as :data:`PLANTS`); empty if the file is absent."""
    return pl.read_csv(path, schema=PLANTS) if path.exists() else PLANTS.to_frame()


def build_plants(jrc: pl.DataFrame, overrides: pl.DataFrame) -> pl.DataFrame:
    """One row per unit EIC; overrides replace JRC rows with the same EIC."""
    return (
        pl.concat([jrc.cast(PLANTS), overrides.cast(PLANTS)])
        .filter(pl.col("eic").is_not_null())
        .unique(subset="eic", keep="last", maintain_order=True)
        .sort("eic")
    )
