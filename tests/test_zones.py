from eu_power_map.zones import BORDERS, UNIT_AREAS, ZONES


def test_borders_join_known_zones_once() -> None:
    assert all(a in ZONES and b in ZONES for a, b in BORDERS)
    assert len({frozenset(b) for b in BORDERS}) == len(BORDERS)


def test_unit_areas_cover_known_zones() -> None:
    assert all(z in ZONES for area in UNIT_AREAS.values() for z in area.zones)


def test_germany_units_are_queried_per_tso() -> None:
    # The DE_LU bidding zone answers "no data" for A73; the four TSO control areas publish it.
    germany = UNIT_AREAS["DE_LU"]
    assert ZONES["DE_LU"].eic not in germany.eics
    assert len(germany.eics) == 4
