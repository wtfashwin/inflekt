import pandas as pd
import pytest

from pipeline.prices import adjust


def frame(symbol, closes, prev_closes=None, start="2026-01-01"):
    dates = pd.bdate_range(start, periods=len(closes))
    prev = prev_closes or [None] + closes[:-1]
    return pd.DataFrame({
        "symbol": symbol, "series": "EQ", "date": dates,
        "prev_close": prev, "high": closes, "low": closes, "close": closes,
        "volume": 1000.0, "turnover_lacs": 10.0, "deliv_pct": 50.0,
    })


def test_unadjusted_split_detected_by_impossible_move():
    # 1:10 split on day 3; NSE leaves PREV_CLOSE unadjusted (as seen for TATAINVEST).
    df = adjust(frame("AAA", [1000.0, 1010.0, 102.0, 103.0]))
    assert df["ca_event"].tolist() == [False, False, True, False]
    assert df["close_adj"].round(2).tolist() == [100.0, 101.0, 102.0, 103.0]
    assert df["volume_adj"].tolist()[0] == 10000.0


def test_prev_close_gap_adjusts_once():
    # NSE adjusted PREV_CLOSE (1:2 split): no second adjustment from the move rule.
    df = adjust(frame("BBB", [200.0, 202.0, 104.0], prev_closes=[None, 200.0, 101.0]))
    assert df["ca_event"].sum() == 1
    assert df["close_adj"].round(2).tolist() == [100.0, 101.0, 104.0]


def test_real_crash_inside_band_is_not_adjusted():
    df = adjust(frame("CCC", [100.0, 80.0, 79.0]))  # -20% lower circuit
    assert not df["ca_event"].any()


def test_missing_session_is_refused():
    # Every stock's PREV_CLOSE on day 3 points at a session we do not have.
    market = [frame(f"S{i:02d}", [100.0, 101.0, 105.0], prev_closes=[None, 100.0, 103.0]) for i in range(25)]
    with pytest.raises(ValueError, match="missing trading session"):
        adjust(pd.concat(market, ignore_index=True))
