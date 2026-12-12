"""Load results snapshots (one row per company) from CSV files.

Sources, in override order:
  1. data/fundamentals/*.csv  bulk imports (Screener export, vendor API dump, ...)
  2. data/manual/*.csv        analyst inputs; a non-blank cell overrides the import

Any source works if it lands as a CSV with canonical or aliased column names.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import yaml

from pipeline.metrics import EVIDENCE_FIELDS, FIELDS, TEXT_FIELDS

BLANKS = {"", "-", "--", "na", "n/a", "nan", "none", "null"}
TRUE_WORDS = {"yes", "y", "true", "1"}
FALSE_WORDS = {"no", "n", "false", "0"}


def norm(name: str) -> str:
    return re.sub(r"[\s._]+", "", name.strip().lower())


def alias_map(path: Path) -> dict[str, str]:
    aliases = yaml.safe_load(path.read_text(encoding="utf-8"))
    mapping = {norm(field): field for field in (*TEXT_FIELDS, *FIELDS)}
    known = set(TEXT_FIELDS) | set(FIELDS)
    for canonical, names in aliases.items():
        if canonical not in known:
            raise ValueError(f"{path.name}: unknown field {canonical!r}")
        for name in names:
            key = norm(name)
            if mapping.get(key, canonical) != canonical:
                raise ValueError(f"{path.name}: {name!r} maps to both {mapping[key]} and {canonical}")
            mapping[key] = canonical
    return mapping


def parse_value(field: str, text: str) -> object:
    text = (text or "").strip()
    if text.lower() in BLANKS:
        return None
    if field in TEXT_FIELDS:
        return text.upper() if field == "symbol" else text
    if field in EVIDENCE_FIELDS:
        word = text.lower()
        if word in TRUE_WORDS:
            return 1.0
        if word in FALSE_WORDS:
            return 0.0
        raise ValueError(f"{field}: expected yes/no, got {text!r}")
    cleaned = text.replace(",", "").replace("₹", "").replace("%", "").strip()
    # PDF and spreadsheet copies often carry a Unicode minus or an en dash.
    cleaned = cleaned.replace("\u2212", "-").replace("\u2013", "-")
    # Values are already in crore; drop a trailing unit such as "924 Cr", inside or
    # outside a bracketed negative: "(924 Cr)" and "(924) Cr".
    unit = re.compile(r"\s*(cr|crore|crores)\.?$", flags=re.IGNORECASE)
    cleaned = unit.sub("", cleaned)
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = "-" + unit.sub("", cleaned[1:-1])
    try:
        return float(cleaned)
    except ValueError:
        raise ValueError(f"{field}: expected a number, got {text!r}") from None


def read_csv(path: Path, mapping: dict[str, str]) -> tuple[list[dict], list[str], list[str]]:
    """Return (rows, unmapped columns, rejected rows). A row with a bad cell is
    rejected with a reason; the rest of the file still loads."""
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        columns = {col: mapping.get(norm(col)) for col in reader.fieldnames or []}
        unmapped = [col for col, field in columns.items() if field is None]
        if "symbol" not in columns.values():
            return [], unmapped, [f"{path.name}: no symbol column (or alias); file skipped"]
        rows, rejected = [], []
        seen: dict[str, int] = {}
        for line_no, raw in enumerate(reader, start=2):
            row, errors = {}, []
            for col, field in columns.items():
                if field is None:
                    continue
                try:
                    value = parse_value(field, raw.get(col, ""))
                except ValueError as exc:
                    errors.append(str(exc))
                    continue
                if value is not None:
                    row[field] = value
            if errors:
                who = row.get("symbol", "?")
                rejected.append(f"{path.name} line {line_no} ({who}): {'; '.join(errors)}")
                continue
            if not row:
                continue
            if not row.get("symbol"):
                rejected.append(f"{path.name} line {line_no}: no symbol")
                continue
            if row["symbol"] in seen:
                rejected.append(
                    f"{path.name} line {line_no} ({row['symbol']}): "
                    f"duplicate of line {seen[row['symbol']]}"
                )
                continue
            seen[row["symbol"]] = line_no
            row.setdefault("source", path.stem)
            rows.append(row)
    return rows, unmapped, rejected


def load_snapshots(dirs: list[Path], aliases: Path) -> tuple[dict[str, dict], list[str], list[str]]:
    """Merge every CSV under the given directories. Later directories override earlier ones.
    Returns (snapshots by symbol, per-file notes, rejected rows with reasons)."""
    mapping = alias_map(aliases)
    merged: dict[str, dict] = {}
    notes: list[str] = []
    rejected: list[str] = []
    for directory in dirs:
        for path in sorted(directory.glob("*.csv")):
            rows, unmapped, bad = read_csv(path, mapping)
            rejected.extend(bad)
            notes.append(f"{path.name}: {len(rows)} companies")
            if unmapped:
                notes.append(f"{path.name}: unmapped columns {unmapped}")
            for row in rows:
                merged.setdefault(row["symbol"], {}).update(row)
    return merged, notes, rejected


def main() -> int:
    """Check results files without a full build: python -m pipeline.fundamentals"""
    root = Path(__file__).resolve().parent.parent
    dirs = [d for d in (root / "data/fundamentals", root / "data/manual") if d.is_dir()]
    snapshots, notes, rejected = load_snapshots(dirs, root / "models/import_aliases.yaml")
    for note in notes:
        print(note)
    for row in rejected:
        print(f"rejected {row}")
    print(f"{len(snapshots)} companies loaded, {len(rejected)} rejected")
    return 1 if rejected else 0


if __name__ == "__main__":
    raise SystemExit(main())
