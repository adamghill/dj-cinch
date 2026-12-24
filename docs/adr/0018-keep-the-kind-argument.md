# 0018. Keep the `kind` argument of backends and filters

Status: Rejected (the rename) · 2026-12-24

## Context
`kind` is `"file"` or `"inline"`: where a piece of a block comes from. `FiltersBackend` read it as `"css"` or
`"js"`, so filters got the wrong type. Backends now get that value as `resource_kind`, and the two names are
easy to confuse.

## Decision
Don't rename `kind`. django-compressor passes the same argument to filters under the same name, so a filter
that reads it can be ported without a change.

## Alternatives
- **Rename it to `source_kind`.** Clearer, and nothing is released yet, but ported filters that read `kind`
  would break.

## Consequences
- `kind` is only passed with `method="input"`, and `resource_kind` with every call.
- In the code of the template tag, `kind` still means `"css"` or `"js"`.
