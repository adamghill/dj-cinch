# 0007. Next offline speedups: CSS URLs, worker count, template walks

Status: Accepted · 2026-12-23

## Context
On the site in `benchmarks/compare.py`, dj-assets builds as fast as django-compressor 4.7.0 (1.40 s and
1.34 s, with overlapping ranges) and renders a page nearly as fast (48 us and 45 us). Profiles of
`benchmarks/offline.py` (10 cores, Python 3.14) show where the rest of the build time goes:

- **50 templates in 10 contexts:** 53% is `CssAbsoluteFilter` resolving `url()` values, 150,000 times.
  Each one checks the disk. The generated CSS repeats one image 300 times per file, so a real project
  would spend less.
- **300 pages that extend a base template:** 66% is Django parsing the templates, and 20% is walking
  them to find compress blocks.
- **Slow commands or storage:** the threads wait. 14 workers instead of 4 took a slow precompiler from
  1.23 s to 0.40 s and slow storage from 0.53 s to 0.24 s, but 1,000 small local blocks from 1.16 s to
  1.35 s.

## Decision
Make these changes, in this order. Each one is kept only if the benchmarks show a gain outside the
noise.

1. **Resolve each CSS `url()` once per file.** Remember the results inside one filter instance, so
   nothing can go stale between files. Give the benchmark a realistic mix of URLs first.
   Done on 2026-12-23: with 60 URLs per file, half of them one sprite, 50 templates in 10 contexts went
   from 2.11 s to 1.11 s, and 1,050 templates in one context from 0.31 s to 0.21 s.
2. **Make the worker count configurable** with `--workers` and `DJ_ASSETS["OFFLINE_WORKERS"]`, and use one
   pool for the whole run. The default stays 4.
   Done on 2026-12-23: with 12 blocks in 10 contexts and 20 ms per storage call, one pool took 0.30 s
   instead of 0.33 s with 14 workers, and 0.93 s instead of 0.99 s with 4. Local files didn't change.
   Contexts share the nodes of a template, and a node renders once at a time, so there is no use for
   more workers than blocks.
3. **Walk a template once for all contexts if it has no `{% extends %}`.** Prototype it, and drop it if
   it gains less than 10%.
   Dropped on 2026-12-23: 50 templates in 10 contexts went from 1.33 s to 1.30 s. The walks take 0.02 s
   of that build.

## Alternatives
- **Raise the default worker count.** It slows down projects whose files are local and quick to
  compress.
- **Remember resolved URLs for the whole run.** It saves more, but a file that changes during the run
  could get an old hash.
- **Reuse the nodes of every template.** `{% extends %}` can depend on the context, so
  [0006](0006-rejected-offline-speedups.md) rejects it. Step 3 is the part that is safe.
- **Speed up page render.** Left out here because the gap to django-compressor was about 3 us per page.
  It was done later: see [0010](0010-remember-source-files.md).
- **Incremental builds.** Deferred in [0005](0005-incremental-offline-compression.md).

## Consequences
- Filters that subclass `CssAbsoluteFilter` and override `post_process_url` have to keep working.
- With one pool, contexts overlap, so the per-node lock needs a test across contexts.
- Step 3 only helps projects with several contexts. Nothing here makes parsing faster.
