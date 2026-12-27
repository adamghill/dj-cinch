import? '../django-lib-conventions/release.justfile'

python_paths := "dj_cinch tests benchmarks noxfile.py"

# List commands
_default:
    just --list --unsorted --justfile {{ justfile() }}

# Set up .venv with the dev group (the latest Django) and install the git hooks
sync:
    uv sync
    uvx prek install

# Tests
test *ARGS:
    .venv/bin/python -m pytest {{ ARGS }}

# The lines and branches the tests miss: test them, delete them, or leave them on purpose
coverage *ARGS:
    .venv/bin/python -m pytest --cov=dj_cinch {{ ARGS }}

# The CI matrix (python x django) locally, via nox + uv. e.g. `just matrix -s tests-3.13`
matrix *ARGS="-s tests":
    uvx nox {{ ARGS }}

# Time `manage.py compress` on generated projects (--help for the options)
bench *ARGS:
    env -u PYTHONDONTWRITEBYTECODE .venv/bin/python benchmarks/offline.py {{ ARGS }}

# Lint Python
lint:
    .venv/bin/ruff check {{ python_paths }}
    .venv/bin/ruff format --check {{ python_paths }}

# Format Python
fmt:
    .venv/bin/ruff format {{ python_paths }}
    .venv/bin/ruff check --fix {{ python_paths }}

# Functions with a cyclomatic complexity over MAX: a reason to look, not to split. Never fails
complexity MAX="10":
    .venv/bin/ruff check --select C901 --config "lint.mccabe.max-complexity={{ MAX }}" --output-format concise --exit-zero dj_cinch

# Type-check the package code with ty (tests are left out: Django's dynamic attributes)
type *ARGS="dj_cinch":
    .venv/bin/ty check {{ ARGS }}

# Lint, type-check and test: run before you commit
check: lint type test

# Build the sdist and wheel into dist/
build:
    rm -rf dist && uv build

# Build the docs into docs/_build/html
docs:
    uv run --group docs sphinx-build -T -E -b html -d docs/_build/doctrees docs docs/_build/html
