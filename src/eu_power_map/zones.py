"""European bidding zones, the borders between them, and the areas publishing unit output.

Zone EIC codes follow ENTSO-E (cross-checked with entsoe-py's ``Area`` table). Every zone and
border listed here answered a live probe; zones without data (GB, MT, TR, UA) are left out.
"""

from dataclasses import dataclass

# Market days are Brussels calendar days, for every zone.
MARKET_TZ = "Europe/Brussels"


@dataclass(frozen=True, slots=True)
class Zone:
    """A bidding zone: generation mix (A75) and cross-border flows (A11) are published per zone.

    Attributes:
        code: Short code used throughout the tables (e.g. ``"FR"``, ``"NO2"``).
        eic: ENTSO-E EIC code.
        name: Display name.
        lat: Latitude of the point used for flow arrows and labels.
        lon: Longitude of that point.
    """

    code: str
    eic: str
    name: str
    lat: float
    lon: float


@dataclass(frozen=True, slots=True)
class UnitArea:
    """An area publishing actual generation per unit (A73).

    ENTSO-E publishes unit output per country or TSO control area, not per bidding zone:
    Germany per TSO, Italy/Norway/Sweden/Denmark as whole countries.

    Attributes:
        code: Short code (usually the country).
        name: Display name.
        eics: Areas to query; their units are merged under ``code``.
        zones: Bidding zones the area covers (links plants to the zone filter).
    """

    code: str
    name: str
    eics: tuple[str, ...]
    zones: tuple[str, ...]


ZONES: dict[str, Zone] = {
    z.code: z
    for z in (
        Zone("AL", "10YAL-KESH-----5", "Albania", 41.1, 20.1),
        Zone("AT", "10YAT-APG------L", "Austria", 47.6, 14.1),
        Zone("BA", "10YBA-JPCC-----D", "Bosnia and Herzegovina", 44.2, 17.8),
        Zone("BE", "10YBE----------2", "Belgium", 50.6, 4.6),
        Zone("BG", "10YCA-BULGARIA-R", "Bulgaria", 42.7, 25.3),
        Zone("CH", "10YCH-SWISSGRIDZ", "Switzerland", 46.8, 8.2),
        Zone("CY", "10YCY-1001A0003J", "Cyprus", 35.0, 33.2),
        Zone("CZ", "10YCZ-CEPS-----N", "Czechia", 49.8, 15.5),
        Zone("DE_LU", "10Y1001A1001A82H", "Germany-Luxembourg", 51.0, 10.2),
        Zone("DK1", "10YDK-1--------W", "Denmark West", 56.1, 9.2),
        Zone("DK2", "10YDK-2--------M", "Denmark East", 55.5, 11.9),
        Zone("EE", "10Y1001A1001A39I", "Estonia", 58.7, 25.5),
        Zone("ES", "10YES-REE------0", "Spain", 40.2, -3.6),
        Zone("FI", "10YFI-1--------U", "Finland", 62.5, 26.0),
        Zone("FR", "10YFR-RTE------C", "France", 46.6, 2.4),
        Zone("GR", "10YGR-HTSO-----Y", "Greece", 39.3, 22.0),
        Zone("HR", "10YHR-HEP------M", "Croatia", 45.3, 15.9),
        Zone("HU", "10YHU-MAVIR----U", "Hungary", 47.1, 19.4),
        Zone("IE_SEM", "10Y1001A1001A59C", "Ireland (SEM)", 53.4, -7.7),
        Zone("IT_NORD", "10Y1001A1001A73I", "Italy North", 45.4, 9.9),
        Zone("IT_CNOR", "10Y1001A1001A70O", "Italy Centre-North", 43.4, 11.3),
        Zone("IT_CSUD", "10Y1001A1001A71M", "Italy Centre-South", 41.9, 13.3),
        Zone("IT_SUD", "10Y1001A1001A788", "Italy South", 40.9, 16.2),
        Zone("IT_CALA", "10Y1001C--00096J", "Italy Calabria", 38.9, 16.4),
        Zone("IT_SICI", "10Y1001A1001A75E", "Italy Sicily", 37.5, 14.1),
        Zone("IT_SARD", "10Y1001A1001A74G", "Italy Sardinia", 40.1, 9.0),
        Zone("LT", "10YLT-1001A0008Q", "Lithuania", 55.3, 23.9),
        Zone("LV", "10YLV-1001A00074", "Latvia", 56.9, 24.9),
        Zone("MD", "10Y1001A1001A990", "Moldova", 47.2, 28.5),
        Zone("ME", "10YCS-CG-TSO---S", "Montenegro", 42.8, 19.3),
        Zone("MK", "10YMK-MEPSO----8", "North Macedonia", 41.6, 21.7),
        Zone("NL", "10YNL----------L", "Netherlands", 52.2, 5.5),
        Zone("NO1", "10YNO-1--------2", "Norway South-East", 60.4, 10.9),
        Zone("NO2", "10YNO-2--------T", "Norway South-West", 59.0, 7.6),
        Zone("NO3", "10YNO-3--------J", "Norway Central", 63.4, 10.4),
        Zone("NO4", "10YNO-4--------9", "Norway North", 68.4, 17.5),
        Zone("NO5", "10Y1001A1001A48H", "Norway West", 60.6, 6.4),
        Zone("PL", "10YPL-AREA-----S", "Poland", 52.1, 19.4),
        Zone("PT", "10YPT-REN------W", "Portugal", 39.6, -8.0),
        Zone("RO", "10YRO-TEL------P", "Romania", 45.9, 24.9),
        Zone("RS", "10YCS-SERBIATSOV", "Serbia", 44.0, 20.8),
        Zone("SE1", "10Y1001A1001A44P", "Sweden Luleå", 66.8, 20.5),
        Zone("SE2", "10Y1001A1001A45N", "Sweden Sundsvall", 63.6, 16.2),
        Zone("SE3", "10Y1001A1001A46L", "Sweden Stockholm", 59.6, 15.2),
        Zone("SE4", "10Y1001A1001A47J", "Sweden Malmö", 56.3, 14.0),
        Zone("SI", "10YSI-ELES-----O", "Slovenia", 46.1, 14.8),
        Zone("SK", "10YSK-SEPS-----K", "Slovakia", 48.7, 19.5),
        Zone("XK", "10Y1001C--00100H", "Kosovo", 42.6, 20.9),
    )
}

# Interconnected zone pairs whose physical flows (A11) are published, checked live.
BORDERS: tuple[tuple[str, str], ...] = (
    ("AL", "GR"), ("AL", "ME"), ("AL", "XK"), ("AT", "CH"), ("AT", "CZ"), ("AT", "DE_LU"),
    ("AT", "HU"), ("AT", "IT_NORD"), ("AT", "SI"), ("BA", "HR"), ("BA", "ME"), ("BA", "RS"),
    ("BE", "DE_LU"), ("BE", "FR"), ("BE", "NL"), ("BG", "GR"), ("BG", "MK"), ("BG", "RO"),
    ("BG", "RS"), ("CH", "DE_LU"), ("CH", "FR"), ("CH", "IT_NORD"), ("CZ", "DE_LU"), ("CZ", "PL"),
    ("CZ", "SK"), ("DE_LU", "DK1"), ("DE_LU", "DK2"), ("DE_LU", "FR"), ("DE_LU", "NL"),
    ("DE_LU", "NO2"), ("DE_LU", "PL"), ("DE_LU", "SE4"), ("DK1", "DK2"), ("DK1", "NL"),
    ("DK1", "NO2"), ("DK1", "SE3"), ("DK2", "SE4"), ("EE", "FI"), ("EE", "LV"), ("ES", "FR"),
    ("ES", "PT"), ("FI", "NO4"), ("FI", "SE1"), ("FI", "SE3"), ("FR", "IT_NORD"),
    ("GR", "IT_SUD"), ("GR", "MK"), ("HR", "HU"), ("HR", "RS"), ("HR", "SI"), ("HU", "RO"),
    ("HU", "RS"), ("HU", "SI"), ("HU", "SK"), ("IT_CALA", "IT_SICI"), ("IT_CALA", "IT_SUD"),
    ("IT_CNOR", "IT_CSUD"), ("IT_CNOR", "IT_NORD"), ("IT_CSUD", "IT_SARD"), ("IT_CSUD", "IT_SUD"),
    ("IT_CSUD", "ME"), ("IT_NORD", "SI"), ("LT", "LV"), ("LT", "PL"), ("LT", "SE4"), ("MD", "RO"),
    ("ME", "RS"), ("ME", "XK"), ("MK", "RS"), ("MK", "XK"), ("NL", "NO2"), ("NO1", "NO2"),
    ("NO1", "NO3"), ("NO1", "NO5"), ("NO1", "SE3"), ("NO2", "NO5"), ("NO3", "NO4"),
    ("NO3", "NO5"), ("NO3", "SE2"), ("NO4", "SE1"), ("NO4", "SE2"), ("PL", "SE4"), ("PL", "SK"),
    ("RO", "RS"), ("RS", "XK"), ("SE1", "SE2"), ("SE2", "SE3"), ("SE3", "SE4"),
)  # fmt: skip


def _single(code: str) -> UnitArea:
    zone = ZONES[code]
    return UnitArea(code, zone.name, (zone.eic,), (code,))


_SINGLE_ZONE_AREAS = (
    "AL", "AT", "BA", "BE", "BG", "CH", "CY", "CZ", "EE", "ES", "FI", "FR", "GR",
    "HU", "LT", "LV", "MD", "ME", "MK", "NL", "PL", "PT", "RO", "SI", "SK", "XK",
)  # fmt: skip

# Areas whose A73 answered live (some publish days late). HR and IE publish no unit output.
UNIT_AREAS: dict[str, UnitArea] = {
    a.code: a
    for a in (
        *(_single(c) for c in _SINGLE_ZONE_AREAS),
        # Germany publishes per TSO: 50Hertz, Amprion, TenneT DE, TransnetBW.
        UnitArea(
            "DE_LU",
            "Germany",
            ("10YDE-VE-------2", "10YDE-RWENET---I", "10YDE-EON------1", "10YDE-ENBW-----N"),
            ("DE_LU",),
        ),
        UnitArea(
            "IT",
            "Italy",
            ("10YIT-GRTN-----B",),
            ("IT_NORD", "IT_CNOR", "IT_CSUD", "IT_SUD", "IT_CALA", "IT_SICI", "IT_SARD"),
        ),
        UnitArea("NO", "Norway", ("10YNO-0--------C",), ("NO1", "NO2", "NO3", "NO4", "NO5")),
        UnitArea("SE", "Sweden", ("10YSE-1--------K",), ("SE1", "SE2", "SE3", "SE4")),
        UnitArea("DK", "Denmark", ("10Y1001A1001A796",), ("DK1", "DK2")),
    )
}
