import pytest

from pipeline.metrics import derive


def test_growth_and_margin_from_levels():
    m = derive({"revenue_q0": 120, "revenue_q4": 100, "ebitda_q0": 24, "ebitda_q4": 15})
    assert m["rev_yoy_q0"] == 20.0
    assert m["ebitda_margin_q0"] == 20.0
    assert m["margin_chg_bps_q0"] == 500.0
    assert m["ebitda_yoy_q0"] == 60.0


def test_report_style_inputs_backfill_year_ago_level():
    m = derive({"revenue_q0": 1241, "rev_yoy_q0": 23, "ebitda_margin_q0": 8.1, "ebitda_margin_q4": 7.3})
    assert m["margin_chg_bps_q0"] == 80.0  # rounding keeps 8.1 - 7.3 from becoming 79.999
    assert m["ebitda_yoy_q0"] == pytest.approx(36.47, abs=0.01)


def test_ebitda_growth_from_growth_and_margins_only():
    m = derive({"rev_yoy_q0": 55, "ebitda_margin_q0": 18.2, "ebitda_margin_q4": 13.5})
    assert m["ebitda_yoy_q0"] == pytest.approx(108.96, abs=0.01)


def test_turnaround_counts_as_beating_revenue_and_negative_base_has_no_growth():
    m = derive({"pat_q0": 70.6, "pat_q4": -9.5, "rev_yoy_q0": 55})
    assert m["pat_yoy_q0"] is None
    assert m["pat_beats_rev"] == 1
    assert derive({"pat_q0": -1, "pat_q4": -9.5, "rev_yoy_q0": 5})["pat_beats_rev"] == 0


def test_core_profit_strips_other_income_and_exceptionals():
    m = derive({
        "revenue_q0": 110, "revenue_q4": 100,
        "pbt_q0": 30, "other_income_q0": 12, "exceptional_q0": 8,
        "pbt_q4": 12, "other_income_q4": 2,
        "pat_q0": 22, "pat_q4": 8,
    })
    assert m["pat_beats_rev"] == 1  # reported PAT +175%
    assert m["core_beats_rev"] == 0  # core 10 vs 10: flat
    assert m["other_income_share"] == 40.0
    assert m["exceptional_share"] == pytest.approx(26.67, abs=0.01)


def test_net_debt_and_cash_flags():
    m = derive({"debt": 500, "cash": 200, "debt_prev": 450, "cash_prev": 50, "fcf_latest_fy": 10})
    assert m["net_debt"] == 300 and m["net_debt_prev"] == 400
    assert m["net_debt_falling"] == 1
    assert m["fcf_positive"] == 1
    assert derive({"debt": 100, "debt_prev": 90})["net_debt_falling"] == 0


def test_missing_inputs_stay_missing():
    m = derive({})
    assert all(value is None for value in m.values())
