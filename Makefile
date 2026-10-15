# Developer commands. On Windows install GNU make (e.g. via Git Bash tooling or winget) or run the
# underlying commands from AGENTS.md. CI overrides PY=python.
ifeq ($(OS),Windows_NT)
  VENV_PY := .venv/Scripts/python
else
  VENV_PY := .venv/bin/python
endif
PY ?= $(VENV_PY)

.PHONY: setup run test lint format clean

setup:
	python -m venv .venv
	$(VENV_PY) -m pip install -r requirements-dev.txt

run:
	$(PY) -m chess_coach.api

test:
	$(PY) -m pytest

lint:
	$(PY) -m ruff format --check .
	$(PY) -m ruff check .

format:
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .

clean:
	$(PY) -c "import pathlib, shutil; [shutil.rmtree(p, ignore_errors=True) for pat in ('.pytest_cache', '.ruff_cache', '**/__pycache__') for p in pathlib.Path('.').glob(pat)]"
