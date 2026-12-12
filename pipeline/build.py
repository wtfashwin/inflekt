"""Build web/data/jcurve.json: model spec + every company with results data, evaluated.

Usage (from the repo root):
    .venv/bin/python -I -m pipeline.build
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import tempfile
from pathlib import Path

import yaml

from pipeline.fundamentals import load_snapshots
from pipeline.metrics import derive
from pipeline.model_check import check_model
from pipeline.prices import load_bhav, price_metrics
from pipeline.rules import evaluate

ROOT = Path(__file__).resolve().parent.parent
INDEX_FILES = {
    "Nifty 50": "ind_nifty50list.csv",
    "Nifty 100": "ind_nifty100list.csv",
    "Nifty 200": "ind_nifty200list.csv",
    "Nifty 500": "ind_nifty500list.csv",
    "Midcap 150": "ind_niftymidcap150list.csv",
    "Smallcap 250": "ind_niftysmallcap250list.csv",
    "Microcap 250": "ind_niftymicrocap250_list.csv",
    "Total Market": "ind_niftytotalmarket_list.csv",
}
PRICE_FIELDS = (
    "close", "sma200", "above_sma200", "ret_1m_pct", "ret_6m_pct", "ret_1y_pct",
    "high_52w", "low_52w", "pct_from_52w_high", "rs_6m_pct", "deliv_20d", "deliv_60d",
    "turnover_cr_20d", "industry_rs_pct", "ca_events",
)
RULE_PRICE_FIELDS = ("industry_rs_pct", "above_sma200", "rs_6m_pct", "ret_1y_pct")
DISCLAIMER = (
    "Research tool only. Not investment advice, not a recommendation, and not a forecast. "
    "Stages are rule-based readings of reported numbers and can change with each quarter."
)


def read_rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return [{k.strip(): (v or "").strip() for k, v in row.items()} for row in csv.DictReader(handle)]


def write_atomic(path: Path, text: str) -> None:
    """Readers of the site see the old file or the new one, never a half-written one."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def gate(new: dict, live: dict | None) -> list[str]:
    """Reasons to refuse publishing over the live data; [] means publish."""
    if live is None:
        return []
    reasons = []
    before, after = live["meta"]["companies_with_results"], new["meta"]["companies_with_results"]
    if after * 2 < before:
        reasons.append(f"companies with results dropped from {before} to {after}")
    # ISO dates sort as text. An older live file may carry no date; then there is nothing to compare.
    new_day, live_day = new["meta"].get("prices_as_of"), live["meta"].get("prices_as_of")
    if new_day and live_day and new_day < live_day:
        reasons.append(f"prices went back from {live_day} to {new_day}")
    def matches(payload):
        return sum(v["verdict"] == "match" for v in payload.get("validation", []))
    if matches(new) < matches(live):
        reasons.append(f"analyst stage matches fell from {matches(live)} to {matches(new)}")
    return reasons


def clean(value):
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if hasattr(value, "item"):
        return clean(value.item())
    return value


def build(ref: Path, bhav: Path, inputs: list[Path], out: Path, force: bool = False) -> dict:
    model = yaml.safe_load((ROOT / "models/jcurve.yaml").read_text(encoding="utf-8"))
    problems = check_model(model, set(derive({})) | set(RULE_PRICE_FIELDS))
    if problems:
        raise SystemExit("models/jcurve.yaml has problems; nothing built:\n  " + "\n  ".join(problems))

    names = {r["SYMBOL"]: r["NAME OF COMPANY"] for r in read_rows(ref / "EQUITY_L.csv")}
    sectors: dict[str, str] = {}
    indices: dict[str, list[str]] = {}
    for label, file in INDEX_FILES.items():
        for row in read_rows(ref / file):
            indices.setdefault(row["Symbol"], []).append(label)
            sectors.setdefault(row["Symbol"], row["Industry"])

    prices, prices_as_of, sector_stats = price_metrics(load_bhav(bhav), sectors, set(names))
    snapshots, notes, rejected = load_snapshots(inputs, ROOT / "models/import_aliases.yaml")

    calls = ROOT / "data/validation/expected_stages.csv"
    expected = {r["symbol"]: r for r in read_rows(calls)} if calls.exists() else {}

    companies, warnings = [], []
    for symbol, raw in sorted(snapshots.items()):
        metrics = derive(raw)
        price = {}
        if symbol in prices.index:
            price = {k: clean(prices.at[symbol, k]) for k in PRICE_FIELDS}
        else:
            warnings.append(f"{symbol}: no price data on {prices_as_of:%Y-%m-%d}")
        for key in RULE_PRICE_FIELDS:
            metrics[key] = price.get(key)
        result = evaluate(model, metrics)
        exp = expected.get(symbol)
        companies.append({
            "symbol": symbol,
            "name": raw.get("name") or names.get(symbol, symbol),
            "sector": sectors.get(symbol),
            "indices": indices.get(symbol, []),
            "period": raw.get("period"),
            "results_date": raw.get("results_date"),
            "source": raw.get("source"),
            "note": raw.get("note"),
            "metrics": metrics,
            "price": price,
            "expected": {"stage": int(exp["expected_stage"]), "source": exp["source"]} if exp and exp["expected_stage"] else None,
            "py": {k: result[k] for k in ("stage", "status", "tone", "confidence", "tests_left", "close", "score", "band", "flagged", "price", "sweet_spot")},
        })

    by_symbol = {c["symbol"]: c for c in companies}
    validation = []
    for symbol, exp in expected.items():
        comp = by_symbol.get(symbol)
        computed = comp["py"]["stage"] if comp else None
        want = int(exp["expected_stage"]) if exp["expected_stage"] else None
        if computed is None:
            verdict = "no results data"
        elif want is None:
            verdict = "no analyst stage"
        else:
            verdict = "match" if computed == want else f"off by {computed - want:+d}"
        validation.append({
            "symbol": symbol, "name": exp["name"], "expected_stage": want, "source": exp["source"],
            "computed_stage": computed, "verdict": verdict,
            "price": {k: clean(prices.at[symbol, k]) for k in PRICE_FIELDS} if symbol in prices.index else None,
        })

    payload = {
        "meta": {
            "model_version": model["version"],
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "prices_as_of": f"{prices_as_of:%Y-%m-%d}",
            "results_periods": sorted({c["period"] for c in companies if c["period"]}),
            "companies_with_results": len(companies),
            "priced_universe": int(len(prices)),
            "inputs": notes,
            "warnings": warnings,
            "rejected_rows": rejected,
            "disclaimer": DISCLAIMER,
        },
        "model": model,
        "sectors": [
            {"sector": s, **{k: clean(v) for k, v in row.items()}}
            for s, row in sector_stats.sort_values("rs_pct", ascending=False).to_dict("index").items()
        ],
        "companies": companies,
        "validation": validation,
    }
    live = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    reasons = gate(payload, live)
    if reasons and not force:
        raise SystemExit(
            f"not published; {out} keeps the last good data:\n  " + "\n  ".join(reasons)
            + "\nre-run with --force if this is expected"
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(out, json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False))

    # Every priced stock, for the "Check a company" picker. Columnar to keep it small.
    cols = ["symbol", "name", "sector", *[k for k in PRICE_FIELDS if k != "ca_events"]]
    rows = [
        [symbol, names.get(symbol, symbol), sectors.get(symbol), *[clean(prices.at[symbol, k]) for k in cols[3:]]]
        for symbol in sorted(prices.index)
    ]
    universe = {"prices_as_of": payload["meta"]["prices_as_of"], "cols": cols, "rows": rows}
    write_atomic(
        out.parent / "universe.json",
        json.dumps(universe, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
    )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ref", type=Path, default=ROOT / "data/raw/ref")
    parser.add_argument("--bhav", type=Path, default=ROOT / "data/raw/bhav")
    parser.add_argument("--inputs", type=Path, nargs="+", default=[ROOT / "data/fundamentals", ROOT / "data/manual"])
    parser.add_argument("--out", type=Path, default=ROOT / "web/data/jcurve.json")
    parser.add_argument("--force", action="store_true", help="publish even if the quality gate fails")
    args = parser.parse_args()
    for folder in args.inputs:
        folder.mkdir(parents=True, exist_ok=True)
    payload = build(args.ref, args.bhav, args.inputs, args.out, args.force)
    meta = payload["meta"]
    print(f"prices as of {meta['prices_as_of']}: {meta['priced_universe']} stocks")
    print(f"companies with results: {meta['companies_with_results']}")
    for note in meta["inputs"] + meta["warnings"]:
        print(f"  {note}")
    for row in meta["rejected_rows"]:
        print(f"  rejected {row}")
    for c in payload["companies"]:
        py = c["py"]
        exp = c["expected"]["stage"] if c["expected"] else "-"
        print(f"  {c['symbol']:<12} stage {py['stage']} ({py['status']}) score {py['score']}/9 flags {py['flagged']} analyst {exp}")
    hits = [v for v in payload["validation"] if v["verdict"] == "match"]
    judged = [v for v in payload["validation"] if v["verdict"] in ("match",) or v["verdict"].startswith("off")]
    print(f"validation: {len(hits)}/{len(judged)} analyst stage calls matched; "
          f"{sum(v['verdict'] == 'no results data' for v in payload['validation'])} names await results data")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
