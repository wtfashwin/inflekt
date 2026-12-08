"""Integrity checks for models/jcurve.yaml (see pipeline/model_check.py)."""

import copy
from pathlib import Path

import yaml

from pipeline.build import RULE_PRICE_FIELDS
from pipeline.metrics import derive
from pipeline.model_check import check_model

ROOT = Path(__file__).resolve().parent.parent
MODEL = yaml.safe_load((ROOT / "models/jcurve.yaml").read_text(encoding="utf-8"))
PRODUCED = set(derive({})) | set(RULE_PRICE_FIELDS)


def test_shipped_model_passes_every_check():
    assert check_model(MODEL, PRODUCED) == []


def test_typos_and_broken_entries_are_all_reported():
    model = copy.deepcopy(MODEL)
    model["flags"][1]["id"] = model["flags"][0]["id"]
    model["params"]["min_quarter_revenue_cr"]["default"] = 900
    model["scorecard"][0]["rule"] = "revnue_q0 >= 1"
    model["stages"].pop()
    errors = check_model(model, PRODUCED)
    assert "flags: duplicate id 'low_base'" in errors
    assert "params.min_quarter_revenue_cr: default 900 outside 0..500" in errors
    assert "revnue_q0 >= 1: unknown metric revnue_q0" in errors
    assert "stages: ids must be 1..6, got [1, 2, 3, 4, 5]" in errors
