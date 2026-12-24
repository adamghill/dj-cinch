# 0015. Inline local CSS imports

Status: Proposed · 2026-12-24

## Context
`@import` has to come before all other rules. When `a.css` and `b.css` are combined, an `@import` in `b.css`
ends up below the rules of `a.css`, and the browser ignores it. 0.1.0 raises an error
for that. Two more problems:

- `@import "sub/c.css"` isn't rewritten, only `url(sub/c.css)` is. From `CACHE/css/` it points to a file that
  doesn't exist, even in the first file of a block.
- The usage docs say to avoid `@import`, but CSS from packages has it, and `@import ... layer(name)` is a
  normal way to put a library in a cascade layer.

## Decision
Add a `CssImportFilter`, and put it in the default filters for CSS.

- A local import is replaced with the content of its file, recursively. Relative URLs are resolved from the
  folder of the file they are in.
- `layer`, `supports()` and media conditions become `@layer`, `@supports` and `@media` blocks around it.
- An import of another site is moved to the top of the output, after `@charset`.
- A file that imports itself, directly or not, raises a `FilterError`. So does a local file that is missing.
- Imported files are reported as `dependencies` ([0014](0014-backends-get-the-whole-block.md)), so a change
  to one is noticed.

## Alternatives
- **Raise an error for an `@import` that would be ignored.** Much less work, and it ends the silent
  failure. Done for 0.1.0, because [0014](0014-backends-get-the-whole-block.md) comes later.
  `CssCompressor.filter_input()` only looks for an `@import` that worked before the files were combined.
- **Only move imports to the top.** The browser then loads them one after another, and moving a local file
  above the rules before it changes which rule wins.
- **Leave it to Lightning CSS.** As an output filter ([lightningcss.md](../lightningcss.md)) it stops with an
  error for an `@import` below other rules, but doesn't inline it. Its `--bundle` option does, but leaves the
  `url()` paths of the imported file as they are, so they break if it is in another folder. The default
  shouldn't lose CSS either way.

## Consequences
- Pages can look different after an upgrade, because imports that didn't load start to work, such as
  `@import "sub/c.css"`. Blocks that raise an error since 0.1.0 start to compress. The changelog has to say so.
- Finding imports needs a small tokenizer that skips comments and strings, not one more regular expression.
- Moving an external import to the top also puts it before local rules that came first. That can't be
  avoided in one file.
