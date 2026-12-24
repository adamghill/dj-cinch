# Architecture decision records

An ADR records a choice between alternatives, or an idea that was rejected or deferred.

Statuses: **Accepted** (in the code), **Proposed**, **Deferred**, **Rejected**.

The Status line links the commits, PRs and branches that carry the decision, once they are pushed to
dj-cinch' own GitHub repo. Link only what is pushed: a commit that was rebased gets its new hash. A
mention of another ADR links to its file, e.g. [0002](0002-backends-own-the-pipeline.md).

| # | Decision | Status |
|---|---|---|
| 0001 | [Fork django-compressor and keep its template tag API](0001-fork-django-compressor.md) | Accepted |
| 0002 | [Backends own the pipeline; filters are one backend](0002-backends-own-the-pipeline.md) | Accepted |
| 0003 | [Support only Django templates and the standard-library HTML parser](0003-django-templates-and-stdlib-parser-only.md) | Accepted |
| 0004 | [Run external commands without a shell by default](0004-commands-run-without-a-shell.md) | Accepted |
| 0005 | [Incremental offline compression, with fingerprints outside the manifest](0005-incremental-offline-compression.md) | Deferred (needs a real project that gains) |
| 0006 | [Offline speedups that are unsafe or worth too little](0006-rejected-offline-speedups.md) | Rejected |
| 0007 | [Next offline speedups: CSS URLs, worker count, template walks](0007-next-offline-speedups.md) | Accepted (step 3 was too small a gain) |
| 0008 | [Leave scripts that aren't classic JavaScript as they are](0008-leave-other-scripts-as-they-are.md) | Accepted |
| 0009 | [Keep the nonce out of cache keys with a placeholder](0009-nonce-placeholder.md) | Accepted |
| 0010 | [Remember which files a block refers to](0010-remember-source-files.md) | Accepted |
| 0011 | [Render the content of a constant block once](0011-render-constant-blocks-once.md) | Accepted |
| 0012 | [Offline speedups measured on real projects](0012-offline-speedups-from-real-projects.md) | Accepted |
| 0013 | [Make import maps from the static files](0013-import-maps.md) | Deferred (until after the first release) |
| 0014 | [Give backends the whole block](0014-backends-get-the-whole-block.md) | Proposed |
| 0015 | [Inline local CSS imports](0015-inline-css-imports.md) | Proposed |
| 0016 | [Write gzip and zstd copies together](0016-gzip-and-zstd-together.md) | Proposed |
| 0017 | [Don't bring back Brotli](0017-no-brotli.md) | Rejected |
| 0018 | [Rename the library to dj-cinch](0018-rename-to-dj-cinch.md) | Accepted |
| 0019 | [Keep the `kind` argument of backends and filters](0019-keep-the-kind-argument.md) | Rejected (the rename) |
| 0020 | [Keep the git history, but start a new changelog](0020-keep-history-new-changelog.md) | Accepted |
| 0021 | [Don't alias the `compressor` package for old plugins](0021-no-compressor-alias.md) | Rejected |
