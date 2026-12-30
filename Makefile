# Everything a contributor runs, in one place.
.PHONY: install test lint format types security gates release

install:
	uv sync --extra dev

test:
	uv run pytest

lint:
	uv run ruff check .

format:
	uv run ruff format .

types:
	uv run mypy

security:
	uv run ruff check --select S --ignore S608 src/

gates: lint format types security test

# The only path to a tag: refuses a dirty tree, a version mismatch, an existing
# tag, or any red gate. `make release VERSION=0.8.0` is the whole release.
release:
	uv run python scripts/release.py $(VERSION) --message "$(VERSION)"
