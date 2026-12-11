# Inflekt — Low-Level Design, appendix

| | |
|---|---|
| Document | Low-Level Design (LLD), appendix |
| Version | v0.1, draft for review |
| Project start | Friday 4 December 2026 |
| This revision | Friday 11 December 2026 |
| Status | Proposed design. Where a section says "today", the code already does it, and the file and line are given. |

The detail behind the slides in [05-LLD.md](05-LLD.md): schemas, file layouts, field lists, state tables, check lists, and where each part lives in today's code. Each section names the slides it backs.

| Section | Covers |
|---|---|
| [B1](#b1-parts-and-components) | Parts and components |
| [B2](#b2-data-model) | Data model |
| [B3](#b3-sources-and-delivery-contracts) | Sources and delivery contracts |
| [B4](#b4-arrival-run-key-and-repeats) | Arrival, run key and repeats |
| [B5](#b5-storage-layout) | Storage layout |
| [B6](#b6-the-run) | The run |
| [B7](#b7-gate-catalogue) | Gate catalogue |
| [B8](#b8-release-hold-and-stop) | Release, hold and stop |
| [B9](#b9-site-contract) | Site contract |
| [B10](#b10-application) | Application |
| [B11](#b11-security) | Security |
| [B12](#b12-infrastructure) | Infrastructure |
| [B13](#b13-delivery-pipeline) | Delivery pipeline |
| [B14](#b14-v2-seams) | v2 seams |
| [B15](#b15-build-order) | Build order |
| [B16](#b16-glossary) | Glossary |
| [B17](#b17-findings-in-todays-code) | Findings in today's code |

---

## B1 Parts and components

*Backs slides 03 and 04.*

Each table says what a component owns, what goes in, what comes out, and which file does it today. "New" means no code exists yet. Today there is no run controller. `make all` chains `data`, `build` and `test` (`Makefile:29`). It keeps no lock and no run record. The steps also start one by one: `make data` (`Makefile:9-11`), `make build` (`:19-20`), `make test` (`:22-24`).

### Part 1: sources and intake

| Component | Owns | In | Out | Today |
|---|---|---|---|---|
| NSE archive fetcher | Download, retry, cache check | Date range; price and reference URLs | `sec_bhavdata_full_DDMMYYYY.csv` per day; `EQUITY_L.csv` and 8 index lists; `missing_dates.txt` | `pipeline/fetch_nse_archives.py:27-38` (URLs), `:52` (`fetch`), `:81` (`cached_bhav_ok`), `:91` (`cmd_bhav`), `:96` (`missing_dates.txt`), `:119` (`cmd_ref`) |
| Results adapter | One source to canonical rows | A results CSV | Rows, unmapped columns, rejected rows | CSV reader: `pipeline/fundamentals.py:70` (`read_csv`). Vendor adapter: new (Q-01, DR-08) |
| Alias map | Column names to canonical fields | `models/import_aliases.yaml` | Name-to-field mapping | `pipeline/fundamentals.py:29` (`alias_map`) |
| Hand-made inputs | Evidence yes/no; analyst calls | Maintainer CSVs | `ev_*` fields; expected stage per symbol | Evidence rides in the results CSV as `ev_*` columns (`pipeline/metrics.py:18`). Analyst calls: `data/validation/expected_stages.csv` (`pipeline/build.py:108-109`). `make backup-inputs` copies `data/manual` and `data/validation` to a checked archive with a `.sha256` file (`Makefile:16-17`, `pipeline/backup_inputs.py`). The default folder is `~/Backups/inflekt` on the same laptop. An off-laptop home is Q-10 |

### Part 2: run and compute

| Component | Owns | In | Out | Today |
|---|---|---|---|---|
| Run controller | One entrypoint, lock, task records, switch read | Config, switch | Run record (JSON) | New (DR-15). Today: `make data`, `make build`, `make test` (`Makefile:9-11`, `:19-20`, `:22-24`) |
| Price engine | Parse, split adjustment, price metrics, sector ranks | Raw price files; sector map | Per-stock price metrics; sector stats | `pipeline/prices.py:50` (`load_bhav`), `:72` (`adjust`), `:104` (`price_metrics`) |
| Metrics engine | Results fields to the metrics the rules read | One flat results row | 39 derived metrics | `pipeline/metrics.py:69` (`derive`); output keys at `:132-171` |
| Rule engine | Steps, checklist, warnings from metrics and the model | Model spec; metrics; optional thresholds | Result: stage, status, score, flags | `pipeline/rules.py:130` (`evaluate`) |
| Config check | Refuse a broken model | `models/jcurve.yaml`; names the pipeline computes | List of problems | `pipeline/model_check.py:30` (`check_model`); called at `pipeline/build.py:93` |
| Build and gate | Assemble the payload; refuse a bad overwrite | All of the above | `jcurve.json`, `universe.json` | `pipeline/build.py:91` (`build`), `:68` (`gate`), `:54` (`write_atomic`) |

### Part 3: data layers

| Layer | Holds | Format | Today |
|---|---|---|---|
| Raw | Files as received, by session date | CSV | Flat folders `data/raw/ref` and `data/raw/bhav` (`pipeline/build.py:203-204`). Session-date layout: new |
| Clean | Typed, split-adjusted prices; normalised results; quarantine | Parquet | New. Today the frames live in memory during `build` (`pipeline/prices.py:50-69`) |
| Metrics | Derived metrics per company-period | Parquet | New. Today `derive` runs per company inside `build` (`pipeline/build.py:113`) |
| Published | Release folders and the pointer `current.json` | JSON | New. Today two files replaced one after the other (`pipeline/build.py:185`, `:194-197`) |

### Part 4: spec, master and control

| Component | Owns | Today |
|---|---|---|
| Model spec | Steps, signs, warnings, thresholds | `models/jcurve.yaml` (top keys at `:14-175`) |
| Gate config | Every check, its level, its threshold | `models/gates.yaml`: new (DR-16). Today two checks are hard-coded in `gate` (`pipeline/build.py:73-79`) |
| Source registry | Id, label, kind, verified, licence class | `models/sources.yaml`: new (DR-19). Today one free-text `source` per company (`pipeline/fundamentals.py:109`) |
| Security master | `security_id`, names, ISIN, sector, index lists | New (DR-18). Today the join is built inline on SYMBOL (`pipeline/build.py:97-103`) |
| Run evidence | Arrival, run, gate and release records | New (see B6, B8) |
| Secrets | Vendor key, bucket tokens, deploy token | New (see B11) |

### Part 5: site and consumers

| Component | Owns | Today |
|---|---|---|
| `web/rules.js`, `web/metrics.js` | Browser mirror of the rule and metrics engines | `web/rules.js:1`, `web/metrics.js:1` (both say they mirror the Python files) |
| `web/app.js` | Load data, merge the user's companies, render | Loads both data files at `web/app.js:871-877` |
| User data in the browser | Saved companies and evidence | Keys `jcurve.evidence.v1`, `jcurve.mine.v1` (`web/app.js:8`); read and write at `:76-83` |
| Notices | Run and at-risk messages | New (Q-14) |
| v2 API and alerts | Seam only (DR-12, Q-18) | New; see B14 |

### Part P: platform

| Component | Owns | Today |
|---|---|---|
| Edge | TLS, access control, headers, `/data/*` | New (DR-22, Q-03). Today `make serve` on localhost (`Makefile:26-27`) |
| Runner | Container that keeps no state | New (DR-21, Q-04). Today `make data` and `make build` run by hand (`Makefile:9-11`, `:19-20`) |
| CI | Python tests, parity, then more checks | One `test` job: `uv sync`, then pytest (`.github/workflows/ci.yml:6-16`) |

## B2 Data model

*Backs slide 17.*

The model is design. The last column says what the code holds today. Every entity is joined by `security_id` or by a key named below.

### Entities

| Entity | Key | Key fields | History rule | Today |
|---|---|---|---|---|
| SECURITY | `security_id` (internal) | `security_id`, first listed date, delisted date | One row, never reused | None. Symbol is the key (`pipeline/build.py:97`) |
| SECURITY_ID_HISTORY | `security_id`, valid from | symbol, ISIN, name, valid from, valid to | A change closes the old row and opens a new one (DR-18) | None. Name from `EQUITY_L.csv` (`pipeline/build.py:97`); reference files overwritten on each fetch (slide 06) |
| SECTOR | sector id | Label, classification source | Reclassification is a new membership row | Sector is the `Industry` text of an index list (`pipeline/build.py:98-103`); sector ranks at `pipeline/prices.py:142-151`. Licensed class: Q-13 |
| INDEX_MEMBERSHIP | `security_id`, index, valid from | Index label, valid to | Append; end-date on exit | Labels in `INDEX_FILES` (`pipeline/build.py:27-36`); built per run at `:100-102`, no history |
| SESSION | Session date (IST) | Date, status SESSION or NO SESSION, source file hash | Append; a date is never edited | Date read from `DATE1` (`pipeline/prices.py:58`). Non-session days are only a `missing_dates.txt` log from the fetcher (`pipeline/fetch_nse_archives.py:96`) |
| PRICE_BAR | `security_id`, session date | Fields as the file gives them: prev_close, high, low, close, volume, turnover, delivery %, series | Append; the adjusted close is derived, not stored over the raw | Fields at `pipeline/prices.py:59-66`; adjusted columns added at `:94-96` |
| CORPORATE_ACTION | `security_id`, effective date, kind | Ratio, detection method, source id | Append; a feed can later replace a detected row | Detected, not recorded: `ca_event` and `adj` at `pipeline/prices.py:90-93`; count only as `ca_events` (`:130`). Source: Q-02 |
| RESULTS_QUARTER | `security_id`, period, source id, first seen | See below | Append only; never updated (DR-17) | One wide row per symbol, merged field by field (`pipeline/fundamentals.py:128-129`) |
| EVIDENCE | `security_id`, evidence type, as-of period | yes/no, note, source id | Append; shows as not known after two results periods (Q-21) | Five `ev_*` fields (`pipeline/metrics.py:18`); browser copy in `jcurve.evidence.v1` (`web/app.js:8`) |
| ANALYST_CALL | `security_id`, call date | Expected stage, source text | Append | `expected_stages.csv` rows (`pipeline/build.py:108-109`, `:134`) |
| MODEL_VERSION | Version, spec hash | Version string, spec hash | Immutable; a changed hash needs a new version (slide 18) | `version` read at `pipeline/build.py:158`; no hash |
| RELEASE | Release id | Status, input hashes, model version, spec hash, counts | Folder never changes; status moves along slide 14 | None. Payload `meta` at `pipeline/build.py:157-168` is the nearest thing |
| EVALUATION | Release id, `security_id` | Stage, status, score, flags, the period used | Belongs to one release; never edited | `py` block per company (`pipeline/build.py:135`) |

Slide 17 names twelve entities. The table lists thirteen rows because SECURITY_ID_HISTORY is how slide 17's "attributes with history" is stored. It is not a thirteenth concept.

Note: slide 17 shows only RESULTS_QUARTER. Code also reads year and balance-sheet fields that belong to no quarter (below). Where they are stored is not decided and has no decision id yet.

### Security id

- Joins every entity. Symbol and ISIN are attributes with a valid-from and valid-to date, because both can change (DR-18).
- A lookup by symbol is always "symbol as of a date".
- Today SYMBOL is the join in every module: `names` and `sectors` (`pipeline/build.py:97-103`), the price index (`:115`), the results merge (`pipeline/fundamentals.py:129`).

### Results per company-period

One row is one company, one fiscal period, one source, one time first seen.

| Field group | Fields (today's names) | Where defined |
|---|---|---|
| Identity | `security_id`, period, source id, first seen, results date | Design. `period`, `results_date`, `source` are text fields today (`pipeline/metrics.py:17`) |
| Quarter P&L | revenue, EBITDA, EBITDA margin, PAT, other income, depreciation, interest, exceptional, PBT, tax, gross profit | Today stored as `_q0`, `_q1`, `_q4`, `_q5` slots (`pipeline/metrics.py:19-30`). Design stores one value per period |
| Reported growth | `rev_yoy_q0`, `rev_yoy_q1`, `ebitda_yoy_q0`, `pat_yoy_q0`, `core_pbt_yoy_q0`, `dep_yoy_q0`, `interest_yoy_q0` | `pipeline/metrics.py:31-32`. `derive` uses a value given directly before it computes one (`:73-74`, `:92`, `:97`) |
| Balance and year fields | `debt`, `cash`, `net_debt`, `cwip`, `roce` and their `_prev`; `fcf_latest_fy`, `capex_latest_fy`, `depreciation_latest_fy` | `pipeline/metrics.py:33-35`. Not tied to a quarter today; storage not decided |
| Evidence | `ev_capacity`, `ev_customer`, `ev_orders`, `ev_utilisation`, `ev_guidance` | `pipeline/metrics.py:18`; kept as EVIDENCE in design |

Today there are 54 input fields in `FIELDS` (`pipeline/metrics.py:19-38`, counted by running it) and `derive` returns 39 keys (`pipeline/metrics.py:132-171`, counted by running it).

Rules for the table:

- A correction is a new row with a later first-seen time. The older row stays.
- Two sources for one company-period are two rows. The source registry priority (DR-19) picks which one a view reads. Today a later file silently overrides an earlier one: manual over import, a non-blank cell wins (`pipeline/fundamentals.py:3-5`, `:129`).
- Duplicates inside one file are rejected (`pipeline/fundamentals.py:102-107`). That check stays; a repeat across files is a new row, not a duplicate.
- The period key format is set when the results adapter is built (Q-01).

### The q0, q1, q4, q5 view

Today `derive` reads four slots named by distance from the latest quarter (`pipeline/metrics.py:8-9`, `QUARTERS` at `:16`). Design keeps `derive` as it is and builds its input from absolute periods.

| Slot | Meaning (`pipeline/metrics.py:8-9`) | Absolute period for latest quarter P |
|---|---|---|
| q0 | Latest quarter | P |
| q1 | Previous quarter | P minus 1 quarter |
| q4 | Same quarter last year | P minus 4 quarters |
| q5 | Previous quarter last year | P minus 5 quarters |

- The view takes an as-of time and a company, picks the latest period first seen at or before that time, and then the rows for P, P-1, P-4, P-5. It picks one row per period by source priority.
- A missing period leaves the slot blank. `derive` treats a blank field as unknown (`pipeline/metrics.py:70` converts through `num`), so nothing passes by default (DR-03).
- With an earlier as-of time the same view returns what was known then. That is how a past day is rebuilt.
- Fields with only q0 and q4 (`other_income`, `depreciation`, `interest`, `exceptional`, `pbt`, `gross_profit`) read the same periods, P and P-4 (`pipeline/metrics.py:24-30`).
- The browser mirror needs no change: it takes the same flat row (`web/metrics.js:1`) and `userCompany` passes the typed row straight to `derive` (`web/app.js:195-198`).

### Map to code in the build

| Build step | Entity read or written |
|---|---|
| `load_snapshots` merges rows by symbol (`pipeline/fundamentals.py:114-130`) | Becomes appends to RESULTS_QUARTER and EVIDENCE, then the view |
| `derive(raw)` (`pipeline/build.py:113`) | Unchanged; input is the view row |
| `price_metrics` (`pipeline/build.py:105`) | Reads PRICE_BAR and SECTOR; writes price fields beside the metrics |
| `evaluate` (`pipeline/build.py:121`) | Writes EVALUATION in a RELEASE |
| `companies[]` and `meta` (`pipeline/build.py:123-168`) | Become the release payload; `meta.model_version` is MODEL_VERSION |

## B3 Sources and delivery contracts

*Backs slides 06 and 09. Slide 05 shows where these sources sit.*

Every source lands in one canonical shape before anything is computed. This section lists, per source, the exact file, columns, key and arrival checks. "Today" lines were checked against the code and the local cache.

### B3.1 NSE prices

| Item | Contract |
|---|---|
| File | `sec_bhavdata_full_DDMMYYYY.csv` from `https://nsearchives.nseindia.com/products/content/` (`pipeline/fetch_nse_archives.py:27`). The name carries the day asked for, not the day traded. |
| Columns (15) | `SYMBOL, SERIES, DATE1, PREV_CLOSE, OPEN_PRICE, HIGH_PRICE, LOW_PRICE, LAST_PRICE, CLOSE_PRICE, AVG_PRICE, TTL_TRD_QNTY, TURNOVER_LACS, NO_OF_TRADES, DELIV_QTY, DELIV_PER` |
| Header quirk | Every name after the first has a leading space in the file. The loader strips them (`pipeline/prices.py:53-54`). |
| Key | `SYMBOL` plus the date in `DATE1` (`DD-Mon-YYYY`, parsed at `pipeline/prices.py:58`). Checked on the cache: no repeated symbol and series pair inside any file. |
| Series kept | `EQ`, `BE`, `BZ` (`pipeline/prices.py:24`, `:57`). Other series (for example `GS`) are in the file and dropped when the file is loaded. |
| Columns used | `SYMBOL, SERIES, DATE1, PREV_CLOSE, HIGH_PRICE, LOW_PRICE, CLOSE_PRICE, TTL_TRD_QNTY, TURNOVER_LACS, DELIV_PER` (`pipeline/prices.py:59-66`). The other five are kept in Raw only. |
| Row band | 2,953 to 3,601 rows per file, observed across the 395 cached files. All 395 have this exact header and one `DATE1` value each. |

Arrival checks (Gate 1, design; thresholds live in `models/gates.yaml`, see B7):

| Check | Today |
|---|---|
| Body is not HTML | Done: a body starting with `<` is retried and never saved (`pipeline/fetch_nse_archives.py:61-64`). |
| Body is not empty | Done: empty body returns "missing" (`:59-60`). |
| Header has the expected names | In part: only `SYMBOL, SERIES, PREV_CLOSE, CLOSE_PRICE` are required, and only for a cached file (`:81-88`). `DATE1` is not checked there. |
| Exactly one `DATE1` value | Not built. |
| Row count inside the band | Not built. The band is proposed from observed counts when `gates.yaml` is written. |
| `DATE1` equals the file name's day, or is earlier | Not built; the rule is in B4. |

### B3.2 NSE reference lists

| File | Header | Used for |
|---|---|---|
| `EQUITY_L.csv` | `SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE` | Listed equities and names (`pipeline/build.py:97`). Keys and values are stripped in `read_rows` (`pipeline/build.py:49-51`). |
| Eight index lists | `Company Name,Industry,Symbol,Series,ISIN Code` | Index tags and sector (`pipeline/build.py:100-103`). |

The eight lists, with the label the build gives each (`pipeline/build.py:27-36`): `ind_nifty50list.csv` (Nifty 50), `ind_nifty100list.csv`, `ind_nifty200list.csv`, `ind_nifty500list.csv`, `ind_niftymidcap150list.csv`, `ind_niftysmallcap250list.csv`, `ind_niftymicrocap250_list.csv`, `ind_niftytotalmarket_list.csv`. The fetcher's list is at `pipeline/fetch_nse_archives.py:28-38`.

- Key: `Symbol` and `ISIN Code`. Sector is the `Industry` column of the first list that names the symbol, in the order above (`pipeline/build.py:103`, `setdefault`). Open question on a licensed sector source: Q-13.
- Today each fetch overwrites the file (`pipeline/fetch_nse_archives.py:65-70`, `:123`). A renamed company or symbol leaves no trace. The design keeps each copy by fetch date.
- Arrival checks (design): header matches; row count within a margin of the last copy; `Symbol` and `ISIN Code` present on every row. None is built today.

### B3.3 Results

| Item | Contract |
|---|---|
| File | A CSV in `data/fundamentals/` (bulk import) or `data/manual/` (analyst typed). The loader reads `*.csv` in each folder, in name order (`pipeline/fundamentals.py:121-123`). Default folders: `pipeline/build.py:205`. |
| Row | One company, one period, ₹ crore. Text fields: `symbol, name, period, results_date, source, note` (`pipeline/metrics.py:17`). |
| Columns | 47, in `templates/results_snapshot.csv`. The file holds the header only. |
| Quarter suffixes | `q0` latest, `q1` previous, `q4` same quarter last year, `q5` previous quarter last year (`pipeline/metrics.py:16`). |
| Column groups | `revenue`, `ebitda`, `pat` at q0 q1 q4 q5; `other_income`, `depreciation`, `interest`, `exceptional`, `pbt` at q0 and q4; `tax_q0`; `gross_profit_q0/q4`; `debt`, `debt_prev`, `cash`, `cash_prev`; `fcf_latest_fy`, `capex_latest_fy`, `depreciation_latest_fy`; `cwip`, `cwip_prev`; `roce`, `roce_prev`; five evidence fields `ev_capacity, ev_customer, ev_orders, ev_utilisation, ev_guidance`; `note`. |
| Allowed but not in the template | Canonical names with no template column, for example `net_debt`, `net_debt_prev`, the `*_yoy_*` fields and `ebitda_margin_*` (`pipeline/metrics.py:19-38`). `data/manual/inflection_report_q2fy27.csv` uses some of them. |

How a cell is read today:

| Rule | Where |
|---|---|
| Blank words: empty, `-`, `--`, `na`, `n/a`, `nan`, `none`, `null` | `pipeline/fundamentals.py:20`, `:46-47` |
| Symbol is upper-cased | `:49` |
| Evidence fields accept yes/no words only (`yes y true 1` / `no n false 0`); anything else rejects the row | `:21-22`, `:50-56` |
| Numbers: commas, `₹`, `%` dropped; Unicode minus and en dash accepted; trailing `cr` or `crore` dropped; `(12)` is negative | `:57-63` |
| A bad cell rejects the whole row with a reason; the rest of the file loads | `:93-96` |
| Duplicate symbol in one file is rejected | `:102-107` |
| File with no symbol column (or alias) is skipped | `:77-78` |
| `source` defaults to the file name without extension | `:109` |
| Rows merge by symbol; a later folder overrides an earlier one cell by cell | `:114-130` (`:129`) |

Column names are matched through `models/import_aliases.yaml` (`pipeline/fundamentals.py:25-41`):

- Matching ignores case, spaces, dots and underscores (`norm`, `:25-26`). Canonical names always work.
- The file has 39 canonical fields with aliases, for example `symbol` from `nse code`, `nse symbol`, `ticker`; `revenue_q0` from `sales latest quarter`.
- An alias for an unknown field fails the load (`:34-35`). An alias that maps to two fields fails the load (`:38-39`).
- Columns that map to nothing are listed as "unmapped columns" in the build notes (`:126-127`). A new alias is one line in this file and needs no adapter.

Today every results row has a blank `results_date` (the one data file, `data/manual/inflection_report_q2fy27.csv`, has the column blank on every row). Nothing parses `period`; it is text (`pipeline/metrics.py:17`).

Arrival checks (Gate 2 for results, design): symbol present, numbers parse, one period per symbol per file, period parses, no duplicate on (symbol, period). Rows that fail go to quarantine with a rule id (slide 16, B7).

Note: slide 06 gives the results key as symbol and period; code keys on symbol alone (`pipeline/fundamentals.py:102`, `:129`). So two periods for one symbol in different files overwrite each other today.

### B3.4 Evidence and analyst calls

| Input | Today | Design |
|---|---|---|
| Evidence (yes/no per company) | Five `ev_*` columns inside the results CSV (`pipeline/metrics.py:18`, `pipeline/fundamentals.py:50-56`). | Keep the yes/no rule; add a source text and an expiry (Q-21). |
| Analyst calls | `data/validation/expected_stages.csv`, header `symbol,name,expected_stage,source` (`pipeline/build.py:108-109`; stage read as an integer at `:134`, `:143`). | Maintainer CSV; "yes or no only; source text present" per slide 06. |

Note: slide 06 shows evidence and analyst calls as one maintainer CSV; code shows two places. The `data/` folder is ignored by git (`.gitignore:5`), so none of these inputs is versioned today. The hand-made ones (`data/manual`, `data/validation`) exist only on this laptop, plus a local copy if `make backup-inputs` was run (`Makefile:16-17`; the default folder is on the same laptop). An off-laptop home is Q-10.

### B3.5 `models/sources.yaml`

The file does not exist yet. It is the source registry (DR-19). One entry per source; the payload carries the list, and per company a field-group-to-source-id map (slide 20).

| Field | Meaning | Source of the field |
|---|---|---|
| `id` | Stable id; goes into the arrival record and the payload | slide 09 |
| `label` | The text users see beside a number | slide 20 |
| `kind` | How the source arrives: public archive, vendor, or maintainer file. Value names not yet fixed. | slide 09 |
| `verified` | Whether the numbers were checked against a primary source | slide 20 |
| `licence_class` | A to E (slide 24); decides where the field may be shown | slides 09, 24 |
| `priority` | Which source wins where two overlap | slide 09 |
| `suspended` | Optional flag; releases that contain the source are withdrawn | slide 15 |

Example entry (design, illustration only: values other than the class are placeholders; the class for NSE prices follows slide 24, class B):

```yaml
sources:
  - id: nse_bhavcopy
    label: "NSE daily price file"
    kind: archive
    verified: true
    licence_class: B
    priority: 1
    suspended: false
```

The results vendor entry waits on Q-01. The class of hand-made evidence and analyst calls is not set; it comes from the licence check below. Whether a closed beta counts as display under NSE terms: Q-19.

### B3.6 Adapter interface

An adapter turns one delivery into canonical rows and reports what it could not map. It does not decide anything about release. Proposed shape (design):

| Part | Rule |
|---|---|
| Input | A raw file or response and its arrival record (B4) |
| Output | Canonical rows; unmapped columns; rejected rows with a reason |
| Must not | Fetch other sources, write to Clean, or touch gates |
| Config | Its `id` in `models/sources.yaml`; column names through `models/import_aliases.yaml` |

Today the nearest thing is `read_csv`, which returns exactly this triple: `(rows, unmapped columns, rejected rows)` (`pipeline/fundamentals.py:70-72`). A vendor adapter would return the same triple.

### B3.7 Add a source

Steps follow slide 09.

| # | Step | Output |
|---|---|---|
| 1 | Licence check: may we store, show, redistribute? Class A to E. | One written answer |
| 2 | Add the entry to `models/sources.yaml` | Reviewed file change |
| 3 | Write the adapter; add aliases | Adapter plus alias lines |
| 4 | Make a synthetic fixture and tests | Fixture in `tests/` |
| 5 | Dry run report | Unmapped columns, rejected rows, coverage |
| 6 | Reconcile against the existing source on the overlap | Differences listed |
| 7 | Turn on in beta | Source id live in beta |
| 8 | Ten clean days | Run records |
| 9 | Turn on in production | Only if the licence class allows it |

A new index list or a new column name skips steps 3 to 6: it is one line in `pipeline/fetch_nse_archives.py:28-38` and `pipeline/build.py:27-36` today, and one line of configuration in the design.

## B4 Arrival, run key and repeats

*Backs slide 07. Slides 12 to 14 show when the run starts and where a day ends.*

### B4.1 What is on disk today

Checked on the local cache `data/raw/bhav` (395 price files):

| Fact | Count |
|---|---|
| Files, each with one `DATE1` value | 395 |
| Files whose `DATE1` equals the day in the file name | 313 |
| Files whose `DATE1` is earlier than the day in the file name | 82 (64 Sundays, 18 on other weekdays) |
| Files whose `DATE1` is later than the name | 0 |
| Distinct `DATE1` values | 313 |
| Days listed in `data/raw/bhav/missing_dates.txt` (404 on earlier tries) | 66 |

So a name that is not a session day usually returns the previous session's file, not a 404. 76 dates have more than one file, and in every one of them the files are byte-identical.

Today the fetcher:

- tries every calendar day, weekends included, because some Sundays are real sessions (`pipeline/fetch_nse_archives.py:91-93`, loop `:100-113`);
- treats 404 as "missing" (`:73-74`) and remembers a 404 only after 7 days (`:98`, `:108-109`);
- uses the machine's local date for "today" (`:98`, `:134`); the design uses IST;
- never reads `DATE1` at download time. It is read later, in `load_bhav` (`pipeline/prices.py:58`).

### B4.2 Arrival record

One record per file asked for. Design; the run writes it before any clean step (slide 07, task 6 on slide 11).

| Field | Meaning |
|---|---|
| `source_id` | From `models/sources.yaml` |
| `session_asked` | The day in the URL |
| `url` | Exact URL fetched |
| `fetched_at` | Time of fetch, IST |
| `http_status` | 200, 404, or other |
| `bytes` | Size of the body |
| `sha256` | Hash of the body as received |
| `date_inside` | `DATE1`, or empty if absent |
| `rows` | Data rows in the file |
| `header_ok` | Header matches the contract in B3.1 |
| `outcome` | `SESSION`, `NO SESSION`, `WAITING`, or `REFUSED` |
| `gate1` | Per-check results, with the check ids from B7 |
| `raw_path` | Where Raw keeps it, by session date |

A refused file (HTML, empty, wrong header, more than one date, row count outside the band) is not stored as data. The record says why.

### B4.3 The date inside decides the day

| What the run sees | Outcome | Next state (slide 14) |
|---|---|---|
| File passes Gate 1 and `date_inside` equals `session_asked` | `SESSION` | `ARRIVED` |
| File passes Gate 1 and `date_inside` is earlier than `session_asked` | `NO SESSION` for `session_asked` | `NO_SESSION` |
| 404 or empty body | `WAITING` | `WAITING`; notice after the cut-off (slide 12) |
| Gate 1 fails | `REFUSED` | day waits |
| `date_inside` is later than `session_asked` | `REFUSED`; never seen in the cache | day waits |

- An earlier `DATE1` is a proof only about `session_asked`. The session it names is processed under its own date.
- A `WAITING` day can also become `NO_SESSION` when the next session's PREV_CLOSE chain proves no gap (B4.6).
- A holiday list, used for notices only, is Q-12. It never decides an outcome.
- The cut-off and retry times are on slide 12 and Q-05. They are not repeated here.

### B4.4 Content hash and release id

| Name | What it is | Rule |
|---|---|---|
| Arrival hash | `sha256` of one downloaded file | In the arrival record |
| Input hash | Hash over the arrival hashes of every file that feeds the day, the results and reference files, and the model, gates and sources files | Proposed; slide 13 names "input and model hashes" |
| Release id | Derived from the input hash, so the same inputs give the same id | Proposed; the release record and folder layout are in B8 |

The run key for a day is its release id. The run record (B6) carries the key; a retry of the same day finds the same key.

### B4.5 Why a repeat changes nothing

1. The pull is a read. It writes only an arrival record and a Raw file named by its hash and session date.
2. If the file's `sha256` is already in Raw, the run keeps the old copy.
3. After compute, the run compares the new release id with the live one (slide 07). If equal, it writes nothing and moves nothing: "Nothing new: no release".
4. A different id means a new candidate release. Gates decide it as for any release (slide 13).
5. A repeat with the same id at the release step changes nothing either (slide 13). A corrected input changes the hash, so it makes a new release; the old one stays in place.

Today there is no hash and no id for the price or results pipeline. The build overwrites `web/data/jcurve.json` and then `universe.json` one after the other (`pipeline/build.py:185`, `:194-197`), so a rerun always rewrites them. The only dedupe is at `pipeline/prices.py:67-68`: one row per symbol and date, `keep="last"`. Files are loaded in name order (`pipeline/prices.py:52`), which sorts by `DDMMYYYY` text, not by date. This is harmless today because files that share a `DATE1` are byte-identical in the cache. (The only hashing in the repo is the new input backup, `pipeline/backup_inputs.py`, see B3.4.)

### B4.6 The PREV_CLOSE chain check

Today (`pipeline/prices.py:72-86`):

| Step | Code |
|---|---|
| For each symbol, compare the file's `PREV_CLOSE` with the previous loaded row's `CLOSE_PRICE` | `:74-75` |
| A difference of 0.5% or less counts as no change | `ADJ_THRESHOLD`, `:25`, `:76` |
| Per date, take the share of symbols that differ | `:79` |
| If more than 20% differ on a date, and that date has at least 20 symbols, stop with an error naming the date and "missing trading session" | `MAX_EVENT_SHARE` `:26`, `GUARD_MIN_STOCKS` `:27`, check `:80-86` |
| Otherwise a gap is a corporate action and becomes an adjustment factor | `:88-93` |

Reasoning: a real corporate action never touches a large share of the market on one day, so a mass mismatch means a session is missing.

Gaps in today's check, for the design to close:

- It runs inside the build over everything loaded, not on arrival. A skipped session is found at build time, after the files were stored.
- It raises one error. It does not hold a day, write a record, or say which session to fetch.
- It cannot tell "no session" from "a session we missed". Only the next session's `PREV_CLOSE` can (slide 07, 14).

Design: when a session arrives, Gate 2 runs this same test between that session and the last released session. The share and minimum-sample values move to `models/gates.yaml`. Pass means no day was skipped, so every day between them with an earlier `DATE1` is confirmed `NO SESSION`. Fail is a hard block (slide 14: "skipped session in the price chain" cannot be accepted); the run record names the missing session.

## B5 Storage layout

*Backs slides 04, 10 and 30. Retention follows Q-09.*

Slide 30 names the record as git plus the raw bucket, the hand-made inputs and the control records. This section lays out four stores: raw, lake, published and control. Hand-made inputs are listed under raw below. Their off-laptop home is open (Q-10); a same-laptop copy exists today (see the end of this section). Clean, Metrics and Published are rebuilt from the record, so raw, control and the hand-made inputs must never be lost.

### The four stores

| Store | Holds | Layer name in the LLD | Access | Backed up |
|---|---|---|---|---|
| raw | Files exactly as received, plus the arrival record for each | Raw | Private | Yes: part of the record |
| lake | Clean and Metrics Parquet | Clean, Metrics | Private | No: rebuilt |
| published | Release folders and the pointer `current.json` | Published | Public only through the edge (design) | No: rebuilt |
| control | Run records, release records, gate acceptances, the stop switch, the lock | none | Private | Yes: part of the record |

Each environment has its own four stores, its own pointer and its own tokens (slide 28).

### Proposed paths

Paths are relative to the store root. Dates are IST session dates, `YYYY-MM-DD`. `RUN` is the run key (see B4 and B6). `REL` is the release id.

**raw**

| Path | File | Notes |
|---|---|---|
| `prices/session=DATE/sec_bhavdata_full_DDMMYYYY.csv` | The NSE price file, byte for byte | Folder date is the DATE1 inside the file, not the date in the file name (slide 07). A file that holds an earlier date is stored under that earlier date and marked NO SESSION. |
| `prices/session=DATE/arrival.json` | Arrival record: URL, fetch time, sha256, DATE1 found, row count, Gate 1 result | One per file |
| `reference/fetched=DATE/EQUITY_L.csv` and the 8 index lists | Reference files, kept by fetch date | Stops the rename history loss on slide 06 |
| `reference/fetched=DATE/arrival.json` | One arrival record per file | |
| `results/received=DATE/NAME.csv` | Results as received from a vendor or a maintainer CSV | Vendor choice is Q-01 |
| `handmade/NAME.csv` | Evidence and analyst calls | Recommended home: a private, versioned bucket (Q-10). Not decided. |

**lake**

| Path | Content |
|---|---|
| `clean/prices/RUN/` | Typed, split-adjusted price bars, from `adjust` |
| `clean/results/RUN/` | One row per company, fiscal period, source and time first seen (DR-17) |
| `clean/quarantine/RUN/` | Rejected rows with rule id and reason |
| `clean/security_master/RUN/` | `security_id`, symbol and ISIN with start and end dates (DR-18) |
| `metrics/RUN/` | Derived metrics per company, price metrics, sector figures |

Output is keyed by run so that a rerun writes a new folder and never edits an old one. The column lists belong to B2.

**published**

| Path | Content |
|---|---|
| `data/current.json` | The pointer: release id, status, schema, file paths and hashes (slide 08). The only file that changes. |
| `data/releases/REL/jcurve.json` | The payload |
| `data/releases/REL/universe.json` | The price universe |
| `data/releases/REL/manifest.json` | Hashes of the files in the folder, model version and spec hash |

Release files are cached for a year; the pointer is always revalidated (slide 08). The field list of the pointer and manifest belongs to B9.

**control**

| Path | Content |
|---|---|
| `runs/RUN.json` | The run record (B6) |
| `releases/REL.json` | The release record: id, state, input hashes, model hash (B8) |
| `acceptances/GATE-DATE.json` | A soft gate accepted, with the reason |
| `switch.json` | ACTIVE, PAUSED or STOPPED, with who and why |
| `lock.json` | The run lock (B6) |

### What never changes

| Item | Rule |
|---|---|
| Raw files and arrival records | Written once. A corrected input is a new file under a new `received=` date. |
| Release folders | Written once, read back and hash-compared before the pointer moves (slide 13). |
| Run and release records | How a state change is written (new file or rewrite) is not decided here; see B8. |
| `current.json`, `switch.json`, `lock.json` | The only files that are replaced. |

### Retention (Q-09, recommended, not yet decided)

| Store | Keep |
|---|---|
| raw | For good |
| control | For good |
| published | The last 30 releases hot, then one per month |
| lake | Rebuilt on demand; not part of Q-09 |

The HLD table says "Last 30 versions" for Published (`docs/01-HLD.md:163`). Q-09 adds the monthly keep.

### How local `data/` maps to it today

| Today | Proposed store |
|---|---|
| `data/raw/bhav/` (396 entries: 395 price files and `missing_dates.txt`) | raw `prices/` |
| `data/raw/bhav/missing_dates.txt` (`pipeline/fetch_nse_archives.py:96`, `:108-109`, `:114`) | Replaced by NO SESSION arrival records |
| `data/raw/ref/` (`EQUITY_L.csv` and 8 index lists, overwritten on each fetch: `pipeline/fetch_nse_archives.py:123`) | raw `reference/fetched=DATE/` |
| `data/fundamentals/` (empty today) and `data/manual/` | raw `results/` and `handmade/` |
| `data/validation/expected_stages.csv` (`pipeline/build.py:108`) | `handmade/` |
| `web/data/jcurve.json`, `web/data/universe.json` (`pipeline/build.py:185`, `:194-197`; default path `:206`) | published `releases/REL/` |
| No lake today: the build parses CSVs in memory | lake |
| No control files today | control |

- Today `data/` and `web/data/` are ignored by git (`.gitignore:5-6`). The hand-made inputs exist only on this laptop (slide 30).
- Today `make backup-inputs` copies `data/manual` and `data/validation` into a checked `.tar.gz` with a `.sha256` file in `BACKUP_DIR`, default `~/Backups/inflekt` (`Makefile:2`, `:16-17`; `README.md:23`). That folder is on the same laptop, so it does not cover losing the laptop. The off-laptop home is Q-10.
- Today a rerun overwrites `web/data/jcurve.json` in place (`pipeline/build.py:185`).

## B6 The run

*Backs slides 11 and 12.*

`python -m pipeline.run` runs fourteen tasks in order, then releases or holds (DR-15, proposed). It does not exist in the code today; `pipeline/` has no `run.py`. Each task reads files and writes files, so a failed run resumes from the failed task (slide 11).

### The fourteen tasks

| # | Task | Reads | Writes | Reused function | On failure |
|---|---|---|---|---|---|
| 1 | `start_run` | control `switch.json`, `lock.json` | Lock, run record | new | STOPPED: exit, no run. PAUSED: run continues, release is skipped (slide 15). Lock held: exit. |
| 2 | `check_config` | `models/jcurve.yaml`, `models/gates.yaml`, `models/sources.yaml` | Result in the run record | `check_model` (`pipeline/model_check.py:30`). Today a failure stops the build (`pipeline/build.py:93-95`). `gates.yaml` and `sources.yaml` do not exist yet. | Hard block. Day held. |
| 3 | `fetch_reference` | NSE reference URLs | raw `reference/` | `cmd_ref` (`pipeline/fetch_nse_archives.py:119`) | Today any file not "ok" gives exit 1 (`:125`, `:127`). Design: keep the last copy and run the row-count check (slide 06). |
| 4 | `fetch_prices` | NSE price URLs | Price files and arrival records | `cmd_bhav` (`:91`), `fetch` (`:52`), `cached_bhav_ok` (`:81`) | 404 means WAITING, not failure (slide 07). After 3 tries `fetch` gives "error" (`:78`) and `cmd_bhav` returns 1 (`:116`); the task fails. |
| 5 | `fetch_results` | Vendor or maintainer CSV | raw `results/` | `read_csv` (`pipeline/fundamentals.py:70`); vendor adapter is new (Q-01) | A missing source is a day-close check, not a crash. |
| 6 | `verify_arrivals` (Gate 1) | Arrival records | Gate 1 result | new; reads the date from DATE1 | A refused file leaves the day WAITING. |
| 7 | `store_raw` | Fetched files | raw, by session date | new layout (B5) | Retry; nothing later runs without it. |
| 8 | `clean_prices` | raw `prices/` | lake `clean/prices/` | `load_bhav` (`pipeline/prices.py:50`) | Fails the run. |
| 9 | `adjust_prices` | Clean prices | Clean prices, adjusted | `adjust` (`pipeline/prices.py:72`) | Raises `ValueError` on a skipped session (`:81-86`). Day held. Gate level is in B7. |
| 10 | `clean_results` | raw `results/` | lake `clean/results/`, quarantine | `load_snapshots` (`pipeline/fundamentals.py:114`), `read_csv` (`:70`) | A bad row is rejected with a reason and the rest loads (`:71-72`, `:93-96`). Design: it goes to quarantine with a rule id. |
| 11 | `build_master` | Reference files | lake `clean/security_master/` | logic at `pipeline/build.py:97-103` | Fails the run. |
| 12 | `derive_metrics` | Clean prices and results, master | lake `metrics/` | `derive` (`pipeline/metrics.py:69`), `price_metrics` (`pipeline/prices.py:104`) | Fails the run. |
| 13 | `evaluate` | Metrics, model | Evaluations | `evaluate` (`pipeline/rules.py:130`) | Fails the run. |
| 14 | `run_gates` (Gates 2 and 3, day close) | All of the above | Gate results | `gate` (`pipeline/build.py:68`) plus new | Hard block or soft block holds the day; warn is recorded. |
| → | `release` or `hold` | Gate results, switch | Release folder, pointer, release record | `write_atomic` (`pipeline/build.py:54`) | Pointer untouched; day HELD. |

Notes on today's code:

- `gate` today has two checks: companies with results fell by more than half, and analyst stage matches fell (`pipeline/build.py:73-79`). The thresholds are in code. Design: they move to `models/gates.yaml` (DR-16, Q-06).
- Today `--force` overrides every reason at once and writes no record (`pipeline/build.py:179`).
- Today `build` does tasks 8 to 13 inside one function that reads whole folders (`pipeline/build.py:97-136`). It has to be split so each task writes its own files.

### Resume (design)

| Case | Behaviour |
|---|---|
| Run fails at task N | The run record shows tasks 1 to N-1 as done and N as failed. A resume with the same run key skips done tasks whose output hash is unchanged and starts at N. |
| Same inputs, run again | The content hash equals the live release, so no release is made (slide 07). |
| Corrected input | A new file in raw changes the hash. Tasks after the changed input rerun. |
| Release step fails after the folder is written | The pointer is untouched (slide 13). Whether the next run reuses the folder or writes a new release id is not decided; see B8. |

How a run key is formed is in B4.

### Run record

One JSON file per run in control `runs/RUN.json`. Proposed fields:

| Field | Meaning |
|---|---|
| `run_key` | The key from B4 |
| `started_at`, `ended_at` | IST, with offset |
| `trigger` | schedule, retry, catch-up or manual (slide 12) |
| `switch_at_start` | ACTIVE, PAUSED or STOPPED |
| `config_hashes` | Hash of `jcurve.yaml`, `gates.yaml`, `sources.yaml` and `import_aliases.yaml` |
| `session_date` | The date inside the price file |
| `day_state` | The slide 14 state, for example EXPECTED, WAITING, NO_SESSION, ARRIVED, EVALUATING, HELD or RELEASED |
| `tasks[]` | Per task: name, status, start, end, input hashes, output hashes, error text |
| `gates[]` | Per check: id, level, result, value, threshold |
| `acceptances[]` | Gate id and the written reason |
| `release_id` | Present when released |
| `notice_sent` | What was sent and when |

The gate ids and levels belong to B7. The release record belongs to B8.

### Lock (design)

- One run at a time per environment. Task 1 writes `lock.json` in control with the run key, the holder and an expiry. It refuses if a live lock exists.
- The release step uses a separate guard: the pointer moves only if it still names the release the run expected (slide 13).
- The write mechanism depends on where the runner runs (Q-04, DR-21).

### Schedule (proposed, IST)

| Time | Run | Behaviour |
|---|---|---|
| 19:15 | First run | A clean day releases at once |
| 19:45 to 23:15, every 30 minutes | Retry | Only while the day is WAITING |
| 21:00 | Notice | At-risk notice if today is not released |
| 07:30 next day | Catch-up | Before the market opens |
| Any time | Manual | For a corrected input |

Times are tuned from recorded arrival times after 20 sessions (slide 12). The release target is 20:00 IST as a target, not a promise (Q-05). Today `make data` is run by hand and its comment says "after 19:00 IST" (`Makefile:9`).

### IST date handling

- All session dates are IST. The session date of a file is the DATE1 inside it, not the date in the file name and not the machine date (slide 07).
- Today the fetcher takes the machine's local date in two places: `today` at `pipeline/fetch_nse_archives.py:134`, which sets the default `--start` (`:136`) and `--end` (`:137`), and the 7-day "settled" window for missing dates (`:98`).
- Effect (inference, not run): on a machine set to UTC, the date is one day behind IST from 00:00 to 05:30 IST. A run in that window would not ask for today's IST file. The proposed run times (19:15 to 23:15 and 07:30 IST) fall outside that window.
- Design: the run computes "today" once with an explicit IST zone, stores it in the run record, and passes it to the fetch tasks as an argument. `cmd_bhav` already takes `start` and `end` as arguments (`:91`), so the change is at the call site and at `:98`.
- The holiday list, used for notices only, is Q-12.

## B7 Gate catalogue

*Backs slide 16 (every layer checks before release) and the data checks in docs/03.*

### Levels

| Level | Meaning | Release effect |
|---|---|---|
| Hard block | No override. | Day held, or file refused. |
| Soft block | Can be accepted, one check at a time, with a written reason (B8, accept record). | Day held until corrected or accepted. |
| Warn | Recorded in the run record and shown in "What is real here". | None. |
| Quarantine | Slide 16 action for Clean results rows. The row is set aside with its rule id; the rest of the file loads. | The row is left out. |

Check ids are proposed. Layers use the slide 16 names: Arrival (Gate 1), Clean prices and Clean results (Gate 2), Metrics (Gate 3), Day close. G0-01 (config) and G4-04 (release rule) are added here.

### Catalogue

"Today" means the code does it now. Where the LLD gives no level, the cell says so.

| Id | Layer | Level | Rule | Threshold | Today |
|---|---|---|---|---|---|
| G0-01 | Config | Hard | Model, gates and sources files load and agree: no unknown metric or param, six stages, nine scorecard items. | Zero problems | Built for the model only: `check_model` (`pipeline/model_check.py:30-75`), called at `pipeline/build.py:93-95`. Gates and sources files do not exist. |
| G1-01 | Arrival | Hard | Body is not empty. | Non-empty | Built in the fetcher: `pipeline/fetch_nse_archives.py:59-60`. |
| G1-02 | Arrival | Hard | Body is not HTML served with status 200. | First byte is not `<` | Built: retried, never cached (`pipeline/fetch_nse_archives.py:61-64`). |
| G1-03 | Arrival | Hard | Header holds the required columns and the file has one data row. | SYMBOL, SERIES, PREV_CLOSE, CLOSE_PRICE | Built for prices only, on cached files: `cached_bhav_ok` (`pipeline/fetch_nse_archives.py:81-88`). Reference and results files are not checked this way. |
| G1-04 | Arrival | Hard | One DATE1 inside the file. It decides the session date. | Exactly one value | Not built. `load_bhav` reads DATE1 per row (`pipeline/prices.py:58`) and keeps one row per symbol and day (`:68`); it never checks the file holds a single date. |
| G1-05 | Arrival | Hard | Row count inside a band. | Band set from recorded files. Slide 06 reports 2,953 to 3,601 rows. The band is not decided. | Not built. |
| G2-01 | Clean prices | Hard | No skipped session in the price chain. | A date fails when more than 20% of stocks show a PREV_CLOSE gap and at least 20 stocks traded | Built: `pipeline/prices.py:79-86`, constants at `:26-27`. It raises `ValueError` and stops the build. It records no held day. |
| G2-02 | Clean prices | Soft | Priced universe within 5% of the previous release. | 5% (Q-06) | Not built. Promised in `docs/03-cicd-and-quality.md:66`. |
| G2-03 | Clean results | Quarantine | Symbol column present. | Present | Built: file skipped with a message (`pipeline/fundamentals.py:77-78`). |
| G2-04 | Clean results | Quarantine | Every number parses. | All cells parse | Built: the row is rejected with a reason, the rest of the file loads (`pipeline/fundamentals.py:86-96`). |
| G2-05 | Clean results | Quarantine | Row has a symbol. | Present | Built: `pipeline/fundamentals.py:99-101`. |
| G2-06 | Clean results | Quarantine | No duplicate company-period. | One row per key | Partly built: symbol only, within one file (`pipeline/fundamentals.py:102-107`). Period is not part of the key. Slide 06 key is symbol and period. |
| G2-07 | Clean results | Quarantine | Period parses and is one value per row. | Parses | Not built. |
| G2-08 | Clean results | Warn | Unmapped columns are reported. | Any | Built: `pipeline/fundamentals.py:76`, `:126-127`. Stored in `meta.inputs` (`pipeline/build.py:164`) and printed (`:215-216`). The page never shows it (slide 20). |
| G3-01 | Metrics | Hard | No NaN or Infinity in the published payload. | None | Partly built: `allow_nan=False` fails the write (`pipeline/build.py:185`, `:194-197`). `clean` turns NaN into null first (`:83-88`), so the write fails only for values `clean` misses. |
| G3-02 | Metrics | Hard | Payload matches its schema; values inside sane bounds. | Bounds not decided | Not built. Promised in `docs/03-cicd-and-quality.md:67`. |
| G3-03 | Metrics | Soft | Companies with results do not halve. | Drop of more than 50% (Q-06) | Built: `pipeline/build.py:73-75`. |
| G3-04 | Metrics | Soft | Analyst-call matches do not fall. | No fall against the live release | Built: `pipeline/build.py:76-79`. It compares the count of matches only, not which companies. |
| G3-05 | Metrics | Soft | Step drift: share of companies changing step in one day. | 10% (Q-06) | Not built. Promised in `docs/03-cicd-and-quality.md:70`. |
| G3-06 | Metrics | Warn | A company with results has no price row. | Per company | Built: `pipeline/build.py:117-118`, into `meta.warnings` (`:165`). |
| G3-07 | Metrics | Hard | Browser and Python agree on every company at default thresholds. | Zero differences | Not built for a release. CI compares 11 summary keys on random cases (`tests/test_parity.py:16`, `:70`). |
| G4-01 | Day close | Level not set in LLD | Prices as-of date equals the latest session. | Not decided | Not built (`docs/03-cicd-and-quality.md:68`). |
| G4-02 | Day close | Level not set in LLD | Every source in the registry is present and counts reconcile. | Not decided | Not built. |
| G4-03 | Day close | Hard | Every source in the payload is cleared for the environment (licence class). | Class rules on slide 24 | Not built. No source registry exists. |
| G4-04 | Release rule | Hard | Every blocking result passed or was accepted. | None open | Not built. Today `gate()` returns reasons and `--force` skips them (B8). |

The LLD sets no level for G4-01 and G4-02. Slide 16 says only that the day is held and a notice is sent. The level needs an owner decision.

Note: this table has 14 rows built or partly built: G0-01, G1-01, G1-02, G1-03, G2-01, G2-03 to G2-06, G2-08, G3-01, G3-03, G3-04, G3-06. Twelve of them hold, refuse or reject something, and that is the count of checks in code today (the list in B17.2). The other two, G2-08 and G3-06, only record a warning. G2-06 and G3-01 are partial. Slide 16 should say twelve, not nine.

Note: slide 16 lists "one date inside" under Gate 1. Code does not check it (G1-04).

### Proposed `models/gates.yaml`

One entry per check. A check's level and threshold change by pull request only. Q-06 reviews the three soft values (5% coverage, 10% drift, 50% results count).

```yaml
version: 1
gates:
  - id: G2-01
    layer: clean_prices
    level: hard          # hard | soft | warn
    rule: no_skipped_session
    params: {max_event_share: 0.2, min_stocks: 20}
    label: No skipped trading session
    on_fail: hold        # hold | refuse_file | quarantine_row | record
  - id: G2-02
    layer: clean_prices
    level: soft
    rule: priced_universe_change_within
    params: {max_change_pct: 5}
    label: Priced stocks within 5% of the previous release
    on_fail: hold
  - id: G3-06
    layer: metrics
    level: warn
    rule: company_has_price_row
    params: {}
    label: Company has no price row
    on_fail: record
```

Rules for the file:

- `check_config` (task 2) refuses an unknown rule name and a duplicate id.
- A hard check cannot be lowered in this file. How the minimum level is enforced is design to settle when `check_config` is written.
- Each check writes one result to the run record: id, level, observed value, threshold, pass or fail.

---

## B8 Release, hold and stop

*Backs slides 13 (release), 14 (held day) and 15 (stop).*

### Release record

The run writes one record per release, in the control store, before any file moves. It never changes after RELEASED, except to add `superseded_by` or `withdrawn`.

| Field | Meaning |
|---|---|
| `release_id` | Names the release. Same input and model give the same id, so a repeat changes nothing (slide 13). Format not decided. |
| `state` | RELEASING, RELEASED, SUPERSEDED, WITHDRAWN. |
| `session_date` | Session date from DATE1. |
| `run_id` | Run record that made it. |
| `input_hashes` | sha256 of each arrival record used. |
| `model_version`, `spec_hash` | From `models/jcurve.yaml`. |
| `gates_hash` | Hash of `models/gates.yaml`. |
| `sources` | Source ids and licence classes present. |
| `files` | Path and sha256 of `jcurve.json` and `universe.json`. |
| `gate_results` | Every check: id, level, observed, threshold, outcome. |
| `accepted` | Accept records for soft checks (below). Empty on a clean day. |
| `previous_release_id` | What the pointer named when the run read it. |
| `created_at`, `released_at` | Timestamps. |

### Pointer (`current.json`)

Fields from slide 08: release id, status, schema version, and file paths with sha256. Status mirrors the switch (ACTIVE, PAUSED, STOPPED). The browser checks file hashes from the pointer (Q-15).

### Release steps

| Step | Action | If it fails |
|---|---|---|
| 1 | Write the release record with `state` RELEASING and the hashes. | No folder, no pointer move. Day held. |
| 2 | Smoke check: payload against schema; browser result equals Python result; counts match the record. | Day held. |
| 3 | Write `releases/ID/` and read it back. Compare each file's sha256. | Pointer untouched. Day held. |
| 4 | Read the switch again. Move the pointer only if it still names `previous_release_id`. | Pointer untouched. Day held. |
| 5 | Set `state` RELEASED. Send the notice. Write the heartbeat. | Release is live. The run records the failed notice and retries it. |

### Compare-and-swap on the pointer

The write says: "set `current.json` to release X only if it still names release Y." The run takes Y from the pointer at run start. If another run or a rollback moved the pointer meanwhile, the write is refused, the run ends HELD, and nothing is overwritten. The mechanism depends on the store the edge reads (Q-03, DR-22). It needs a conditional write; how to get one is not decided.

A release folder is never written over. A run that finds `releases/ID/` already present with matching hashes goes straight to step 4. A mismatch is a hard stop and a notice.

### Rollback

Rollback moves the pointer back to an earlier release id by the same compare-and-swap write. It needs a reason, written to the control record. The pulled release becomes WITHDRAWN. The earlier release folder is still there (retention is Q-09).

### Day states

| From | To | Trigger |
|---|---|---|
| (start) | EXPECTED | A session is due. |
| EXPECTED | ARRIVED | File holds its own date. |
| EXPECTED | WAITING | Past the cut-off with no file. |
| WAITING | ARRIVED | File arrives. |
| WAITING | NO_SESSION | File shows an earlier date, or the next session proves no gap. |
| ARRIVED | EVALUATING | Run starts tasks 8 to 14. |
| EVALUATING | RELEASED | Every blocking check passed or accepted. |
| EVALUATING | HELD | A blocking check failed. |
| HELD | EVALUATING | Corrected input. |
| HELD | RELEASED | Accept with reason. Soft checks only. |
| HELD | SUPERSEDED | A later day is released. |
| RELEASED | RESTATED | Corrected input after release. |
| RELEASED | WITHDRAWN | Release pulled. |

Each release is a whole snapshot, so a later clean day supersedes a held one without replaying it.

### Accept with reason

One accept record per soft check, never a blanket. Hard checks refuse the request.

| Field | Meaning |
|---|---|
| `day` | Session date. |
| `run_id`, `release_id` | What was accepted into. |
| `gate_id` | One id from B7. |
| `observed`, `threshold` | Values at the time. |
| `reason` | Written text. Required. |
| `accepted_by`, `accepted_at` | Who and when. |

The record is written to control as `acceptances/GATE-DATE.json` (B5) and copied into the release record. Showing accepted exceptions in "What is real here" is recommended in Q-07.

Cannot be accepted (slide 14): config integrity failure, skipped session, empty, HTML or wrong-header file, a file with more than one date or a row count outside the band, NaN, Infinity or schema-invalid payload, browser and Python disagreement, a field from a source not cleared for display. In B7 these are G0-01, G1-01 to G1-05, G2-01, G3-01, G3-02, G3-07, G4-03. Can be accepted: G2-02, G3-03, G3-04, G3-05.

Today: `--force` (`pipeline/build.py:207`) skips the whole reason list (`:179`) and records nothing. The reason list holds only G3-03 and G3-04 (`:68-80`). The message tells the user to re-run with `--force` (`:182`). The gate compares against the file already at `out` (`:177`), so with no live file there is no gate (`:70-71`).

### The switch

A control record in the control store with one state:

| State | Runs | Release | Site |
|---|---|---|---|
| ACTIVE | Run | Allowed | Shows the live release. |
| PAUSED | Run | Nothing is released | Keeps the last release. |
| STOPPED | Not specified in the LLD | Nothing is released | Shows "data withdrawn" and no market data. |

Every change writes who, when and why. Where the control record lives is a storage choice under DR-14.

### Four enforcement points

| Point | What it does |
|---|---|
| Run start (task 1) | Reads the switch first. STOPPED ends the run. PAUSED runs but cannot reach the release step. |
| Release step | Reads the switch again before the pointer moves (step 4). A change mid-run is honoured. |
| Pointer status | The pointer carries the status. The page reads it on every load and shows the plain message when it is STOPPED or unreadable (slide 19). |
| Edge rule on `/data/*` | Second layer, so it also covers cached files. |

A stop takes effect on the next page load: the pointer is always revalidated and release files are cached for a year (slide 08), so the pointer status and the edge rule are what stop a cached file.

### Source suspension

`models/sources.yaml` gets a status per source (field name proposed: ACTIVE or SUSPENDED). A suspended source is refused at G4-03 on the next run. Releases that contain it are withdrawn: their state becomes WITHDRAWN. What the pointer then names, and whether it moves to the newest earlier release without that source, is not set in the LLD and needs an owner decision. Today no source registry exists (DR-19).

## B9 Site contract

*Backs slide 08 (pointer, release, versioning). Also slides 05, 13 and 15.*

This section has two halves. "Today" is what the code writes and reads now. "Design" is the proposed contract in DR-14. Field names in the design are working names. The slide 08 list (release id, status, schema, file paths and hashes) is fixed; the spelling is not.

### B9.1 Today: two files, no pointer

| Item | Today |
|---|---|
| Files | `web/data/jcurve.json` and `web/data/universe.json` (`pipeline/build.py:185`, `:194-197`) |
| Pointer | None. The page fetches both files by fixed path (`web/app.js:871-872`) |
| Versions | No schema field. `meta.model_version` comes from `models/jcurve.yaml` (`pipeline/build.py:158`; `models/jcurve.yaml:15`) |
| Git | `web/data/` is ignored (`.gitignore:6`; `data/` at `:5`) |

Top-level fields of `jcurve.json` (`pipeline/build.py:156-176`):

| Field | What it holds | Built at |
|---|---|---|
| `meta` | Run facts and the disclaimer; keys below | `pipeline/build.py:157-168` |
| `model` | The whole `models/jcurve.yaml`, copied in. Keys: `id, version, name, summary, params, metrics, stages, scorecard, bands, flags, manual_checks, price, questions` | `pipeline/build.py:169` |
| `sectors` | One row per sector: `sector, members, median_6m, above_sma200, rs_pct` | `pipeline/build.py:170-173` |
| `companies` | One entry per company with results | `pipeline/build.py:174` |
| `validation` | One row per analyst call: `symbol, name, expected_stage, source, computed_stage, verdict, price` | `pipeline/build.py:175`, rows built at `:150-153` |

`meta` keys: `model_version, generated_at, prices_as_of, results_periods, companies_with_results, priced_universe, inputs, warnings, rejected_rows, disclaimer` (`pipeline/build.py:157-167`).

Each `companies[]` entry has: `symbol, name, sector, indices, period, results_date, source, note, metrics, price, expected, py` (`pipeline/build.py:123-135`).
- `price` holds the 15 `PRICE_FIELDS` (`pipeline/build.py:37-41`, `:116`).
- `py` holds the Python result as 11 keys: `stage, status, tone, confidence, tests_left, close, score, band, flagged, price, sweet_spot` (`pipeline/build.py:135`).
- `expected` is `{stage, source}` or null (`pipeline/build.py:134`).

`universe.json` is columnar (`pipeline/build.py:187-193`):

| Field | Holds |
|---|---|
| `prices_as_of` | Same date as `meta.prices_as_of` (`pipeline/build.py:193`) |
| `cols` | `symbol, name, sector`, then the `PRICE_FIELDS` without `ca_events` (`pipeline/build.py:188`) |
| `rows` | One array per priced stock, in `cols` order, sorted by symbol (`pipeline/build.py:189-192`) |

The page reads only `rows` and `cols` of the universe file (`web/app.js:880-883`). It never compares `universe.prices_as_of` with the other file.

### B9.2 Design: the pointer

`current.json` is the only file that moves. The run writes it last, after the release folder is written, read back and hash-checked (slide 13). A held day leaves it untouched.

Illustrative example. Values are placeholders, not real hashes or ids:

```json
{
  "schema": "1.0",
  "release_id": "rel-example",
  "status": "ACTIVE",
  "model": { "version": "0.1", "spec_hash": "sha256:..." },
  "prices_as_of": "YYYY-MM-DD",
  "files": {
    "jcurve":   { "path": "/data/releases/rel-example/jcurve.json",   "sha256": "..." },
    "universe": { "path": "/data/releases/rel-example/universe.json", "sha256": "..." }
  }
}
```

| Field | Meaning | Used by |
|---|---|---|
| `schema` | `major.minor` of the contract | Page contract check (slide 19) |
| `release_id` | Names the folder. A repeat with the same id changes nothing (slide 13) | Page, run |
| `status` | The switch state: ACTIVE, PAUSED or STOPPED (slide 15). STOPPED makes the page show "data withdrawn" | Page, every load |
| `model.version`, `model.spec_hash` | Slide 18 says the release carries both | Self-check, CI |
| `prices_as_of` | Lets the page warn when the price date is more than one working day old (slide 20) | Page |
| `files.*.path`, `.sha256` | Where each file is, and what it must hash to | Page; whether the page checks hashes is Q-15 |

How a release id is built is not decided here; see DR-14 and slide 13.

### B9.3 Design: release folder

```
releases/<release_id>/
  jcurve.json
  universe.json
  manifest.json    hashes of the files in the folder, model version, spec hash (B5)
```

- A folder is written once and never edited. Rollback moves the pointer to an earlier id (slide 13).
- The two data files keep today's top-level fields (B9.1) so the app needs few changes. Adding the source list and per-field source ids (slide 20) is a minor addition.
- The release record (input hashes, gate results, accepted exceptions) is a control record, not a file in this folder. See B5 and B8.
- Retention of old folders is Q-09.

### B9.4 Versioning rules

| Change | Version step | Page behaviour |
|---|---|---|
| Add a field, add a value that old pages can ignore | Minor | Old pages keep working |
| Rename a field, remove one, change a meaning or unit | Major | App supports the current and the previous major during a switch (slide 08) |
| Pointer names a major the page does not know | Not a version step | Plain message, no market data (slide 19) |

A payload with NaN, Infinity or a schema failure cannot be accepted (slide 14). Today `clean()` turns NaN and infinity into null and `allow_nan=False` rejects any left over (`pipeline/build.py:83-88`, `:185`).

### B9.5 Cache headers (design)

| Path | Header | Why |
|---|---|---|
| `/data/current.json` | `Cache-Control: no-cache` (always revalidate) | A move of the pointer must show on the next load (slide 15) |
| `/data/releases/<id>/*` | `Cache-Control: public, max-age=31536000, immutable` | Folders never change (slide 08: "cached for a year") |
| Site files | Not decided here | |

Today the repo sets no header. Local serving is Python's `http.server` (`Makefile:26-27`), and the page asks for `cache: "no-store"` on each file (`web/app.js:873`). That flag would no longer be needed for release files.

### B9.6 The two-file replace issue today

1. `build()` runs the gate, then writes `jcurve.json` (`pipeline/build.py:178-185`).
2. Later in the same call it writes `universe.json` (`:194-197`).
3. Each write is atomic: temp file, fsync, `os.replace` (`:54-65`). The pair is not.
4. If the process stops between steps 1 and 2, or a reader loads between them, the page gets new `jcurve.json` with old `universe.json`. The page fetches both in parallel (`web/app.js:871-876`) and does not compare them.
5. The "Check a company" picker and user-entered companies take prices from `universe.json` (`web/app.js:196-201`). Report companies use the prices inside `jcurve.json`.
6. The gate reads the live `jcurve.json` only (`pipeline/build.py:177-178`). The universe file has no gate.

The design closes this: both files sit in one release folder, and the page reaches them only through the pointer (slide 08, DR-14).

---

## B10 Application

*Backs slides 18, 19, 20 and 21 (spec and engines, page load, source labels, browser data).*

### B10.1 The two engines side by side

Both engines read the model spec `models/jcurve.yaml` (21 thresholds, 43 metrics, 6 steps, 9 signs, 6 warnings and 2 price tests, counted from the file).

| Part | Python (the record) | Browser (the view) |
|---|---|---|
| Raw field list | `FIELDS`, `pipeline/metrics.py:19-38` | `FIELDS`, `web/metrics.js:6-24` |
| Derive metrics | `derive`, `pipeline/metrics.py:69` | `derive`, `web/metrics.js:49` |
| Evidence fields | `pipeline/metrics.py:18` | `web/metrics.js:5` |
| Rule parser | `RULE_RE`, `pipeline/rules.py:16` | `RULE_RE`, `web/rules.js:4` |
| Operators | `OPS`, `pipeline/rules.py:18` | `OPS`, `web/rules.js:6` |
| Default thresholds | `default_params`, `pipeline/rules.py:40` | `defaultParams`, `web/rules.js:23` |
| One rule, one node | `eval_rule` `:44`, `eval_node` `:75` | `evalRule` `:29`, `evalNode` `:55` |
| Near miss, blockers | `is_near` `:90`, `blockers` `:99` | `isNear` `:67`, `blockers` `:74` |
| Status, band | `status_for` `:109`, `band_for` `:123` | `statusFor` `:83`, `bandFor` `:92` |
| Full evaluation | `evaluate`, `pipeline/rules.py:130-187` | `evaluate`, `web/rules.js:96-147` |

Both `evaluate` functions return the same 15 keys: `stage, next_stage, tests_left, close, status, tone, confidence, stages, score, band, items, flags, flagged, price, sweet_spot` (`pipeline/rules.py:171-187`; `web/rules.js:130-146`).

Points where they differ in form but are meant to agree:
- Python casts override values to float (`pipeline/rules.py:133`); JS spreads them over the defaults (`web/rules.js:97`).
- Python has `TEXT_FIELDS` for text columns (`pipeline/metrics.py:17`); the JS file has no matching list.
- Three-state truth (true, false, unknown) is the rule in both files (`pipeline/rules.py:5-6`; `web/rules.js:2`). Unknown never counts as a pass.

The browser also owns things Python does not: display text (`STATUS_TIPS`, `TIPS`, `web/app.js:42-58`), the form field lists (`MAIN_FIELDS`, `MORE_FIELDS`, `EVIDENCE`, `web/app.js:13-36`) and number formatting (`web/app.js:88-104`).

### B10.2 Parity today

| Test | What it compares | Cases | Where |
|---|---|---|---|
| Metrics | `derive` output, every key, plus a check for keys only the JS makes | 3,000 random raw inputs, seed 11 | `tests/test_parity.py:54-66`; `tests/metrics_parity.mjs:8-21` |
| Engines | `evaluate` output on 11 summary keys, with a random threshold set on about 30% of cases | 3,000 random metric sets, seed 7 | `tests/test_parity.py:16`, `:69-86`; `tests/rules_parity.mjs:8`, `:23-31` |
| Built data | Same 11 keys for every company in `web/data/jcurve.json`, at default thresholds | One per company | `tests/rules_parity.mjs:13-19` when run with no argument; `make test` runs it if the file exists (`Makefile:24`) |

- The two random tests give the 6,000 cases of slide 18.
- Both random tests skip when `node` is missing (`tests/test_parity.py:54`, `:69`). CI installs node 22 and runs `pytest` (`.github/workflows/ci.yml:12-16`), so they run there.
- The 11 keys are summary keys only. The per-test results the drawer shows (`stages[].test`, `stages[].support`, `items`, `flags`) are not compared. The drawer reads them from `r.stages` (`web/app.js:315-316`).
- `rules_parity.mjs` compares only keys present in `expected` (`tests/rules_parity.mjs:25`).

### B10.3 Parity, proposed

| Layer | Check | When |
|---|---|---|
| Per test | Compare `stages[].ok`, each `test` and `support` node, `items[].ok`, `flags[].ok` and the `price` map, not only the 11 keys | CI random cases, and every release |
| Every company | Run the browser engine in node over every company of the candidate release at default thresholds; any difference is a hard block (slide 14) | Release smoke check (slide 13) |
| Spec hash | A changed spec hash with an unchanged `model.version` fails CI (slide 18) | CI |

- The release carries the Python per-test result so the page can check itself (B10.4). Its size and shape are not fixed; confirm during the schema work under DR-20.
- The metrics test stays as it is: it already compares every key.

### B10.4 Page load sequence

Today (`web/app.js:870-899`):

1. Fetch `data/jcurve.json` and `data/universe.json` with `cache: "no-store"` (`:871-876`). Any non-OK answer throws (`:874`).
2. Set `state.data`, `state.model` from `data.model`, and fill `state.universe` from the rows (`:878-883`).
3. Read the URL hash, build the header chip and footer from `meta` (`:885-888`; hash parser at `:697-707`).
4. Render the form and thresholds, wire events, render the list (`:889-894`).
5. On failure, show "Could not load data" (`:897-899`).

There is no contract check, no status check and no self-check today. The page recomputes every step from `companies[].metrics` (`web/app.js:205-210`) and never reads `companies[].py`.

Design (slide 19):

| Step | What happens | If it fails |
|---|---|---|
| 1 Load pointer | `GET /data/current.json`, revalidated | Plain message |
| 2 Check contract | Known major `schema`; `status` is ACTIVE or PAUSED | Plain message, no market data; STOPPED shows "data withdrawn" |
| 3 Load release | Both files from the pointer's paths; hashes checked if Q-15 is on | Plain message |
| 4 Self-check | Run `evaluate` at default thresholds for each company and compare with the release's Python result | Message that page and data do not match |
| 5 Merge | The user's companies and evidence (B10.6) | |
| 6 Evaluate | With the thresholds from the hash (`p.<name>`) or the defaults | |
| 7 Render | | |

The self-check runs at default thresholds, before the user's thresholds apply, so a changed threshold never trips it.

### B10.5 Source labels

Today the source text is typed into the page, and one label is used for every report company.

| Text | Where |
|---|---|
| "Typed in by hand from the inflection report PDF you shared. Not yet checked against company filings." | `web/app.js:250` |
| "from report" (list chip) and "your numbers" | `web/app.js:285-286` |
| "from report, not yet checked" (drawer) | `web/app.js:318` |
| "Real NSE prices up to <date>" | `web/app.js:353` |
| "typed in by hand from the inflection report PDF you shared" (What's real, results line) | `web/app.js:604` |
| "The report's step calls come from that PDF and from a stage chart in an AI chat screenshot. No named analyst made them." | `web/app.js:607` |
| Price text (`TIPS.prices`), "official NSE daily files" | `web/app.js:56`, `:603` |

Not shown anywhere: `meta.inputs`, `meta.warnings`, `meta.rejected_rows`. Only `prices_as_of`, `priced_universe`, `disclaimer`, `model_version` and `generated_at` from `meta` are read in `web/app.js`.

The data already has one per-company source string: `companies[].source` (`pipeline/build.py:130`). The drawer shows it under "Where the numbers come from" (`web/app.js:356-357`).

Design (slide 20, DR-19). Names are working names:

| Payload part | Content |
|---|---|
| `sources` | One entry per source from `models/sources.yaml`: id, label, kind, verified, licence class (A-E) |
| Per company | A map from field group to source id |
| Page | Builds every label from these two; no source text typed in `app.js` |

- A field with no source or no value shows "no data", never a pass.
- "What is real here" lists sources and dates, rejected rows, accepted exceptions (Q-07) and what is missing.
- A field from a source not cleared for display cannot be accepted (slide 14).

### B10.6 Browser storage

| Key | Value shape | Written at |
|---|---|---|
| `jcurve.mine.v1` | `{ "<SYMBOL>": { "raw": { <field>: number }, "saved": "<ISO timestamp>" } }` | `web/app.js:575-576`; delete `:586-587`; undo `:591` |
| `jcurve.evidence.v1` | `{ "<SYMBOL>": { "<ev_key>": 0, 1 or null } }` | `web/app.js:802-807` |

Facts:
- Keys are defined at `web/app.js:8` and read at load (`:66-67`). `load()` returns `{}` on any parse error (`:76-82`); the old value is then overwritten at the next save.
- `raw` keys come from the form fields: `MAIN_FIELDS` and `MORE_FIELDS` (`web/app.js:13-29`).
- Evidence keys are `ev_capacity, ev_customer, ev_orders, ev_utilisation, ev_guidance` (`web/app.js:30-36`). An evidence value equal to the release value is dropped, not stored (`:803`, `:805`).
- A company in `mine` replaces the report entry in the list (`web/app.js:206-209`).
- Thresholds and filters are not in storage. They live in the URL hash: `tab, q, stage, co, p.<name>` (`web/app.js:697-717`).
- Storage is tied to the site origin, so a new address starts empty (slide 21).
- Hand-typed text is escaped by `esc` before it reaches the page (`web/app.js:7`).

### B10.7 Export file (design)

Today there is no export or import. A search of `web/app.js` for export, download, `Blob` and `createObjectURL` finds none. DR-25 proposes "Download my companies" and "Load a file"; slide 21 says the file carries a schema version and the same file is accepted by a v2 account.

The schema name below is a placeholder; it is not decided.

```json
{
  "schema": "<name>/1",
  "exported_at": "ISO timestamp",
  "mine":     { "<SYMBOL>": { "raw": { }, "saved": "ISO timestamp" } },
  "evidence": { "<SYMBOL>": { "ev_capacity": 1 } }
}
```

| Rule | Detail |
|---|---|
| Content | The two stored values, unchanged, so one file maps to the two keys |
| Load | Proposed: validate `schema` first and refuse an unknown major. Which majors are accepted is not decided |
| Merge | Not decided; whether a load replaces or merges with what is stored is open under DR-25 |
| Privacy | The file is the user's act (licence class D, slide 24). The page may talk only to its own origin (slide 21) |
| Name | Not fixed |

Open: when hand-entered evidence expires (Q-21).

## B11 Security

*Backs slides 22-26: trust zones, licence classes, governed changes, secrets, input handling, incidents.*

### B11.1 Trust zones and controls

Design. The edge is the only public door. Every arrow in the table crosses a control that is authenticated and logged.

| Zone | What is in it | Controls | Allowed to call |
|---|---|---|---|
| Z0 Outside | Browsers, NSE archive, results vendor | Trusted for nothing. Every download is parsed as hostile input (B11.5). | Browsers call Z1 only |
| Z1 Edge | TLS, access control, headers; serves files only | Access list for beta; headers in B12.4; read-only binding to the published bucket; the stop rule on `/data/*` (slide 15) | Published bucket (read) |
| Z2 Runner | Pipeline container | No inbound port. Outbound allow-list (B12.2). Keeps no state. Tokens scoped per store (B11.4). | NSE, vendor, Z3, notifier |
| Z3 Stores | raw, lake, control (private); published (private except through the edge) | Per-environment buckets and tokens. No public bucket URL. | Reached from Z2 (write) and Z1 (read published only) |
| Z4 Secrets | Vendor key, bucket tokens, deploy token | Held in a secret store, never in the repo. Rotated on any incident. | Read by Z2 and CI only |
| Z5 Admin | GitHub, consoles | MFA. Changes by pull request and CI (B11.3). | Configures Z1 and Z2 |

Today there is no edge, runner container or bucket. The site is served by `python3 -I -m http.server 8765 --bind 127.0.0.1` (`Makefile:27`). Data stays under `data/` and `web/data/`, both ignored by git (`.gitignore:5-6`). Hosting and runner choices are open: Q-03, Q-04 (DR-10, DR-21, DR-22).

### B11.2 Licence classes and how the build enforces them

| Class | Examples in this repo | Where it may live | Enforcement (design) |
|---|---|---|---|
| A Never commit, never publish | Secrets; raw vendor files that forbid redistribution | Secret store; raw bucket (private) | Secret scan in CI; a field from a class A source in a release makes the release refused and the file quarantined |
| B Private until licensed | NSE-derived prices and price metrics | Beta and local, behind access control | Not allowed in Preview or in a public Production; see table below |
| C Publish as derived readings | Metrics, steps, checklist from a source cleared for display | Any environment the source is cleared for | Every field names a source id and an as-of date |
| D The user's own | Numbers and evidence typed in the browser | Browser storage only (`web/app.js:8`, `:83`) | No upload path exists; the page may call only its own origin (B11.5) |
| E Open | Code, model spec, docs | The repo (public) | None needed |

Which class may appear in a release or on a site, by environment (design, from slides 24 and 28 and DR-19, DR-23):

| Class | Local | Preview | Beta | Production |
|---|---|---|---|---|
| A | Never in a release or the repo | Same | Same | Same |
| B | Yes | No | Yes, allow-list | Only after the NSE display licence (Q-17) |
| C | Yes | Synthetic sample only | Yes | Only if the source is cleared for display |
| D | Browser only | Browser only | Browser only | Browser only |

How the build enforces it (design):

1. `models/sources.yaml` gives each source an id, label, kind, verified flag and licence class. A per-environment "cleared for" setting is part of DR-19; its exact field name is not decided.
2. The payload lists the sources and, per company, which source each field group came from.
3. `check_config` (task 2) refuses a config in which a source has no class.
4. The release smoke check (slide 13 step 2) is extended to walk every field group, look up its source and class, and refuse the release if the environment is not cleared for it. This is a hard block with no override (slide 14).
5. A suspended source in `sources.yaml` withdraws every release that contains it (slide 15).

Today none of this exists. The source text is fixed in the page (`web/app.js:250`, `:318`, `:604`, `:607`). Only one `source` per company survives a merge, because `merged.setdefault(...).update(row)` lets a later file overwrite it (`pipeline/fundamentals.py:129`, `:109`). Whether a closed beta counts as display under NSE terms is open: Q-19.

### B11.3 Governed changes

A governed change is a pull request that passes machine checks. The record is the commit, the run record and the release record.

| Governed item | Where it lives | Machine check on the pull request (design) | Built today |
|---|---|---|---|
| Model spec | `models/jcurve.yaml` | Model integrity, rule semantics, parity, spec hash vs version (slide 18) | Integrity and parity tests run; spec-hash check not built |
| Gate thresholds | `models/gates.yaml` | Schema check of the file | Not built (file does not exist) |
| Sources and licence classes | `models/sources.yaml` | Every source has a class | Not built (file does not exist) |
| Aliases | `models/import_aliases.yaml` | Loads; no alias maps to two fields | File exists; check not built |
| Access list | Edge config (Q-03) | Reviewed in the pull request | Not built |
| Secrets | Secret store | Secret scan on the repo | Not built (`docs/03-cicd-and-quality.md:55` lists gitleaks; `:57` says planned) |
| Stop and resume | Control record | Reason is required; written to the run record | Not built |
| Accept a soft gate | Control record | One gate at a time, reason required, shown on the site (Q-07) | Today `--force` waves all gate failures through at once and records nothing (`pipeline/build.py:179`, `:207`) |

Today CI runs `pytest` only (`.github/workflows/ci.yml:16`), on pull requests and pushes to `main` and `dev` (`.github/workflows/ci.yml:3-5`). `main` is not protected yet; the public repo allows it (Q-16, DR-24, DR-26). When a second person joins, their approval becomes required on `models/`, `.github/` and `infra/` (DR-24). `infra/` does not exist in the repo yet.

### B11.4 Secrets

No secret exists in the code today: the NSE fetch needs no key (`pipeline/fetch_nse_archives.py:56-57`, only a `User-Agent` header). The list below is the design.

| Secret | Used by | Lives in | Scope rule |
|---|---|---|---|
| Results vendor key | Runner, task `fetch_results` | Runner secret store | Read-only API key. Vendor is open: Q-01 |
| Raw, lake, control bucket token | Runner | Runner secret store | Read and write on this environment's three private buckets only |
| Published bucket write token | Runner | Runner secret store | Write to this environment's published bucket only. Cannot deploy site code (DR-14) |
| Published bucket read binding | Edge | Edge config, as a binding not a key | Read only |
| Site deploy token | CI | GitHub Actions secrets | Deploys site files only; held by CI, not by the runner |
| Preview bucket token | CI | GitHub Actions secrets | Preview bucket only (slide 29) |
| Notice and heartbeat credential | Runner | Runner secret store | Send only. Channel is open: Q-14 |

Rules: one set of tokens per environment (slide 28). No secret in the repo or in an image layer. CI uses short-lived tokens (`docs/01-HLD.md:186`). The runner secret store depends on where the runner runs: Q-04. Rotation is a recover step in B11.6.

### B11.5 Input handling

Every download and every file the user types or loads is treated as hostile text.

| Input | Where it is parsed | What stops bad input | Gap |
|---|---|---|---|
| NSE price CSV | `load_bhav`, `pd.read_csv(..., dtype=str)` then `pd.to_numeric(errors="coerce")` (`pipeline/prices.py:50-62`, `:65-66`) | A body starting with `<` is not cached (`pipeline/fetch_nse_archives.py:61-64`). A bad number becomes NaN; the JSON write uses `allow_nan=False`, so a NaN left in the payload fails the write (`pipeline/build.py:185`) | No check for header, one DATE1 or row band on arrival: Gate 1 is design (slide 16) |
| Results CSV | `read_csv` (`pipeline/fundamentals.py:70-111`) | UTF-8 with BOM accepted (`:73`); no symbol column means the file is skipped (`:77-78`); a bad cell rejects the row with a reason (`:86-96`); no symbol and duplicate symbol rejected (`:99-107`) | Rejected rows are never shown to users (slide 20) |
| Number cells | `parse_value` (`pipeline/fundamentals.py:57-67`) | Strips `,`, `₹`, `%`, Unicode minus and en dash, trailing "Cr"; brackets mean negative; anything else raises | None found |
| Evidence cells | `parse_value` (`pipeline/fundamentals.py:50-56`) | Yes or no words only; other text raises | None found |
| Reference CSV | `read_rows`, `csv.DictReader` with stripped keys and values (`pipeline/build.py:49-51`) | Strips whitespace only | Row count against the last copy is design (slide 16) |
| Page link hash | `readHash` (`web/app.js:697-707`) | `tab` is checked against a fixed list; a `p.<name>` parameter must be a known name and a finite number | `q`, `stage` and `co` are free text. `q` is used lower-cased as a filter (`web/app.js:274`); `co` is compared with symbols |
| Browser storage | `load` (`web/app.js:76-82`) | `JSON.parse` in try/catch; bad JSON becomes `{}` | No schema check on load; keys carry `v1` (`web/app.js:8`). The file export is DR-25 |
| Text shown on the page | `esc` (`web/app.js:6-7`) | Escapes `& < > " '`; null becomes an empty string | `esc` is applied by hand at each call site |

Escape rule (design): every value put into an `innerHTML` template goes through `esc`. Examples today: company names and symbols (`web/app.js:288`), tooltip text in an attribute (`web/app.js:84`). Values not escaped today are numbers and fixed strings from the page, such as `data-stage="${v}"` (`web/app.js:266`) and `style="--i:${Math.min(i, 12)}"` (`web/app.js:287`). A new template that puts data in without `esc` is a defect. The browser smoke test planned in `docs/03-cicd-and-quality.md:33` should include a payload with markup in a company name.

The page makes one kind of network call: two same-origin `fetch` calls for `data/jcurve.json` and `data/universe.json` (`web/app.js:872-876`). The only `<script>` in `web/index.html` is `app.js` (`:102`), and the file holds no external URL. The page also tells search engines to stay away (`web/index.html:6`).

### B11.6 Incident severities and steps

| Sev | Meaning | Response | Who | Review |
|---|---|---|---|---|
| 1 | Wrong data live, or a licence or security exposure | Stop or roll back at once | Maintainer | Written note in the record |
| 2 | A day held, or data stale by more than one session | Next working window | Maintainer | With the day's run record |
| 3 | Warnings | None at once | Maintainer | Weekly |

Steps (slide 26). Support is best effort; the system fails safe.

| Step | Data fault | Licence or security fault |
|---|---|---|
| 1 Detect | Gate failure, missed heartbeat, stale pointer | Secret alert, vendor or NSE notice, a class A or B field found in the wrong place |
| 2 Triage | Maintainer reads the run record | Maintainer decides the severity |
| 3 Contain | Automatic: the day is held and the previous release stays | Set the switch to STOPPED. It takes effect on the next page load (slide 15). Then roll the pointer back if a bad release is live |
| 4 Tell | Notice to the maintainer; "What is real here" shows the hold | Notice on the site; tell the vendor or NSE; pass any legal notice to counsel. Channel: Q-14 |
| 5 Recover | Corrected input or an accept with a reason | Rotate every secret the exposure could have touched (B11.4), purge the file or history (Q-11), resume, write a note in the record |

The sev 1 trigger "a licence or security exposure" has no automatic detector today. The secret scan and the licence check in B11.2 are what would raise it.

## B12 Infrastructure

*Backs slides 27-30: environments, network, container, edge, recovery.*

### B12.1 Environments

Design. One site build is promoted unchanged. Each environment has its own buckets, pointer and tokens (slide 28). Names are not decided; `<env>` stands for the environment.

| | Local | Preview | Beta | Production |
|---|---|---|---|---|
| Site | `make serve` (`Makefile:26-27`) | One URL per pull request | Behind an allow-list | Public, after the NSE licence (Q-17) |
| Data | Real, in `data/` | Synthetic sample, labelled as sample (DR-23) | Real daily releases | Real daily releases; display-cleared sources only |
| Raw, lake, control buckets | Folders under `data/` | None | `<env>` private buckets | `<env>` private buckets |
| Published bucket and pointer | `web/data/` files today; a pointer is design | A preview bucket only (slide 29) | Own published bucket, own `current.json` | Own published bucket, own `current.json` |
| Runner | The maintainer's laptop | None; CI builds the sample | Runner, or laptop standby | Runner, or laptop standby |
| Tokens | None | Preview bucket token and deploy token, held by CI | Own set (B11.4) | Own set (B11.4) |
| Who | Maintainer | Reviewers | Invited users | Everyone |
| Class B allowed | Yes | No | Yes | Only after the licence |

Notes.

- `docs/03-cicd-and-quality.md:16` says Preview shows "same as last published". Slide 28 and DR-23 replace this with synthetic data.
- The two data files, `web/data/jcurve.json` and `web/data/universe.json`, are the whole of "Published" today. They are written one after the other (`pipeline/build.py:185`, `:194-197`).
- The beta allow-list covers people working on the product until Q-19 is answered.
- Where Beta and Production data come from, and which service holds the buckets, depends on Q-03 and Q-04.

### B12.2 Network allow-list

Design. The runner has no inbound port. It calls out to a fixed list.

| Destination | Used for | Basis | Status |
|---|---|---|---|
| `nsearchives.nseindia.com` | Price files and reference lists | URLs at `pipeline/fetch_nse_archives.py:27-37` | Known. Whether it serves datacentre addresses is not known; a fetch trial decides (DR-21, Q-04) |
| Results vendor host | Results pull | Slide 29 | Open: Q-01 |
| Bucket endpoints for this environment | Store reads and writes | Slide 29 | Open: Q-03, Q-04 |
| Notifier and heartbeat endpoints | Notice and heartbeat | Slide 29 | Open: Q-14 |

Everything else is blocked. Today the pipeline calls only the `nsearchives` host. DR-05 says prices come from the public archive with no protected endpoints. The fetcher times out after 30 seconds (`pipeline/fetch_nse_archives.py:57`) and tries up to three times (`:52`) with jittered waits (`:41-43`), honouring `Retry-After` (`:46-49`, `:75`). It sends a browser string as its name (`:23-26`); whether to use an honest product name is Q-20.

Inbound (design): users reach only the edge, over HTTPS. CI reaches the edge and the preview bucket only. A v2 API would sit behind the same edge under `/api/*` (slide 29; seam in B14).

### B12.3 Container

Design (DR-21): the runner is one container image that keeps no state. State is in the buckets.

| Item | Design |
|---|---|
| Image contents | Python 3.13 and the locked dependencies; the pipeline code; `models/` |
| Entry point | `python -m pipeline.run` (DR-15) |
| Start | A schedule. Times are proposed on slide 12 and tuned from recorded arrival times (Q-05) |
| Inputs | Environment name and bucket settings from the secret store; nothing else |
| Local disk | Scratch only. A failed run resumes from the failed task by reading files again (slide 11) |
| Network | Outbound only, per B12.2 |
| Standby | The laptop runs the same image against the same buckets (slide 30) |
| Where it runs | A managed job, a small VM, or the laptop. A five-day fetch trial decides: Q-04 |

Today the repo has no Dockerfile, no `infra/` folder and no run entrypoint; the build is `python -m pipeline.build` (`Makefile:20`). CI and `make setup` use Python 3.13 and `uv` (`.github/workflows/ci.yml:11`, `:15`; `Makefile:7`).

### B12.4 Edge configuration

Design (DR-22). One origin serves the site files and `/data/*`, so the page needs no cross-origin setup. The edge product is proposed in Q-03; the rows below are what the edge must do whichever host is chosen.

| Path | Cache rule | Why |
|---|---|---|
| `/data/current.json` | Always revalidated | The pointer must be fresh; a stop reaches the next page load (slides 8, 15) |
| `/data/releases/<id>/*` | Cached for a year | A release folder never changes (slide 8) |
| Site files (`index.html`, `app.js`, `rules.js`, `metrics.js`, `style.css`) | Not decided | They are promoted as one build, so they should change together; settle with the deploy design in B13 |

Today the page fetches with `cache: "no-store"` (`web/app.js:873`), which skips the browser cache for both data files. Under the new rules the pointer is revalidated and release files use the cache.

Response headers. Only `connect-src 'self'` comes from the LLD (slide 29). The other rows are a proposed baseline, not stated in the LLD, and are for review.

| Header | Value (proposed) | Reason |
|---|---|---|
| `Content-Security-Policy` | `default-src 'self'; connect-src 'self'; script-src 'self'; frame-ancestors 'none'` plus a style rule, see below | Typed numbers cannot leave the origin (slide 21); no third-party script (slide 19) |
| `X-Content-Type-Options` | `nosniff` | Stop a data file being read as script |
| `Referrer-Policy` | `no-referrer` | Send no page address to other sites |
| `Strict-Transport-Security` | Set by the host | TLS only |
| Access control | Allow-list in Beta (Q-19); none in Production after the licence (Q-17) | Slide 24 |

`script-src 'self'` and `connect-src 'self'` fit today's code (one same-origin script, same-origin fetches; B11.5). `style-src 'self'` would not: `web/app.js:287` and `:635` put `style="..."` attributes into `innerHTML`, which a strict style rule blocks. Either allow inline style attributes or move those two values to classes or CSS custom properties set from script. This is a decision for the build of the edge; it is not on the decisions list.

The edge also holds a second stop rule on `/data/*` that covers cached files (slide 15).

### B12.5 Recovery

Proposed targets (slide 30):

| Target | Value |
|---|---|
| Released days lost | None |
| Site back | Within 1 hour |
| Runner back | Within 4 hours |
| Full rebuild | Within 30 minutes |

The record is git plus four stores. Everything else is rebuilt.

| Part | In the record | How it is protected |
|---|---|---|
| Code, model, config | git | Remote repo |
| Raw | Raw bucket | Kept for good (Q-09) |
| Hand-made inputs | Versioned store | Home is open: Q-10. Until then, `make backup-inputs` (B12.6) |
| Control records | Control bucket | Kept for good (Q-09) |
| Clean, Metrics, Published | Rebuilt | 30 releases kept hot, then one per month (Q-09) |

Rebuild steps (design):

| # | Case | Steps |
|---|---|---|
| 1 | Bad release live | Move `current.json` back to an earlier release id. One step, no deploy (slide 13) |
| 2 | Edge host lost | Deploy the same site build to the new host; point the host at the published bucket. Edge host choice: Q-03 |
| 3 | Runner lost | Start the same image on the standby laptop or a new host with the same bucket settings (DR-21, Q-04) |
| 4 | Published bucket lost | Run the rebuild from Raw and hand-made inputs: Clean, Metrics, then release |
| 5 | Everything lost except git | Restore Raw and hand-made inputs from their stores, then step 4 |

A rebuild reads the Raw layout by session date (task 7) and writes a new release. It does not need any old Clean or Metrics file.

### B12.6 The hand-made inputs gap

Today the hand-made inputs exist only on this laptop. `data/` is ignored by git (`.gitignore:5`), and the build reads them from there:

| File | What it is | Read at |
|---|---|---|
| `data/manual/inflection_report_q2fy27.csv` | Hand-made results | Default inputs `data/fundamentals` and `data/manual` (`pipeline/build.py:205`) |
| `data/validation/expected_stages.csv` | Analyst calls | `pipeline/build.py:108-109` |

`data/fundamentals/` is empty. Raw price and reference files in `data/raw/` can be fetched again from the NSE archive while the archive still serves them. The hand-made files cannot be fetched from anywhere, so a lost laptop loses them. Git does not cover them either: `.gitignore:4` is a comment saying nothing under these folders is committed, and `data/` is ignored at `:5`.

A local backup tool exists. `make backup-inputs` (`Makefile:16-17`) runs `pipeline/backup_inputs.py`. It copies `data/manual` and `data/validation` into a checked `.tar.gz` with a `.sha256` file, in `BACKUP_DIR` (`Makefile:2`, default `~/Backups/inflekt`). That folder is on the same laptop, so a lost laptop still loses it unless `BACKUP_DIR` points to a synced or external folder (`README.md:23`). The off-laptop home is still open: Q-10 (a private, versioned bucket). It must land before the runner leaves the laptop. Q-11 covers data files already in git history: the repo is public, so they are purged now (DR-26).

## B13 Delivery pipeline

*Backs slide 25 (one maintainer, the machine holds the second key) and `docs/03-cicd-and-quality.md`.*

### CI jobs: today and planned

Today one workflow, `.github/workflows/ci.yml`, has one job, `test`. It runs on every pull request and on pushes to `main` and `dev` (`.github/workflows/ci.yml:2-5`). The steps are: checkout, set up uv, set up Node 22, `uv sync --python 3.13`, then `pytest` (`.github/workflows/ci.yml:10-16`).

| Check | State today | Where | Planned job |
|---|---|---|---|
| Unit tests (rules, metrics, prices, model, fetch, importer, build I/O, input backup) | Built | `.github/workflows/ci.yml:16`; files in `tests/` | Stays |
| Parity, Python vs browser | Built; runs inside pytest and skips if Node is missing | `tests/test_parity.py:54`, `:69` | Stays; adds per-test results (slide 18) |
| Model integrity | Built | `pipeline/model_check.py:30`; `tests/test_model.py` | Joins the config-integrity check over `models/gates.yaml` and `models/sources.yaml` |
| Lint | Not built. `ci.yml` has no lint step | `docs/03` | Lint job |
| Secret scan (gitleaks) | Not built. `ci.yml` has no such step | `docs/03` | gitleaks job |
| Build on fixture data | Not built | `docs/03` | Fixture build job (synthetic sample, DR-23) |
| Playwright smoke | Not built | `docs/03` | Smoke job: load, filter, check a company |
| Spec hash check | Not built. Nothing in `pipeline/` or `web/*.js` hashes the model | slide 18 | Fails CI when the spec hash changes and `version` does not |
| Report-reproduction test | Skips in CI, because `data/manual` is out of git | `tests/test_rules.py:75-76`; `.gitignore:5` | Runs again once the fixture exists |

Note: `models/gates.yaml` and `models/sources.yaml` do not exist yet. `models/` holds `import_aliases.yaml` and `jcurve.yaml` only. The config-integrity check over the two new files is design.

### Planned job order

`docs/03` shows this order. It is design, not built.

```mermaid
flowchart LR
  A["Lint"] --> B["pytest and parity"] --> C["Config integrity<br/>spec hash"] --> D["gitleaks"] --> E["Fixture build"] --> F["Playwright smoke"] --> G["Preview deploy"]
```

Preview deploys carry synthetic data only (DR-23, proposed). In `docs/03` the Playwright smoke test gates the `dev` to `main` pull request, not the `feature/*` one (`docs/03-cicd-and-quality.md:32-33`).

### Branch model

| Branch | Today | Design |
|---|---|---|
| `main` | Exists on `origin` | Live code. |
| `dev` | Named in `docs/03` and in the CI trigger (`.github/workflows/ci.yml:5`), but not on `origin` | Open: keep the two-branch model of `docs/03`, or merge straight to `main`. The LLD does not decide. |
| `feature/*` | Not a convention yet; local branches are named by topic (for example `lld`, `importer-hardening`) | Pull request into the next branch, with checks. |

Note: `docs/03` shows `feature/*` to `dev` to `main`. `origin` has `main` only (checked with `git ls-remote --heads origin`), so that flow is not in use today.

### How a model change is governed

A model change is a pull request that edits `models/jcurve.yaml` and its tests together (`docs/03`, Quality standards). Gate thresholds in `models/gates.yaml` and source lines in `models/sources.yaml` follow the same path (slide 25).

| Step | What happens |
|---|---|
| 1 | Pull request changes the spec, the tests, and `version` in the same change. |
| 2 | CI runs integrity, rule tests and parity. A changed spec hash with an unchanged `version` fails CI (slide 18). |
| 3 | Merge. The next run reads the new spec. |
| 4 | The release carries the model version and spec hash (slide 18). |

Today `version` is `"0.1"` (`models/jcurve.yaml:15`) and nothing checks it against the content.

### Q-16: the branch protection gap

The repo is public, so GitHub allows branch protection on `main` (DR-26). It is not turned on: the API answers "Branch not protected". So nothing stops a direct push to `main`, and a red CI run does not block a merge. Until Q-16 is decided:

- The rule is a working habit, not an enforced control.
- When a second person joins, their approval becomes required on `models/`, `.github/` and `infra/`. `infra/` does not exist today.
- Recommendation in Q-16: protect `main` with the CI job required, and name a second approver before public launch.

## B14 v2 seams

*Backs slides 05, 21 and 29, and DR-12, DR-25, Q-18.*

v1 builds seams and no v2 service. v2 scope and timing are open (Q-18, DR-12). Nothing in v1 depends on a v2 choice.

### The three seams

| Seam | v1 builds | v2 later uses it to |
|---|---|---|
| Release event file | The run writes a release event file (slide 05). | Feed v2 alerts. |
| Browser data export | "Download my companies" and "Load a file": one JSON file with a schema version (DR-25, slide 21). | Accept the same file in a v2 account. |
| `/api/*` on the same edge | Nothing served. The path sits behind the same edge as the site (slide 29). | Put the v2 API behind the edge with no cross-origin setup. |

### Release event file

Proposed design. The LLD fixes neither the field list nor the file location. A starting set that points at the release and copies no data from it:

| Field | Meaning |
|---|---|
| `release_id` | The release folder name |
| `session_date` | The trading day |
| `model_version`, `spec_hash` | As on the release |

Open: when the file is written, what happens on a held day, and whether it carries a status. Today the code writes no event or run record: `pipeline/build.py` writes `jcurve.json` and `universe.json` only (`pipeline/build.py:185`, `:194-197`).

### Export file accepted by v2

Today the page keeps two browser-storage keys: `jcurve.evidence.v1` and `jcurve.mine.v1` (`web/app.js:8`). Each entry in `mine` holds `raw` (the typed numbers) and `saved` (an ISO time) (`web/app.js:575`). Today there is no download or load: nothing in `web/app.js` writes or reads a file.

| Part of the export file | Source |
|---|---|
| `schema` version | New |
| `mine`: symbol to `{raw, saved}` | `jcurve.mine.v1` |
| `evidence` | `jcurve.evidence.v1` |

Design: load refuses an unknown major schema version. The file holds only the user's own data, never release data. Saved data is tied to the site address, so a move from the tunnel to a real address loses it without an export (slide 21).

### `/api/*` behind the same edge

The edge serves the site, `/data/*` and, later, `/api/*` on one origin (slide 29). That lets the page keep `connect-src 'self'` (slide 29). v2 sketch in `docs/04`: FastAPI and Postgres in an India region, with tables `users`, `watchlists`, `watchlist_items`, `alert_rules`, `alert_events`, `audit_log`. DR-12 is proposed, not accepted.

Today the one `fetch` in `web/app.js` uses `cache: "no-store"` (`web/app.js:873`).

### What is deliberately not built

- No accounts, sign-in, server-side saved lists or alert rules in v1 (DR-09 keeps user data in the browser).
- No alerts worker, no Postgres, no FastAPI service.
- No `/api/*` route served.
- No sync of browser data to a server.

All of it waits on the licence and on Q-18: "after the licence; seams only until then".

## B15 Build order

*Backs slides 11, 12, 13, 14, 16, 18, 19, 20, 25, 31.*

Nine steps, in this order. Each step ships on its own and leaves the site working. A step starts when the steps it depends on are done. No step has a date or a length; the order is the plan.

| # | Step | Implements | Depends on | Waits on |
|---|---|---|---|---|
| 1 | IST dates and a freshness check | Slide 12 | none | none (Q-12 is for notices only) |
| 2 | Release folders and the pointer | DR-14; slides 08, 13 | 1 | Q-15 (hashes in the pointer) |
| 3 | Run entrypoint and run record | DR-15; slides 11, 13, 15 | 1, 2 | Q-14 (notice channel); until then notices go to the run log |
| 4 | `models/gates.yaml`, three levels, accept with a reason | DR-16; slides 14, 16 | 2, 3 | Q-06 (thresholds), Q-07 (show exceptions) |
| 5 | Per-test parity and the page self-check | DR-20, DR-25; slides 18, 19, 21 | 2 | none |
| 6 | `models/sources.yaml`, source in the payload, show rejected rows and warnings | DR-19, DR-13; slides 09, 20, 24 | 4, 5 | Q-19 (who may be invited in beta); the build rule itself does not wait |
| 7 | CI gaps | DR-23, DR-24; slide 25; `docs/03` | 2 | Q-08 (preview data), Q-16 (allowed now that the repo is public; not turned on) |
| 8 | Data model and results adapter | DR-17, DR-18, DR-08, DR-07; slides 09, 17 | 3, 4, 6 | Q-01 (vendor), Q-02 (corporate actions), Q-21 (evidence expiry); Q-13 does not block |
| 9 | Platform | DR-10, DR-11, DR-21, DR-22; slides 27 to 30 | 2, 3, 7 | Q-03, Q-04, Q-09, Q-10, Q-16, Q-19 (before beta), Q-17 (before public), Q-20 (fetch trial), Q-11, Q-18 (seams only) |

### Step 1. IST dates and a freshness check

- **Delivers:** the fetcher and the run use the Indian date, not the machine's. The build reports when `prices_as_of` is older than the newest session that arrived.
- **Today:** the fetcher reads `dt.date.today()` at `pipeline/fetch_nse_archives.py:98` and `:134`. Nothing compares `prices_as_of` with anything (`pipeline/build.py:160`).
- **Note:** until step 4 the freshness check is a warning in the build output. In step 4 it moves into `models/gates.yaml` as a gate.
- **Done when:** a test with a clock at an hour where UTC and IST fall on different days picks the IST date; a fixture with stale prices produces the freshness message.

### Step 2. Release folders and the pointer

- **Delivers:** `releases/ID/jcurve.json` and `universe.json` written once, then `current.json` moved. The release record holds id, input hashes and model hash. The app reads the pointer, then the release.
- **Today:** `jcurve.json` is written at `pipeline/build.py:185`, then `universe.json` at `:194-197`, each with its own `write_atomic` (`:54`). The app fetches both by fixed name (`web/app.js:870-877`). The build and fetch code compute no hash. The only hashing is in `pipeline/backup_inputs.py`, which hashes backup files.
- **Done when:** a build killed between the two files leaves the pointer on the earlier release; a rerun with the same inputs creates no new release; moving the pointer back to an earlier id restores the earlier site; the pointer write refuses if it no longer names the expected release.
- **Detail:** file layout and pointer fields are in B8 and B9.

### Step 3. Run entrypoint and run record

- **Delivers:** `python -m pipeline.run` with the fourteen tasks of slide 11, each reading and writing files, and one run record per run. The switch is read at the start and again before the pointer moves (slide 15).
- **Today:** `build()` does intake, compute and write in one function (`pipeline/build.py:91-198`). A skipped session raises a bare `ValueError` (`pipeline/prices.py:82`), which ends the build with a traceback and no record.
- **Done when:** a run killed in task 9 resumes at task 9; a failed task is named in the run record; a PAUSED switch lets the run finish and releases nothing.
- **Detail:** task contract and record fields are in B6.

### Step 4. gates.yaml, three levels, accept with a reason

- **Delivers:** every check in B7 as a line in `models/gates.yaml` with a level (hard block, soft block, warn) and a threshold. Soft gates are accepted one at a time with a written reason, recorded in the release record. Three new gates: coverage within 5%, step drift within 10%, freshness (`docs/03-cicd-and-quality.md:66`, `:68`, `:70`). `--force` is removed.
- **Today:** `gate()` has two checks (`pipeline/build.py:68-80`). `--force` skips all of them and records nothing (`:179`, `:207`).
- **Done when:** each hard gate has a failing fixture that no accept can pass; a soft gate accepted without a reason is refused; an accepted gate appears in the release record; each of the three new gates has a failing fixture. Thresholds start at the values in Q-06; the review that Q-06 asks for changes the file, not the code.
- **Detail:** gate list in B7; accept command in B8.

### Step 5. Per-test parity and the page self-check

- **Delivers:** the payload carries each company's full Python result (every step test and checklist sign, not 11 keys). The release check compares the browser with it for every company. The page runs the same comparison at default thresholds on load and shows the banner of slide 19. "Download my companies" and "Load a file" (DR-25).
- **Today:** the payload keeps 11 keys under `py` (`pipeline/build.py:135`). Rules parity checks the same 11 keys (`tests/test_parity.py:16`, `tests/rules_parity.mjs:8`). The page re-evaluates every company (`web/app.js:210`, `:486`) and never reads `py`. Storage keys are `jcurve.mine.v1` and `jcurve.evidence.v1` (`web/app.js:8`); there is no export.
- **Done when:** a test that edits one threshold in `web/rules.js` makes the release check fail and the page banner appear; a spec hash change with the same version fails CI.
- **Detail:** B10.

### Step 6. sources.yaml and the source in the payload

- **Delivers:** `models/sources.yaml` with one line per source (id, label, kind, verified, licence class). The payload carries the list and, per company, a source id for each field group. The page builds every label from it. "What is real here" shows `rejected_rows`, `warnings`, `inputs` and accepted exceptions (Q-07). The build refuses a release holding a field from a source not cleared for the environment.
- **Today:** source text is typed into the page (`web/app.js:250`, `:318`, `:604`, `:607`). One `source` per company survives the merge (`pipeline/fundamentals.py:109`, `:129`). `meta.inputs`, `meta.warnings` and `meta.rejected_rows` are written (`pipeline/build.py:164-166`) and never read by `web/app.js`.
- **Done when:** none of the four typed strings remain in `web/app.js`; a rejected row in a fixture is visible on the page; a fixture field from a source of the wrong licence class stops the build.
- **Detail:** B3, B9, B10, B11.

### Step 7. CI gaps

- **Delivers:** lint, secret scan, build on a synthetic fixture release, parity on that build, and the browser smoke test, all in CI. The report-reproduction test runs from the fixture.
- **Today:** CI runs `pytest` only (`.github/workflows/ci.yml:16`). The report test skips when `data/manual` has no CSV (`tests/test_rules.py:75-76`), which is always so in CI because `data/` is ignored (`.gitignore:5`).
- **Done when:** `ci.yml` has a job for each check in `docs/03-cicd-and-quality.md:47-55` and the report-reproduction test no longer skips in CI.
- **Detail:** B13.

### Step 8. Data model and results adapter

- **Delivers:** results stored per company-period, append-only (DR-17). `security_id` with symbol and ISIN as dated attributes (DR-18). `derive` unchanged, fed by a view that builds q0, q1, q4, q5. A results adapter for the chosen vendor, with a dry-run report (slide 09).
- **Today:** merge is by SYMBOL and ignores the period (`pipeline/fundamentals.py:128-129`). Names and sectors join on SYMBOL (`pipeline/build.py:97-103`). `results_date` is blank on every row of `data/manual/inflection_report_q2fy27.csv`.
- **Note:** the storage and the view can be built and tested on the existing CSV format. Only the adapter and its field mapping wait on Q-01. Corporate actions wait on Q-02. Sector stays "no data" until Q-13.
- **Done when:** the four report companies get the same step and status from the view as from the flat row; a past day can be rebuilt as it was known then; the adapter dry run lists unmapped columns, rejected rows and coverage.
- **Detail:** B2, B3.

### Step 9. Platform

- **Delivers:** edge, runner, buckets, environments, recovery, as in slides 27 to 30.
- **Waits on:** Q-03 (edge host), Q-04 (runner, decided by the fetch trial, which also tests Q-20), Q-09 (retention), Q-10 (off-laptop home for hand-made inputs, before the runner leaves the laptop), Q-16 (branch protection), Q-19 (before beta), Q-17 (before public), Q-11, Q-18.
- **Today:** the runner is the maintainer's laptop. Hand-made inputs are ignored by git (`.gitignore:5`) and exist only on that laptop, plus a local backup: `make backup-inputs` (`Makefile:16-17`, `pipeline/backup_inputs.py`) writes a checked `.tar.gz` and `.sha256` to `~/Backups/inflekt`, which is on the same laptop.
- **Done when:** the done-checks in B12 and B13 pass.
- **Detail:** B12, B13.

## B16 Glossary

*Backs all slides; terms a new joiner meets first on slides 03 to 21.*

| Term | Meaning |
|---|---|
| Accept with a reason | The maintainer lets a held day release past one soft gate, with a written reason that is recorded and shown (slide 14, DR-16). |
| Adapter | Code that turns one source's file into the canonical rows (slide 09). |
| Alias map | `models/import_aliases.yaml`: other column names for a canonical field. |
| Arrival record | One record per file fetched: URL, sha256, the date inside the file (slide 03). |
| Beta | Environment behind an allow-list, with real daily releases (slide 28). |
| Bhavcopy | NSE's end-of-day price file for all listed stocks. This project reads `sec_bhavdata_full_DDMMYYYY.csv`. |
| Checklist | The nine signs on the J-curve scorecard (`scorecard` in `models/jcurve.yaml`). Each is pass, fail or unknown. |
| Clean | The data layer after types, split adjustment and quarantine (slide 10). |
| Company-quarter | The centre of the data model: one company's results for one period (slide 17). |
| DATE1 | The trading date inside a bhavcopy row. It, not the file name, says which session the file holds (`pipeline/prices.py:58`). |
| Day close | The last task: sources present, counts reconcile, data fresh (slide 16). |
| DR-nn | A numbered record in `docs/02-architecture-and-decisions.md`. |
| Edge | The one public door: CDN, access control, headers. Serves files only (slide 23). |
| Evidence | Hand-entered yes or no answers about a company (capacity, customer, orders, utilisation, guidance), with a note and a source (`EVIDENCE_FIELDS`, `pipeline/metrics.py:18`). |
| Gate | A check that sits between layers (slide 16). |
| Hard block | A gate with no override (slide 16). |
| Held day | A day whose release was stopped by a blocking check. The previous release stays live (slide 14). |
| Heartbeat | A signal the runner sends after each run so an outside check can notice silence (Q-14). |
| ISIN | The security code issued for a listed security. It can change, so it is a dated attribute, not a key (DR-18). |
| Licence class A to E | The class each source carries in `models/sources.yaml`; it decides where its data may be shown (slide 24). |
| Metrics | The derived layer: company, price and sector numbers (slide 10). |
| Model version, spec hash | The version in `models/jcurve.yaml` and a hash of its content. A changed hash with the same version fails CI (slide 18). |
| Near miss | A failing test within `near_tolerance_pct` of passing (`pipeline/rules.py:134`). |
| No session | A day the market was shut. The file named for that day holds the previous session's date (slide 07). |
| Parity | The browser engine and the Python engine give the same answer for the same input (slide 18). |
| Pointer | `current.json`: a small file that names the live release, its status and its file hashes (slide 08). |
| PREV_CLOSE | A bhavcopy column: the previous close as NSE reports it. The adjust step reads it to find corporate actions, and it exposes a skipped session (slide 07, `pipeline/prices.py:72-86`). |
| Published | The layer the site reads: release folders and the pointer (slide 10). |
| q0, q1, q4, q5 | Latest quarter, previous quarter, same quarter a year ago, previous quarter a year ago (`pipeline/metrics.py:8-9`). |
| Quarantine | Rows set aside with a rule id and a reason instead of being used (slide 16). |
| Raw | Files kept exactly as received, by session date (slide 10). |
| Record vs view | The Python result is the record. The browser result is the view (slide 18, DR-20). |
| Release | A folder of data files that never changes, with a record of its inputs and checks (slide 13). |
| Run record | One JSON file per run: tasks, status, gate results, any accept (slide 11). |
| Runner | The container that runs the pipeline. It has no inbound port (slide 29). |
| Security id, security master | An internal id for each listed security, and the table that holds it with symbol, ISIN, name and sector as dated attributes (DR-18). |
| Self-check | On load, the page evaluates at default thresholds and compares with the record (slide 19). |
| Series | The NSE trading series. Only EQ, BE and BZ are read (`pipeline/prices.py:24`). |
| Session | One trading day that NSE held, whatever weekday it fell on. Two real Sunday sessions exist (slide 07). |
| Soft block | A gate that holds the day but can be accepted with a reason (slide 14). |
| Source registry | `models/sources.yaml`: every source with id, label, kind, verified flag and licence class (DR-19). |
| Step | One of the six stages of the J-curve. The code and the YAML call it `stage`; the page and the LLD say step. |
| Stop switch | ACTIVE, PAUSED or STOPPED, read at four points (slide 15). |
| Superseded | A held day replaced because a later day released (slide 14). |
| Synthetic sample | Made-up data labelled as sample, used in preview (DR-23). |
| Three-state logic | A test is pass, fail or unknown. Unknown never counts as a pass (DR-03). |
| Universe | Every priced stock, written to `universe.json` for the "Check a company" picker (`pipeline/build.py:187-197`). |
| Warn | A check result that is recorded and does not hold the day (slide 16). |
| Warning (on a company) | One of the six fake-J-curve flags in `models/jcurve.yaml` (`flags`). Different from a gate warn. |
| WAITING | A day past the cut-off with no file yet (slide 14). |

## B17 Findings in today's code

*Backs slides 06, 07, 08, 12, 14, 16, 18, 19, 20, 21, 25, 30.*

### B17.1 Gaps between today's code and the design

"Step" is the build step in B15.

| # | File:line | What it does today | Why it matters | Step |
|---|---|---|---|---|
| 1 | `pipeline/fetch_nse_archives.py:98`, `:134` | Uses the machine's local date for the settled cut-off and the default end date | On a UTC server the day shifts for part of the evening | 1 |
| 2 | `pipeline/build.py:159-160` | `prices_as_of` is the newest DATE1 in the files; nothing compares it with the run time or the newest arrived session. In the local `web/data/jcurve.json`, `prices_as_of` is 2026-12-04 and `generated_at` is 2026-12-08 | A stale site looks the same as a fresh one | 1, 4 |
| 3 | `web/app.js:886` | The header chip always shows the price date; no staleness message | Slide 20 says the page flags prices more than one working day old | 6 |
| 4 | `pipeline/fetch_nse_archives.py:59-60` | An empty body returns `missing`, the same as a 404 (`:73-74`) | The design refuses an empty file; a day with an empty file reads as a holiday | 3 |
| 5 | `pipeline/fetch_nse_archives.py:96-97`, `:108-109`, `:114` | A date that returned `missing` more than seven days ago is written to `missing_dates.txt` and never fetched again | A wrong "missing" is permanent; the log is keyed by the requested date, not by DATE1 | 3 |
| 6 | `pipeline/fetch_nse_archives.py:81-88` | A cached file is trusted if it has four header names and one row. DATE1 is not read | A file under a non-session name that holds the previous session is accepted as that day (slide 07) | 3 |
| 7 | `pipeline/prices.py:58`, `:67-68` | DATE1 is read after loading; the same session under two names is silently reduced to one row per symbol and day, keeping the last | Gate 1 needs the date at arrival and a record that a duplicate was seen | 3 |
| 8 | `pipeline/fetch_nse_archives.py:70`, `:119-127` | Each fetch overwrites `EQUITY_L.csv` and the index lists in place; no hash, no row count against the last copy | Rename history is lost (slide 06); no arrival record exists. The fetch and build code compute no hash | 3 |
| 9 | `pipeline/prices.py:79-86` | The skipped-session check works on file content, but only for dates with at least 20 stocks (`:27`) and more than 20% showing a gap (`:26`). It raises `ValueError` | It is a hard block in the design; today it is an uncaught error with no record | 3, 4 |
| 10 | `pipeline/prices.py:111-115` | Stocks absent on the newest date are dropped without a message | A fall in the priced universe is invisible; the coverage gate does not exist | 4 |
| 11 | `pipeline/build.py:68-80` | `gate()` has two checks: results count more than halves, analyst matches fall. It returns `[]` when there is no live file (`:70-71`) | Coverage, step drift and freshness are listed as not built in `docs/03-cicd-and-quality.md:66-70` | 4 |
| 12 | `pipeline/build.py:179`, `:207` | `--force` passes every failed gate and records nothing | No reason is kept, and no gate can be treated as hard | 4 |
| 13 | `pipeline/build.py:108-109` | If `data/validation/expected_stages.csv` is missing, analyst-call checks silently do not run | The day close must say which sources were present | 4 |
| 14 | `pipeline/build.py:185`, `:194-197` | Two files written one after the other | A reader can load a new `jcurve.json` with an old `universe.json` (slide 08) | 2 |
| 15 | `pipeline/build.py:157-168` | `meta` has no release id, no input hashes, no model hash | A release cannot be compared, repeated or rolled back by content | 2 |
| 16 | `pipeline/build.py:91-198` | One function does everything; no task files | A failure cannot resume from the failed task | 3 |
| 17 | `pipeline/build.py:93-95`, `pipeline/model_check.py:30` | Config integrity covers `models/jcurve.yaml` only | `gates.yaml` and `sources.yaml` need the same check | 4, 6 |
| 18 | `pipeline/build.py:135` | `py` keeps 11 of the result's keys; the per-test results (`stages`, `items`, `flags`) are dropped | The page cannot be checked per test | 5 |
| 19 | `tests/test_parity.py:16`, `tests/rules_parity.mjs:8`, `:16-18`, `Makefile:22-24` | Rules parity compares 11 keys. The all-companies check reads local `web/data/jcurve.json` and runs only from `make test` when that file exists | Release-time parity is not part of CI and covers no per-test result | 5, 7 |
| 20 | `web/app.js:210`, `:486` | The page evaluates every company and never reads `py` | A page and data that do not match would not be noticed (slide 19) | 5 |
| 21 | `web/app.js:870-877` | Loads `data/jcurve.json` and `data/universe.json` by fixed name with `cache: "no-store"`; no schema or status check | No pointer, no stop, no contract check | 2, 5 |
| 22 | `web/app.js:8`, `:78-83` | Saved data under `jcurve.mine.v1` and `jcurve.evidence.v1`; no export | Moving the site address loses saved data (slide 21) | 5 |
| 23 | `web/app.js:250`, `:318`, `:604`, `:607` | Source text typed into the page | A new source or a corrected label needs a page change (DR-19) | 6 |
| 24 | `pipeline/build.py:164-166`; no use in `web/app.js` | `meta.inputs`, `meta.warnings` and `meta.rejected_rows` are written and never shown | A rejected results row is invisible to the user (slide 20) | 6 |
| 25 | `pipeline/fundamentals.py:109`, `:128-129` | One `source` per company (`setdefault` to the file name); later folders override earlier ones by symbol; period ignored | Per-field-group source is impossible; history cannot be held | 6, 8 |
| 26 | `pipeline/metrics.py:17`, `pipeline/build.py:129`; `data/manual/inflection_report_q2fy27.csv` | `results_date` passes through and is blank on all four rows | "When was this known" cannot be answered | 8 |
| 27 | `pipeline/build.py:97-103` | Names and sector join on SYMBOL; sector is the first index list that names the symbol | A rename breaks the join; sector is known for 747 of 2,629 stocks (local `web/data/universe.json`) | 8 |
| 28 | `.github/workflows/ci.yml:16` | CI runs `pytest` only | Lint, secret scan, fixture build and browser smoke are not run (`docs/03-cicd-and-quality.md:57`) | 7 |
| 29 | `tests/test_rules.py:75-76`, `.gitignore:5` | The report-reproduction test skips when `data/manual` has no CSV, which is always so in CI | The four-company check never guards a pull request | 7 |
| 30 | `pipeline/fetch_nse_archives.py:23-26` | Sends a browser User-Agent string | Q-20: an honest name must be tested in the fetch trial | 9 |
| 31 | `.gitignore:5-6`; `Makefile:16-17`; `pipeline/backup_inputs.py` | `data/` and `web/data/` are ignored. Hand-made inputs exist only on one laptop. `make backup-inputs` copies `data/manual` and `data/validation` to a checked archive in `~/Backups/inflekt`, on the same laptop | A lost laptop loses the inputs and the backup together; the off-laptop home is still open (Q-10) | 9 |

### B17.2 Checks that exist in code today

Slide 16 says nine checks exist in code. This list counts twelve, some in part, and B7 agrees. The slide number should change to twelve.

| # | Check | File:line |
|---|---|---|
| 1 | Model integrity | `pipeline/model_check.py:30`, used at `pipeline/build.py:93-95` |
| 2 | Empty body not stored | `pipeline/fetch_nse_archives.py:59-60` (reported as `missing`; see finding 4) |
| 3 | HTML page served as data not stored | `pipeline/fetch_nse_archives.py:61-64` |
| 4 | Cached file needs header and a row | `pipeline/fetch_nse_archives.py:81-88` |
| 5 | Skipped session | `pipeline/prices.py:79-86` |
| 6 | Results file needs a symbol column | `pipeline/fundamentals.py:77-78` |
| 7 | Bad cell rejects the row | `pipeline/fundamentals.py:93-96` |
| 8 | Row with no symbol rejected | `pipeline/fundamentals.py:99-101` |
| 9 | Duplicate symbol rejected | `pipeline/fundamentals.py:102-107` |
| 10 | NaN and Infinity refused | `pipeline/build.py:185`, `:196` (`allow_nan=False`) |
| 11 | Companies with results more than halve | `pipeline/build.py:73-75` |
| 12 | Analyst stage matches fall | `pipeline/build.py:76-79` |

Not a check: unmapped columns are listed as notes (`pipeline/fundamentals.py:126-127`) and do not stop a build.

### B17.3 Lines cited in the LLD, checked

Each line below was opened and read in the current files.

| Slide | Cited | Result |
|---|---|---|
| 07, 14 | `pipeline/prices.py:77-86`; `pipeline/build.py:179` | Correct. The session check starts at the comment on `:77`; `:179` is the `--force` test. |
| 08 | `pipeline/build.py:185`, `:194-197` | Correct |
| 11 | `check_model` `pipeline/model_check.py:30`; `cmd_ref` `pipeline/fetch_nse_archives.py:119`; `read_csv` `pipeline/fundamentals.py:70`; `load_bhav` `pipeline/prices.py:50`; `adjust` `:72`; `load_snapshots` `pipeline/fundamentals.py:114`; `pipeline/build.py:97-103`; `price_metrics` `pipeline/prices.py:104`; `evaluate` `pipeline/rules.py:130`; `gate` `pipeline/build.py:68`; `write_atomic` `:54` | Correct |
| 12 | `pipeline/fetch_nse_archives.py:98`, `:134` | Correct |
| 18 | `tests/test_parity.py:16` | Correct. Rules parity compares 11 keys. Metrics parity is a separate test (`tests/test_parity.py:54-67`). The 6,000 cases are two loops of 3,000 (`:60`, `:74`). |
| 19 | `companies[].py` never read | Correct; no use of `py` in `web/app.js` |
| 20 | `web/app.js:250`, `318`, `604`, `607`; sector 747 of 2,629 | Correct. The sector count was checked against the local `universe.json`. |
| 23 | `web/app.js:7` | Correct (`esc`) |
| 30 | `.gitignore:5` | Correct |
| 31 | `pipeline/fetch_nse_archives.py:23-26` | Correct |
| `docs/03` | `.github/workflows/ci.yml:16`; `tests/test_rules.py:75-76`; `pipeline/prices.py:79-86`; `pipeline/fundamentals.py:93-107`, `:126-127`; `pipeline/build.py:68-80`, `:185` | Correct |
| `docs/02` | `pipeline/fundamentals.py:109`, `:128-129` | Correct |

Slide 12 says the build of 8 December published prices of 4 December. The local `web/data/jcurve.json` matches (`generated_at` 2026-12-08, `prices_as_of` 2026-12-04). The file is not in git, so this is a local check, not a repo line.
