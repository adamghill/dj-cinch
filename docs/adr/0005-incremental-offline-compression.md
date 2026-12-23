# 0005. Incremental offline compression, with fingerprints outside the manifest

Status: Deferred · 2026-12-21 · needs a real project that would gain from it

## Context
`manage.py compress` compresses every block again on every run. It skips duplicate blocks within a
run, but keeps nothing between runs.

The manifest can't answer "is this block unchanged?". Its key is a hash of the block's rendered
content, kind, mode and name, so it stays the same when a linked file changes. The files can't be
added to the key either: at request time the template tag computes it without reading them.

A prototype that hashed every source file and skipped every block was timed on the generated projects
in `benchmarks/offline.py` (4 workers, medians of 4 runs, nothing changed between runs):

| Project | Now | Incremental |
|---|---|---|
| 40 files, precompiler that takes 0.1 s | 1.25 s | 0.01 s |
| 1,000 blocks from 10 contexts | 1.14 s | 0.20 s |
| 40 blocks, storage that takes 20 ms per call | 0.54 s | 0.26 s |
| 300 pages that extend a base template | 0.48 s | 0.42 s |
| 1,000 templates without blocks, 50 with one | 1.16 s | 1.06 s |

## Decision
Not built yet. The large gain is with slow precompilers. `DJ_ASSETS["CACHEABLE_PRECOMPILERS"]` with a
cache that outlives the process already covers the ones that compile each file on its own, and the
ones with imports (Sass, bundlers) can't be skipped until they declare what they read. Two
simpler changes made since then took the slow storage project to 0.29 s and the one with 1,000
templates without blocks to 0.21 s. Build it
when a real project's build is slow for a reason those don't fix. If it is built:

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
