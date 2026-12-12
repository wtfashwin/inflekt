from pathlib import Path

import pytest

from pipeline.fundamentals import alias_map, norm, parse_value, read_csv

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


def test_unicode_minus_and_en_dash_read_as_negative():
    assert parse_value("pat_yoy_q0", "\u22128") == -8.0
    assert parse_value("pat_q4", "\u20139.5") == -9.5


def test_trailing_crore_unit_is_dropped():
    assert parse_value("capex_latest_fy", "924 Cr") == 924.0
    assert parse_value("net_debt", "1,638 crore") == 1638.0
    assert parse_value("cash", "12cr.") == 12.0


def test_bracketed_negative_with_unit_reads_as_negative():
    assert parse_value("net_debt", "(924 Cr)") == -924.0
    assert parse_value("net_debt", "(924) Cr") == -924.0
    assert parse_value("net_debt", "(1,638 crore)") == -1638.0


def test_screener_style_headers_map(tmp_path):
    path = tmp_path / "screen.csv"
    path.write_text(
        "Name,NSE Code,Sales latest quarter,Sales preceding year quarter,OPM latest quarter,Mystery column\n"
        "Foo Ltd,FOO,120,100,18.5,x\n",
        encoding="utf-8",
    )
    rows, unmapped, rejected = read_csv(path, alias_map(ALIASES))
    assert rows[0]["symbol"] == "FOO"
    assert rows[0]["revenue_q0"] == 120.0 and rows[0]["revenue_q4"] == 100.0
    assert rows[0]["ebitda_margin_q0"] == 18.5
    assert unmapped == ["Mystery column"]
    assert rejected == []


def test_bad_row_is_rejected_and_the_rest_still_load(tmp_path):
    path = tmp_path / "mixed.csv"
    path.write_text(
        "symbol,revenue_q0,ev_orders\n"
        "AAA,100,yes\n"
        "BBB,12O,maybe\n"
        "CCC,300,no\n",
        encoding="utf-8",
    )
    rows, _, rejected = read_csv(path, alias_map(ALIASES))
    assert [r["symbol"] for r in rows] == ["AAA", "CCC"]
    assert len(rejected) == 1
    assert rejected[0].startswith("mixed.csv line 3 (BBB):")
    assert "revenue_q0: expected a number, got '12O'" in rejected[0]
    assert "ev_orders: expected yes/no, got 'maybe'" in rejected[0]


def test_second_row_for_same_symbol_is_rejected(tmp_path):
    path = tmp_path / "dupes.csv"
    path.write_text("symbol,revenue_q0\nAAA,100\naaa,999\n", encoding="utf-8")
    rows, _, rejected = read_csv(path, alias_map(ALIASES))
    assert rows == [{"symbol": "AAA", "revenue_q0": 100.0, "source": "dupes"}]
    assert rejected == ["dupes.csv line 3 (AAA): duplicate of line 2"]


def test_file_without_symbol_column_is_skipped_with_reason(tmp_path):
    path = tmp_path / "nosym.csv"
    path.write_text("company,revenue_q0\nFoo Ltd,100\n", encoding="utf-8")
    rows, _, rejected = read_csv(path, alias_map(ALIASES))
    assert rows == []
    assert rejected == ["nosym.csv: no symbol column (or alias); file skipped"]


def test_row_with_data_but_no_symbol_is_rejected_and_blank_rows_ignored(tmp_path):
    path = tmp_path / "gaps.csv"
    path.write_text("symbol,revenue_q0\nAAA,100\n,250\n,\n", encoding="utf-8")
    rows, _, rejected = read_csv(path, alias_map(ALIASES))
    assert [r["symbol"] for r in rows] == ["AAA"]
    assert rejected == ["gaps.csv line 3: no symbol"]


def test_alias_used_for_two_fields_is_refused(tmp_path):
    path = tmp_path / "aliases.yaml"
    path.write_text("revenue_q0: [sales]\nrevenue_q4: [Sales]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="maps to both revenue_q0 and revenue_q4"):
        alias_map(path)


def test_shipped_aliases_load():
    assert alias_map(ALIASES)[norm("NSE Code")] == "symbol"


def test_alias_for_unknown_field_is_refused(tmp_path):
    path = tmp_path / "aliases.yaml"
    path.write_text("revenu_q0: [sales]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown field 'revenu_q0'"):
        alias_map(path)
