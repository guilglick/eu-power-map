import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import httpx
import pytest
import respx

from eu_power_map.entsoe import (
    EntsoeAuthError,
    EntsoeClient,
    EntsoeError,
    day_bounds_utc,
    parse_flows,
    parse_generation_by_type,
    parse_generation_per_unit,
    parse_unit_capacity,
    unit_windows,
)
from tests.factories import (
    acknowledgement,
    capacity_series,
    flow_series,
    gl_document,
    period,
    publication_document,
    type_series,
    unit_series,
)

URL = "https://entsoe.test/api"
WINDOW = ("202312312300", "202401012300")


@pytest.fixture
def entsoe(client: httpx.Client) -> EntsoeClient:
    return EntsoeClient(client, "secret", URL, max_requests_per_second=1000)


# --- Time windows --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2024, 1, 15), ("202401142300", "202401152300")),
        (date(2024, 7, 15), ("202407142200", "202407152200")),
        (date(2024, 3, 31), ("202403302300", "202403312200")),  # DST: 23-hour day
    ],
)
def test_day_bounds_are_brussels_days_in_utc(day: date, expected: tuple[str, str]) -> None:
    assert day_bounds_utc(day, day) == expected


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2024, 1, 15), [("202401142300", "202401152300")]),
        (date(2024, 3, 31), [("202403302300", "202403312200")]),  # 23-hour day: one window
        # 25-hour day: A73 refuses windows over 24 h, so 1 h + 24 h.
        (date(2026, 10, 25), [("202610242200", "202610242300"), ("202610242300", "202610252300")]),
    ],
)
def test_unit_windows_never_exceed_24_hours(day: date, expected: list[tuple[str, str]]) -> None:
    assert unit_windows(day) == expected


# --- Client --------------------------------------------------------------------------------------


@respx.mock
def test_generation_per_unit_query(entsoe: EntsoeClient) -> None:
    route = respx.get(URL).respond(200, content=gl_document())
    window = ("202401142300", "202401152300")
    assert entsoe.generation_per_unit("10YFR-RTE------C", window) == gl_document()
    assert dict(route.calls.last.request.url.params) == {
        "securityToken": "secret",
        "documentType": "A73",
        "processType": "A16",
        "in_Domain": "10YFR-RTE------C",
        "periodStart": "202401142300",
        "periodEnd": "202401152300",
    }


@respx.mock
def test_physical_flows_direction(entsoe: EntsoeClient) -> None:
    route = respx.get(URL).respond(200, content=b"<x/>")
    entsoe.physical_flows("FROM", "TO", date(2024, 1, 1), date(2024, 1, 31))
    params = route.calls.last.request.url.params
    assert (params["out_Domain"], params["in_Domain"], params["documentType"]) == (
        "FROM",
        "TO",
        "A11",
    )


@respx.mock
def test_no_data_400_is_returned_for_the_parser(entsoe: EntsoeClient) -> None:
    respx.get(URL).respond(400, content=acknowledgement())
    assert entsoe.generation_by_type("Z", date(2024, 1, 1), date(2024, 1, 2)) == acknowledgement()


@respx.mock
def test_bad_token_raises(entsoe: EntsoeClient) -> None:
    respx.get(URL).respond(401)
    with pytest.raises(EntsoeAuthError):
        entsoe.generation_per_unit("Z", WINDOW)


@pytest.mark.parametrize("status", [503, 599])
@respx.mock
def test_transient_errors_are_retried(entsoe: EntsoeClient, status: int) -> None:
    responses = [httpx.Response(status), httpx.Response(200, content=b"ok")]
    route = respx.get(URL).mock(side_effect=responses)
    assert entsoe.generation_per_unit("Z", WINDOW) == b"ok"
    assert route.call_count == 2


@pytest.mark.parametrize("status", [403, 599])
@respx.mock
def test_errors_raise_without_leaking_the_token(entsoe: EntsoeClient, status: int) -> None:
    respx.get(URL).respond(status)
    with pytest.raises(httpx.HTTPStatusError) as info:
        entsoe.generation_per_unit("Z", WINDOW)
    assert "secret" not in str(info.value)
    assert str(status) in str(info.value)


@respx.mock
def test_throttle_holds_across_threads(client: httpx.Client) -> None:
    respx.get(URL).respond(400, content=acknowledgement())
    api = EntsoeClient(client, "secret", URL, max_requests_per_second=50)
    began = time.monotonic()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: api.generation_per_unit("Z", WINDOW), range(12)))
    # 12 request starts spaced >= 1/50 s apart, whatever the number of threads.
    assert time.monotonic() - began >= 11 / 50


# --- Parsers -------------------------------------------------------------------------------------


def test_per_unit_rows_carry_unit_identity() -> None:
    xml = gl_document(
        unit_series("17W-A", "BELLEVILLE 1", "B14", period("2024-01-14T23:00", [1300, 1310])),
        unit_series("17W-B", "CORDEMAIS 4", "B05", period("2024-01-14T23:00", [500])),
    )
    df = parse_generation_per_unit(xml)
    assert df.height == 3
    assert df.filter(unit_eic="17W-A").get_column("mw").to_list() == [1300, 1310]
    assert df.filter(unit_eic="17W-B").row(0, named=True)["unit_name"] == "CORDEMAIS 4"
    assert set(df.get_column("production_eic")) == {"P1"}  # registeredResource: the plant


def test_omitted_points_repeat_previous_value() -> None:
    xml = gl_document(type_series("B04", period("2024-01-14T23:00", [10, None, 30, None])))
    assert parse_generation_by_type(xml).get_column("mw").to_list() == [10, 10, 30, 30]


@pytest.mark.parametrize("minutes", [15, 30, 60])
def test_resolution_sets_step_length(minutes: int) -> None:
    xml = gl_document(type_series("B16", period("2024-01-14T23:00", [1, 2], minutes)))
    df = parse_generation_by_type(xml)
    assert df.get_column("minutes").to_list() == [minutes, minutes]
    assert (df["ts_utc"][1] - df["ts_utc"][0]).total_seconds() == minutes * 60


def test_by_type_drops_consumption_series() -> None:
    xml = gl_document(
        type_series("B10", period("2024-01-14T23:00", [200])),
        type_series("B10", period("2024-01-14T23:00", [150]), consumption=True),
    )
    assert parse_generation_by_type(xml).get_column("mw").to_list() == [200]


def test_flows() -> None:
    xml = publication_document(flow_series(period("2024-01-14T23:00", [1000, 900])))
    assert parse_flows(xml).get_column("mw").to_list() == [1000, 900]


def test_no_data_acknowledgement_gives_empty_frame() -> None:
    df = parse_generation_per_unit(acknowledgement())
    assert df.is_empty()
    assert "unit_eic" in df.columns


def test_error_acknowledgement_raises() -> None:
    with pytest.raises(EntsoeError, match="exceeds the allowed maximum"):
        parse_flows(acknowledgement("999", "Request exceeds the allowed maximum"))


def test_unsupported_resolution_raises() -> None:
    xml = gl_document(type_series("B04", period("2024-01-14T23:00", [1])).replace("PT60M", "P1D"))
    with pytest.raises(EntsoeError, match="resolution"):
        parse_generation_by_type(xml)


def test_unit_capacity_takes_the_latest_year() -> None:
    xml = gl_document(capacity_series("P1", "DOEL 4", "B14", 1000.0, 1026.0))
    assert parse_unit_capacity(xml).rows() == [("P1", "DOEL 4", 1026.0)]
