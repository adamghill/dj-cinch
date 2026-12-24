# 0014. Give backends the whole block

Status: Proposed · 2026-12-24

## Context
[0002](0002-backends-own-the-pipeline.md) says that a backend controls the whole transformation, resolves
imports and writes source maps. It can't yet. For a block with `a.js` and `b.js`, `compress()` is called
three times:

1. with the content and `filename` of `a.js`
2. with the content and `filename` of `b.js`
3. with the combined text, and no file names

It returns one string. So a bundler never sees all files of a block together, a source map has nowhere to
go, and files that the bundler read itself aren't noticed when they change. For React,
[reactjs.md](../reactjs.md) therefore uses a precompiler on one entry file, which has the same limits.

## Decision
Add a method that is called once per output file:

```python
class BaseCompressorBackend:
    def compress_block(self, sources: list[Source], *, kind: str) -> Output: ...
```

- `Source` has `path` (`None` for inline code), `basename`, `content`, `attrs` and `charset`.
- `Output` has `content`, `source_map`, `files` (other files to save, by name) and `dependencies` (paths
  that the backend read).
- The base class implements it with today's calls to `compress()`, so existing backends keep working.
- dj-assets saves the files and adds the `sourceMappingURL` comment, because it chooses the name. SRI hashes
  are calculated after that.
- `dependencies` are remembered with the output, and their modification times count for the cache.
- A backend can declare that it takes modules. Then `type="module"` scripts are combined too, and the
  output tag keeps the type. Otherwise [0008](0008-leave-other-scripts-as-they-are.md) applies.

## Alternatives
- **Pass the source paths to the last `compress()` call.** Small, but inline
  code has no path, and source maps and dependencies are still impossible.
- **Ship an esbuild backend.** It would need a version of esbuild to follow. Keep it as a tested example
  in the docs, and look at it again when the interface is stable.

## Consequences
- It comes before [0015](0015-inline-css-imports.md), which needs `dependencies`. It also gives
  [0005](0005-incremental-offline-compression.md) the declared files that it lacks.
- A backend that overrides `compress_block()` gets the source files as they are. `PRECOMPILERS` don't run
  for it, because their output no longer matches `path`.
- Bundles with several chunks need relative URLs between them, so `files` are saved next to the output and
  keep the names that the backend gave them. Those names need a content hash of their own.
