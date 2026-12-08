# J-Curve Tracker (MVP)

Project started Friday 4 December 2026. Design documents: [HLD](docs/01-HLD.md) · [Architecture and decisions](docs/02-architecture-and-decisions.md) · [CI/CD and quality](docs/03-cicd-and-quality.md) · [Backend engineering plan](docs/04-backend-engineering-plan.md).

Places each company on the 6-stage investment and earnings cycle (manufacturing capability →
capacity creation → customer acquisition → capacity monetisation → earnings acceleration →
cash generation and debt reduction), scores it on the 9-point J-curve scorecard, flags fake
J-curves, and checks re-rating from prices. Research tool only; not investment advice.

## Run it

```sh
make setup   # Python 3.13 env via uv
make data    # NSE public archive: bhavcopy (~15 months, cached) + index lists
make check-inputs  # vet results CSVs; lists rejected rows
make build   # writes web/data/jcurve.json
make test    # Python tests + Python/browser engine parity
make serve   # http://127.0.0.1:8765
```

Daily refresh after 19:00 IST: `make data build`.

## How it is built

| Part | File |
| --- | --- |
| Model spec: stages, scorecard, flags, thresholds (one file, no code) | `models/jcurve.yaml` |
| Rule engine, Python | `pipeline/rules.py` |
| Rule engine, browser (mirror; parity-tested) | `web/rules.js` |
| Results snapshot → metrics | `pipeline/metrics.py` |
| CSV importer + column aliases | `pipeline/fundamentals.py`, `models/import_aliases.yaml` |
| Prices from bhavcopy | `pipeline/prices.py` |
| Build | `pipeline/build.py` |
| Analyst stage calls used for validation | `validation/expected_stages.csv` |
| Static site | `web/` |

A company sits at the highest stage whose test passes; earlier stages show as completed.
The next stage's test is the stuck gate. Missing data makes a test unknown, never a pass.
Thresholds can be changed in the UI (saved in the link) or in `models/jcurve.yaml`.

## Adding results data

The build reads every CSV in `data/fundamentals/` (bulk imports), then `data/manual/`
(analyst inputs; a filled cell overrides the import). One row per company, ₹ crore.
Columns: `templates/results_snapshot.csv`. Quarter suffixes: `q0` latest, `q1` previous,
`q4` same quarter last year, `q5` previous quarter last year. `ev_*` columns take yes/no.

A row with a cell that cannot be read (a word in a number column, anything but yes/no in
an `ev_*` column), with no symbol, or repeating a symbol already in the same file is
rejected with a reason; the rest of the file still loads. A file with no symbol column is
skipped. Numbers may carry commas, ₹, %, a trailing `Cr`, brackets or a Unicode minus for
negatives. Rejected rows are printed by `make check-inputs` and `make build` and listed in
`meta.rejected_rows` of `web/data/jcurve.json`.

A Screener.in screen export can be dropped in directly if it includes these columns (names
are mapped in `models/import_aliases.yaml`; the build prints any column it cannot map):
NSE Code, Sales latest quarter, Sales preceding quarter, Sales preceding year quarter,
Operating profit latest quarter, Operating profit preceding year quarter, OPM latest quarter,
OPM preceding year quarter, Other income latest quarter, Depreciation latest quarter,
Interest latest quarter, Profit before tax latest quarter, Tax latest quarter,
Net profit latest quarter, Net profit preceding year quarter, Extraordinary items latest
quarter, Debt, Debt preceding year, Cash Equivalents, Free cash flow last year,
Capital work in progress, Return on capital employed.
These names have not been checked against a live export yet.

## Data notes

- Current results data: the four companies in the Q2 FY27 inflection report, entered by
  hand and not independently verified. All four match the report's stage and status.
- NSE `sec_bhavdata_full` does not adjust `PREV_CLOSE` for most splits and bonuses
  (TATAINVEST 1:10 on 2025-10-14 shows as -89.6%). The build treats a one-day move no
  price band allows as a corporate action. Small bonuses (1:3 and smaller) are not
  caught; production needs NSE's corporate-action file or a licensed feed.
- NSE holds special sessions on some Sundays (Budget day, Diwali Muhurat). The fetcher
  tries every calendar day; the build refuses to run if a session is missing.
- Symbol changes split history (e.g. JSWDULUX); an ISIN-keyed security master fixes this.
- Displaying NSE data publicly needs an NSE data licence.

## Deploy (not done; behind Cloudflare Access per the product plan)

1. `npx wrangler login` (once, interactive)
2. `npx wrangler pages project create jcurve-tracker --production-branch main`
3. `npx wrangler pages deploy web --project-name jcurve-tracker`
4. Cloudflare Zero Trust → Access → Applications → Self-hosted: `jcurve-tracker.pages.dev`
   and `*.jcurve-tracker.pages.dev`, policy "allow these emails". This also protects
   `data/jcurve.json`, which is served from the same domain.
