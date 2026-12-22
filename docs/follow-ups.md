# Follow-ups

Known bugs, gaps and small tasks. Delete an entry when it's done; a choice between alternatives gets
an ADR in [adr/](adr/README.md).

## Page render: slower than django-compressor
- **Cache the settings.** With offline compression, a page with four blocks renders in 70 us;
  django-compressor 4.7.0 takes 47 us (`uv run benchmarks/compare.py`, 2026-12-21, 10 cores, Django
  5.2). `AssetsSettings.__getattr__` works a setting out again on every access, about 10 times per
  block. With the values cached in a prototype, dj-assets took 47 to 49 us. The cache has to be
  cleared on Django's `setting_changed` signal, when a setting is assigned or deleted on the object,
  and it must keep a lazy `STATIC_URL` lazy (`OfflineCompressTestCaseWithLazyStringAlikeUrls`).

  | Library | Build | Render a page | Files per page | Output |
  |---|---|---|---|---|
  | Django's hashed static files, no bundles | 0.75 s | 50 us | 7 | 2813 KiB |
  | django-pipeline 4.2.0 | 2.01 s | 155 us | 4 | 2012 KiB |
  | django-compressor 4.7.0 | 1.55 s | 47 us | 4 | 2072 KiB |
  | dj-assets | 1.61 s | 70 us | 4 | 2072 KiB |

  The build times of django-compressor and dj-assets are a tie: their ranges overlap.

## Upstream
- **Review django-compressor 4.7** (2026-11-12), released after the fork, for changes to port. One is
  known: it replaces the deprecated `codecs.open`, which `Compressor.get_filecontent` still uses.

## Offline compression: speed
In this order. The rejected ideas are in [0006](adr/0006-rejected-offline-speedups.md). Compare
before and after with `uv run python benchmarks/offline.py` (generated projects, about 25 s). The
numbers below are its medians with each change patched in, on 2026-12-21 (10 cores, Python 3.14,
Django 5.1).

1. **Don't parse templates that can't have a block.** 1.16 s to 0.21 s with 1,000 templates that have
   none; no gain when every template extends another. Skip a file only if it matches neither
   `{%\s*compress\b` nor `{%\s*extends\b`. A child template with no `{% compress %}` of its own can
   override a `{% block %}` inside its parent's, and skipping it loses a manifest entry, which raises
   `OfflineGenerationError` in production. Read the file the template loader would pick.
2. **Don't call `storage.exists()` when forced.** 0.54 s to 0.29 s with storage that takes 20 ms per
   call. In `Compressor.output_file`, use `if forced or not self.storage.exists(new_filepath)`. Forced
   runs already save every time, so only the wasted call goes away.
3. **Make the worker count configurable** (`--workers`, `ASSETS["OFFLINE_WORKERS"]`), and use one pool
   for the whole run. Keep the default of 4. Going from 4 to 14 workers helps when threads wait (slow
   precompiler 1.23 s to 0.40 s, slow storage 0.53 s to 0.24 s), but costs time when they don't (1,000
   small local blocks: 1.16 s to 1.35 s, and 0.96 s with 1 worker).

## Documentation
- **The README links to `MIGRATION.md`, which doesn't exist.** The guide is
  [changes-from-django-compressor.md](changes-from-django-compressor.md).
- **`contributing.md` still describes django-compressor,** with a repo URL that the package rename
  broke.
