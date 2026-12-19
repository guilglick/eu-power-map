import io
import zipfile
from pathlib import Path

from eu_power_map.plants import JRC_UNITS_FILE, build_plants, load_jrc, load_overrides

JRC_CSV = (
    "eic_p,eic_g,name_p,name_g,capacity_p,capacity_g,type_g,lat,lon,country\n"
    'P1,U1,BELLEVILLE,BELLEVILLE 1,2620,1310,"Nuclear",47.51,2.87,France\n'
    'P2,U2,GHOST,GHOST 1,500,500,"Fossil Gas",,,France\n'
    'P1,U1,BELLEVILLE,BELLEVILLE 1,2620,1310,"Nuclear",,,France\n'
)


def jrc_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(JRC_UNITS_FILE, JRC_CSV)
    return buf.getvalue()


def test_load_jrc() -> None:
    df = load_jrc(jrc_zip())
    assert df.columns == ["eic", "plant_name", "capacity_mw", "lat", "lon"]
    assert df.height == 2
    assert df.row(0) == ("U1", "BELLEVILLE", 1310.0, 47.51, 2.87)


def test_overrides_win(tmp_path: Path) -> None:
    path = tmp_path / "overrides.csv"
    path.write_text("eic,plant_name,capacity_mw,lat,lon\nU2,GHOST FIXED,480,48.0,3.0\n")
    plants = build_plants(load_jrc(jrc_zip()), load_overrides(path))
    assert plants.filter(eic="U2").row(0) == ("U2", "GHOST FIXED", 480.0, 48.0, 3.0)
    assert plants.height == 2


def test_missing_overrides_file_is_empty(tmp_path: Path) -> None:
    assert load_overrides(tmp_path / "absent.csv").is_empty()
