# Follow-ups

Known bugs, gaps and small tasks. Delete an entry when it's done; a choice between alternatives gets
an ADR in [adr/](adr/README.md).

## Offline compression: speed
In this order. The rejected ideas are in [0006](adr/0006-rejected-offline-speedups.md).

1. **Add a benchmark** with templates that have no blocks, inherited blocks, several contexts and a
   slow precompiler. It decides [0005](adr/0005-incremental-offline-compression.md) too.
2. **Don't parse templates that can't have a block.** Skip a file only if it matches neither
   `{%\s*compress\b` nor `{%\s*extends\b`. A child template with no `{% compress %}` of its own can
   override a `{% block %}` inside its parent's, and skipping it loses a manifest entry, which raises
   `OfflineGenerationError` in production. Read the file the template loader would pick.
3. **Don't call `storage.exists()` when forced.** In `Compressor.output_file`, use
   `if forced or not self.storage.exists(new_filepath)`. Forced runs already save every time, so only
   the wasted call goes away.
4. **Make the worker count configurable** (`--workers`, `ASSETS["OFFLINE_WORKERS"]`), and use one pool
   for the whole run. Keep the default of 4 until the benchmark supports another: 14 workers were no
   faster in the synthetic run.

## Documentation
- **The README links to `MIGRATION.md`, which doesn't exist.** The guide is
  [changes-from-django-compressor.md](changes-from-django-compressor.md).
- **`contributing.md` still describes django-compressor,** with a repo URL that the package rename
  broke.
