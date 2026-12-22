# 0005. Incremental offline compression, with fingerprints outside the manifest

Status: Deferred · 2026-12-21 · needs the benchmark in [follow-ups](../follow-ups.md)

## Context
`manage.py compress` compresses every block again on every run. It skips duplicate blocks within a
run, but keeps nothing between runs.

The manifest can't answer "is this block unchanged?". Its key is a hash of the block's rendered
content, kind, mode and name, so it stays the same when a linked file changes. The files can't be
added to the key either: at request time the template tag computes it without reading them.

## Decision
Not built until a benchmark on a realistic project shows that compressing unchanged blocks is where
the time goes. If it is built:

- It is opt-in.
- Fingerprints go in a separate file, and the manifest format stays as it is.
- A fingerprint covers the rendered content; the block's kind, mode and name; the content of each
  source file; the content of files that CSS `url()` points to, when their hash is added to the
  output; and every setting that changes the output, including backends, precompilers and SRI.
- A backend or precompiler declares any other files it reads (Sass imports, `node_modules`). One that
  doesn't is never skipped.
- A block is skipped only if its output files still exist.

## Alternatives
- **Reuse the manifest key.** It serves old output after a linked file changes.
- **Use mtimes instead of content hashes.** A fresh checkout in CI changes every mtime, so nothing
  would be skipped.

## Consequences
- It helps only where the previous output and the fingerprint file survive between runs. A build that
  starts from an empty directory gains nothing.
