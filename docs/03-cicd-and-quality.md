# J-Curve Tracker — CI/CD and Quality

| | |
|---|---|
| Version | v0.1, draft for review |
| Project start | Friday 4 December 2026 |
| This revision | Sunday 6 December 2026 |

**Summary:** two environment branches, one build artifact, and gated publishing of data.

## Environments

| Environment | Purpose | Data | Users |
|---|---|---|---|
| Local | Develop and test | Real prices, sample results | Maintainer |
| Preview | Every pull request gets a preview URL | Same as last published | Reviewers |
| Beta | Closed feedback | Published daily data | Invited users (Access allow-list) |
| Production | Public | Published daily data | Everyone (after licence) |

## Branch and release model

```mermaid
flowchart LR
  F["feature/*"] -->|PR + checks| D["dev"]
  D -->|preview deploy| P["Preview URL"]
  D -->|PR + approval| M["main"]
  M -->|deploy| B["Beta / Production"]
```

| Stage | Entry | Checks | Approval |
|---|---|---|---|
| feature → dev | Pull request | Lint, unit tests, parity tests, model integrity, build on sample data | 1 reviewer |
| dev → main | Pull request | All of the above plus browser smoke test (Playwright) | Maintainer |
| main → deploy | Merge | Upload the same built site; no rebuild per environment | Automatic |

## Code checks (CI)

```mermaid
flowchart LR
  A["Lint<br/>ruff, eslint"] --> B["pytest<br/>rules, metrics, prices, model"]
  B --> C["Parity<br/>node vs python, 6,000 cases"]
  C --> D["Build on fixture data"]
  D --> E["Browser smoke<br/>load, filter, check a company"]
  E --> F["Deploy preview"]
```

| Check | Tool | Fails the build when |
|---|---|---|
| Model integrity | `tests/test_model.py` | A rule names an unknown metric or param, or YAML keys are malformed |
| Rule semantics | `tests/test_rules.py` | Three-state logic, near-miss or placement changes unexpectedly |
| Report reproduction | `tests/test_rules.py` | Any of the 4 report companies changes step or status |
| Metric derivations | `tests/test_metrics.py` | Growth, margins, core profit or net debt are wrong |
| Price adjustment | `tests/test_prices.py` | Split detection, missing-session guard or crash handling breaks |
| Engine parity | `tests/test_parity.py` | Browser and Python disagree on any random case |
| Secrets | gitleaks | A key or token is committed |

## Data checks (daily run)

Publishing is blocked, and yesterday's data stays live, if any gate fails.

| Gate | Rule |
|---|---|
| Session completeness | No missing trading day. More than 20% of stocks showing a price gap on one date stops the run. |
| Coverage | Priced universe within 5% of the previous day |
| Values | No NaN or Infinity in published JSON; percentages within sane bounds |
| Freshness | Prices as-of date equals the latest trading day |
| Results import | Every unmapped column is reported; rows without a symbol are rejected |
| Stage drift | More than 10% of companies changing step in one day needs review |

## Quality standards

- Every model change updates `models/jcurve.yaml` and its tests in the same pull request.
- No fabricated or placeholder data in published files; missing data is null.
- Every user-visible number shows its source and as-of date.
- Accessibility: keyboard navigation, focus states, reduced-motion support.
