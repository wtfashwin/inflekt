from pathlib import Path

import pytest
import yaml

from pipeline.fundamentals import load_snapshots
from pipeline.metrics import derive
from pipeline.rules import eval_node, eval_rule, evaluate

ROOT = Path(__file__).resolve().parent.parent
MODEL = yaml.safe_load((ROOT / "models/jcurve.yaml").read_text(encoding="utf-8"))
PARAMS = {"t": 100.0}


def test_rule_three_state():
    assert eval_rule("x >= t", {"x": 120}, PARAMS, 25)["ok"] is True
    assert eval_rule("x >= t", {"x": 80}, PARAMS, 25)["ok"] is False
    assert eval_rule("x >= t", {}, PARAMS, 25)["ok"] is None
    assert eval_rule("x >= t", {"x": None}, PARAMS, 25)["ok"] is None


def test_rule_rhs_kinds():
    assert eval_rule("x > 0", {"x": 1}, {}, 25)["rhs_kind"] == "number"
    assert eval_rule("x > -10", {"x": -5}, {}, 25)["ok"] is True
    assert eval_rule("x > y", {"x": 2, "y": 1}, {}, 25)["rhs_kind"] == "metric"
    with pytest.raises(ValueError):
        eval_rule("x >>= 1", {}, {}, 25)


def test_near_miss_inclusive_boundary():
    assert eval_rule("x >= t", {"x": 75}, PARAMS, 25)["near"] is True
    assert eval_rule("x >= t", {"x": 74.9}, PARAMS, 25)["near"] is False
    assert eval_rule("x <= -10", {"x": -8}, {}, 25)["near"] is True
    assert eval_rule("x == 1", {"x": 0}, {}, 25)["near"] is False


def test_groups_unknown_handling():
    m = {"a": 1, "b": 0}
    assert eval_node({"all": ["a == 1", "c == 1"]}, m, {}, 25)["ok"] is None
    assert eval_node({"all": ["b == 1", "c == 1"]}, m, {}, 25)["ok"] is False
    assert eval_node({"any": ["a == 1", "c == 1"]}, m, {}, 25)["ok"] is True
    assert eval_node({"any": ["b == 1", "c == 1"]}, m, {}, 25)["ok"] is None
    assert eval_node({"any": ["b == 1"]}, m, {}, 25)["ok"] is False


def test_empty_metrics_is_stage_zero():
    result = evaluate(MODEL, {})
    assert result["stage"] == 0
    assert result["status"] == "Not enough data"
    assert result["score"] == 0


def test_highest_passing_stage_wins_and_next_gate_reported():
    metrics = {"rev_yoy_q0": 30, "margin_chg_bps_q0": 250, "fcf_positive": 0, "net_debt_falling": 0}
    result = evaluate(MODEL, metrics)
    assert result["stage"] == 5
    assert result["next_stage"] == 6
    assert result["status"] == "Inflection under way"


def test_thresholds_are_parameters():
    metrics = {"rev_yoy_q0": 23, "margin_chg_bps_q0": 80}
    assert evaluate(MODEL, metrics)["stage"] == 4
    assert evaluate(MODEL, metrics, {"margin_bps_min": 75})["stage"] == 5


def test_stage_six_proxy_needs_growing_ebitda():
    base = {"interest_yoy_q0": -20}
    assert evaluate(MODEL, {**base, "ebitda_yoy_q0": 12})["stage"] == 6
    assert evaluate(MODEL, {**base, "ebitda_yoy_q0": -5})["stage"] == 0


@pytest.fixture(scope="module")
def report_results():
    if not any((ROOT / "data/manual").glob("*.csv")):
        pytest.skip("no local results data in data/manual")
    snapshots, _, rejected = load_snapshots([ROOT / "data/manual"], ROOT / "models/import_aliases.yaml")
    assert rejected == []
    return {sym: evaluate(MODEL, derive(raw)) for sym, raw in snapshots.items()}


@pytest.mark.parametrize(
    "symbol, stage, status",
    [
        ("RKFORGE", 5, "Inflection under way"),
        ("PARAGMILK", 4, "Close, one test left"),
        ("GREAVESCOT", 4, "Possible, not yet proven"),
        ("HEGAM", 2, "Ahead, but not near"),
    ],
)
def test_matches_inflection_report(report_results, symbol, stage, status):
    """The four companies in inflection-report-en.pdf: same stage and same status wording."""
    assert report_results[symbol]["stage"] == stage
    assert report_results[symbol]["status"] == status


def test_report_flags(report_results):
    assert "low_base" in report_results["RKFORGE"]["flagged"]  # PAT moved from a loss
    assert "other_income" in report_results["HEGAM"]["flagged"]  # 117 cr other income on 430 cr revenue
