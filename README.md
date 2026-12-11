# Inflekt

Inflekt finds Indian listed companies at the turning point of their earnings cycle.

It places each company on a 6 stage J curve, from building capacity to earning cash, and scores it on a 9 point checklist. It warns when a profit jump may not be real, and checks whether the share price has already moved.

Research tool only. Not investment advice.

## Run it

```sh
make setup          # Python environment
make data           # download NSE price files into data/raw
make check-inputs   # check your results files
make backup-inputs  # archive data/manual and data/validation
make build          # write the site data
make test           # run the tests
make serve          # open http://127.0.0.1:8765
```

Refresh daily after 19:00 IST with `make data build`.

Your hand-made inputs are gitignored. `make backup-inputs` saves them to `~/Backups/inflekt`, with a checksum file. Restore with `tar -xzf ARCHIVE -C <repo>`. A folder on this machine does not protect against losing the laptop, so set `BACKUP_DIR` to a synced or external folder.

## Where things live

| What | Where |
| --- | --- |
| Stages, checklist and thresholds | `models/jcurve.yaml` |
| Rules (Python and browser copy) | `pipeline/rules.py`, `web/rules.js` |
| Results importer | `pipeline/fundamentals.py` |
| Prices | `pipeline/prices.py` |
| Build | `pipeline/build.py` |
| Website | `web/` |
| Design documents | `docs/` |
| Low-level design | `docs/05-LLD.md` |

## Your data

No data is kept in git. Everything stays on your machine in `data/`.

| Folder | Holds |
| --- | --- |
| `data/raw` | NSE price files, downloaded by `make data` |
| `data/fundamentals` | Bulk results files, such as a Screener export |
| `data/manual` | Your own results entries; these win over bulk files |
| `data/validation` | Analyst stage calls the build checks itself against |
| `web/data` | Site data written by `make build` |

Results files are CSV, one row per company, amounts in ₹ crore. The columns are in `templates/results_snapshot.csv`. Other column names can be mapped in `models/import_aliases.yaml`.

A bad row is skipped with a reason and the rest still loads. The build will not replace the site data if the new data looks worse. Use `.venv/bin/python -I -m pipeline.build --force` when that is expected.

## Good to know

NSE price files do not adjust for most splits and bonuses. The build spots large ones from impossible one day moves. Small bonuses are missed.

Showing NSE data in public needs an NSE data licence. The site is meant to run behind Cloudflare Access.
