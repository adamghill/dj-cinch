# Changes from django-compressor

(django-sekizai_support)=

## Removed django-sekizai support

The ``django-sekizai`` integration from django-compressor has been removed in
favor of keeping the core package dependency-free. If you need equivalent
functionality, manage your asset blocks with standard Django template
inheritance or a custom template tag.

dj-assets is a maintained fork of django-compressor. It keeps the template
tag API and core behavior, but the package, settings, and extensibility model
have changed.

## Package name

- Install with `pip install dj-assets`.
- Add `"dj_assets"` (with an underscore) to `INSTALLED_APPS`.
- Import from `dj_assets` instead of `compressor`.

## Backends replace `COMPRESS_FILTERS`

The biggest API change is the move from a list of filters to a configurable
backend for each asset kind.

Old django-compressor style:

```
COMPRESS_FILTERS = {
    "css": ["compressor.filters.css_default.CssAbsoluteFilter"],
    "js": ["compressor.filters.jsmin.rJSMinFilter"],
}
```

New dj-assets style:

```
COMPRESS_BACKENDS = {
    "css": {
        "BACKEND": "dj_assets.backends.filters.FiltersBackend",
        "FILTERS": ["dj_assets.filters.css_default.CssAbsoluteFilter"],
    },
    "js": {
        "BACKEND": "dj_assets.backends.filters.FiltersBackend",
        "FILTERS": [],
    },
}
```

`FiltersBackend` is a drop-in backend that applies the legacy filter classes
in order. You can also write your own backend by subclassing
`dj_assets.backends.base.BaseCompressorBackend`.

## Safer `CompilerFilter`

`dj_assets.filters.base.CompilerFilter` now executes external precompilers with
`shell=False` by default. Arguments are built as a list and placeholders such as
`{infile}` and `{outfile}` are replaced with their raw values, so filenames
containing shell metacharacters cannot inject commands.

If your precompiler genuinely needs shell features (pipes, redirection, etc.),
opt back in by setting `shell = True` on a subclass::

    class ShellCompiler(CompilerFilter):
        shell = True
        command = "cat {infile} > {outfile}"

When `shell=True` is enabled, `infile` and `outfile` are still quoted before
being interpolated into the command string.

## Removed bundled filters and parsers

dj-assets removes the external-tool filters and optional parser backends that
required heavy or unmaintained dependencies. You can still use any of them by
writing a small `CompilerFilter` subclass or a custom backend, but nothing is
bundled.

Filters removed from the core package:

- `rcssmin` / `rjsmin` minifiers
- `csscompressor`
- `Calmjs`
- YUI Compressor
- Google Closure Compiler
- clean-css
- yUglify
- `CssDataUriFilter`
- `TemplateFilter`

Parser backends removed:

- BeautifulSoup
- html5lib
- lxml

Only the standard-library HTML parser remains, selected via the default
`COMPRESS_PARSER = "dj_assets.parser.AutoSelectParser"`.

## Other removals

- `django-sekizai` integration has been removed.
- `compressor.models` and the related database table are gone; compressed output
  is stored on the configured storage backend only.

## Packaging and tooling changes

- Build/packaging is configured in `pyproject.toml`.
- `MANIFEST.in` and `tox.ini` have been removed.
- CI uses a native uv-based GitHub Actions matrix instead of tox.
- Development commands are in the `justfile`.
- A `py.typed` marker is shipped with the package for type-checker support.

## Settings changes

- `COMPRESS_FILTERS` is deprecated. Use `COMPRESS_BACKENDS` instead.
- The default value of `COMPRESS_OFFLINE_MANIFEST_STORAGE_ALIAS` is now
  `"dj_assets-offline"` (the typo `"compressor-offine"` was also fixed).
- The default parser is now `"dj_assets.parser.AutoSelectParser"`.

## What stayed the same

- The template tag API is unchanged: `{% load compress %}` and
  `{% compress css %}` / `{% compress js %}` work as before.
- The same offline compression management command
  `python manage.py compress`.
- Precompilers, custom storage backends, signals, and SRI support remain.
