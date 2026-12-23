(reactjs-support)=

# React / JSX Support

Modern React code is usually written as JSX and uses ECMAScript modules with
`import` statements. That does not fit the legacy filter model, because filters
only receive a single concatenated string of JavaScript. They cannot:

- Resolve `import { useState } from 'react'` against `node_modules`.
- Transpile JSX syntax such as `<App />`.
- Emit source maps or multiple output chunks.

The correct tool for this is a **custom backend**. Backends implement
`dj_assets.backends.base.BaseCompressorBackend` and receive the collected
content plus context such as `kind`, `filename`, and `charset`, so they can run
a real bundler.

## esbuild example

Assume you have `esbuild` installed and a Django app named `myapp`.

### 1. Write the backend

```python
# myproject/backends/esbuild.py
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from django.conf import settings
from dj_assets.backends.base import BaseCompressorBackend


class EsbuildBackend(BaseCompressorBackend):
    def __init__(self, options: dict[str, Any] | None = None) -> None:
        super().__init__(options=options)
        self.target = self.options.get("TARGET", "es2022")
        self.source_map = self.options.get("SOURCE_MAP", False)
        self.external = self.options.get("EXTERNAL", [])

    def compress(self, content: str, **kwargs: Any) -> str:
        # Collect the original source paths from kwargs if available,
        # otherwise fall back to the concatenated content.
        source_paths = kwargs.get("source_paths", [])

        with tempfile.TemporaryDirectory() as tmpdir:
            entry = os.path.join(tmpdir, "entry.js")
            outfile = os.path.join(tmpdir, "bundle.js")

            with open(entry, "w") as f:
                if source_paths:
                    for path in source_paths:
                        f.write(f"import {path!r};\n")
                else:
                    f.write(content)

            cmd = [
                "esbuild",
                entry,
                "--bundle",
                "--minify",
                "--target=" + self.target,
                "--outfile=" + outfile,
                "--jsx=automatic",
            ]
            if self.source_map:
                cmd.append("--sourcemap")
            for dep in self.external:
                cmd.extend(["--external", dep])

            subprocess.run(cmd, check=True)

            with open(outfile) as f:
                return f.read()
```

### 2. Point JavaScript at the backend

```python
# settings.py
DJ_ASSETS["BACKENDS"] = {
    "css": {
        "BACKEND": "dj_assets.backends.filters.FiltersBackend",
        "FILTERS": ["dj_assets.filters.css_default.CssAbsoluteFilter"],
    },
    "js": {
        "BACKEND": "myproject.backends.esbuild.EsbuildBackend",
        "TARGET": "es2022",
        "SOURCE_MAP": True,
        "EXTERNAL": ["react", "react-dom"],
    },
}
```

### 3. Use it in templates

```django
{% load compress %}

{% compress js %}
<script type="text/javascript" src="{% static 'js/app.jsx' %}"></script>
<script type="text/javascript" src="{% static 'js/components/Button.jsx' %}"></script>
{% endcompress %}
```

When `dj-assets` processes this block it will invoke `EsbuildBackend.compress()`,
which runs `esbuild` against a generated entry point, resolves JSX imports, and
returns the bundled, minified JavaScript.

## Comparison with filters

You might be tempted to solve this with a `CommandInputFilter` or a custom
filter subclass. That works for single-file transforms such as converting one
`.jsx` file to plain JavaScript, but it does not work for bundling because:

- Filters see the concatenated output of all source files, not their individual
  paths and imports.
- Filters cannot write side artifacts such as `.js.map` source maps.
- Filters return exactly one string, so they cannot represent multiple output
  chunks.

For anything that needs a bundler, minifier with source maps, or module-aware
tool, use a custom backend instead of a filter.
