PY := .venv/bin/python -I
BACKUP_DIR ?= $(HOME)/Backups/inflekt

.PHONY: setup data check-inputs backup-inputs build test serve all

setup:            ## create the Python environment
	uv sync --python 3.13

data:             ## download NSE public archive files (cached; safe to re-run daily after 19:00 IST)
	python3 -I pipeline/fetch_nse_archives.py ref --out data/raw/ref
	python3 -I pipeline/fetch_nse_archives.py bhav --out data/raw/bhav

check-inputs:     ## check results CSVs in data/fundamentals and data/manual; lists rejected rows
	$(PY) -m pipeline.fundamentals

backup-inputs:    ## copy data/manual and data/validation into a checked archive in BACKUP_DIR
	$(PY) -m pipeline.backup_inputs --out "$(BACKUP_DIR)"

build:            ## evaluate every company and write web/data/jcurve.json
	$(PY) -m pipeline.build

test:             ## Python tests + browser-engine parity on the built data
	$(PY) -m pytest -q
	@if [ -f web/data/jcurve.json ]; then node tests/rules_parity.mjs; fi

serve:            ## open http://127.0.0.1:8765
	python3 -I -m http.server 8765 --bind 127.0.0.1 --directory web

all: data build test
