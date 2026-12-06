"""Randomised parity test between pipeline/rules.py and web/rules.js (needs node)."""

import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from pipeline.rules import default_params, evaluate

ROOT = Path(__file__).resolve().parent.parent
MODEL = yaml.safe_load((ROOT / "models/jcurve.yaml").read_text(encoding="utf-8"))
KEYS = ("stage", "status", "tone", "confidence", "tests_left", "close", "score", "band", "flagged", "price", "sweet_spot")


def random_metrics(rng: random.Random) -> dict:
    out = {}
    for name, spec in MODEL["metrics"].items():
        if rng.random() < 0.25:
            continue
        unit = spec["unit"]
        if unit == "flag":
            out[name] = rng.choice([0, 1])
        elif unit == "bps":
            out[name] = rng.choice([rng.uniform(-400, 600), 100, 75, 74.9])
        elif unit == "pctile":
            out[name] = round(rng.uniform(0, 100), 1)
        elif unit == "x":
            out[name] = rng.uniform(0, 4)
        elif unit == "₹ cr":
            out[name] = rng.uniform(-200, 3000)
        else:
            out[name] = rng.choice([rng.uniform(-60, 150), 15, 10, 0, -10])
    return out


def random_raw(rng: random.Random) -> dict:
    from pipeline.metrics import FIELDS, EVIDENCE_FIELDS

    raw = {}
    for field in FIELDS:
        if rng.random() < 0.45:
            continue
        if field in EVIDENCE_FIELDS:
            raw[field] = rng.choice([0, 1])
        else:
            raw[field] = rng.choice([round(rng.uniform(-300, 3000), rng.choice([0, 1, 2])), 0, -5.5, 12.125, 100])
    return raw


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_python_and_browser_metrics_agree(tmp_path):
    from pipeline.metrics import derive

    rng = random.Random(11)
    cases = []
    for _ in range(3000):
        raw = random_raw(rng)
        cases.append({"raw": raw, "expected": derive(raw)})
    path = tmp_path / "metric_cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    proc = subprocess.run(["node", str(ROOT / "tests/metrics_parity.mjs"), str(path)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_python_and_browser_engines_agree(tmp_path):
    rng = random.Random(7)
    defaults = default_params(MODEL)
    cases = []
    for _ in range(3000):
        metrics = random_metrics(rng)
        params = {}
        if rng.random() < 0.3:
            key = rng.choice(list(defaults))
            spec = MODEL["params"][key]
            params[key] = round(rng.uniform(spec["min"], spec["max"]), 1)
        result = evaluate(MODEL, metrics, params)
        cases.append({"metrics": metrics, "params": params, "expected": {k: result[k] for k in KEYS}})
    path = tmp_path / "cases.json"
    path.write_text(json.dumps({"model": MODEL, "cases": cases}), encoding="utf-8")
    proc = subprocess.run(["node", str(ROOT / "tests/rules_parity.mjs"), str(path)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr + proc.stdout
