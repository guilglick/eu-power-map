"""Builders for minimal ENTSO-E XML documents."""

from collections.abc import Sequence
from datetime import datetime, timedelta

GL_NS = "urn:iec62325.351:tc57wg16:451-6:generationloaddocument:3:0"
PUB_NS = "urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:0"


def period(start: str, values: Sequence[float | None], minutes: int = 60) -> str:
    """A period starting at ``start`` (ISO, UTC); ``None`` values are omitted (curve A03)."""
    begin = datetime.fromisoformat(start)
    end = begin + timedelta(minutes=minutes * len(values))
    points = "".join(
        f"<Point><position>{i}</position><quantity>{v}</quantity></Point>"
        for i, v in enumerate(values, start=1)
        if v is not None
    )
    return (
        f"<Period><timeInterval><start>{begin:%Y-%m-%dT%H:%MZ}</start>"
        f"<end>{end:%Y-%m-%dT%H:%MZ}</end></timeInterval>"
        f"<resolution>PT{minutes}M</resolution>{points}</Period>"
    )


def unit_series(eic: str, name: str, psr: str, *periods: str, plant: str = "P1") -> str:
    return (
        "<TimeSeries><inBiddingZone_Domain.mRID>10YFR-RTE------C</inBiddingZone_Domain.mRID>"
        f"<registeredResource.mRID>{plant}</registeredResource.mRID>"
        f"<MktPSRType><psrType>{psr}</psrType><PowerSystemResources><mRID>{eic}</mRID>"
        f"<name>{name}</name></PowerSystemResources></MktPSRType>{''.join(periods)}</TimeSeries>"
    )


def type_series(psr: str, *periods: str, consumption: bool = False) -> str:
    domain = "outBiddingZone_Domain.mRID" if consumption else "inBiddingZone_Domain.mRID"
    return (
        f"<TimeSeries><{domain}>10YFR-RTE------C</{domain}>"
        f"<MktPSRType><psrType>{psr}</psrType></MktPSRType>{''.join(periods)}</TimeSeries>"
    )


def flow_series(*periods: str) -> str:
    return f"<TimeSeries>{''.join(periods)}</TimeSeries>"


def gl_document(*series: str) -> bytes:
    return f'<GL_MarketDocument xmlns="{GL_NS}">{"".join(series)}</GL_MarketDocument>'.encode()


def publication_document(*series: str) -> bytes:
    tag = "Publication_MarketDocument"
    return f'<{tag} xmlns="{PUB_NS}">{"".join(series)}</{tag}>'.encode()


def acknowledgement(code: str = "999", text: str = "No matching data found") -> bytes:
    return (
        '<Acknowledgement_MarketDocument xmlns="urn:iec62325.351:tc57wg16:451-1:'
        f'acknowledgementdocument:7:0"><Reason><code>{code}</code><text>{text}</text>'
        "</Reason></Acknowledgement_MarketDocument>"
    ).encode()


def capacity_series(plant: str, name: str, psr: str, *mw: float) -> str:
    """An A71 series: one yearly point per value (the last one is the latest year)."""
    periods = "".join(
        f"<Period><resolution>P1Y</resolution><Point><position>1</position>"
        f"<quantity>{v}</quantity></Point></Period>"
        for v in mw
    )
    return (
        f"<TimeSeries><registeredResource.mRID>{plant}</registeredResource.mRID>"
        f"<registeredResource.name>{name}</registeredResource.name>"
        f"<MktPSRType><psrType>{psr}</psrType></MktPSRType>{periods}</TimeSeries>"
    )
