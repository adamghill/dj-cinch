# 0002. Backends own the pipeline; filters are one backend

Status: Accepted · 2026-08-02

## Context
A filter takes a string and returns a string. It can't resolve imports from `node_modules`, write a
source map beside the output, or treat CSS and JavaScript differently.

## Decision
`DJ_ASSETS["BACKENDS"]` names one backend per asset kind. A backend subclasses `BaseCompressorBackend`
and gets the content plus its context (`kind`, `filename`, `charset`), so it controls the whole
transformation. The old filter chain is one of them, `FiltersBackend`.

## Alternatives
- **Keep only the filter list** (`COMPRESS_FILTERS`). Simpler, but it can't do any of the above.

## Consequences
- Existing filter classes still run, inside `FiltersBackend`.
- A backend can read files that dj-assets doesn't know about. Anything that caches a backend's output
  has to allow for that ([0005](0005-incremental-offline-compression.md)).
- [reactjs.md](../reactjs.md) is the worked example, with esbuild.
