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

# Run Django tests
runtests:
    uv run coverage run --branch --source=dj_assets -m django test --settings=dj_assets.test_settings dj_assets

# Show coverage report
coveragereport:
    uv run coverage report --omit="dj_assets/test*"

# Format code with ruff
format:
    uv run ruff check --fix dj_assets
    uv run ruff format dj_assets
