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
Add an optional method that is called once per output file:

```python
class MyBackend(BaseCompressorBackend):
    def compress_block(self, sources: list[Source], *, resource_kind: str) -> Output: ...
```

- `Source` has `path` (`None` for inline code), `basename`, `content`, `attrs` and `charset`.
- `Output` has `content`, `source_map`, `files` (other files to save, by name) and `dependencies` (paths
  that the backend read).
- The argument is `resource_kind`, `"css"` or `"js"`, as in `compress()`. There, `kind` means something else
  ([0018](0018-keep-the-kind-argument.md)).
- A backend without the method keeps today's path through `compress()`, which doesn't change. The base class
  doesn't imitate it, because dj-cinch does more between those calls: it runs precompilers, adds semicolons
  and checks each `@import`.
- dj-cinch names the source map after its own content, and adds the `sourceMappingURL` comment before it names
  the output. So the output gets a new name if only the map changes, and its SRI hash includes the comment.
- `dependencies` are remembered in the cache, and their modification times count for the cache key.
- A backend lists the extra types that it takes in `mimetypes`, such as `module` or `text/jsx`. Modules are
  combined separately from classic scripts, and the output tag keeps the type. Other types follow
  [0008](0008-leave-other-scripts-as-they-are.md).
- With `ENABLED` off, a backend that sets `run_with_compression_disabled` still gets each tag as a block of its
  own, because a browser can't run JSX. Filters use the same name.

## Alternatives
- **Pass the source paths to the last `compress()` call.** Small, but inline
  code has no path, and source maps and dependencies are still impossible.
- **Ship an esbuild backend.** It would need a version of esbuild to follow. Keep it as a tested example
  in the docs, and look at it again when the interface is stable.

## Prototype
Built on 2026-12-24 with an esbuild backend, to check that 0.1.0 doesn't rule this out. It doesn't: settings,
template tags and backends with only `compress()` work as before, and the existing tests pass unchanged. Bundling,
code splitting, source maps, changed imports, SRI, offline compression and `ENABLED` off work. Healthchecks and
pretix were as fast as without it.

It didn't cover CSS backends, remote storage or `manage.py compress --processes`.

## Consequences
- [0015](0015-inline-css-imports.md) needs `dependencies` too, but its filter runs inside `FiltersBackend`, which
  keeps the old path. Remembering them has to work for filters as well.
- It also gives [0005](0005-incremental-offline-compression.md) the declared files that it lacks.
- A backend that has `compress_block()` gets the source files as they are. `PRECOMPILERS` don't run
  for it, because their output no longer matches `path`. It also has to rewrite each `url()` in CSS itself.
- Bundles with several chunks need relative URLs between them, so `files` are saved next to the output and
  keep the names that the backend gave them. Those names need a content hash of their own. A block with
  extra files can't be `inline`.
- `inline` and `preload` need template changes for modules: `js_inline.html` has no `type`, and `preload`
  needs `rel="modulepreload"`. A project that overrides `js_inline.html` has to add the `type` to its copy.
