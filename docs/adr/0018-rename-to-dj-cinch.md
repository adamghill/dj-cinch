# 0018. Rename the library to dj-cinch

Status: Accepted · 2026-12-24

## Context
The fork was called dj-assets. `django-assets` is another library on PyPI, and it also bundles and minifies
CSS and JavaScript for Django. "Assets" also promises more than this library does. Nothing was released or
pushed under the old name, so a rename breaks nobody's project.

## Decision
Call it dj-cinch: a cinch pulls things tight, and is something easy. The package is `dj_cinch` and the
settings are in `DJ_CINCH`. The template tag stays `{% compress %}`
([0001](0001-fork-django-compressor.md)).

## Alternatives
- **Keep dj-assets.** No work, but people would mix it up with django-assets.
- **dj-mixdown, dj-mix or dj-medley.** dj-mix is hard to search for.

## Consequences
- The other ADRs and the changelog use the new name, also for what happened before the rename.
- Commits up to 2026-12-24 use the old one.
- Output of a project that ran an unreleased dj-assets has to be made again: the cache keys, the template
  folder (`dj_cinch/`) and the placeholders in the offline manifest changed.
