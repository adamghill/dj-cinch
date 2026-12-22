# Follow-ups

Known bugs, gaps and small tasks. Delete an entry when it's done; a choice between alternatives gets
an ADR in [adr/](adr/README.md).

## Changes to port from django-compressor
Reviewed up to 4.7.0 and `f04f40b` (2026-11-19). The fork point is `d08bcab`. Its other changes don't
apply here: they're for Jinja2, Brotli and its own test requirements, or are already in the fork.

- **Replace the deprecated `codecs.open`** in `Compressor.get_filecontent` (upstream `24c0650`), but
  with `open(filename, encoding=charset, newline="")`. Upstream left `newline` out, which turns CRLF
  into LF and so changes the output and its hash for files with Windows line endings.
- **Test on Django 6.1 and Python 3.15 in CI** (upstream `8d8a2eb`, `2bc8c46`). The suite passed on
  both on 2026-12-22, so only the matrix and the classifiers need to change.
- **Decide whether to drop Django 4.2 and 5.1, and Python 3.10,** as upstream did. The shared
  conventions support Django 5.2+ and Python 3.11+.

## Offline compression: speed
The rejected ideas are in [0006](adr/0006-rejected-offline-speedups.md). Compare before and after with
`uv run python benchmarks/offline.py` (generated projects, about 25 s).

- **Make the worker count configurable** (`--workers`, `ASSETS["OFFLINE_WORKERS"]`), and use one pool
  for the whole run. Keep the default of 4. Going from 4 to 14 workers helps when threads wait (slow
  precompiler 1.23 s to 0.40 s, slow storage 0.53 s to 0.24 s), but costs time when they don't (1,000
  small local blocks: 1.16 s to 1.35 s, and 0.96 s with 1 worker). Measured on 2026-12-21 with 10
  cores, Python 3.14 and Django 5.1.

## Documentation
- **The README links to `MIGRATION.md`, which doesn't exist.** The guide is
  [changes-from-django-compressor.md](changes-from-django-compressor.md).
- **`contributing.md` still describes django-compressor,** with a repo URL that the package rename
  broke.
