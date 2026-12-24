# dj-assets

[![PyPI version](https://img.shields.io/pypi/v/dj-assets.svg)](https://pypi.python.org/pypi/dj-assets)
[![Build Status](https://img.shields.io/github/actions/workflow/status/adamghill/dj-assets/ci.yml?branch=main)](https://github.com/adamghill/dj-assets/actions?query=workflow%3ACI)

`dj-assets` processes and combines linked and inline JavaScript or CSS in a Django template into single cacheable static files. Optional minification is
available via the `minify` extra.

It is a fork of [django-compressor](https://github.com/django-compressor/django-compressor) with a pluggable backend architecture and a small, modernized core. It aims to be an (almost) drop-in replacement for django-compressor -- see [changes from django-compressor](docs/changes-from-django-compressor.md) for details.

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

Add `dj-assets` to your dependencies and include `dj_assets` in
`INSTALLED_APPS`:

```python
INSTALLED_APPS = (
    ...,
    "dj_assets",
)
```

To enable minification, install the optional `minify` extra and add the
`CssFilter` and `JsFilter` to `DJ_ASSETS["BACKENDS"]`:

```bash
pip install dj-assets[minify]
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

`dj-assets` keeps the same template tag API, but the package and settings have changed:

1. Install `dj-assets` and remove `django-compressor`.
2. Add `"dj_assets"` (with an underscore) to `INSTALLED_APPS`.
3. Move the `COMPRESS_*` settings to the `DJ_ASSETS` dictionary, and replace `COMPRESS_FILTERS` with
   `DJ_ASSETS["BACKENDS"]`.
4. Update imports from `compressor` to `dj_assets`.

See [Changes from django-compressor](docs/changes-from-django-compressor.md) for the full migration guide.

## Configuration

Assets are processed through backends configured in `DJ_ASSETS["BACKENDS"]`. See
the documentation for built-in backends and how to write custom ones.
