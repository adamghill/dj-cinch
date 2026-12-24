# Changes from django-compressor

dj-cinch is a maintained fork of django-compressor. It keeps the template
tag API and core behavior, but the package, settings, and extensibility model
have changed.

## Package name

- Install with `pip install dj-cinch`.
- Add `"dj_cinch"` (with an underscore) to `INSTALLED_APPS`.
- Import from `dj_cinch` instead of `compressor`.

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

New dj-cinch style:

```
DJ_CINCH = {
    "BACKENDS": {
        "css": {
            "BACKEND": "dj_cinch.backends.filters.FiltersBackend",
            "FILTERS": ["dj_cinch.filters.css_default.CssAbsoluteFilter"],
        },
        "js": {
            "BACKEND": "dj_cinch.backends.filters.FiltersBackend",
            "FILTERS": [],
        },
    },
}
```

### Why backends?

A **filter** only operates on the already-collected content string. The legacy
`COMPRESS_FILTERS` setting forced every asset kind through the same
"concatenate, then run a list of filters" pipeline.

A **backend** controls every step for its asset kind. Its `compress()` method is called
with `method="input"` for each file or inline script in a block, with context such as
`filename` and `charset`, and then with `method="output"` for the combined content. Every
call gets `resource_kind`, which is `"css"` or `"js"`. This means a backend can:

- Run external tools that need the real path of a source file.
- Use different strategies for CSS and JavaScript instead of the same abstraction.

It returns one string, so it can't write other files such as source maps, and it doesn't
get the paths of all files in a block at once.

`FiltersBackend` is the drop-in compatibility backend that applies the legacy
filter classes in order. For anything that does not fit the string-in/string-out
filter model, write a backend by subclassing
`dj_cinch.backends.base.BaseCompressorBackend`.

Bundling JSX/React with `esbuild` doesn't need a backend. See {ref}`reactjs-support`.

## `CompilerFilter` renamed to `CommandInputFilter`

`dj_cinch.filters.base.CompilerFilter` has been split into stage-specific
command filters:

- `CommandInputFilter` (renamed from `CompilerFilter`) — runs an external
  command on each input hunk, before concatenation. Use this for
  precompilers such as CoffeeScript, Less, or JSX.
- `CommandOutputFilter` (new) — runs an external command on the fully
  assembled output. Use this for bundle-wide tools such as `terser` or
  `cleancss`.
- `CachedCommandInputFilter` (renamed from `CachedCompilerFilter`) — the
  cached variant of `CommandInputFilter`.

The old name `CachedCompilerFilter` is no longer available. `CompilerFilter` is
kept for filters that were written for django-compressor. It is a
`CommandInputFilter` that splits an option with several arguments, such as
`--use autoprefixer`, see {ref}`django-compressor-plugins`. For your own filters,
update any imports and references:

```python
from dj_cinch.filters import CommandInputFilter, CachedCommandInputFilter
```

New code should use `CommandInputFilter` for precompilers and
`CommandOutputFilter` for final-output processing.

Example using `CommandOutputFilter` to minify JS with `terser`:

```python
from dj_cinch.filters.base import CommandOutputFilter


class TerserFilter(CommandOutputFilter):
    command = "terser --compress --mangle"


DJ_CINCH = {
    "BACKENDS": {
        "js": {
            "BACKEND": "dj_cinch.backends.filters.FiltersBackend",
            "FILTERS": [
                "myapp.filters.TerserFilter",
            ],
        },
    },
}
```

## Safer command filters

`dj_cinch.filters.base.CommandInputFilter` (formerly `CompilerFilter`) now
executes external precompilers with `shell=False` by default. Arguments are built
as a list and placeholders such as `{infile}` and `{outfile}` are replaced with
their raw values, so filenames containing shell metacharacters cannot inject
commands.

If your precompiler genuinely needs shell features (pipes, redirection, etc.),
opt back in by setting `shell = True` on a subclass:

```python
class ShellCompiler(CommandInputFilter):
    shell = True
    command = "cat {infile} > {outfile}"
```

When `shell=True` is enabled, `infile` and `outfile` are still quoted before
being interpolated into the command string.

## Removed bundled filters and parsers

dj-cinch removes the external-tool filters and optional parser backends that
required heavy or unmaintained dependencies. Most of these can still be used by
writing a small `CommandInputFilter` or `CommandOutputFilter` subclass, or a
custom backend.

The `rcssmin` / `rjsmin` minifiers are available as an optional extra:

```bash
pip install dj-cinch[minify]
```

Enable them by adding `CssFilter` and `JsFilter` to `DJ_CINCH["BACKENDS"]`.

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

Only the standard-library HTML parser remains; the parser is no longer
configurable.

(django-sekizai_support)=

## Removed django-sekizai support

The ``django-sekizai`` integration from django-compressor has been removed in
favor of keeping the core package dependency-free. If you need equivalent
functionality, manage your asset blocks with standard Django template
inheritance or a custom template tag.

## Removed Jinja2 support

Jinja2 offline and in-request compression support has been removed. dj-cinch only
supports the Django template language. If you were using the Jinja2 extension or
`./manage.py compress --engine jinja2`, switch your templates to Django templates
or keep using django-compressor.

## Other removals

- `BrotliCompressorFileStorage` has been removed. `ZstdCompressorFileStorage` is new, and needs
  Python 3.14.

## Packaging and tooling changes

- Build/packaging is configured in `pyproject.toml`.
- `MANIFEST.in` and `tox.ini` have been removed.
- CI uses a native uv-based GitHub Actions matrix instead of tox.
- Development commands are in the `justfile`.
- A `py.typed` marker is shipped with the package for type-checker support.

## Settings changes

- The `COMPRESS_*` settings are ignored. They are keys of the `DJ_CINCH` dictionary now, without the
  prefix: `COMPRESS_OFFLINE` is `DJ_CINCH["OFFLINE"]`.
- `COMPRESS_FILTERS` and `COMPRESS_COMPRESSORS` are gone. Use `DJ_CINCH["BACKENDS"]` instead.
- The default value of `DJ_CINCH["OFFLINE_MANIFEST_STORAGE_ALIAS"]` is now
  `"dj_cinch-offline"` (the typo `"compressor-offine"` was also fixed).
- The parser is no longer configurable; only `dj_cinch.parser.HtmlParser` is used.

## What stayed the same

- The template tag API is unchanged: `{% load compress %}` and
  `{% compress css %}` / `{% compress js %}` work as before.
- The same offline compression management command
  `python manage.py compress`.
- Precompilers, custom storage backends, signals, and SRI support remain.
