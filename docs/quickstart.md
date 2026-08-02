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

- Define {attr}`COMPRESS_ROOT <django.conf.settings.COMPRESS_ROOT>` in settings
  if you don't already have `STATIC_ROOT` or if you want it in a different
  folder.

## Backends

dj-assets processes assets through backends configured in
{attr}`COMPRESS_BACKENDS <django.conf.settings.COMPRESS_BACKENDS>`. The default
CSS backend applies `CssAbsoluteFilter`; the default JS backend does not
apply any filter.

To customize, provide a dotted path to a class implementing
`dj_assets.backends.base.BaseCompressorBackend`:

```
COMPRESS_BACKENDS = {
    "css": {
        "BACKEND": "dj_assets.backends.filters.FiltersBackend",
        "FILTERS": [
            "dj_assets.filters.css_default.CssAbsoluteFilter",
            "myapp.filters.MinifyCss",
        ],
    },
    "js": {
        "BACKEND": "dj_assets.backends.filters.FiltersBackend",
        "FILTERS": [
            "myapp.filters.MinifyJs",
        ],
    },
}
```

(dependencies)=

## Optional Dependencies

If you write a backend that relies on an external tool (for example a
`CompilerFilter` subclass), install the required binary or package yourself.
dj-assets's core has no required optional dependencies.

[staticfiles]: https://docs.djangoproject.com/en/stable/ref/contrib/staticfiles/
