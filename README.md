<h1 align="center">dj-cinch</h1>
<p align="center"><em>Your CSS and JavaScript, cinched together.</em></p>
<p align="center"><a href="https://pypi.org/project/dj-cinch/"><img alt="PyPI" src="https://img.shields.io/pypi/v/dj-cinch"></a></p>

`dj-cinch` combines the CSS and JavaScript in a Django template into files that browsers can cache forever. Wrap your `<link>`, `<style>` and `<script>` tags in `{% compress %}`: many tags in, few files out.

It is a fork of [django-compressor](https://github.com/django-compressor/django-compressor) with a modernized core, pluggable backends, and designed for better performance while staying mostly compatible. See [Migrating from django-compressor](#migrating-from-django-compressor) for details.

Note: this library was made with the help of AI/LLMs, although I wouldn't call it vibe-coded. In any event, if that offends your sensibilities, feel free to not use it. 😎

## Features

- **Linked and inline code:** files, `<style>` and inline `<script>` tags are combined in the order they are in the template.
- **Never stale:** the name of a file depends on its content, so it can have a far-future expiration date.
- **During a request or ahead of time:** files are made when a page needs them, or by `manage.py compress` when you deploy.
- **Precompilers:** run Sass, Less, `esbuild` or any other command on your static files first.
- **Pluggable backends:** use your own code to process CSS or JavaScript.
- **Safe to leave in:** modules, import maps and JSON scripts stay as they are, and `nonce`, `async`, `defer` and `nomodule` are kept.
- **Only needs Django:** minification is an optional extra, which installs `rcssmin` and `rjsmin`.

## Install

```bash
uv add dj-cinch
```

OR

```bash
pip install dj-cinch
```

```python
# settings.py
INSTALLED_APPS = [
    ...,
    "dj_cinch",
]

STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
    "dj_cinch.finders.CompressorFinder",
]

# The combined files are written here
STATIC_ROOT = BASE_DIR / "staticfiles"
```

Python 3.11+ and Django 5.2+ are supported.

## Usage

```html+django
{% load compress static %}

{% compress css %}
<link rel="stylesheet" href="{% static 'css/one.css' %}">
<style>p { color: red; }</style>
{% endcompress %}

{% compress js %}
<script src="{% static 'js/one.js' %}"></script>
<script>var foo = "bar";</script>
{% endcompress %}
```

Each block becomes one tag:

```html
<link rel="stylesheet" href="/static/CACHE/css/output.c4ab3ba1e353.css" type="text/css">
<script src="/static/CACHE/js/output.d7c2803d74bd.js"></script>
```

Nothing is combined while `DEBUG` is `True`. To try it in development, add `DJ_CINCH = {"ENABLED": True}` to `settings.py`.

`{% compress js inline %}` puts the result in the page instead of in a file. See [Usage](https://github.com/adamghill/dj-cinch/blob/main/docs/usage.md) for all options.

### Compress when you deploy

Set `DJ_CINCH = {"OFFLINE": True}`, and run the command after `collectstatic`:

```bash
python manage.py collectstatic
python manage.py compress
```

### WhiteNoise

If [WhiteNoise](https://whitenoise.readthedocs.io) serves your files, dj-cinch sets `WHITENOISE_IMMUTABLE_FILE_TEST` when Django starts, unless you set it yourself. Otherwise WhiteNoise doesn't recognize the combined files, and browsers only keep them for 60 seconds. `DJ_CINCH = {"WHITENOISE": False}` turns this off. See [WhiteNoise](https://github.com/adamghill/dj-cinch/blob/main/docs/scenarios.md#whitenoise) for what the pattern matches.

### Minify

```bash
uv add "dj-cinch[minify]"
```

```python
# settings.py
DJ_CINCH = {
    "BACKENDS": {
        "css": {
            "FILTERS": [
                "dj_cinch.filters.css_default.CssAbsoluteFilter",
                "dj_cinch.filters.minify.CssFilter",
            ],
        },
        "js": {
            "FILTERS": ["dj_cinch.filters.minify.JsFilter"],
        },
    },
}
```

## Settings

The most used settings, with their defaults:

```python
DJ_CINCH = {
    "ENABLED": not DEBUG,  # False: the tags in a block stay as they are
    "OFFLINE": False,  # True: only use files made by `manage.py compress`
    "PRECOMPILERS": [],  # (type, command or filter) pairs, such as ("text/x-scss", "sass {infile} {outfile}")
    "OUTPUT_DIR": "CACHE",  # the folder for the combined files, inside STATIC_ROOT
    "COMMAND_TIMEOUT": 60,  # seconds before an external command is stopped
    "WHITENOISE": True,  # False: don't set WHITENOISE_IMMUTABLE_FILE_TEST
}
```

See [Settings](https://github.com/adamghill/dj-cinch/blob/main/docs/settings.md) for the others.

## Benchmarks

The time to render all `{% compress %}` tags of one page, after its files were made:

| project | django-compressor | dj-cinch |
|---|---:|---:|
| [Healthchecks](https://github.com/healthchecks/healthchecks) | 497 µs | 35 µs (14.2x) |
| [helfertool](https://github.com/helfertool/helfertool) | 116 µs | 25 µs (4.7x) |
| [byro](https://github.com/byro/byro) | 208 µs | 45 µs (4.6x) |
| [ephios](https://github.com/ephios-dev/ephios) | 1521 µs | 538 µs (2.8x) |
| [pretix](https://github.com/pretix/pretix) | 51 µs | 20 µs (2.5x) |

The tags are often a small part of a page, so a whole request gains less: from about nothing to 1.5x. `manage.py compress` is 1.4x faster for two projects, and about equal for three. See [Benchmarks](https://github.com/adamghill/dj-cinch/blob/main/docs/benchmarks.md) for the method and all results.

## Migrating from django-compressor

Templates don't have to change. The package and the settings do:

1. Replace `"compressor"` with `"dj_cinch"` in `INSTALLED_APPS`, and `compressor.finders.CompressorFinder` with `dj_cinch.finders.CompressorFinder` in `STATICFILES_FINDERS`.
2. Move the `COMPRESS_*` settings to `DJ_CINCH`, without the prefix. The exception is `COMPRESS_FILTERS`: its lists go in `DJ_CINCH["BACKENDS"]`, as the `FILTERS` of `css` and `js`. Minification is off unless you [turn it on](#minify).
3. Import from `dj_cinch` instead of `compressor`.
4. Uninstall django-compressor, unless you use plugins that import from it.

Most [django-compressor plugins](https://github.com/adamghill/dj-cinch/blob/main/docs/django-compressor-plugins.md) work without changes. However, Jinja2 templates and django-sekizai aren't supported. See [Changes from django-compressor](https://github.com/adamghill/dj-cinch/blob/main/docs/changes-from-django-compressor.md) for everything that is different.

## Documentation

All documentation is in [`docs`](https://github.com/adamghill/dj-cinch/tree/main/docs).

## Development

See [Contributing](https://github.com/adamghill/dj-cinch/blob/main/docs/contributing.md).

## License

MIT. Includes code from django-compressor and django-compress, see [`LICENSE`](https://github.com/adamghill/dj-cinch/blob/main/LICENSE).
