from pathlib import Path

import pytest

from pipeline.fundamentals import alias_map, parse_value, read_csv

ROOT = Path(__file__).resolve().parent.parent
ALIASES = ROOT / "models/import_aliases.yaml"


def test_parse_value_formats():
    assert parse_value("revenue_q0", "1,241.5") == 1241.5
    assert parse_value("revenue_q0", "(12)") == -12.0
    assert parse_value("rev_yoy_q0", "23%") == 23.0
    assert parse_value("revenue_q0", "-") is None
    assert parse_value("ev_orders", "Yes") == 1.0
    assert parse_value("symbol", " rkforge ") == "RKFORGE"
    with pytest.raises(ValueError):
        parse_value("ev_orders", "maybe")


def test_screener_style_headers_map(tmp_path):
    path = tmp_path / "screen.csv"
    path.write_text(
        "Name,NSE Code,Sales latest quarter,Sales preceding year quarter,OPM latest quarter,Mystery column\n"
        "Foo Ltd,FOO,120,100,18.5,x\n",
        encoding="utf-8",
    )
    rows, unmapped = read_csv(path, alias_map(ALIASES))
    assert rows[0]["symbol"] == "FOO"
    assert rows[0]["revenue_q0"] == 120.0 and rows[0]["revenue_q4"] == 100.0
    assert rows[0]["ebitda_margin_q0"] == 18.5
    assert unmapped == ["Mystery column"]
