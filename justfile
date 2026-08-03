# Justfile

set shell := ["bash", "-c"]

# Setup environment
setup:
    uv sync --all-extras

# Run linting with ruff
lint:
    uv run ruff check dj_assets
    uv run ruff format --check dj_assets

# Run pytest
test:
    uv run python -m pytest --cov=dj_assets --cov-branch

# Show coverage report
coverage:
    uv run coverage report

# Format code with ruff
format:
    uv run ruff check --fix dj_assets
    uv run ruff format dj_assets
