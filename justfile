# Justfile

set shell := ["bash", "-c"]

# Setup environment
setup:
    uv sync --all-extras

# Run all tests
test: lint runtests coveragereport

# Run linting with ruff
lint:
    uv run ruff check dj_assets
    uv run ruff format --check dj_assets

# Run pytest
runtests:
    uv run python -m pytest --cov=dj_assets --cov-branch

# Show coverage report
coveragereport:
    uv run coverage report

# Format code with ruff
format:
    uv run ruff check --fix dj_assets
    uv run ruff format dj_assets
