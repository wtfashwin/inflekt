# J-Curve Tracker — Backend Engineering Plan

| | |
|---|---|
| Version | v0.1, draft for review |
| Project start | Friday 4 December 2026 |
| This revision | Sunday 6 December 2026 |

This document maps each area of the backend-engineering landscape to one choice for this project. For each area we pick one tool and say when it is needed. The principle: use the fewest moving parts that keep the system robust.

## Capability map

```mermaid
mindmap
  root((J-Curve Tracker))
    Hosting
      Static CDN: Cloudflare Pages
      Pipeline VM: India region
    Backend
      Python 3.13 pipeline
      FastAPI for v2
    Data
      Parquet + DuckDB history
      Postgres for v2 users
      Object storage for published JSON
    Communication
      Static JSON over HTTPS
      REST API v2
      Email / WhatsApp alerts v2
    Cloud services
      DNS, TLS, CDN: Cloudflare
      Access control: Cloudflare Access
      Secrets: platform secret store
      IaC: Terraform
    Lifecycle
      GitHub + Actions
      pytest, node, Playwright
      Docker for the pipeline
      Monitoring + alerts
```

## Choices by area

| Area | Choice | Phase | Why |
|---|---|---|---|
| **Hosting: static** | Cloudflare Pages | P2 | Free CDN, preview per PR, works with Access |
| **Hosting: compute** | One small India-region VM (e.g. AWS Mumbai or GCP asia-south1) | P2 | Stable Indian IP for NSE downloads; cron |
| **Backend language** | Python 3.13 (pandas, numpy) | P0 | Data work; already built |
| **Backend framework** | FastAPI | v2 | Typed, async, simple; same language as pipeline |
| **ORM** | SQLAlchemy | v2 | Mature, works with Postgres and Alembic migrations |
| **Analytical store** | Parquet files + DuckDB | P1 | No server, fast, open format |
| **Transactional DB** | Postgres (managed, India region) | v2 | Accounts, saved lists, alert subscriptions |
| **Object storage** | Cloudflare R2 | P2 | Versioned published JSON, no egress fees |
| **Cache / queue** | Not needed until alerts; then Redis or a managed queue | v2 | Avoid unused parts |
| **API style** | Static JSON now; REST (OpenAPI) in v2 | P0 / v2 | Simple clients; documented contract |
| **Messaging** | Email via SMTP provider; WhatsApp Business API later | v2 | Alerts after each daily run |
| **CDN** | Cloudflare | P2 | Same vendor as DNS and Access |
| **DNS + TLS** | Cloudflare DNS, automatic certificates | P2 | Managed, no renewals |
| **Identity** | Cloudflare Access (beta); magic-link email sign-in (v2) | P2 / v2 | No passwords to store |
| **Secrets** | GitHub Actions secrets; VM secret manager | P2 | No secrets in the repo |
| **Containers** | Docker image for the pipeline | P2 | Same runtime on laptop, VM and CI |
| **Orchestration** | systemd timer with retries (not Kubernetes) | P2 | One daily job does not need a cluster |
| **IaC** | Terraform for VM, R2, DNS, Access | P2 | Reproducible environments |
| **CI/CD** | GitHub Actions | P0 | Already the code host |
| **Testing** | pytest, node parity scripts, Playwright | P0 / P2 | Unit, parity, browser |
| **Monitoring** | Uptime check + run-status alerts; Grafana or managed logs later | P2 | Know when data is stale |
| **Issues / tasks** | GitHub Issues + Projects | P0 | Next to the code |
| **Load balancing** | Not needed: CDN serves all reads | — | Static architecture |
| **CMS** | Not needed: docs live in the repo | — | — |

## Robustness controls

```mermaid
flowchart TB
  A["Fetch with retries<br/>and cache"] --> B["Validate inputs<br/>(sessions, schema)"]
  B --> C["Compute"]
  C --> D["Quality gates"]
  D -->|pass| E["Publish new version"]
  D -->|fail| F["Keep last good version<br/>+ alert"]
  E --> G["Keep 30 versions<br/>(instant rollback)"]
```

| Failure | Control |
|---|---|
| NSE file late or missing | Retry with backoff, honouring Retry-After; HTML error pages are never cached; run again at 21:00 IST; keep last good version |
| Missing trading session | Build refuses to run (guard in `prices.py`) |
| Bad results row | Rejected with a reason; the rest of the import continues (`fundamentals.py`, `make check-inputs`) |
| Model edit breaks a rule | Model-integrity test fails in CI |
| Browser/Python drift | Parity tests fail in CI |
| CDN or host outage | Static files can be redeployed to any host |
| Data loss | Raw files kept; full rebuild in minutes |

## v2 service sketch

```mermaid
flowchart LR
  U["Browser"] -->|HTTPS| API["FastAPI"]
  API --> PG[("Postgres<br/>India region")]
  RUN["Daily pipeline"] -->|new stages| AL["Alerts worker"]
  AL --> PG
  AL --> EM["Email / WhatsApp"]
```

Tables: `users`, `watchlists`, `watchlist_items`, `alert_rules`, `alert_events`, `audit_log`.
