# Contributing

Bug reports and pull requests are welcome in the
[dj-cinch repository](https://github.com/adamghill/dj-cinch). For a new feature or a change in
behavior, open an issue first, so we can agree on it before you write the code.

## Set up

You need [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/).

```bash
just setup     # install everything, with the test and docs extras
just test      # run the tests with coverage
just lint      # check the code with ruff
just format    # fix and format the code
```

## Pull requests

- Keep one change per commit, with its test.
- A bug fix needs a test that fails without the fix.
- Add a line to `docs/changelog.md` for a change that users can see, and update the docs.
- If you chose between alternatives, add an architecture decision record in `docs/adr/`. Read the
  existing ones first: they list what was already rejected, and why.

## Speed

Measure a change that could affect speed before and after:

```bash
# Time `manage.py compress` on generated projects
uv run python benchmarks/offline.py

# Compare with django-compressor and other libraries
uv run benchmarks/compare.py

# Compare with django-compressor on real projects (downloads about 2 GB the first time)
uv run python benchmarks/real_sites.py
```

The results for real projects are in [Benchmarks](benchmarks.md).

## Documentation

The docs are written in Markdown and built with [Sphinx](https://www.sphinx-doc.org/):

```bash
uv sync --extra docs
uv run --no-sync sphinx-build -E -b html docs docs/_build/html
```

## Releases

1. Set `__version__` in `dj_cinch/__init__.py` and rename the "Next" heading in `docs/changelog.md`.
2. Publish a GitHub release with that version as its tag, such as `0.1.0`. The `Publish` workflow builds
   the package and uploads it to PyPI. It stops if the tag and the version differ.
