# 0001. Fork django-compressor and keep its template tag API

Status: Accepted · 2026-08-02

## Context
django-compressor passes every asset kind through one pipeline: concatenate, then run a list of
string filters. Bundlers such as esbuild need more than that
([0002](0002-backends-own-the-pipeline.md)). It also carries integrations and optional parsers with
heavy or unmaintained dependencies. The main reasons to fork are to depend on less, and to be free to
break backward compatibility and let go of old approaches.

## Decision
Fork it as dj-assets, with the import package `dj_assets`. Templates keep working as they are:
`{% load compress %}`, `{% compress css %}`, `{% compress js %}` and `manage.py compress` don't
change. The package name, the settings (one `DJ_ASSETS` dict) and the way the library is extended do.

## Consequences
- It is almost a drop-in replacement: templates move over unchanged, settings and custom filters
  don't. Every difference is listed in
  [changes-from-django-compressor.md](../changes-from-django-compressor.md).
- Upstream fixes have to be ported by hand, because the package was renamed. django-compressor is
  reviewed up to 4.7.0 and `f04f40b` (2026-11-19), and what applies here is ported, except Python
  3.15 support. The next review starts there.
- The upstream copyright notices stay in `LICENSE`.
