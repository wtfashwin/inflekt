# Inflekt — High-Level Design

| | |
|---|---|
| Document | High-Level Design (HLD) |
| Version | v0.1, draft for review |
| Project start | Friday 4 December 2026 |
| This revision | Sunday 6 December 2026 |
| Status | MVP running locally; target architecture proposed |
| Low-level design | `05-LLD.md`: how each part of the target is built |

**Contents:**

1. Purpose and scope
2. Users
3. Context
4. Current MVP
5. Target architecture
6. Data flow
7. Data layers
8. The model
9. Security and compliance
10. Operations
11. Delivery plan
12. Risks

---

## 1. Purpose and scope

We place each listed Indian company on a six-step investment-to-earnings cycle (the "J-curve"), using its reported quarterly results. Share prices are used only to check whether the market has noticed.

| In scope (v1) | Out of scope (v1) |
|---|---|
| Six-step stage tracker, 9-sign checklist, fake-J-curve warnings | Price targets, recommendations, forecasts |
| Prices for all NSE listed equities (daily) | Intraday data, charts, mobile apps |
| User-entered results ("Check a company"), saved in the browser | User accounts, alerts (planned for v2) |
| Results import from licensed CSV or API | Scraping of protected websites |

**Design principles**

- The browser only evaluates. All computation runs in Python, except the shared rule engine, which is parity-tested.
- Honest by construction. Every number carries its source. Missing data is shown as missing and never counts as a pass.
- The whole model is one spec file. A threshold change needs no code change.
- Static first. User traffic is served from a CDN, so cost stays flat as users grow.
- India data residency for any future user data.

## 2. Users

| User | What they do |
|---|---|
| Retail investor | Browses companies by step and reads the plain-language reasons |
| Active researcher | Enters a company's numbers, tests thresholds, saves a watchlist |
| Analyst (internal) | Maintains the results data and evidence; reviews mismatches |
| Maintainer | Runs the pipeline, releases versions, owns data licensing |

## 3. Context

```mermaid
flowchart LR
  NSE["NSE public archive<br/>bhavcopy, index lists"] --> P["J-Curve pipeline<br/>(Python)"]
  RES["Results source<br/>licensed API or CSV export"] --> P
  P --> CDN["Static site + data<br/>(CDN)"]
  CDN --> U["Users<br/>browser"]
  U -. "own numbers<br/>(browser only)" .-> U
```

## 4. Current MVP (as of 6 Dec 2026)

```mermaid
flowchart LR
  A["fetch_nse_archives.py<br/>bhavcopy + index lists"] --> B["prices.py<br/>split adjustment, 200-DMA,<br/>returns, strength"]
  C["data/manual/*.csv<br/>report numbers"] --> D["fundamentals.py<br/>import + aliases"]
  D --> E["metrics.py<br/>derive"]
  B --> F["build.py"]
  E --> F
  M["models/jcurve.yaml<br/>the model"] --> F
  F --> J["web/data/jcurve.json<br/>web/data/universe.json"]
  J --> W["Static web app<br/>rules.js + metrics.js"]
  W --> L["Laptop server + Cloudflare<br/>quick tunnel (demo)"]
```

| Item | State |
|---|---|
| Prices | 2,629 listed equities, about 15 months, real NSE data |
| Results | 4 companies typed from a report (not verified), plus any numbers users enter |
| Tests | 31 passing, including 6,000 randomized Python ↔ browser parity cases |
| Hosting | Laptop + temporary public tunnel. Not production. |

## 5. Target architecture

```mermaid
flowchart TB
  subgraph SRC["1 · Sources"]
    S1["NSE archive<br/>(licensed for display)"]
    S2["Results API<br/>(licensed vendor)"]
    S3["Corporate actions feed"]
  end
  subgraph RUN["2 · Pipeline: India VM or scheduled runner"]
    R1["Scheduler<br/>19:00 IST, retries"]
    R2["Ingest + validate"]
    R3["Security master<br/>(ISIN-keyed)"]
    R4["Compute<br/>metrics, stages, prices"]
    R5["Quality gates<br/>and reconciliation"]
  end
  subgraph STORE["3 · Storage"]
    T1["Parquet history<br/>(DuckDB)"]
    T2["Object storage<br/>published JSON, versioned"]
  end
  subgraph EDGE["4 · Edge"]
    E1["CDN + static app"]
    E2["Access control<br/>(beta: Cloudflare Access)"]
  end
  subgraph V2["5 · v2 services"]
    A1["API (FastAPI)<br/>accounts, saved lists"]
    A2["Postgres<br/>(India region)"]
    A3["Alerts worker<br/>email / WhatsApp"]
  end
  S1 --> R2
  S2 --> R2
  S3 --> R3
  R1 --> R2 --> R3 --> R4 --> R5
  R5 -->|pass| T1
  R5 -->|pass| T2
  T2 --> E1
  E2 --> E1
  E1 --> U["Users"]
  U --> A1 --> A2
  R5 --> A3
```

## 6. Daily data flow

```mermaid
sequenceDiagram
  participant S as Scheduler
  participant N as NSE archive
  participant V as Results source
  participant P as Pipeline
  participant Q as Quality gates
  participant O as Object storage
  participant C as CDN
  S->>P: Start run (after 19:00 IST)
  P->>N: Fetch bhavcopy (all calendar days)
  P->>V: Fetch new results filings
  P->>P: Adjust splits, compute metrics and stages
  P->>Q: Counts, nulls, ranges, missing sessions
  alt All gates pass
    Q->>O: Publish versioned JSON (as-of date)
    O->>C: Purge cache
  else Any gate fails
    Q->>P: Keep yesterday's data, raise alert
  end
```

## 7. Data layers

| Layer | Content | Format | Retention |
|---|---|---|---|
| Raw | Files exactly as received | CSV / JSON | Full history |
| Clean | Typed, de-duplicated, split-adjusted prices; normalized results | Parquet | Full history |
| Metrics | One row per company per period: derived metrics | Parquet | Full history |
| Published | `jcurve.json`, `universe.json`, model spec, as-of stamp | JSON | Last 30 versions |

## 8. The model

```mermaid
flowchart LR
  S1["1 Working<br/>business"] --> S2["2 Building<br/>capacity"] --> S3["3 Winning<br/>customers"] --> S4["4 Sales<br/>ramping up"] --> S5["5 Profits<br/>speeding up"] --> S6["6 Cash in,<br/>debt down"]
```

- **Placement.** A company sits at the highest step whose test passes. The next step's test is reported as the gap ("0.20 pts short").
- **Checklist.** 9 signs, each labelled measured, estimated or analyst evidence. Bands: Story / Emerging / Strong / Exceptional.
- **Warnings.** Low base, other income, exceptional items, low tax, commodity or inventory gain, core profit lagging.
- **Price check.** Above the 200-day average and in the top 40% for 6-month strength = market noticing. Up 100% or more in a year = extended.
- All thresholds live in `models/jcurve.yaml` and can be changed in the UI.

## 9. Security and compliance

| Area | Control |
|---|---|
| Market data licence | NSE display licence required before public release. Until then, access-controlled beta only. |
| Results data | Licensed API or the user's own export. No scraping of protected sites. |
| User data (v1) | Stays in the user's browser (localStorage). Nothing is sent to a server. |
| User data (v2) | India region, encrypted at rest, minimal personal data, DPDP Act duties. |
| Secrets | None in the repository. CI uses short-lived tokens. |
| Advice regulation | Research tool only. No recommendations or price targets (SEBI RA rules). |

## 10. Operations

| Concern | Approach |
|---|---|
| Freshness | Each payload is stamped with its as-of date; the UI shows it. |
| Failure | A failed gate keeps the previous version live and raises an alert. |
| Monitoring | Run status, uptime check, data-freshness check. |
| Recovery | Rebuild from raw files; versioned published JSON allows instant rollback. |

## 11. Delivery plan

| Phase | Outcome | Gate |
|---|---|---|
| P0, Dec 2026 | MVP: model, prices, UI, user-entered companies | Done locally |
| P1, Jan 2027 | Licensed results source for Nifty 500; corporate-actions feed | Results for 400+ companies |
| P2, Jan 2027 | Scheduled pipeline + CDN hosting behind Access; closed beta | Daily run green 10 days in a row |
| P3, Feb 2027 | Validation against filings; threshold review with experts | Expert sign-off |
| P4, after licence | Public launch; v2 accounts and alerts | NSE licence in place |

## 12. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| No licensed results source | Coverage stays tiny | Vendor decision in P1; user entry meanwhile |
| NSE unadjusted splits | Wrong price signals | Price-band detection now; corporate-actions feed in P1 |
| Model mis-calibration | Wrong steps | Expert review; thresholds in one spec file |
| Licensing breach | Legal | Access-controlled until licensed |
| Over-trust by users | Reputational | Honesty labels, "no data" rules, research-only wording |
