"""Integrity checks for models/jcurve.yaml. A typo here silently turns a test into 'unknown',
so the build refuses to run on a model that fails any check."""

from __future__ import annotations

from pipeline.rules import NUMBER_RE, RULE_RE


def rules_in(node):
    if isinstance(node, str):
        yield node
    else:
        for child in node.get("all", node.get("any", [])):
            yield from rules_in(child)


def all_rules(model: dict):
    for stage in model["stages"]:
        yield from rules_in(stage["test"])
        for support in stage.get("support", []):
            yield from rules_in(support)
    for item in model["scorecard"]:
        yield from rules_in(item["rule"])
    for flag in model["flags"]:
        yield from rules_in(flag["rule"])
    for rule in model["price"].values():
        yield from rules_in(rule)


def check_model(model: dict, produced: set[str]) -> list[str]:
    """Return every problem found; [] means the model is safe to run.
    produced: every metric name the pipeline computes."""
    errors = []
    # Unquoted commas inside YAML flow mappings split a value into stray keys.
    for name, spec in model["metrics"].items():
        if set(spec) != {"label", "unit"}:
            errors.append(f"metrics.{name}: keys {sorted(spec)}")
    for name, spec in model["params"].items():
        if set(spec) != {"label", "unit", "default", "min", "max", "step"}:
            errors.append(f"params.{name}: keys {sorted(spec)}")
        elif not spec["min"] <= spec["default"] <= spec["max"]:
            errors.append(f"params.{name}: default {spec['default']} outside {spec['min']}..{spec['max']}")
    for item in model["scorecard"]:
        if set(item) != {"id", "label", "method", "rule", "how"}:
            errors.append(f"scorecard.{item.get('id')}: keys {sorted(item)}")
        if item.get("method") not in {"auto", "proxy", "manual"}:
            errors.append(f"scorecard.{item.get('id')}: unknown method {item.get('method')!r}")
    for flag in model["flags"]:
        if set(flag) != {"id", "label", "rule", "why"}:
            errors.append(f"flags.{flag.get('id')}: keys {sorted(flag)}")
    for section in ("scorecard", "flags"):
        ids = [item.get("id") for item in model[section]]
        for dup in sorted({i for i in ids if ids.count(i) > 1}):
            errors.append(f"{section}: duplicate id {dup!r}")
    stage_ids = [s["id"] for s in model["stages"]]
    if stage_ids != [1, 2, 3, 4, 5, 6]:
        errors.append(f"stages: ids must be 1..6, got {stage_ids}")
    if len(model["scorecard"]) != 9:
        errors.append(f"scorecard: expected 9 items, got {len(model['scorecard'])}")
    maxes = [band["max"] for band in model["bands"]]
    if maxes != sorted(maxes) or not maxes or maxes[-1] != 9:
        errors.append(f"bands: max must rise to 9, got {maxes}")
    for rule in all_rules(model):
        match = RULE_RE.match(rule)
        if not match:
            errors.append(f"rule {rule!r}: cannot parse")
            continue
        lhs, _, rhs = match.groups()
        if lhs not in model["metrics"]:
            errors.append(f"{rule}: unknown metric {lhs}")
        elif lhs not in produced:
            errors.append(f"{rule}: nothing computes {lhs}")
        if not NUMBER_RE.match(rhs) and rhs not in model["params"] and rhs not in model["metrics"]:
            errors.append(f"{rule}: unknown name {rhs}")
    return errors
