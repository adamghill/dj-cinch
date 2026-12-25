# Contributing

Bug reports and pull requests are welcome in the
[dj-cinch repository](https://github.com/adamghill/dj-cinch). For a new feature or a change in
behavior, open an issue first, so we can agree on it before you write the code.

## Set up

You need [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/).

```bash
just sync      # install everything and the git hooks
just test      # run the tests with coverage
just check     # lint, type-check and test: run it before you commit
just fmt       # fix and format the code
just matrix    # run the tests on every supported Python and Django
```

## Pull requests

- Keep one change per commit, with its test.
- A bug fix needs a test that fails without the fix.
- Add a line under `## Unreleased` in `CHANGELOG.md` for a change that users can see, and update the docs.
- If you chose between alternatives, add an architecture decision record in `docs/adr/`. Read the
  existing ones first: they list what was already rejected, and why.

## Speed

Measure a change that could affect speed before and after:

```bash
# Time `manage.py compress` on generated projects
just bench

# Compare with django-compressor and other libraries
uv run benchmarks/compare.py

# Compare with django-compressor on real projects (downloads about 2 GB the first time)
uv run python benchmarks/real_sites.py
```

The results for real projects are in [Benchmarks](benchmarks.md).

## Documentation

The docs are written in Markdown and built with [Sphinx](https://www.sphinx-doc.org/):

```bash
just docs
```

## Releases

1. Run `just release X.Y.Z` on `main`. It checks the code, sets the version in `pyproject.toml`, moves the
   notes in `CHANGELOG.md` from `## Unreleased` to `## X.Y.Z`, commits and tags. It needs
   [django-lib-conventions](https://github.com/adamghill/django-lib-conventions) checked out beside this repo.
2. Push the commit and the tag: `git push origin main X.Y.Z`. The `release` workflow uploads the package to
   PyPI and creates the GitHub release. It stops if the tag and the version differ.
