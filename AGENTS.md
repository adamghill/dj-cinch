# Agent Notes for dj-cinch

This library follows `../django-lib-conventions/docs/conventions.md`; `just audit ../dj-cinch` there reports drift.

## Project Overview

`dj-cinch` is a Django library that combines and minifies linked/inline JavaScript or CSS in a Django template into cacheable static files. It is a fork of `django-compressor` with a pluggable backend architecture and a trimmed, modernized core.

- Language: Python (>=3.11)
- Framework: Django (5.2, 6.0, 6.1)
- Package manager: `uv`
- Build backend: hatchling
- License: MIT

## Project Structure

- `dj_cinch/` — Main source package.
  - `templatetags/compress.py` — The `{% compress %}` template tag.
  - `backends/` — Pluggable compression backends.
  - `filters/` — Built-in filters (CSS URL normalization, etc.).
  - `parser/` — HTML parsing with the standard library.
  - `offline/` — Offline compression support (`compress` management command).
- `tests/` — Test suite.
  - `settings.py` — Django settings used when running tests.
  - `conftest.py` — Pytest configuration and fixtures.
- `docs/` — Sphinx documentation (source suffix `.md`, uses `myst_parser` and `furo` theme).
  - `adr/` — Architecture decision records (not part of the Sphinx build).
- `justfile` — Common development commands.
- `pyproject.toml` — Project metadata, dependencies, and tool configuration.

## Development Commands

Use `uv` for dependency management and the `just` recipes in `justfile`:

```bash
just sync     # set up .venv and the git hooks
just test     # tests
just coverage # the lines and branches the tests miss
just matrix   # the CI matrix, with nox
just lint     # ruff check and ruff format --check
just fmt      # fix and format
just type     # ty on dj_cinch
just check    # lint, type and test: run it before you commit
just build    # sdist and wheel into dist/
```

### Benchmarks

```bash
# Time `manage.py compress` on generated projects (--help for the options)
just bench

# Compare with django-compressor, django-pipeline and plain Django static files
uv run benchmarks/compare.py

# Compare with django-compressor on six real projects (downloads about 2 GB the first time)
uv run python benchmarks/real_sites.py
```

### Docs

```bash
just docs   # Sphinx, into docs/_build/html
```

Read the Docs builds are configured in `.readthedocs.yaml`.

## Testing Notes

- Tests are run via pytest using `tests/settings.py`.
- The test matrix covers Python 3.11–3.15 against Django 5.2, 6.0, and 6.1, with the same pairs as `../django-lib-conventions/templates/noxfile.py`.
- `dj_cinch.finders.CompressorFinder` must be present in `STATICFILES_FINDERS` for the test settings to work.
- `just coverage` collects branch coverage, source-limited to `dj_cinch`. It finds untested code; it isn't a target.

## Code Style and Tooling

- Ruff is used for linting and formatting.
- The ruff rules, line length (100) and ty settings are the shared ones of `../django-lib-conventions`. The
  tests ignore `PT009` and `PT027`, because they are unittest classes from django-compressor.
- Prefer existing code style; avoid adding or removing comments unless asked.

## Key Configuration

Important Django settings (documented in `docs/settings.md`):

- `DJ_CINCH["ENABLED"]` — Toggle compression (default: opposite of `DEBUG`).
- `DJ_CINCH["BACKENDS"]` — Mapping of `css`/`js` to backend configuration.
  - Built-in: `dj_cinch.backends.default.SimpleCompressorBackend`, `dj_cinch.backends.filters.FiltersBackend`.
- `DJ_CINCH["PRECOMPILERS"]` — Iterable of `(mimetype, command_or_filter)` for compiling languages like CoffeeScript, Less, Sass, etc.
- `DJ_CINCH["STORAGE"]`, `DJ_CINCH["ROOT"]`, `DJ_CINCH["URL"]`, `DJ_CINCH["OUTPUT_DIR"]` — Control where compressed files are written.
- `DJ_CINCH["SRI_HASHES"]` — Add Subresource Integrity hashes to output tags.

## Backends vs Filters

`dj-cinch` distinguishes between **backends** and **filters**:

- A **backend** is the top-level handler assigned to an asset kind in
  `DJ_CINCH["BACKENDS"]`. It implements `dj_cinch.backends.base.BaseCompressorBackend`
  and owns the pipeline for that kind. `compress()` is called with `method="input"`
  for each file or inline script (plus context such as `filename` and `charset`),
  then with `method="output"` for the combined content. It returns one string, so it
  can't write companion files (source maps) or see all source paths at once; ADR 0014
  proposes that.

- A **filter** is a string-in/string-out class used inside `FiltersBackend`.
  Filters operate on the already-collected content and cannot change the overall
  compression strategy or produce side artifacts. They are useful for
  URL normalization, minification, and similar content-only transforms.

Use a **custom backend** when the legacy filter chain is not enough, for example:

- Running a tool that needs the real path of each file, with logic that a command string can't express.
- Handling the input and output steps together, or CSS and JavaScript differently.

Bundling JSX/React with `esbuild` only needs a precompiler (`docs/reactjs.md`).

Use **filters inside `FiltersBackend`** for the legacy filter-chain behavior
(URL rewriting, minification, simple pre/post-processing). Built-in command
filters are `dj_cinch.filters.CommandInputFilter` (per-hunk precompilation)
and `dj_cinch.filters.CommandOutputFilter` (final-output command runner).

## Decision Records

- Read `docs/adr/README.md` before proposing a design change or a speedup; it lists what was already rejected or deferred, and why.
- When you choose between alternatives, or reject or defer an idea, add an ADR in `docs/adr/` and a row in its `README.md`. The format follows "Decision records" in `../django-lib-conventions/docs/conventions.md`.
- Don't add plan files to the repo.

## CI

`.github/workflows/test.yml` runs the tests on every supported pair of Python and Django, lints, and installs the built wheel.

To release, run `just release X.Y.Z`, then push `main` and the tag. `.github/workflows/release.yml` uploads to PyPI and creates the GitHub release from `CHANGELOG.md`. Versions have no `v` prefix.

## Useful Documentation

- `docs/index.md` — Project overview and contents.
- `docs/quickstart.md` — Installation and basic usage.
- `docs/usage.md` — Template tag usage.
- `docs/settings.md` — All available settings.
- `docs/behind-the-scenes.md` — How compression works.
- `docs/changes-from-django-compressor.md` — Migration notes from django-compressor.
- `docs/django-compressor-plugins.md` — Using filters written for django-compressor.
- `docs/reactjs.md` — Bundling JSX/React with esbuild as a precompiler.
- `docs/lightningcss.md` — Lightning CSS as an output filter.
- `docs/benchmarks.md` — Speed on real projects, compared with django-compressor.
