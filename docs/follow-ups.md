# Follow-ups

Known bugs, gaps and small tasks. Delete an entry when it's done; a choice between alternatives gets
an ADR in [adr/](adr/README.md).

## Upstream
django-compressor is reviewed up to 4.7.0 and `f04f40b` (2026-11-19). What applies here is ported,
except Python 3.15, which the shared conventions don't include yet. Next time, start from there.

## Documentation
- **The README links to `MIGRATION.md`, which doesn't exist.** The guide is
  [changes-from-django-compressor.md](changes-from-django-compressor.md).
- **`contributing.md` still describes django-compressor,** with a repo URL that the package rename
  broke.
