# 0008. Leave scripts that aren't classic JavaScript as they are

Status: Accepted · 2026-12-23

## Context
Every `<script>` in a `{% compress js %}` block was combined into one classic script. A module lost its
`type="module"`, so its `import` became a syntax error, and JSON was mixed into the JavaScript.
Nothing reported it.

## Decision
A script is combined if its `type` is missing, empty or a JavaScript MIME type, or if
`DJ_ASSETS["PRECOMPILERS"]` has an entry for it. Any other script stays in its place, exactly as it was
written. It isn't compressed, and its `src` isn't looked up. Scripts before and after it end up in
separate files, so the order doesn't change.

`preload` leaves these scripts out: the block is on the page a second time without `preload`, so they
would run twice.

## Alternatives
- **Raise an error.** Nothing is missed, but a page breaks until the tag is moved out of the block.
- **Combine modules with each other.** Joining files doesn't resolve their imports. A bundler does,
  in a custom backend ([0002](0002-backends-own-the-pipeline.md)).

## Consequences
- A type without a precompiler, for example because of a typo in `PRECOMPILERS`, no longer raises an
  error for scripts. The browser ignores the tag. CSS still raises one.
