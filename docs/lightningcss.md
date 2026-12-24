(lightningcss-support)=

# Lightning CSS

[Lightning CSS](https://lightningcss.dev/) turns new CSS, such as nesting and new color syntax, into CSS that
older browsers understand. It also adds vendor prefixes and minifies.

Use it for browser support. If you only want smaller files, `dj_assets.filters.minify.CssFilter` is faster and
doesn't need Node.js.

## Set it up

### 1. Install the command

```bash
npm install lightningcss-cli
```

### 2. Write a filter

```python
# myproject/filters.py
from dj_assets.filters import CommandOutputFilter


class LightningCssFilter(CommandOutputFilter):
    command = "node_modules/.bin/lightningcss --minify --targets '>= 0.25%'"
```

`--targets` is a [browserslist](https://browsersl.ist/) query for the browsers that you support.

The path to the command is relative to the folder that Django is started from. Use an absolute path if that
isn't always the same.

### 3. Add it to the CSS filters

```python
# settings.py
DJ_ASSETS = {
    "BACKENDS": {
        "css": {
            "FILTERS": [
                "dj_assets.filters.css_default.CssAbsoluteFilter",
                "myproject.filters.LightningCssFilter",
            ],
        },
    },
}
```

Keep `CssAbsoluteFilter`, which corrects the `url()` paths. You don't need `CssFilter` too.

The filter runs once for each output file. Use {ref}`offline compression <offline-compression>` to run it when
you deploy instead of during a request.

## Good to know

- **It doesn't run when {attr}`~django.conf.settings.DJ_ASSETS["ENABLED"]` is `False`**, which is the default
  with `DEBUG` on. The browser then gets your CSS as you wrote it. Set it to `True` to check the result in an
  older browser.
- **`UnexpectedImportRule` means that an `@import` is below other rules**, where browsers ignore it. This
  happens when a file with an `@import` isn't the first one in its block. Replace the `@import` with a
  `<link>` in the block. The line in the error is a line of the combined CSS, not of your file.
- **Be careful with `--bundle`.** It replaces an `@import` with the content of the file, but doesn't change the
  `url()` paths in it. They break if that file is in another folder.
