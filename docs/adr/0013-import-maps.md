# 0013. Make import maps from the static files

Status: Deferred · 2026-12-24 · until after the first release

## Context
Modules are left as they are ([0008](0008-leave-other-scripts-as-they-are.md)), so a project without a
bundler has two problems that `{% static %}` doesn't solve:

- `import { x } from "./util.js"` asks for `util.js`, not for the name with a hash that
  `ManifestStaticFilesStorage` gave it. The browser can keep an old copy.
- `import "htmx"` only works with an import map, which has to be written by hand.

An import map solves both. A browser resolves `./util.js` to a full URL before it looks in the map, so an
entry from `/static/js/util.js` to `/static/js/util.3f2a.js` works without changing the JavaScript.

## Decision
Add an `{% importmap %}` tag that prints one map from a setting:

```python
DJ_ASSETS["IMPORT_MAP"] = {
    "IMPORTS": {"htmx": "js/vendor/htmx.esm.js"},  # a static path or a full URL
    "DIRS": ["js/app"],  # an entry for every module in these folders
}
```

- URLs come from the static files storage. `DIRS` adds nothing if the storage doesn't change the names.
- With `SRI_HASHES`, local files are added to the map's `integrity` key.
- `{% importmap nonce=csp_nonce %}` sets the nonce.
- The map is made once per process, under the same conditions as in
  [0011](0011-render-constant-blocks-once.md).
- A page has one map. Chrome 133 and Safari 18.4 allow several, but Firefox 150 has that
  [turned off by default](https://bugzilla.mozilla.org/show_bug.cgi?id=2093267).

## Alternatives
- **Do nothing.** A handwritten map with `{% static %}` works today, and is enough for a few names. It is
  too much work for every module of an app.
- **Rewrite the imports**, as Django's experimental `support_js_module_import_aggregation` does. It finds
  them with regular expressions, and a change to one file gives every file that imports it a new name.
- **Recommend [django-js-asset](https://pypi.org/project/django-js-asset/).** It calls its import maps
  extremely experimental, and entries are added in Python, one by one.
- **Bundle the modules.** Fewer requests, but it needs a JavaScript tool. That is
  [0014](0014-backends-get-the-whole-block.md), and a project can use both.

## Consequences
- It is the first feature that isn't about `{% compress %}`.
- Modules aren't minified or combined. Moving them to `CACHE/` would break their relative imports.
- The tag has to be above every module on the page. The library can't check that.
- The whole map is in the HTML of every page, so `DIRS` should hold an app's modules, not a vendor folder.
