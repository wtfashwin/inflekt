"""Integrity checks for models/jcurve.yaml. A typo here silently turns a test into 'unknown'."""

from pathlib import Path

import yaml

from pipeline.build import RULE_PRICE_FIELDS
from pipeline.metrics import derive
from pipeline.rules import RULE_RE, NUMBER_RE

ROOT = Path(__file__).resolve().parent.parent
MODEL = yaml.safe_load((ROOT / "models/jcurve.yaml").read_text(encoding="utf-8"))


def rules_in(node):
    if isinstance(node, str):
        yield node
    else:
        for child in node.get("all", node.get("any", [])):
            yield from rules_in(child)


def all_rules():
    for stage in MODEL["stages"]:
        yield from rules_in(stage["test"])
        for support in stage.get("support", []):
            yield from rules_in(support)
    for item in MODEL["scorecard"]:
        yield from rules_in(item["rule"])
    for flag in MODEL["flags"]:
        yield from rules_in(flag["rule"])
    for rule in MODEL["price"].values():
        yield from rules_in(rule)


def test_entries_have_exact_keys():
    # Unquoted commas inside YAML flow mappings split a value into stray keys.
    for name, spec in MODEL["metrics"].items():
        assert set(spec) == {"label", "unit"}, name
    for name, spec in MODEL["params"].items():
        assert set(spec) == {"label", "unit", "default", "min", "max", "step"}, name
        assert spec["min"] <= spec["default"] <= spec["max"], name
    for item in MODEL["scorecard"]:
        assert set(item) == {"id", "label", "method", "rule", "how"}, item["id"]
        assert item["method"] in {"auto", "proxy", "manual"}
    for flag in MODEL["flags"]:
        assert set(flag) == {"id", "label", "rule", "why"}, flag["id"]
    assert [s["id"] for s in MODEL["stages"]] == [1, 2, 3, 4, 5, 6]
    assert len(MODEL["scorecard"]) == 9


def test_every_rule_references_known_names():
    produced = set(derive({})) | set(RULE_PRICE_FIELDS)
    for rule in all_rules():
        match = RULE_RE.match(rule)
        assert match, rule
        lhs, _, rhs = match.groups()
        assert lhs in MODEL["metrics"], f"{rule}: unknown metric {lhs}"
        assert lhs in produced, f"{rule}: nothing computes {lhs}"
        if not NUMBER_RE.match(rhs):
            assert rhs in MODEL["params"] or rhs in MODEL["metrics"], f"{rule}: unknown name {rhs}"


def test_bands_cover_zero_to_nine():
    maxes = [band["max"] for band in MODEL["bands"]]
    assert maxes == sorted(maxes) and maxes[-1] == 9
