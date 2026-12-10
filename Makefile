PY ?= .venv/bin/python
PIP ?= .venv/bin/pip

.PHONY: install install-dev run dev test lint check backup grant clean-cache

.venv:
	python3 -m venv .venv

install: .venv
	$(PIP) install -r requirements.txt

install-dev: .venv
	$(PIP) install -r requirements-dev.txt

run:
	$(PY) run.py

dev:
	ENVIRONMENT=development ALLOW_DEV_AUTH=true BOT_MODE=disabled $(PY) run.py

test:
	$(PY) -m pytest

lint:
	.venv/bin/ruff check novadrop run.py start_windows.py scripts tests
	@if command -v node >/dev/null 2>&1; then node --check webapp/app.js; fi
	$(PY) -m compileall -q novadrop run.py start_windows.py scripts

check: lint test

backup:
	$(PY) scripts/backup_db.py

# usage: make grant UID=900001 STARS=500
grant:
	$(PY) scripts/dev_grant.py $(UID) $(STARS) --clear-wager

clean-cache:
	find novadrop tests scripts -type d -name __pycache__ -prune -exec rm -rf {} +
