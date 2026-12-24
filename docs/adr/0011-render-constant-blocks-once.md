# 0011. Render the content of a constant block once

Status: Proposed · 2026-12-24

## Context
With offline compression, about 70% of a page render was Django's `{% static %}` inside the compress
blocks. Its result was only used to look up the output in the manifest.

## Decision
If a block holds nothing but text and `{% static 'literal/path' %}`, a node remembers its content. In
`benchmarks/compare.py`'s site a page renders in 16 us instead of 42 us. Without offline compression, a
cached page takes 85 us instead of 130 us, together with preparing the configuration in the cache key
only once.

The content is rendered again if the URLs or the storage change, and always when `DEBUG` is on or when
the static files storage has its own `url()`, `_url()`, `base_url` or `stored_name()`.

## Alternatives
- **Remember it for every storage.** A storage can return another URL for each tenant, or a signed one.
- **Also allow variables and other tags.** Their result can change with every request.

## Consequences
- Projects with a storage such as django-storages' S3 don't gain anything.
- One string per block stays in memory for as long as its template does.
