# dj-cinch

[![PyPI version](https://img.shields.io/pypi/v/dj-cinch.svg)](https://pypi.python.org/pypi/dj-cinch)
[![Build Status](https://img.shields.io/github/actions/workflow/status/adamghill/dj-cinch/ci.yml?branch=main)](https://github.com/adamghill/dj-cinch/actions?query=workflow%3ACI)

`dj-cinch` processes and combines linked and inline JavaScript or CSS in a Django template into single cacheable static files. Optional minification is
available via the `minify` extra.

It is a fork of [django-compressor](https://github.com/django-compressor/django-compressor) with a pluggable backend architecture and a small, modernized core. It aims to be an (almost) drop-in replacement for django-compressor -- see [changes from django-compressor](https://github.com/adamghill/dj-cinch/blob/main/docs/changes-from-django-compressor.md) for details.

## How it works

In your templates, all HTML code between the tags `{% compress css %}` and
`{% endcompress %}` is parsed and searched for CSS. Likewise, `{% compress js %}` and
`{% endcompress %}` is parsed and searched for JavaScript. Once found, the styles and scripts are subsequently processed with optional, configurable backends.

As the final step the template tag outputs a `<script>` or `<link>`
tag pointing to the optimized file. Alternatively it can also inline the
resulting content into the original template directly.

Since the file name is dependent on the content, these files can be given a far
future expiration date without worrying about stale browser caches.

For increased performance, the processing can also be run once manually outside
of the request/response cycle by using the Django management command
`manage.py compress`.

## Installation

1. Install `dj-cinch`:

   ```bash
   pip install dj-cinch
   ```

2. Add `dj_cinch` (with an underscore) to `INSTALLED_APPS`:

   ```python
   INSTALLED_APPS = (
       # other apps
       "dj_cinch",
   )
   ```

3. If you use Django's `staticfiles` app, which new projects do by default, add the
   `dj-cinch` finder to `STATICFILES_FINDERS`:

   ```python
   STATICFILES_FINDERS = (
       "django.contrib.staticfiles.finders.FileSystemFinder",
       "django.contrib.staticfiles.finders.AppDirectoriesFinder",
       # other finders
       "dj_cinch.finders.CompressorFinder",
   )
   ```

4. Set `STATIC_ROOT` if you don't have it already. The compressed files are written there,
   unless you set `DJ_CINCH["ROOT"]` to a different folder:

   ```python
   STATIC_ROOT = BASE_DIR / "staticfiles"
   ```

Compression is off while `DEBUG` is `True`. To try it in development, set
`DJ_CINCH = {"ENABLED": True}`.

### Minification

To enable minification, install the optional `minify` extra:

```bash
pip install "dj-cinch[minify]"
```

Then add `CssFilter` and `JsFilter` to `DJ_CINCH["BACKENDS"]`:

```python
DJ_CINCH = {
    "BACKENDS": {
        "css": {
            "FILTERS": [
                "dj_cinch.filters.css_default.CssAbsoluteFilter",
                "dj_cinch.filters.minify.CssFilter",
            ],
        },
        "js": {
            "FILTERS": [
                "dj_cinch.filters.minify.JsFilter",
            ],
        },
    },
}
```

## Basic usage

```html+django
{% load compress static %}

{% compress css %}
<link rel="stylesheet" href="{% static 'css/one.css' %}" type="text/css">
<style type="text/css">p { color: red; }</style>
{% endcompress %}

{% compress js %}
<script src="{% static 'js/one.js' %}"></script>
<script type="text/javascript">var foo = "bar";</script>
{% endcompress %}
```

## Migrating from django-compressor

`dj-cinch` keeps the same template tag API, but the package and settings have changed:

1. Install `dj-cinch` and remove `django-compressor`, unless you use plugins for it (see below).
2. Add `"dj_cinch"` (with an underscore) to `INSTALLED_APPS`.
3. Move the `COMPRESS_*` settings to the `DJ_CINCH` dictionary, and replace `COMPRESS_FILTERS` with
   `DJ_CINCH["BACKENDS"]`.
4. Update imports from `compressor` to `dj_cinch`.

See [Changes from django-compressor](https://github.com/adamghill/dj-cinch/blob/main/docs/changes-from-django-compressor.md) for the full migration guide.

Most filters and precompilers written for django-compressor work without changes, if django-compressor stays
installed but isn't in `INSTALLED_APPS`. See
[django-compressor plugins](https://github.com/adamghill/dj-cinch/blob/main/docs/django-compressor-plugins.md).

## Configuration

Assets are processed through backends configured in `DJ_CINCH["BACKENDS"]`. See
[the settings](https://github.com/adamghill/dj-cinch/blob/main/docs/settings.md) for all options, and
[the documentation](https://github.com/adamghill/dj-cinch/tree/main/docs) for everything else.
