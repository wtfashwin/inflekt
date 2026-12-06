"""Evaluate the J-curve model spec (models/jcurve.yaml) against one company's metrics.

web/rules.js is a line-for-line mirror of this module. tests/rules_parity.mjs checks
that both produce identical results for every company in web/data/jcurve.json.

Truth values are three-state: True, False, or None (unknown because data is missing).
Unknown never counts as a pass.
"""

from __future__ import annotations

import math
import re
from typing import Any

RULE_RE = re.compile(r"^\s*([a-z0-9_]+)\s*(>=|<=|==|!=|>|<)\s*(-?\d+(?:\.\d+)?|[a-z0-9_]+)\s*$")
NUMBER_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
OPS = {
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
}


def num(value: Any) -> float | None:
    if value is None or isinstance(value, str) and not value.strip():
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(out) or math.isinf(out) else out


def default_params(model: dict) -> dict[str, float]:
    return {key: float(spec["default"]) for key, spec in model["params"].items()}


def eval_rule(text: str, metrics: dict, params: dict, tol_pct: float) -> dict:
    match = RULE_RE.match(text)
    if not match:
        raise ValueError(f"bad rule: {text!r}")
    lhs_name, op, rhs_tok = match.groups()
    lhs = num(metrics.get(lhs_name))
    if NUMBER_RE.match(rhs_tok):
        rhs, rhs_kind = float(rhs_tok), "number"
    elif rhs_tok in params:
        rhs, rhs_kind = num(params[rhs_tok]), "param"
    else:
        rhs, rhs_kind = num(metrics.get(rhs_tok)), "metric"
    ok = None if lhs is None or rhs is None else bool(OPS[op](lhs, rhs))
    near = False
    if ok is False and rhs_kind != "metric" and rhs not in (None, 0.0) and op in (">=", ">", "<=", "<"):
        gap = (rhs - lhs) if op in (">=", ">") else (lhs - rhs)
        near = 0 <= gap <= abs(rhs) * tol_pct / 100
    return {
        "kind": "rule",
        "rule": text,
        "metric": lhs_name,
        "op": op,
        "rhs": rhs_tok,
        "rhs_kind": rhs_kind,
        "value": lhs,
        "target": rhs,
        "ok": ok,
        "near": near,
    }


def eval_node(node: Any, metrics: dict, params: dict, tol_pct: float) -> dict:
    if isinstance(node, str):
        return eval_rule(node, metrics, params, tol_pct)
    kind = "all" if "all" in node else "any"
    children = [eval_node(child, metrics, params, tol_pct) for child in node[kind]]
    oks = [child["ok"] for child in children]
    if not oks:
        ok = None
    elif kind == "all":
        ok = False if False in oks else (None if None in oks else True)
    else:
        ok = True if True in oks else (None if None in oks else False)
    return {"kind": kind, "ok": ok, "children": children}


def is_near(node: dict) -> bool:
    if node["kind"] == "rule":
        return bool(node["near"])
    if node["kind"] == "any":
        return any(is_near(child) for child in node["children"])
    failing = [child for child in node["children"] if child["ok"] is not True]
    return len(failing) == 1 and is_near(failing[0])


def blockers(node: dict) -> tuple[int, bool]:
    """How many top-level tests still block this node, and whether it is one near miss."""
    if node["ok"] is True:
        return 0, False
    if node["kind"] == "all":
        failing = [child for child in node["children"] if child["ok"] is not True]
        return len(failing), len(failing) == 1 and is_near(failing[0])
    return 1, is_near(node)


def status_for(stage: int, close: bool) -> tuple[str, str]:
    if stage == 0:
        return "Not enough data", "grey"
    if stage == 6:
        return "Cash phase", "green"
    if stage == 5:
        return "Inflection under way", "green"
    if close:
        return "Close, one test left", "amber"
    if stage >= 3:
        return "Possible, not yet proven", "amber"
    return "Ahead, but not near", "blue"


def band_for(model: dict, score: int) -> dict:
    for band in model["bands"]:
        if score <= band["max"]:
            return band
    return model["bands"][-1]


def evaluate(model: dict, metrics: dict, params: dict | None = None) -> dict:
    p = default_params(model)
    if params:
        p.update({key: float(value) for key, value in params.items()})
    tol = p["near_tolerance_pct"]

    stages = []
    for spec in model["stages"]:
        test = eval_node(spec["test"], metrics, p, tol)
        support = [eval_node(s, metrics, p, tol) for s in spec.get("support", [])]
        stages.append({"id": spec["id"], "ok": test["ok"], "test": test, "support": support})

    stage = max((s["id"] for s in stages if s["ok"] is True), default=0)
    next_stage = stage + 1 if stage < len(stages) else None
    left, close = blockers(stages[next_stage - 1]["test"]) if next_stage else (0, False)
    status, tone = status_for(stage, close)

    confidence = None
    if stage:
        support_oks = [s["ok"] for s in stages[stage - 1]["support"]]
        if support_oks:
            if all(ok is True for ok in support_oks):
                confidence = "confirmed"
            elif False in support_oks:
                confidence = "mixed"
            else:
                confidence = "unconfirmed"

    items = [
        {"id": item["id"], "ok": eval_node(item["rule"], metrics, p, tol)["ok"]}
        for item in model["scorecard"]
    ]
    score = sum(1 for item in items if item["ok"] is True)
    flags = [
        {"id": flag["id"], "ok": eval_node(flag["rule"], metrics, p, tol)["ok"]}
        for flag in model["flags"]
    ]
    price = {key: eval_node(rule, metrics, p, tol)["ok"] for key, rule in model["price"].items()}
    flagged = [flag["id"] for flag in flags if flag["ok"] is True]
    sweet_spot = stage in (4, 5) and not flagged and price["extended"] is not True

    return {
        "stage": stage,
        "next_stage": next_stage,
        "tests_left": left,
        "close": close,
        "status": status,
        "tone": tone,
        "confidence": confidence,
        "stages": stages,
        "score": score,
        "band": band_for(model, score)["label"],
        "items": items,
        "flags": flags,
        "flagged": flagged,
        "price": price,
        "sweet_spot": sweet_spot,
    }
