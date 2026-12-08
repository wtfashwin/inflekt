"""Download public NSE archive files (bhavcopy with delivery, index lists, equity master).

Only static files on nsearchives.nseindia.com are fetched. The nseindia.com website
and its /api endpoints are not used.

Usage:
    python3 -I pipeline/fetch_nse_archives.py bhav --out data/raw/bhav   # last ~15 months, cached
    python3 -I pipeline/fetch_nse_archives.py ref --out data/raw/ref
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
BHAV_URL = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{ddmmyyyy}.csv"
REF_FILES = {
    "EQUITY_L.csv": "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
    "ind_nifty50list.csv": "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv",
    "ind_nifty100list.csv": "https://nsearchives.nseindia.com/content/indices/ind_nifty100list.csv",
    "ind_nifty200list.csv": "https://nsearchives.nseindia.com/content/indices/ind_nifty200list.csv",
    "ind_nifty500list.csv": "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
    "ind_niftymidcap150list.csv": "https://nsearchives.nseindia.com/content/indices/ind_niftymidcap150list.csv",
    "ind_niftysmallcap250list.csv": "https://nsearchives.nseindia.com/content/indices/ind_niftysmallcap250list.csv",
    "ind_niftymicrocap250_list.csv": "https://nsearchives.nseindia.com/content/indices/ind_niftymicrocap250_list.csv",
    "ind_niftytotalmarket_list.csv": "https://nsearchives.nseindia.com/content/indices/ind_niftytotalmarket_list.csv",
}


def backoff(attempt: int, base: float = 2.0, cap: float = 30.0) -> float:
    """Full jitter: a random wait up to base * 2**attempt, so retries do not land in step."""
    return random.uniform(0, min(cap, base * 2**attempt))


def retry_after(exc: urllib.error.HTTPError, cap: float = 60.0) -> float | None:
    """Seconds asked for by a 429/503 Retry-After header, capped; None if absent."""
    value = (exc.headers or {}).get("Retry-After", "")
    return min(float(value), cap) if value.strip().isdigit() else None


def fetch(url: str, dest: Path, retries: int = 3) -> str:
    """Return 'ok', 'missing' (404, e.g. a holiday) or 'error'."""
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read()
            if not body:
                return "missing"
            if body.lstrip()[:1] == b"<":
                # A block or error page served with status 200; never cache it as data.
                time.sleep(backoff(attempt))
                continue
            tmp = dest.with_suffix(dest.suffix + ".part")
            with tmp.open("wb") as handle:
                handle.write(body)
                handle.flush()
                os.fsync(handle.fileno())
            tmp.replace(dest)
            return "ok"
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return "missing"
            time.sleep(retry_after(exc) or backoff(attempt))
        except (urllib.error.URLError, TimeoutError):
            time.sleep(backoff(attempt))
    return "error"


def cached_bhav_ok(path: Path) -> bool:
    """A cached bhavcopy is trusted only if it has the expected header and at least one row."""
    if not path.exists():
        return False
    with path.open(encoding="utf-8-sig", errors="replace") as handle:
        header, first_row = handle.readline(), handle.readline()
    columns = {col.strip() for col in header.split(",")}
    return {"SYMBOL", "SERIES", "PREV_CLOSE", "CLOSE_PRICE"} <= columns and bool(first_row.strip())


def cmd_bhav(start: dt.date, end: dt.date, out: Path, pause: float) -> int:
    """Weekends are tried too: NSE holds special sessions on some Sundays (Budget day,
    Diwali Muhurat). Missing one breaks the PREV_CLOSE chain used for adjustments."""
    out.mkdir(parents=True, exist_ok=True)
    # Dates that 404'd more than a week ago will not appear later: remember them.
    missing_log = out / "missing_dates.txt"
    known_missing = set(missing_log.read_text().split()) if missing_log.exists() else set()
    settled = dt.date.today() - dt.timedelta(days=7)
    counts = {"ok": 0, "missing": 0, "error": 0, "cached": 0}
    day = start
    while day <= end:
        dest = out / f"sec_bhavdata_full_{day:%d%m%Y}.csv"
        if cached_bhav_ok(dest) or day.isoformat() in known_missing:
            counts["cached"] += 1
        else:
            status = fetch(BHAV_URL.format(ddmmyyyy=f"{day:%d%m%Y}"), dest)
            counts[status] += 1
            if status == "missing" and day < settled:
                known_missing.add(day.isoformat())
            if status == "error":
                print(f"error {day}", file=sys.stderr)
            time.sleep(pause)
        day += dt.timedelta(days=1)
    missing_log.write_text("\n".join(sorted(known_missing)) + "\n")
    print(counts)
    return 0 if counts["error"] == 0 else 1


def cmd_ref(out: Path, pause: float) -> int:
    out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for name, url in REF_FILES.items():
        status = fetch(url, out / name)
        print(f"{status:8s} {name}")
        failed += status != "ok"
        time.sleep(pause)
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bhav")
    today = dt.date.today()
    # ~15 months: enough for a 1-year return, 52-week range and a 200-day average.
    b.add_argument("--start", type=dt.date.fromisoformat, default=today - dt.timedelta(days=460))
    b.add_argument("--end", type=dt.date.fromisoformat, default=today)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--pause", type=float, default=0.4)
    r = sub.add_parser("ref")
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--pause", type=float, default=0.4)
    args = parser.parse_args(argv)
    if args.cmd == "bhav":
        return cmd_bhav(args.start, args.end, args.out, args.pause)
    return cmd_ref(args.out, args.pause)


if __name__ == "__main__":
    raise SystemExit(main())
