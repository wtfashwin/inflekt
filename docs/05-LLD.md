# Inflekt — Low-Level Design

| | |
|---|---|
| Document | Low-Level Design (LLD) |
| Version | v0.1, draft for review |
| Project start | Friday 4 December 2026 |
| This revision | Wednesday 9 December 2026 |
| Status | Proposed design. Where a slide says "today", the code already does it. |

How each part of Inflekt is built: intake, the daily run, checks and release, the data model, the app, security and the platform. For the maintainer and anyone who joins.

**How to read this.** Each section is one slide. The title is the claim. One line qualifies it. One diagram shows it. At most two notes follow. "Detail" points to the appendix (`06-LLD-appendix.md`). "Parts" says which of the six parts the slide covers:

**1** Sources and intake · **2** Run and compute · **3** Data layers · **4** Spec, master and control · **5** Site and consumers · **P** Platform

## The design in brief

1. **One pipeline; sources, model and gates are configuration.** A new index, alias, threshold or check is a reviewed file change. A new source adds one adapter and one licence line.
2. **The site shows only released days.** Each release is a folder that never changes; one small pointer file says which is live. A held day changes nothing users see.
3. **Every number names its source; licensed data stays behind access control.** The source travels in the data contract, not in page text. The licence class of each source decides where it may be shown.

## 02 · Six architecture documents, one LLD.

*Each document opens with its own overview, then the detail slides.*

| Document | Covers | Slides |
|---|---|---|
| Solution architecture | Six parts and fifteen steps from NSE file to screen | 03–04 |
| Integration architecture | Sources, arrival, the site contract, new sources | 05–09 |
| Data architecture and data model | The run, release, held days, stop, checks, data model | 10–17 |
| Application architecture | Model spec, two engines, honesty contract, the user's data | 18–21 |
| Security architecture | Trust zones, licence classes, governed change, incidents | 22–26 |
| Infrastructure architecture | Environments, network, recovery | 27–30 |
| Decisions | What the owner needs to decide | 31 |

---

# Solution architecture

## 03 · Fifteen steps from NSE file to a company's step on screen.

*Processing starts at step 3; users see data from step 13.* Parts: 1 2 3 4 5

```mermaid
flowchart TB
  subgraph A[" "]
    direction LR
    s1["1 NSE publishes<br/>prices and lists"] --> s2["2 Results arrive<br/>vendor pull or CSV drop"] --> s3["3 Run starts<br/>schedule, lock"] --> s4["4 Arrival record<br/>URL, sha256, date inside"] --> s5["5 Gate 1<br/>files"]
  end
  subgraph B[" "]
    direction LR
    s6["6 Raw<br/>unchanged, by session"] --> s7["7 Clean prices<br/>typed, split-adjusted"] --> s8["8 Clean results<br/>bad rows quarantined"] --> s9["9 Security master<br/>names, ISIN, sector"] --> s10["10 Metrics<br/>company, price, sector"]
  end
  subgraph C[" "]
    direction LR
    s11["11 Evaluate<br/>step, checklist, warnings"] --> s12["12 Gates and day close<br/>release or hold"] --> s13["13 Release<br/>folder written, pointer moves"] --> s14["14 Edge serves<br/>behind access control"] --> s15["15 Browser evaluates<br/>user's thresholds; notice sent"]
  end
  A --> B --> C
  style s13 fill:#e0e3f5,stroke:#0a1a9a
```

Detail: [B1](06-LLD-appendix.md#b1-parts-and-components), [B6](06-LLD-appendix.md#b6-the-run)

## 04 · Each part zooms into one HLD area.

*Scope, phases and vendor options stay in the HLD.* Parts: all

| Part | Components | | | Detail |
|---|---|---|---|---|
| 1 Sources and intake | NSE archive fetcher | Results adapters and alias map | Hand-made inputs: evidence, analyst calls | B3, B4 |
| 2 Run and compute | Run controller: one entrypoint, task records | Price engine | Metrics and rule engine | B6, B7 |
| 3 Data layers | Raw: files as received | Clean and Metrics: Parquet | Published: releases and pointer | B2, B5 |
| 4 Spec, master and control | Model, gates and sources in YAML | Security master | Run evidence in JSON; secrets | B8, B11 |
| 5 Site and consumers | Static app: `rules.js`, `metrics.js` | User data in the browser | Notices; v2 API and alerts as a seam only | B9, B10, B14 |
| P Platform | Edge: CDN and access control | Runner: a container in India | Environments, CI/CD, recovery | B12, B13 |

Detail: [B1](06-LLD-appendix.md#b1-parts-and-components)

---

# Integration architecture

## 05 · Sources are pulled; the site reads one pointer.

*One agreed contract per source and one for the site.* Parts: 1 5

```mermaid
flowchart LR
  subgraph SRC["Sources, pulled"]
    N["NSE public archive<br/>prices, lists"]
    V["Results vendor<br/>API or export"]
    M["Maintainer CSVs<br/>results, evidence, analyst calls"]
  end
  R["Daily run"]
  subgraph PUB["Published"]
    P["current.json<br/>the pointer"] --> F["releases/ID/<br/>jcurve.json, universe.json"]
  end
  S["The site<br/>browser"]
  N --> R
  V --> R
  M --> R
  R --> PUB
  PUB --> S
  R -.-> O["Run notice<br/>to the maintainer"]
  R -.-> E["Release event file<br/>for v2 alerts"]
```

- A new source is configuration plus one adapter (slide 09).

Detail: slides 06–09

## 06 · A trading day is one price file; results come as a snapshot.

*Every source lands in a canonical shape before anything is computed.* Parts: 1

| Source | One delivery is | Key | Checked on arrival |
|---|---|---|---|
| NSE prices | `sec_bhavdata_full_DDMMYYYY.csv`, 15 columns, 2,953 to 3,601 rows | SYMBOL and the DATE1 inside the file | Not HTML, header, one DATE1, row band |
| NSE reference | `EQUITY_L.csv` and 8 index lists, kept by fetch date | SYMBOL, ISIN | Header; row count against the last copy |
| Results | CSV, one row per company-period, ₹ crore. Columns in `templates/results_snapshot.csv`; other names through `models/import_aliases.yaml` | Symbol and period | Symbol present, numbers parse, no duplicate, period parses |
| Evidence and analyst calls | Maintainer CSV: yes or no, with a note and a source | Symbol | Yes or no only; source text present |

- Today every results row has a blank `results_date`, and reference files are overwritten on each fetch, so rename history is lost.

Detail: [B3](06-LLD-appendix.md#b3-sources-and-delivery-contracts)

## 07 · The date inside the file starts a day.

*The run pulls on a schedule; a release is known by its content, so a repeat changes nothing.* Parts: 1 2

```mermaid
flowchart LR
  T["Schedule fires"] --> G["GET the file for each day<br/>since the last released session"]
  G --> A1["File holds its own date"] --> A2["SESSION arrived"]
  G --> B1["File holds an earlier date"] --> B2["NO SESSION that day"]
  G --> C1["404"] --> C2["Nothing yet: WAITING"]
  A2 --> REC["Arrival record<br/>one per file"]
  B2 --> REC
  C2 -.-> AL["Notice after the cut-off"]
  REC --> RUN["Compute"] --> H{"Content hash<br/>same as live?"}
  H -->|yes| NOP["Nothing new: no release"]
  H -->|no| REL["Candidate release"]
```

- Checked on the local cache: 82 of 395 price files are named for a non-session day and hold the previous session (64 Sundays, 18 holidays). Two real Sunday sessions exist, 1 February and 8 November 2026.
- The next session's PREV_CLOSE chain is the final proof that no day was skipped (today: `pipeline/prices.py:77-86`).

Detail: [B4](06-LLD-appendix.md#b4-arrival-run-key-and-repeats)

## 08 · The site reads the pointer, then one release.

*Both data files always come from the same release.* Parts: 3 5

```mermaid
sequenceDiagram
  participant B as Browser
  participant E as Edge
  participant S as Published bucket
  B->>E: GET /data/current.json, always revalidated
  E->>S: read pointer
  S-->>B: release id, status, schema, file paths and hashes
  B->>E: GET /data/releases/ID/jcurve.json and universe.json
  S-->>B: files that never change, cached for a year
  B->>B: check schema and status, self-check, render
```

- Adding a field is a minor version. Renaming or removing one is a major version; the app supports the current and the previous major during a switch.
- Today the two files are replaced one after the other (`pipeline/build.py:185`, `:194-197`), so a reader can get a new one with an old one.

Detail: [B9](06-LLD-appendix.md#b9-site-contract)

## 09 · A new source is one adapter and one licence line.

*No pipeline change; the licence is checked first.* Parts: 1 4

```mermaid
flowchart TB
  subgraph A[" "]
    direction LR
    o1["1 Licence check<br/>store, show, redistribute?"] --> o2["2 Line in sources.yaml<br/>id, kind, licence class, label, priority"] --> o3["3 Adapter<br/>to canonical rows, plus aliases"] --> o4["4 Synthetic fixture<br/>and tests"] --> o5["5 Dry run report<br/>unmapped columns, rejected rows, coverage"]
  end
  subgraph B[" "]
    direction LR
    o6["6 Reconcile<br/>overlap with the existing source"] --> o7["7 On in beta"] --> o8["8 Ten clean days"] --> o9["9 On in production"]
  end
  A --> B
  style o1 fill:#e0e3f5,stroke:#0a1a9a
```

- A new index list or column alias is one line of configuration and needs no adapter.

Detail: [B3](06-LLD-appendix.md#b3-sources-and-delivery-contracts)

---

# Data architecture and data model

## 10 · Released data only, from Raw to the screen.

*Checks at every layer, a pointer, held days and a stop.* Parts: 2 3

```mermaid
flowchart LR
  RAW["Raw<br/>files as received"] --> CL["Clean<br/>typed, adjusted; Gates 1 and 2"] --> ME["Metrics<br/>derived; Gate 3"] --> PU["Published<br/>release folders"] --> PT["Pointer<br/>current.json"] --> SI["Site<br/>released data only"]
  CL -.-> Q["Quarantine<br/>rule id and reason"]
  ME -.-> HD["Held day<br/>previous release stays"]
  SW["Stop switch"] -.-> PT
```

Detail: slides 11–17

## 11 · One run processes every trading day.

*One Python entrypoint, fourteen tasks, then release or hold. Most tasks already exist as functions.* Parts: 2

| # | Task | Reuses today's code |
|---|---|---|
| 1 | `start_run`: lock, run record, read the switch | new |
| 2 | `check_config`: model, gates, sources | `check_model` (`pipeline/model_check.py:30`) |
| 3 | `fetch_reference` | `cmd_ref` (`pipeline/fetch_nse_archives.py:119`) |
| 4 | `fetch_prices` | `cmd_bhav`, `fetch`, `cached_bhav_ok` |
| 5 | `fetch_results` | `read_csv` (`pipeline/fundamentals.py:70`); vendor adapter new |
| 6 | `verify_arrivals`: Gate 1 | new; reads the date from DATE1 |
| 7 | `store_raw` by session date | new layout |
| 8 | `clean_prices` | `load_bhav` (`pipeline/prices.py:50`) |
| 9 | `adjust_prices` | `adjust` (`pipeline/prices.py:72`) |
| 10 | `clean_results`, quarantine | `load_snapshots` (`pipeline/fundamentals.py:114`) |
| 11 | `build_master` | logic at `pipeline/build.py:97-103` |
| 12 | `derive_metrics` | `derive` (`pipeline/metrics.py:69`), `price_metrics` (`pipeline/prices.py:104`) |
| 13 | `evaluate` | `evaluate` (`pipeline/rules.py:130`) |
| 14 | `run_gates`: Gates 2 and 3, day close | `gate` (`pipeline/build.py:68`) plus new |
| → | `release` or `hold` | `write_atomic` (`pipeline/build.py:54`) |

- Each task reads files and writes files, so a failed run resumes from the failed task.

Detail: [B6](06-LLD-appendix.md#b6-the-run)

## 12 · A clean day is live the same evening.

*All times are IST and proposed; they are tuned from recorded arrival times after 20 sessions.* Parts: 2

```mermaid
flowchart LR
  A["19:15<br/>first run; a clean day releases at once"] --> B["19:45 to 23:15<br/>retry every 30 minutes while WAITING"] --> D["07:30 next day<br/>catch-up run before the market opens"] --> E["Any time<br/>manual run for a corrected input"]
  B -.-> C["21:00<br/>at-risk notice if today is not released"]
```

- Today nothing checks freshness: the build of 8 December published prices of 4 December with no warning.
- All session dates are IST. Today the fetcher uses the machine's local date (`pipeline/fetch_nse_archives.py:98`, `:134`), which shifts on a UTC server.

Detail: [B6](06-LLD-appendix.md#b6-the-run)

## 13 · The pointer moves only after every gate passes.

*Release is automatic on a clean day, repeatable, and reversible in one step.* Parts: 2 3

```mermaid
flowchart LR
  r1["1 Release record<br/>id, RELEASING, input and model hashes"] --> r2["2 Smoke check<br/>schema; browser = Python; counts"] --> r3["3 Write folder<br/>read back, compare hash"] --> r4["4 Move pointer<br/>only if it still names the expected release"] --> r5["5 Commit<br/>RELEASED, notice, heartbeat"]
  r3 -.->|fails| h["Pointer untouched<br/>day HELD"]
  r4 -.->|fails| h
  style r4 fill:#e0e3f5,stroke:#0a1a9a
```

- A repeat with the same release id changes nothing. Rollback is the pointer moved back to an earlier id.
- Each release is a whole snapshot, so a later clean day supersedes a held one.

Detail: [B8](06-LLD-appendix.md#b8-release-hold-and-stop)

## 14 · A held day changes nothing the user sees.

*It leaves hold by a corrected input, or by an accept with a written reason.* Parts: 2 3

```mermaid
stateDiagram-v2
  [*] --> EXPECTED
  EXPECTED --> ARRIVED: file holds its own date
  EXPECTED --> WAITING: past cut-off, no file
  WAITING --> ARRIVED: file arrives
  WAITING --> NO_SESSION: file shows an earlier date, or the next session proves no gap
  ARRIVED --> EVALUATING
  EVALUATING --> RELEASED: every blocking check passed or accepted
  EVALUATING --> HELD: a blocking check failed
  HELD --> EVALUATING: corrected input
  HELD --> RELEASED: accept with reason, soft gates only
  HELD --> SUPERSEDED: a later day is released
  RELEASED --> RESTATED: corrected input after release
  RELEASED --> WITHDRAWN: release pulled
```

- **Cannot be accepted:** config integrity failure · skipped session in the price chain · empty, HTML or wrong-header file · NaN, Infinity or schema-invalid payload · browser and Python disagree on any company · a field from a source not cleared for display.
- **Can be accepted with a reason:** coverage drop · step drift · fewer analyst-call matches · fewer companies with results. Today `--force` waves all of these through at once and records nothing (`pipeline/build.py:179`).

Detail: [B8](06-LLD-appendix.md#b8-release-hold-and-stop)

## 15 · A stop takes effect on the next page load.

*Three states, enforced at four points, without waiting for a deploy.* Parts: 2 3 5

```mermaid
flowchart LR
  SW["Switch<br/>ACTIVE, PAUSED or STOPPED"] --> P1["Run start<br/>reads the switch first"]
  SW --> P2["Release step<br/>reads it again before the pointer moves"]
  SW --> P3["Pointer status<br/>the page checks it on every load"]
  SW --> P4["Edge rule on /data/*<br/>second layer; also covers cached files"]
```

- PAUSED: runs continue, nothing is released, the site keeps the last release. STOPPED: the site shows "data withdrawn" and no market data.
- One source can be suspended in `models/sources.yaml`; releases that contain it are withdrawn.

Detail: [B8](06-LLD-appendix.md#b8-release-hold-and-stop)

## 16 · Every layer checks before release.

*A check blocks or warns. Rules are data, not code.* Parts: 2 3

```mermaid
flowchart LR
  g1["Arrival · Gate 1<br/>not HTML, header, one date inside, row band"] --> g2["Clean prices · Gate 2<br/>no skipped session, coverage"] --> g3["Clean results · Gate 2<br/>symbol, numbers, one period, no duplicate"] --> g4["Metrics and steps · Gate 3<br/>no NaN, drift, analyst calls, browser = Python"] --> g5["Day close<br/>sources present, counts reconcile, fresh"] --> g6["Release rule<br/>every blocking result passed or accepted"]
  g1 -.-> f1["File refused<br/>day waits"]
  g2 -.-> f2["Day held"]
  g3 -.-> f3["Rows quarantined<br/>with rule id"]
  g4 -.-> f4["Day held"]
  g5 -.-> f5["Day held; notice"]
  g6 -.-> f6["Nothing released"]
```

- Three levels: hard block (no override), soft block (can be accepted with a reason), warn (recorded). Thresholds live in `models/gates.yaml`.
- Today twelve of the checks exist in code, some in part (list in appendix B17.2, catalogue in B7). Three more are promised in `docs/03` but not built: coverage within 5%, step drift within 10%, freshness.

Detail: [B7](06-LLD-appendix.md#b7-gate-catalogue)

## 17 · Twelve entities; the company-quarter is the centre.

*The reading follows a company through its quarters. History is append-only.* Parts: 3 4

```mermaid
erDiagram
  SECURITY ||--o{ PRICE_BAR : "has one per session"
  SECURITY ||--o{ RESULTS_QUARTER : "reports"
  SECURITY ||--o{ CORPORATE_ACTION : "undergoes"
  SECURITY ||--o{ EVIDENCE : "has"
  SECURITY ||--o{ ANALYST_CALL : "is placed by"
  SECURITY ||--o{ EVALUATION : "is read as"
  SECURITY }o--|| SECTOR : "belongs to"
  SECURITY ||--o{ INDEX_MEMBERSHIP : "is listed in"
  SESSION ||--o{ PRICE_BAR : "dates"
  RELEASE ||--o{ EVALUATION : "contains"
  MODEL_VERSION ||--o{ EVALUATION : "judged by"
  RESULTS_QUARTER ||--o{ EVALUATION : "feeds"
```

- Joined by an internal `security_id`. Symbol and ISIN are attributes with history, because both can change.
- The q0, q1, q4, q5 snapshot the rules read becomes a view over absolute periods. `derive` stays as it is, and any past day can be rebuilt as it was known then.

Detail: [B2](06-LLD-appendix.md#b2-data-model)

---

# Application architecture

## 18 · One spec, two engines, checked on every release.

*The Python result is the record; the browser result is the view.* Parts: 4 5

```mermaid
flowchart LR
  Y["models/jcurve.yaml<br/>21 thresholds, 43 metrics, 6 steps, 9 signs, 6 warnings"] --> PY["pipeline/rules.py<br/>the record: gates, history, alerts"]
  Y --> JS["web/rules.js<br/>the view: live thresholds, the user's numbers"]
  PY --> PC["Parity<br/>CI: 6,000 random cases<br/>Release: every company"]
  JS --> PC
  PC --> REL["Release carries<br/>model version and spec hash"]
```

- Today parity compares 11 summary keys (`tests/test_parity.py:16`), not the per-test results the drawer shows. The release check covers those too.
- A changed spec hash with an unchanged version fails CI.

Detail: [B10](06-LLD-appendix.md#b10-application)

## 19 · The browser only evaluates.

*No build step, no third-party script, no call beyond its own origin.* Parts: 5

```mermaid
flowchart LR
  a["Load pointer"] --> b["Check contract<br/>schema, status"] --> c["Load the release"] --> d["Self-check<br/>browser at defaults = build result"] --> e["Merge the user's companies and evidence"] --> f["Evaluate<br/>with the user's thresholds"] --> g["Render"]
  b -.->|unreadable or STOPPED| x["Plain message<br/>no market data"]
  d -.->|differs| y["Banner: page and data do not match; reload"]
```

- The self-check catches a page and data that do not match. Today the page recomputes every step and never reads the build's result (`companies[].py`), so nothing would catch it.

Detail: [B10](06-LLD-appendix.md#b10-application)

## 20 · Every number names its source; a gap stays a gap.

*Labels are built from the data contract, not typed into the page.* Parts: 4 5

```mermaid
flowchart LR
  SY["models/sources.yaml<br/>id, label, kind, verified, licence class"] --> PL["Payload<br/>sources list; per company: field group to source id"]
  PL --> L1["Label beside each number"]
  PL --> L2["What is real here<br/>sources and dates, rejected rows, accepted exceptions, what is missing"]
  PL --> L3["No data<br/>shown as no data, never a pass"]
```

- Today the source text is fixed in the page (`web/app.js:250`, `318`, `604`, `607`), and `meta.rejected_rows`, `meta.warnings` and `meta.inputs` are never shown.
- Sector is known for 747 of 2,629 stocks; the box says so. If the price date is more than one working day old, the page says that too.

Detail: [B10](06-LLD-appendix.md#b10-application)

## 21 · Your numbers stay in your browser.

*Saved under versioned keys; a file export is the backup and the v2 seam.* Parts: 5

```mermaid
flowchart LR
  LS["Browser storage<br/>jcurve.mine.v1, jcurve.evidence.v1"] -->|Download my companies| FI["JSON file<br/>with a schema version"]
  FI -->|Load a file| LS
  FI -.->|later| V2["v2 account<br/>same file accepted"]
```

- Saved data is tied to the site address. Moving from the tunnel to a real address loses it without an export.
- The page may talk only to its own origin, so typed numbers cannot leave.

Detail: [B10](06-LLD-appendix.md#b10-application), [B14](06-LLD-appendix.md#b14-v2-seams)

---

# Security architecture

## 22 · Six trust zones; every change leaves a record.

*Licensed data stays private; one maintainer cannot skip the checks.* Parts: all

| Topic | Rule | Slide |
|---|---|---|
| Zones | One public door, the edge. The runner has no inbound port. Stores are private except through the edge. | 23 |
| Data | Each source carries a licence class. The build refuses a release that breaks it. | 24 |
| Change | Every governed change is a pull request that passes machine checks. Exceptions are written down and shown. | 25 |
| Incidents | Data faults hold the day. Licence and security faults stop the site. | 26 |

Detail: slides 23–26

## 23 · One public door: the edge.

*Every arrow crosses an authenticated, logged control.* Parts: P

```mermaid
flowchart LR
  subgraph Z0["Z0 Outside: trusted for nothing"]
    U["Browsers"]
    NS["NSE archive"]
    VD["Results vendor"]
  end
  subgraph Z1["Z1 Edge"]
    ED["TLS, access control, headers<br/>serves files only"]
  end
  subgraph Z2["Z2 Runner"]
    RN["Pipeline container<br/>no inbound port"]
  end
  subgraph Z3["Z3 Stores"]
    PB["published"]
    PR["raw, lake, control<br/>private"]
  end
  Z4["Z4 Secrets<br/>vendor key, bucket tokens, deploy token"]
  Z5["Z5 Admin<br/>GitHub, consoles with MFA; changes by PR and CI"]
  U --> ED --> PB
  RN --> NS
  RN --> VD
  RN --> PR
  RN --> PB
  Z4 -.-> RN
  Z5 -.-> ED
  Z5 -.-> RN
```

- Downloads are parsed as hostile input; values are escaped before they reach the page (today: `esc` at `web/app.js:7`).

Detail: [B11](06-LLD-appendix.md#b11-security)

## 24 · The licence decides what may be shown.

*Each source carries a class; the build refuses a release that breaks it.* Parts: 3 4

| Class | What | Rule |
|---|---|---|
| A · Never commit, never publish | Secrets; raw vendor files that forbid redistribution; personal data (none in v1) | Release refused; file quarantined |
| B · Private until licensed | NSE-derived prices and price metrics | Behind access control only; public after the NSE display licence |
| C · Publish as derived readings | Metrics, steps and checklist from a source cleared for display | Each carries a source id and an as-of date |
| D · The user's own | Numbers and evidence typed in the browser | Stay in the browser; export is the user's act |
| E · Open | Code, model spec, docs | The repo is public; market and results data stay out of git (`.gitignore:5-6`) |

- Whether a closed beta counts as display under NSE terms is a question for NSE or counsel (decision Q-19).

Detail: [B11](06-LLD-appendix.md#b11-security)

## 25 · One maintainer, so the machine holds the second key.

*Nothing reaches `main` or the pointer without passing checks; exceptions are written down and shown.* Parts: 4 P

```mermaid
flowchart LR
  c1["Change proposed<br/>pull request"] --> c2["Machine checks<br/>tests, parity, config integrity, secret scan"] --> c3["Merge"] --> c4["Apply<br/>deploy or next run"] --> c5["Record<br/>commit, run record, release record"]
  ex["Accept a soft gate<br/>reason written, shown on the site"] --> c5
  st["Emergency stop<br/>at once, reason recorded"] --> c5
```

- Governed: model spec · gate thresholds · sources and licence classes · aliases · access list · secrets · stop and resume · accepting a soft gate.
- The repo is public, so GitHub allows branch protection on `main`, but it is not turned on yet (decision Q-16). When a second person joins, their approval becomes required on `models/`, `.github/` and `infra/`.

Detail: [B11](06-LLD-appendix.md#b11-security), [B13](06-LLD-appendix.md#b13-delivery-pipeline)

## 26 · Data faults hold the day; licence and security faults stop the site.

*Support is best effort; the system fails safe.* Parts: all

```mermaid
flowchart LR
  i1["1 Detect<br/>gate failure, missed heartbeat, stale pointer, secret alert, vendor or NSE notice"] --> i2["2 Triage<br/>maintainer"] --> i3["3 Contain<br/>hold is automatic; stop for licence or security"] --> i4["4 Tell<br/>notice on the site; vendor or NSE; counsel on any legal notice"] --> i5["5 Recover<br/>corrected data, resume, note in the record"]
```

- Severity 1: wrong data live, or a licence or security exposure. Stop or roll back at once. Severity 2: a day held, or data stale by more than one session. Next working window. Severity 3: warnings. Weekly review.

Detail: [B11](06-LLD-appendix.md#b11-security)

---

# Infrastructure architecture

## 27 · Edge worldwide, runner in India, storage is the record.

*Three places, four buckets, and no server to keep alive for users.* Parts: P

```mermaid
flowchart LR
  GH["GitHub<br/>code, CI, site deploy"] --> EDGE["Edge, worldwide<br/>site files and /data/*"]
  RUN["Runner, India<br/>container on a schedule"] --> ST["Stores<br/>raw, lake, published, control"]
  ST --> EDGE
  EDGE --> USERS["Users"]
  LAP["Laptop<br/>standby runner"] -.-> ST
```

Detail: slides 28–30

## 28 · Every environment stands alone.

*One site build is promoted unchanged; the data each may hold differs.* Parts: P

| Environment | Site | Data | Who |
|---|---|---|---|
| Local | `make serve` | Real, in `data/` | Maintainer |
| Preview | A URL per pull request | Synthetic sample, labelled as sample | Reviewers |
| Beta | Behind an allow-list | Real daily releases | Invited users |
| Production | Public, after the NSE licence | Real daily releases; display-cleared sources only | Everyone |

- Preview links never carry licensed data. Each environment has its own buckets, pointer and tokens.

Detail: [B12](06-LLD-appendix.md#b12-infrastructure)

## 29 · The runner has no inbound door.

*Users reach only the edge; the runner only calls out.* Parts: P

```mermaid
flowchart LR
  US["Users"] -->|HTTPS| EG["Edge<br/>site files and /data/* on one origin"]
  EG --> PBK["published bucket"]
  RNR["Runner<br/>no inbound"] -->|outbound allow-list| NSE["NSE public archive"]
  RNR --> VEN["Results vendor"]
  RNR --> BKT["Buckets"]
  RNR --> NOT["Notifier and heartbeat"]
  CI["CI"] --> EG
  CI --> PRV["Preview bucket only"]
  API["v2 API, later<br/>/api/* behind the same edge"] -.-> EG
```

- Site and data share one origin, so the page needs no cross-origin setup and can be held to `connect-src 'self'`.

Detail: [B12](06-LLD-appendix.md#b12-infrastructure)

## 30 · Any machine can rebuild the site from Raw.

*The record is git plus four stores; everything else is rebuilt.* Parts: 3 P

```mermaid
flowchart LR
  subgraph REC["The record: backed up"]
    G["git<br/>code, model, config"]
    RW["raw bucket"]
    HM["hand-made inputs<br/>versioned"]
    CT["control records"]
  end
  subgraph REB["Rebuilt from the record"]
    C2["Clean"] --> M2["Metrics"] --> P2["Published"]
  end
  REC --> REB
  SB["Standby runner: the laptop<br/>same container, same buckets"] -.-> REB
```

- Proposed targets: no released day lost · site back within 1 hour · runner back within 4 hours · full rebuild within 30 minutes.
- Today the hand-made inputs exist only on one laptop (`.gitignore:5`). `make backup-inputs` (`Makefile:16-17`) copies them to `~/Backups/inflekt`, which is on the same laptop. The off-laptop home is Q-10.

Detail: [B12](06-LLD-appendix.md#b12-infrastructure)

---

# Decisions

## 31 · What the owner needs to decide.

*Each item carries a recommendation. Dates are proposed.*

| # | Decision | Recommendation | Decide by |
|---|---|---|---|
| Q-01 | Results vendor (DR-08) | A commercial API with display rights for the product; Screener export for private research only | 15 Jan 2027 |
| Q-02 | Corporate-actions source | NSE's daily corporate-action file if it is on the public archive (to verify); else the results vendor's feed | 15 Jan 2027 |
| Q-03 | Edge host (DR-10, DR-22) | Cloudflare: one Worker with static assets and a bucket binding, behind Access | 15 Jan 2027 |
| Q-04 | Where the runner runs (DR-11, DR-21) | A container on a schedule in Mumbai; managed job or VM decided by a 5-day fetch trial | 15 Jan 2027 |
| Q-05 | Release target time | 20:00 IST as a target, not a promise, until arrival times are measured | After 20 recorded sessions |
| Q-06 | Soft-gate thresholds | Keep 5% coverage, 10% drift, 50% results count | Review after 30 sessions |
| Q-07 | Show accepted exceptions to users | Yes, in "What is real here" | With the gate work |
| Q-08 | Preview data | Synthetic sample only | With the CI work |
| Q-09 | Retention | Raw and control for good; 30 releases hot, then one per month | 15 Jan 2027 |
| Q-10 | Home for hand-made inputs | A private, versioned bucket | Before the runner moves off the laptop |
| Q-11 | Data files in git history | The repo is public (DR-26): rewrite history without the data files, force-push, and ask GitHub Support to purge the old pull-request refs | Now |
| Q-12 | Holiday list | Keep a small file, used for notices only | With the run work |
| Q-13 | Sector for the 72% of stocks with none | Leave as "no data" until a licensed classification is chosen | Feb 2027 |
| Q-14 | Notice channel and heartbeat service | Email plus one chat channel; an outside heartbeat check | With the run work |
| Q-15 | Browser checks file hashes from the pointer | On | With the pointer work |
| Q-16 | Enforcing checks on `main`, and a second approver | Protect `main` with the CI job required; the free plan allows it because the repo is public. Name a second approver before public launch | 15 Jan 2027 |
| Q-17 | Public launch gate | NSE licence, expert sign-off (P3), counsel's view on research-tool wording | Before P4 |
| Q-18 | v2 scope and timing (DR-12) | After the licence; seams only until then | Feb 2027 |
| Q-19 | Closed beta under NSE terms | Ask NSE or counsel whether invited-user access needs a licence; until then keep the allow-list to people working on the product | Before beta |
| Q-20 | How the fetcher names itself | Today it sends a browser string (`pipeline/fetch_nse_archives.py:23-26`). Test an honest product name in the fetch trial; if the archive refuses it, treat that as a reason to license a feed | With the fetch trial |
| Q-21 | When hand-entered evidence expires | After two results periods it shows as "not known" | With the results work |

**What happens next.** The owner answers each item; the answers go into the decision register (`02-architecture-and-decisions.md`) and this design.

Detail: [B15 build order](06-LLD-appendix.md#b15-build-order), [B17 findings](06-LLD-appendix.md#b17-findings-in-todays-code)
