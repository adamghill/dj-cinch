# 0017. Don't bring back Brotli

Status: Rejected · 2026-12-24

## Context
django-compressor has a `BrotliCompressorFileStorage`. The fork removed it on 2026-08-02 and added
`ZstdCompressorFileStorage`. The reason wasn't written down.

## Decision
Leave it out. Brotli isn't in Python's standard library, so it needs the `brotli` package, a compiled
dependency. gzip and zstd (Python 3.14) don't, and the core depends only on Django
([0001](0001-fork-django-compressor.md)).

## Alternatives
- **An optional extra**, as for the minifiers. One more package to test on every version of Python, for a
  storage that a project can write itself:

  ```python
  import brotli
  from dj_assets.storage import CompressorFileStorage


  class BrotliCompressorFileStorage(CompressorFileStorage):
      def save(self, filename, content):
          return self.save_with_copy(filename, content, ".br", brotli.compress)
  ```

## Consequences
- WhiteNoise serves `.gz` and `.br` copies, and its changelog doesn't mention zstd up to 6.12.0. With it,
  only the gzip copies are of use, unless the project adds the class above.
- `save_with_copy()` has to keep working for subclasses.
- Look at this again if Python's standard library gets Brotli.
