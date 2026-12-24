# Quickstart

## Installation

- Install dj-assets with your favorite Python package manager:

  ```
  pip install dj-assets
  ```

- Add `'dj_assets'` to your `INSTALLED_APPS` setting:

  ```
  INSTALLED_APPS = (
      # other apps
      "dj_assets",
  )
  ```

- See the list of {ref}`settings` to modify dj-assets's default behaviour and
  make adjustments for your website.

- In case you use Django's [staticfiles] contrib app, add dj-assets's file
  finder to the `STATICFILES_FINDERS` setting, like this:

  ```
  STATICFILES_FINDERS = (
      "django.contrib.staticfiles.finders.FileSystemFinder",
      "django.contrib.staticfiles.finders.AppDirectoriesFinder",
      # other finders..
      "dj_assets.finders.CompressorFinder",
  )
  ```

- Define {attr}`DJ_ASSETS["ROOT"] <django.conf.settings.DJ_ASSETS["ROOT"]>` in settings
  if you don't already have `STATIC_ROOT` or if you want it in a different
  folder.

## Backends

dj-assets processes assets through backends configured in
{attr}`DJ_ASSETS["BACKENDS"] <django.conf.settings.DJ_ASSETS["BACKENDS"]>`. A backend is
a class that decides how the content of an asset kind is transformed. The
built-in `FiltersBackend` applies a list of pluggable filter classes to the
content. Its `FILTERS` option lists the classes to run.

The default CSS backend applies `CssAbsoluteFilter` (to normalize `url()` paths
and add cache-busting hashes). The default JS backend has no filters.

To enable minification, install the optional `minify` extra and add the
built-in `CssFilter` and `JsFilter` to `DJ_ASSETS["BACKENDS"]`:

```bash
pip install dj-assets[minify]
```

```python
DJ_ASSETS = {
    "BACKENDS": {
        "css": {
            "FILTERS": [
                "dj_assets.filters.css_default.CssAbsoluteFilter",
                "dj_assets.filters.minify.CssFilter",
            ],
        },
        "js": {
            "FILTERS": [
                "dj_assets.filters.minify.JsFilter",
            ],
        },
    },
}
```

Your own filter classes go in the same lists. To replace the whole backend, set `BACKEND` to the
dotted path of a class that implements `dj_assets.backends.base.BaseCompressorBackend`:

```python
DJ_ASSETS = {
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
binary or package yourself. dj-assets itself only depends on Django.

[staticfiles]: https://docs.djangoproject.com/en/stable/ref/contrib/staticfiles/
