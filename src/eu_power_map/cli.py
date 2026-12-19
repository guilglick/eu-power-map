"""Command line: ``epm update`` (hourly) and ``epm plants refresh`` (yearly)."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

import typer

from eu_power_map import update as update_mod
from eu_power_map.entsoe import EntsoeClient, make_http
from eu_power_map.settings import Settings, get_settings

app = typer.Typer(no_args_is_help=True, help="European electricity map: ENTSO-E → JSON.")
plants_app = typer.Typer(no_args_is_help=True, help="Plant reference tables.")
app.add_typer(plants_app, name="plants")
log = logging.getLogger("eu_power_map")


@app.callback()
def _setup(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


@contextmanager
def _api(settings: Settings) -> Iterator[EntsoeClient]:
    if settings.entsoe_api_key is None:
        raise typer.BadParameter("Set EPM_ENTSOE_API_KEY (in .env) to your ENTSO-E token")
    with make_http(settings.http_timeout) as http:
        yield EntsoeClient(
            http,
            settings.entsoe_api_key.get_secret_value(),
            settings.entsoe_url,
            settings.max_requests_per_second,
        )


def _refresh(settings: Settings, api: EntsoeClient) -> None:
    update_mod.refresh_reference(
        api,
        settings.jrc_url,
        settings.overrides_path,
        settings.reference_dir,
        settings.max_concurrent_requests,
    )


@plants_app.command("refresh")
def plants_refresh() -> None:
    """Rebuild the reference tables: JRC unit locations and ENTSO-E plant names/capacities."""
    settings = get_settings()
    with _api(settings) as api:
        _refresh(settings, api)


@app.command()
def update() -> None:
    """Fetch the latest data and write zones.json, flows.json and plants.json."""
    settings = get_settings()
    with _api(settings) as api:
        if not (settings.reference_dir / "production_units.parquet").exists():
            _refresh(settings, api)
        failures = update_mod.update(
            api,
            settings.reference_dir,
            settings.out_dir,
            settings.max_concurrent_requests,
            settings.unit_lookback_days,
        )
    if failures:  # the JSON is still written: a few failed requests only leave gaps
        log.warning("%d requests failed: %s", len(failures), ", ".join(failures[:10]))
