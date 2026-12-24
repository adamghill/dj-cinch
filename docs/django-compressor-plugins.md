(django-compressor-plugins)=

# django-compressor plugins

Many filters and precompilers that were written for django-compressor also work in dj-cinch. Most of them only
import a base class from the `compressor` package.

## Use a plugin as it is

Install django-compressor next to dj-cinch, because the plugin imports from it:

```bash
pip install dj-cinch django-compressor django-libsass
```

Don't add `"compressor"` to `INSTALLED_APPS`. Both packages have a `{% compress %}` tag and a `compress`
command.

Then name the plugin in the `DJ_CINCH` setting. A precompiler goes in `PRECOMPILERS`, and a filter goes in the
`FILTERS` of its backend:

```python
# settings.py
DJ_CINCH = {
    "PRECOMPILERS": [
        ("text/x-scss", "django_libsass.SassCompiler"),
    ],
    "BACKENDS": {
        "css": {
            "FILTERS": [
                "dj_cinch.filters.css_default.CssAbsoluteFilter",
                "refreshcss.filters.RefreshCSSFilter",
            ],
        },
    },
}
```

A plugin keeps reading its own settings, such as `LIBSASS_OUTPUT_STYLE` or `COMPRESS_POSTCSS_PLUGINS`.

## Port a filter

To do without django-compressor, copy the filter into your project and import from `dj_cinch`:

```python
# myproject/filters.py
from dj_cinch.filters import CompilerFilter


class AutoprefixerFilter(CompilerFilter):
    command = "{binary} {args}"
    options = (
        ("binary", "node_modules/.bin/postcss"),
        ("args", "--use autoprefixer"),
    )
```

`CompilerFilter` differs from `CommandInputFilter` in one way: it splits an option with
several arguments. `CommandInputFilter` passes `--use autoprefixer` on as one argument, which postcss ignores
without an error. Put quotes inside the option around a value that has a space.

### Commands that need a shell

`CompilerFilter` doesn't run a shell either. A command that has `>`, `|` or `&&`, or that starts with a variable
such as `NODE_PATH=...`, needs `shell = True` on the class.

```{warning}
With `shell = True`, don't put quotes around `{infile}` and `{outfile}`. dj-cinch already quotes them, and with
quotes of your own a file named `a$(command).css` runs that command.
```

### Settings

`dj_cinch.conf.settings` doesn't have the `COMPRESS_*` settings. Use `DJ_CINCH` settings instead, such as
`settings.ROOT` for `COMPRESS_ROOT`, or read your own setting from `django.conf`.

## Tested plugins

These were tested with django-compressor 4.7.0, Django 6.1 and Python 3.13.

| Plugin | As it is | Ported |
|---|---|---|
| [django-libsass](https://pypi.org/project/django-libsass/) 0.9 | Works | Works |
| [refreshcss](https://pypi.org/project/refreshcss/) 0.6.0 | Works | Works |
| [tg-utils](https://pypi.org/project/tg-utils/) 1.0.3 | Works | Works |
| [django-compressor-js](https://pypi.org/project/django-compressor-js/) 0.1.0 | Works with dukpy 0.5.1 or older | The same |
| [django-compressor-postcss](https://pypi.org/project/django-compressor-postcss/) 0.8.2 | Works | Works |
| [django-compressor-autoprefixer](https://pypi.org/project/django-compressor-autoprefixer/) 0.1.0 | Works | Works |
| [django-compressor-purgecss-filter](https://github.com/jdbit/django-compressor-purgecss-filter) | Works | Works |
| [django-vue-rollup](https://pypi.org/project/django-vue-rollup/) 0.1.2 | Works | Needs `shell = True` |
| [django-compressor-toolkit](https://pypi.org/project/django-compressor-toolkit/) 0.6.0, SCSS | Works with a `sass` command | Needs `shell = True` |
| [django-pyscss](https://pypi.org/project/django-pyscss/) 2.0.3 | Fails on Python 3.11 and later, also in django-compressor | The same |

django-compressor-purgecss-filter isn't on PyPI. The test used a class with the same command and options, not a
copy of its file.

A plugin that replaces a compressor class or the template tag, or that is for Jinja2 or Mako templates, doesn't
work.
