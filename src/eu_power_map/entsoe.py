"""ENTSO-E Transparency Platform: throttled HTTP client, pure XML parsers and fuel mapping.

The only module that talks to ENTSO-E. Client methods return raw XML bytes. Parsers turn them
into long polars frames with one row per time step: ``ts_utc`` (step start), ``minutes`` (step
length) and ``mw`` (average power over the step, null when missing), plus the series' keys.

XML tags are matched with ElementTree's ``{*}`` wildcard, so the parsers work whatever namespace
a document type uses.
"""

import re
import threading
import time as clock
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

import httpx
import polars as pl
import stamina

from eu_power_map.zones import MARKET_TZ


class EntsoeError(RuntimeError):
    """The API answered with an error, or the document is malformed."""


class EntsoeAuthError(RuntimeError):
    """The security token is missing or rejected: no point in continuing the run."""


# --- Fuels ---------------------------------------------------------------------------------------


class Fuel(StrEnum):
    """Display fuel groups. Declaration order is the legend order."""

    NUCLEAR = "Nuclear"
    HYDRO = "Hydro"
    WIND = "Wind"
    SOLAR = "Solar"
    GAS = "Gas"
    COAL = "Coal"
    BIOENERGY = "Bioenergy"
    OTHER = "Other"


PSR_TO_FUEL: dict[str, Fuel] = {
    "B01": Fuel.BIOENERGY,  # Biomass
    "B02": Fuel.COAL,  # Lignite
    "B03": Fuel.COAL,  # Coal-derived gas
    "B04": Fuel.GAS,
    "B05": Fuel.COAL,  # Hard coal
    "B06": Fuel.OTHER,  # Oil
    "B07": Fuel.COAL,  # Oil shale
    "B08": Fuel.COAL,  # Peat
    "B09": Fuel.OTHER,  # Geothermal
    "B10": Fuel.HYDRO,  # Pumped storage
    "B11": Fuel.HYDRO,  # Run-of-river
    "B12": Fuel.HYDRO,  # Reservoir
    "B13": Fuel.HYDRO,  # Marine
    "B14": Fuel.NUCLEAR,
    "B15": Fuel.OTHER,  # Other renewable
    "B16": Fuel.SOLAR,
    "B17": Fuel.OTHER,  # Waste
    "B18": Fuel.WIND,  # Offshore
    "B19": Fuel.WIND,  # Onshore
    "B20": Fuel.OTHER,
    "B25": Fuel.OTHER,  # Energy storage
}


# --- HTTP ----------------------------------------------------------------------------------------

USER_AGENT = "eu-power-map/0.1 (+open-data research)"
# 599: non-standard gateway timeout, returned by ENTSO-E when a backend query is overloaded.
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504, 599})
FORMAT = "%Y%m%d%H%M"
MAX_UNIT_WINDOW = timedelta(hours=24)  # A73: "must not span more than 1 day"


def make_http(timeout: float) -> httpx.Client:
    """An ``httpx.Client`` with a descriptive User-Agent."""
    return httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT}, follow_redirects=True)


def _is_transient(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in RETRYABLE_STATUS
    return isinstance(exc, httpx.TransportError)


@stamina.retry(on=_is_transient, attempts=4, wait_initial=1.0, wait_max=30.0)
def get(http: httpx.Client, url: str, params: dict[str, str] | None = None) -> httpx.Response:
    """GET ``url``, retrying transient errors with exponential backoff.

    Other HTTP errors are returned, not raised: ENTSO-E reports "no data" with a 400 status.
    """
    response = http.get(url, params=params)
    if response.status_code in RETRYABLE_STATUS:
        response.raise_for_status()
    return response


def _midnight_utc(day: date) -> datetime:
    return datetime.combine(day, time.min, ZoneInfo(MARKET_TZ)).astimezone(UTC)


def day_bounds_utc(start: date, end: date) -> tuple[str, str]:
    """Format market days ``[start, end]`` (Brussels time) as ENTSO-E UTC period bounds."""
    after = end + timedelta(days=1)
    return _midnight_utc(start).strftime(FORMAT), _midnight_utc(after).strftime(FORMAT)


def unit_windows(day: date) -> list[tuple[str, str]]:
    """UTC windows covering one market day, none longer than A73's 24-hour limit.

    One window, except on the 25-hour clock-change day: a first hour, then 24 hours.
    """
    start, end = _midnight_utc(day), _midnight_utc(day + timedelta(days=1))
    cut = max(start, end - MAX_UNIT_WINDOW)
    return [
        (a.strftime(FORMAT), b.strftime(FORMAT)) for a, b in ((start, cut), (cut, end)) if a < b
    ]


@dataclass(slots=True)
class EntsoeClient:
    """Throttled ENTSO-E client, safe to share between threads.

    Attributes:
        http: Underlying HTTP client.
        token: Security token.
        base_url: API endpoint.
        max_requests_per_second: Client-side throttle, below the API's 400 requests/minute.
    """

    http: httpx.Client
    token: str
    base_url: str
    max_requests_per_second: float = 5.0
    _last_request: float = field(default=0.0, init=False)
    _throttle: threading.Lock = field(default_factory=threading.Lock, init=False)

    def _query(self, params: dict[str, str]) -> bytes:
        # Threads queue here so request *starts* stay spaced out; waiting for the (slow) answer
        # happens outside the lock, in parallel.
        with self._throttle:
            wait = 1 / self.max_requests_per_second - (clock.monotonic() - self._last_request)
            if wait > 0:
                clock.sleep(wait)
            self._last_request = clock.monotonic()
        try:
            response = get(self.http, self.base_url, {"securityToken": self.token, **params})
            if response.status_code == httpx.codes.UNAUTHORIZED:
                raise EntsoeAuthError("ENTSO-E rejected the security token (EPM_ENTSOE_API_KEY)")
            if response.status_code != httpx.codes.BAD_REQUEST:  # 400 = "no data": parser decides
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            # httpx puts the full URL, token included, in the message: rebuild it without.
            raise httpx.HTTPStatusError(
                f"ENTSO-E returned HTTP {exc.response.status_code} for {params}",
                request=exc.request,
                response=exc.response,
            ) from None
        return response.content

    def generation_per_unit(self, area_eic: str, window: tuple[str, str]) -> bytes:
        """A73: actual generation per unit (≥100 MW) over one window from :func:`unit_windows`."""
        return self._query(
            {
                "documentType": "A73",
                "processType": "A16",
                "in_Domain": area_eic,
                "periodStart": window[0],
                "periodEnd": window[1],
            }
        )

    def generation_by_type(self, zone_eic: str, start: date, end: date) -> bytes:
        """A75: generation per production type over market days ``[start, end]``."""
        p_start, p_end = day_bounds_utc(start, end)
        return self._query(
            {
                "documentType": "A75",
                "processType": "A16",
                "in_Domain": zone_eic,
                "periodStart": p_start,
                "periodEnd": p_end,
            }
        )

    def physical_flows(self, from_eic: str, to_eic: str, start: date, end: date) -> bytes:
        """A11: physical flows ``from_eic`` → ``to_eic`` over market days ``[start, end]``."""
        p_start, p_end = day_bounds_utc(start, end)
        return self._query(
            {
                "documentType": "A11",
                "out_Domain": from_eic,
                "in_Domain": to_eic,
                "periodStart": p_start,
                "periodEnd": p_end,
            }
        )

    def installed_capacity_per_unit(self, area_eic: str, year: int) -> bytes:
        """A71: installed capacity and official name per production unit, for one year."""
        p_start, p_end = day_bounds_utc(date(year, 1, 1), date(year, 12, 31))
        return self._query(
            {
                "documentType": "A71",
                "processType": "A33",
                "in_Domain": area_eic,
                "periodStart": p_start,
                "periodEnd": p_end,
            }
        )


# --- Parsers (pure) ------------------------------------------------------------------------------

NO_DATA_TEXT = "No matching data found"  # ENTSO-E answers code 999 for every failure
_RESOLUTION = re.compile(r"PT(\d+)M")

STEP_SCHEMA = {"ts_utc": pl.Datetime("us", "UTC"), "minutes": pl.Int16(), "mw": pl.Float64()}
UNIT_SCHEMA = pl.Schema(
    {
        "unit_eic": pl.String(),
        "unit_name": pl.String(),
        "production_eic": pl.String(),
        "psr_type": pl.String(),
        **STEP_SCHEMA,
    }
)
TYPE_SCHEMA = pl.Schema({"psr_type": pl.String(), **STEP_SCHEMA})
FLOW_SCHEMA = pl.Schema(STEP_SCHEMA)
CAPACITY_SCHEMA = pl.Schema(
    {
        "production_eic": pl.String(),
        "production_name": pl.String(),
        "capacity_mw": pl.Float64(),
    }
)

type Keys = tuple[str | None, ...]


def _optional(el: ET.Element, path: str) -> str | None:
    """Text at ``path``; ``None`` when the tag is missing or empty."""
    return el.findtext(path) or None


def _required(el: ET.Element, path: str) -> str:
    """Text at ``path``; raise when the tag is missing or empty."""
    if not (text := el.findtext(path)):
        raise EntsoeError(f"Missing <{path.replace('{*}', '')}> in <{el.tag.rsplit('}', 1)[-1]}>")
    return text


def _steps(period: ET.Element) -> Iterator[tuple[datetime, int, float | None]]:
    """Every step of one ``<Period>``.

    Curve type A03 omits points that repeat the previous value, so missing positions are
    forward-filled. With curve type A01 every position is present and nothing changes.
    """
    resolution = _required(period, "{*}resolution")
    if (match := _RESOLUTION.fullmatch(resolution)) is None:
        raise EntsoeError(f"Unsupported resolution {resolution!r}")
    minutes = int(match.group(1))
    start = datetime.fromisoformat(_required(period, "{*}timeInterval/{*}start"))
    end = datetime.fromisoformat(_required(period, "{*}timeInterval/{*}end"))
    points: dict[int, float | None] = {}
    for p in period.iterfind("{*}Point"):
        quantity = _optional(p, "{*}quantity")
        points[int(_required(p, "{*}position"))] = None if quantity is None else float(quantity)
    step, value = timedelta(minutes=minutes), None
    for i in range((end - start) // step):
        value = points.get(i + 1, value)
        yield start + i * step, minutes, value


def _root(xml: bytes) -> ET.Element | None:
    """Parse the document; ``None`` for a "no matching data" acknowledgement."""
    root = ET.fromstring(xml)
    if not root.tag.endswith("Acknowledgement_MarketDocument"):
        return root
    text = root.findtext("{*}Reason/{*}text") or ""
    if NO_DATA_TEXT in text:
        return None
    raise EntsoeError(f"ENTSO-E error {root.findtext('{*}Reason/{*}code')}: {text}")


def _parse(
    xml: bytes, schema: pl.Schema, keys: Callable[[ET.Element], Keys | None]
) -> pl.DataFrame:
    """Expand every TimeSeries for which ``keys`` returns its identifying values (None skips)."""
    rows: list[tuple[object, ...]] = []
    if (root := _root(xml)) is not None:
        for series in root.iterfind("{*}TimeSeries"):
            if (values := keys(series)) is not None:
                for period in series.iterfind("{*}Period"):
                    rows.extend((*values, *step) for step in _steps(period))
    return pl.DataFrame(rows, schema=schema, orient="row")


def _unit_keys(series: ET.Element) -> Keys:
    return (
        _optional(series, "{*}MktPSRType/{*}PowerSystemResources/{*}mRID"),
        _optional(series, "{*}MktPSRType/{*}PowerSystemResources/{*}name"),
        _optional(series, "{*}registeredResource.mRID"),  # the unit's production unit (plant)
        _optional(series, "{*}MktPSRType/{*}psrType"),
    )


def _type_keys(series: ET.Element) -> Keys | None:
    # Series with an out-domain are consumption (e.g. pumped storage pumping): skip them.
    if series.find("{*}outBiddingZone_Domain.mRID") is not None:
        return None
    return (_optional(series, "{*}MktPSRType/{*}psrType"),)


def _no_keys(_series: ET.Element) -> Keys:
    return ()


def parse_generation_per_unit(xml: bytes) -> pl.DataFrame:
    """Parse an A73 document (actual generation per generation unit)."""
    return _parse(xml, UNIT_SCHEMA, _unit_keys)


def parse_generation_by_type(xml: bytes) -> pl.DataFrame:
    """Parse an A75 document (generation per production type; consumption series dropped)."""
    return _parse(xml, TYPE_SCHEMA, _type_keys)


def parse_flows(xml: bytes) -> pl.DataFrame:
    """Parse an A11 document. It does not name the border: add it at the call site."""
    return _parse(xml, FLOW_SCHEMA, _no_keys)


def parse_unit_capacity(xml: bytes) -> pl.DataFrame:
    """Parse an A71 document: official name and capacity (latest year given) per plant."""
    rows: list[tuple[object, ...]] = []
    if (root := _root(xml)) is not None:
        for series in root.iterfind("{*}TimeSeries"):
            quantities = series.findall("{*}Period/{*}Point/{*}quantity")
            rows.append(
                (
                    _optional(series, "{*}registeredResource.mRID"),
                    _optional(series, "{*}registeredResource.name"),
                    float(quantities[-1].text) if quantities and quantities[-1].text else None,
                )
            )
    return pl.DataFrame(rows, schema=CAPACITY_SCHEMA, orient="row")
