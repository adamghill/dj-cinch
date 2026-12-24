(reactjs-support)=

# React / JSX Support

Browsers can't run JSX, and `import { useState } from "react"` has to be resolved against
`node_modules`. [esbuild](https://esbuild.github.io/) does both. Run it as a
{attr}`precompiler <django.conf.settings.DJ_ASSETS["PRECOMPILERS"]>`.

## Bundle with esbuild

### 1. Install the packages

```bash
npm install react react-dom esbuild
```

esbuild looks for `node_modules` in the folder of the file it bundles, and then in each folder above it.

### 2. Add the precompiler

```python
# settings.py
DJ_ASSETS = {
    "PRECOMPILERS": (
        (
            "text/jsx",
            "node_modules/.bin/esbuild {infile} --bundle --minify --jsx=automatic",
        ),
    ),
}
```

The path to esbuild is relative to the folder that Django is started from. Use an absolute path if that
isn't always the same.

esbuild uses the production version of React because of `--minify`.

### 3. Use it in templates

```django
{% load compress static %}

{% compress js %}
<script type="text/jsx" src="{% static 'js/app.jsx' %}"></script>
{% endcompress %}
```

List only the entry file. esbuild adds everything that it imports, such as `./components/Button.jsx`. Two
entry files would each get their own copy of React.

The precompiler also runs when {attr}`~django.conf.settings.DJ_ASSETS["ENABLED"]` is `False`, so it works
during development too.

## Limits

- **A change to an imported file can be missed.** dj-assets only knows about the entry file, so without
  `DEBUG` a cached page keeps the old bundle. Use {ref}`offline compression <offline-compression>` in
  production: `manage.py compress` bundles everything again on every run.
- **Don't add `text/jsx` to `DJ_ASSETS["CACHEABLE_PRECOMPILERS"]`.** Its cache doesn't notice changes to
  imported files either, also not during development.
- **The output is one file.** Separate source maps and code splitting aren't supported. During development,
  `--sourcemap=inline` puts the source map in the bundle.
