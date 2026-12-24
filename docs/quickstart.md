# Quickstart

## Installation

- Install dj-cinch with your favorite Python package manager:

  ```
  pip install dj-cinch
  ```

- Add `'dj_cinch'` to your `INSTALLED_APPS` setting:

  ```
  INSTALLED_APPS = (
      # other apps
      "dj_cinch",
  )
  ```

- See the list of {ref}`settings` to modify dj-cinch's default behaviour and
  make adjustments for your website.

- In case you use Django's [staticfiles] contrib app, add dj-cinch's file
  finder to the `STATICFILES_FINDERS` setting, like this:

  ```
  STATICFILES_FINDERS = (
      "django.contrib.staticfiles.finders.FileSystemFinder",
      "django.contrib.staticfiles.finders.AppDirectoriesFinder",
      # other finders..
      "dj_cinch.finders.CompressorFinder",
  )
  ```

- Define {attr}`DJ_CINCH["ROOT"] <django.conf.settings.DJ_CINCH["ROOT"]>` in settings
  if you don't already have `STATIC_ROOT` or if you want it in a different
  folder.

## Backends

dj-cinch processes assets through backends configured in
{attr}`DJ_CINCH["BACKENDS"] <django.conf.settings.DJ_CINCH["BACKENDS"]>`. A backend is
a class that decides how the content of an asset kind is transformed. The
built-in `FiltersBackend` applies a list of pluggable filter classes to the
content. Its `FILTERS` option lists the classes to run.

The default CSS backend applies `CssAbsoluteFilter` (to normalize `url()` paths
and add cache-busting hashes). The default JS backend has no filters.

To enable minification, install the optional `minify` extra and add the
built-in `CssFilter` and `JsFilter` to `DJ_CINCH["BACKENDS"]`:

```bash
pip install dj-cinch[minify]
```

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

Your own filter classes go in the same lists. To replace the whole backend, set `BACKEND` to the
dotted path of a class that implements `dj_cinch.backends.base.BaseCompressorBackend`:

```python
DJ_CINCH = {
    "BACKENDS": {
        "js": {
            "BACKEND": "myapp.backends.MyBackend",
        },
    },
}
```

(dependencies)=

## Optional Dependencies

If you write a backend that relies on an external tool (for example a
`CommandInputFilter` or `CommandOutputFilter` subclass), install the required
binary or package yourself. dj-cinch itself only depends on Django.

[staticfiles]: https://docs.djangoproject.com/en/stable/ref/contrib/staticfiles/
