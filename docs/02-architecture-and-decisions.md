# J-Curve Tracker — Architecture and Decisions

| | |
|---|---|
| Version | v0.1, draft for review |
| Project start | Friday 4 December 2026 |
| This revision | Sunday 6 December 2026 |

How to read this: each decision record (DR) states the decision, its status and the reason. "Accepted" means implemented in the MVP. "Proposed" needs the owner's approval.

## Decision summary

| ID | Decision | Status | Owner | Decide by |
|---|---|---|---|---|
| DR-01 | Static-first architecture: precomputed JSON on a CDN | Accepted | Maintainer | 4 Dec 2026 |
| DR-02 | One model spec file (`models/jcurve.yaml`) evaluated by Python and browser | Accepted | Maintainer | 5 Dec 2026 |
| DR-03 | Three-state logic: missing data is "unknown", never a pass | Accepted | Maintainer | 5 Dec 2026 |
| DR-04 | Stage = highest passing step; next step reported as the gap | Accepted | Maintainer | 5 Dec 2026 |
| DR-05 | Prices from NSE public archive only; no protected endpoints | Accepted | Maintainer | 6 Dec 2026 |
| DR-06 | Split adjustment by price-band detection until a corporate-actions feed exists | Accepted (interim) | Maintainer | 6 Dec 2026 |
| DR-07 | Results through a pluggable CSV snapshot format | Accepted | Maintainer | 6 Dec 2026 |
| DR-08 | Licensed results vendor for coverage | Proposed | Owner | 15 Jan 2027 |
| DR-09 | User-entered companies stored in the browser only (v1) | Accepted | Maintainer | 6 Dec 2026 |
| DR-10 | Hosting: Cloudflare Pages + Access for beta | Proposed | Owner | 15 Jan 2027 |
| DR-11 | Pipeline runtime: India VM or scheduled runner | Proposed | Maintainer | 15 Jan 2027 |
| DR-12 | v2 backend: FastAPI + Postgres in an India region | Proposed | Maintainer | Feb 2027 |
| DR-13 | Honesty labels on every data source in the UI | Accepted | Maintainer | 6 Dec 2026 |

## Component view

```mermaid
flowchart LR
  subgraph Python["Pipeline (Python 3.13)"]
    F1["fetch_nse_archives"] --> F2["prices"]
    F3["fundamentals"] --> F4["metrics.derive"]
    F2 --> F5["build"]
    F4 --> F5
    F6["rules.evaluate"] --> F5
  end
  Y["models/jcurve.yaml"] --> F6
  Y --> W2
  F5 --> J["jcurve.json + universe.json"]
  subgraph Browser["Web app (no build step)"]
    W1["metrics.js (mirror)"] --> W2["rules.js (mirror)"] --> W3["app.js UI"]
  end
  J --> W3
  T["Parity tests<br/>6,000 random cases"] -.-> F4 & W1 & F6 & W2
```

## Records

### DR-01 Static-first architecture
- **Decision:** Python computes everything daily and publishes JSON. The browser loads it from a CDN.
- **Why:** Cost and load stay flat as users grow; there is no server to attack or scale.
- **Consequence:** Personal features (accounts, alerts) need a separate v2 service (DR-12).

### DR-02 One model spec, two engines
- **Decision:** Stages, checklist, warnings and thresholds live in YAML. `pipeline/rules.py` and `web/rules.js` evaluate them identically.
- **Why:** Analysts change the model without code; the UI can test thresholds live.
- **Control:** Randomized parity tests (3,000 rule cases and 3,000 metric cases) run in CI.

### DR-03 Three-state logic
- **Decision:** Each test is true, false or unknown. Unknown never counts as a pass or as a checklist point.
- **Why:** Protects against false confidence from partial data.

### DR-04 Stage placement
- **Decision:** The highest passing step wins, and earlier steps are shown as complete. "Close, one test left" applies when the single failing test is within 25% of its threshold.
- **Why:** Two years of quarterly data cannot show capex from earlier cycles. This placement reproduced all four report calls (not an independent test: same source).

### DR-05 Price source
- **Decision:** Only static files on `nsearchives.nseindia.com`. The `nseindia.com` website and API are not used: they are bot-protected and blocked.
- **Consequence:** A display licence is still required before public release.

### DR-06 Corporate-action adjustment (interim)
- **Finding:** `sec_bhavdata_full` does not adjust `PREV_CLOSE` for most splits (TATAINVEST 1:10 on 14 Oct 2025 appears as −89.6%).
- **Decision:** Treat a one-day move outside the price band (below 0.70x or above 1.45x) as a corporate action, snapped to a clean ratio. Fetch every calendar day so Sunday sessions are not missed. Refuse to build if a session is missing.
- **Gap:** Bonuses of 1:3 and smaller are not detected. Replace with a corporate-actions feed in P1.

### DR-07 Pluggable results format
- **Decision:** One CSV row per company with canonical columns (`templates/results_snapshot.csv`) and an alias map (`models/import_aliases.yaml`) for vendor and Screener column names.
- **Why:** The source can change without touching the model.

### DR-08 Licensed results vendor (proposed)

| Option | Cost | Automation | Licence risk |
|---|---|---|---|
| EODHD fundamentals API | ~₹5,000 / month | Full | Low (commercial API) |
| IndianAPI.in | Free 500 req / month; ₹399 Hobby | Full | Check terms |
| Screener.in premium export | ~₹416 / month | Weekly manual upload | No redistribution allowed |
| User entry (current) | Free | Manual per company | None |

Recommendation: a commercial API for the public product; Screener export for internal research only.

### DR-09 User data in the browser (v1)
- **Decision:** Saved companies and evidence live in `localStorage`.
- **Why:** No personal data on servers, no accounts, no DPDP processing in v1.

### DR-10 Hosting (proposed)
- **Decision:** Cloudflare Pages for static assets; Cloudflare Access (email allow-list) during beta; public only after the NSE licence.
- **Current state:** Laptop + quick tunnel, for demo only.

### DR-11 Pipeline runtime (proposed)
- **Options:** India-region VM (stable IP, cron) or GitHub Actions scheduled runner (simple, but foreign IPs may be blocked by NSE).
- **Recommendation:** An India-region VM with systemd timer, retries and alerting.

### DR-12 v2 backend (proposed)
- FastAPI service, Postgres (India region), magic-link sign-in, saved lists, alerts after each daily run (email first, WhatsApp later).

### DR-13 Honesty labels
- Every row and number states its source: real NSE data, report (not verified), or your numbers. Validation against the report carries a circularity warning.
