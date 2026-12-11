# Inflekt — Architecture and Decisions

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
| DR-14 | Releases are folders that never change, with one pointer file | Proposed | Maintainer | 15 Jan 2027 |
| DR-15 | One run entrypoint with a record per run; no orchestrator | Proposed | Maintainer | 15 Jan 2027 |
| DR-16 | Gates as data in three levels; a soft gate is accepted one at a time, with a reason | Proposed | Maintainer | 15 Jan 2027 |
| DR-17 | Results stored per company-period, append-only | Proposed | Maintainer | 15 Jan 2027 |
| DR-18 | Internal security id; symbol and ISIN kept as history | Proposed | Maintainer | 15 Jan 2027 |
| DR-19 | Source registry with a licence class; the source travels in the payload | Proposed | Owner | 15 Jan 2027 |
| DR-20 | The Python result is the record; the page checks itself against it | Proposed | Maintainer | 15 Jan 2027 |
| DR-21 | The runner is a container that keeps no state; a fetch trial decides where it runs | Proposed | Maintainer | 15 Jan 2027 |
| DR-22 | Edge: one Cloudflare Worker serves the site and `/data/*` on one origin | Proposed | Owner | 15 Jan 2027 |
| DR-23 | Preview deployments carry synthetic sample data only | Proposed | Owner | 15 Jan 2027 |
| DR-24 | One maintainer: CI holds the second key | Proposed | Owner | 15 Jan 2027 |
| DR-25 | A file export backs up the user's browser data and is the v2 seam | Proposed | Maintainer | Feb 2027 |
| DR-26 | The repo stays public; market and results data stay out of git and out of its history | Accepted | Owner | 11 Dec 2026 |

DR-14 to DR-25 come from the low-level design (`05-LLD.md`), written on 9 December 2026. Its open decisions, Q-01 to Q-21, are listed on slide 31 of that document. DR-26 is the owner's answer on repo visibility and Q-11, given on 11 December 2026.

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

### DR-14 Release folders and a pointer (proposed)
- **Decision:** Each release is written to its own folder and never changed. `current.json` names the live release and moves only after every blocking check passes, by a compare-and-swap write.
- **Why:** Today the two site files are replaced one after the other (`pipeline/build.py:185`, `:194-197`), so a reader can load a mismatched pair. A pointer also gives rollback and stop without a deploy.
- **Rejected:** Overwrite in place (the current gap). Site and data in one deploy: four hops and three vendors on the daily path, and the runner would need a token that can deploy site code.

### DR-15 One run entrypoint (proposed)
- **Decision:** `python -m pipeline.run` runs the tasks in order and writes one JSON record per run. A scheduler starts it.
- **Why:** There is one daily job. An orchestrator would be a second thing to keep alive.
- **Rejected:** Airflow or Dagster. Make as the orchestrator: no record of what ran. A CI workflow as the scheduler: kept as a fallback.

### DR-16 Gates as data (proposed)
- **Decision:** Checks live in `models/gates.yaml`, each with a level: hard block, soft block or warn. A soft block is accepted one gate at a time with a written reason, which is recorded and shown on the site.
- **Why:** `--force` overrides every soft gate at once and records nothing (`pipeline/build.py:179`).
- **Consequence:** Hard gates have no override.

### DR-17 Results per company-period (proposed)
- **Decision:** Store one row per company, fiscal period, source and time first seen. Never update a row. The q0, q1, q4, q5 snapshot the rules read is a view over these rows.
- **Why:** "Latest quarter" moves every quarter, so the current wide row cannot hold history. Merging today ignores the period (`pipeline/fundamentals.py:128-129`).
- **Consequence:** Any past day can be rebuilt as it was known then, which honest back-tests need.

### DR-18 Internal security id (proposed)
- **Decision:** Join on an internal `security_id`. Keep symbol and ISIN as attributes with start and end dates.
- **Why:** Symbols change on renames and ISINs change on face-value splits. Today everything joins on SYMBOL (`pipeline/build.py:97-103`).
- **Refines:** The HLD's ISIN-keyed security master.

### DR-19 Source registry (proposed)
- **Decision:** `models/sources.yaml` lists each source with an id, the label users see, its kind, whether it is verified, and a licence class. The payload carries the list and, per company, which source each field group came from. The build refuses a release that contains a field from a source not cleared for that environment.
- **Why:** DR-13 asks for a source on every number. Today the label text is fixed in the page (`web/app.js:250`, `318`, `604`, `607`), and only one `source` per company survives a merge (`pipeline/fundamentals.py:109`).

### DR-20 Record and view (proposed)
- **Decision:** The Python result in the payload is the record, used by gates, history and alerts. The browser result is the view. On load the page compares its own result at default thresholds with the record and shows a banner if they differ.
- **Why:** Code and data ship separately, and today the page never reads the record.
- **Refines:** DR-02.

### DR-21 Stateless runner (proposed)
- **Decision:** The pipeline runs as a container that keeps no state; all state is in the buckets. Try a managed container job in Mumbai first, then a small VM, then the maintainer's machine. A five-day fetch trial decides.
- **Why:** It is not known whether the NSE archive serves datacentre addresses. A runner with no state can move in minutes, and the laptop becomes the standby.
- **Refines:** DR-11.

### DR-22 Edge on one origin (proposed)
- **Decision:** One Cloudflare Worker serves the static site and `/data/*` from the published bucket, behind Access.
- **Why:** One origin needs no cross-origin setup, one access policy and a strict content policy. Cloudflare now recommends Workers with static assets over Pages for new projects.
- **Refines:** DR-10.

### DR-23 Synthetic preview data (proposed)
- **Decision:** Preview deployments use a small synthetic release, labelled as sample data. Real data appears only in beta and production.
- **Why:** A preview link must never carry licensed data. The same fixture lets CI run the checks that stopped when data left git.

### DR-24 The machine holds the second key (proposed)
- **Decision:** Every governed change is a pull request that must pass CI before it merges. When a second person joins, their approval becomes required on `models/`, `.github/` and `infra/`.
- **Blocker:** none now. The repo is public, so GitHub allows branch protection on `main`. It is not turned on yet (Q-16).

### DR-25 Browser data export (proposed)
- **Decision:** The site offers "Download my companies" and "Load a file": a JSON file with a schema version.
- **Why:** Saved data is tied to the site address and is lost when the address changes. The same file is what v2 accounts will accept.
- **Refines:** DR-09.

### DR-26 Public repo, no data in history
- **Decision:** The GitHub repo stays public. Market and results data stay out of git (`.gitignore:5-6`) and are removed from its history.
- **Why:** On 11 December 2026 the repo was found to be public. Old commits still held site data built from NSE prices, and the analyst calls. Licence class B keeps NSE-derived data private until the NSE licence (slide 24).
- **Consequence:** History is rewritten without the data files and force-pushed, and GitHub Support is asked to purge the old pull-request refs. Branch protection on `main` is now possible (Q-16). Answers Q-11.
