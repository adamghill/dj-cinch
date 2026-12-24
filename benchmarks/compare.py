# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "dj-assets",
#   "django==5.2.20",
#   "django-compressor==4.7.0",
#   "django-pipeline==4.2.0",
#   "rcssmin==1.3.0",
#   "rjsmin==1.3.0",
# ]
# [tool.uv.sources]
# dj-assets = { path = "..", editable = true }
# ///
"""
Compare dj-assets with other Django asset libraries on one generated site.

    uv run benchmarks/compare.py [--runs 5] [--only NAME ...]

The site has 100 pages. Each page loads a bundle that every page shares (3 JS and 2 CSS
files) and a bundle of its own (1 JS and 1 CSS file). Every library minifies with rjsmin
and rcssmin, and writes file names that contain a content hash.

- build: collectstatic, plus the library's own command if it has one
- render: one page with DEBUG off, after the build, in a new process with warm templates
- output: the files the pages load, and how many of them one page loads

Each library's pages are checked: every file a page loads exists, and together they hold
all the code of that page's source files.

django-assets isn't included: the command of its last release (2.0, 2019) fails on Django
5.2. django-vite and django-webpack-loader leave the bundling to a JavaScript tool.
"""

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PAGES = 100
SHARED_JS = ["site0.js", "site1.js", "site2.js"]
SHARED_CSS = ["site0.css", "site1.css"]


def js_tag(url):
    return f'<script src="{url}"></script>'


def css_tag(url):
    return f'<link rel="stylesheet" href="{url}">'


def static_url(name):
    return f"{{% static '{name}' %}}"


def compress_page(page):
    def block(kind, tags):
        return f"{{% compress {kind} %}}{''.join(tags)}{{% endcompress %}}"

    return (
        "{% load static compress %}"
        + block("css", [css_tag(static_url(name)) for name in SHARED_CSS])
        + block("css", [css_tag(static_url(f"page{page}.css"))])
        + block("js", [js_tag(static_url(name)) for name in SHARED_JS])
        + block("js", [js_tag(static_url(f"page{page}.js"))])
    )


def static_page(page):
    return (
        "{% load static %}"
        + "".join(
            css_tag(static_url(name)) for name in [*SHARED_CSS, f"page{page}.css"]
        )
        + "".join(js_tag(static_url(name)) for name in [*SHARED_JS, f"page{page}.js"])
    )


def pipeline_page(page):
    return (
        "{% load pipeline %}{% stylesheet 'site' %}"
        f"{{% stylesheet 'page{page}' %}}"
        f"{{% javascript 'site' %}}{{% javascript 'page{page}' %}}"
    )


LIBRARIES = {
    "django (no bundles)": static_page,
    "django-pipeline": pipeline_page,
    "django-compressor": compress_page,
    "dj-assets": compress_page,
}


def bundles(kind):
    shared = SHARED_JS if kind == "js" else SHARED_CSS
    return {"site": shared} | {f"page{i}": [f"page{i}.{kind}"] for i in range(PAGES)}


def background(i):
    """In a file of 200 rules, 20 use a sprite and 13 an image of their own."""
    if i % 10 == 0:
        return "  background: url(sprite.png);\n"
    if i % 15 == 1:
        return f"  background: url({i}.png);\n"
    return ""


def generate(root):
    source = root / "source"
    source.mkdir(parents=True)
    names = ["site0", "site1", "site2", *(f"page{i}" for i in range(PAGES))]
    for name in names:
        (source / f"{name}.js").write_text(
            "".join(
                f"function {name}_{i}(a, b) {{\n  // add\n  return a + b;\n}}\n"
                for i in range(200)
            )
        )
        (source / f"{name}.css").write_text(
            "".join(
                f".{name}_{i} {{\n  /* color */\n  color: red;\n{background(i)}}}\n"
                for i in range(200)
            )
        )
    for name in ["sprite", *range(200)]:
        (source / f"{name}.png").write_bytes(b"png")
    for library, page in LIBRARIES.items():
        templates = root / library / "templates"
        templates.mkdir(parents=True)
        for i in range(PAGES):
            (templates / f"page{i}.html").write_text(page(i))


class PipelineMinifier:
    """django-pipeline has no rjsmin or rcssmin compressor of its own."""

    def __init__(self, verbose=False):
        pass

    def compress_js(self, js):
        import rjsmin

        return rjsmin.jsmin(js)

    def compress_css(self, css):
        import rcssmin

        return rcssmin.cssmin(css)


def setup(library, root):
    import django
    from django.conf import settings

    static = root / library / "static"
    apps = ["django.contrib.staticfiles"]
    finders = ["django.contrib.staticfiles.finders.FileSystemFinder"]
    storage = "django.contrib.staticfiles.storage.StaticFilesStorage"
    extra = {}
    if library == "django (no bundles)":
        storage = "django.contrib.staticfiles.storage.ManifestStaticFilesStorage"
    elif library == "django-pipeline":
        apps.append("pipeline")
        storage = "pipeline.storage.PipelineManifestStorage"
        minifier = f"{Path(__file__).stem}.PipelineMinifier"
        extra = {
            "PIPELINE": {
                "PIPELINE_ENABLED": True,
                "DISABLE_WRAPPER": True,
                "JS_COMPRESSOR": minifier,
                "CSS_COMPRESSOR": minifier,
                "JAVASCRIPT": {
                    name: {"source_filenames": files, "output_filename": f"b/{name}.js"}
                    for name, files in bundles("js").items()
                },
                "STYLESHEETS": {
                    name: {
                        "source_filenames": files,
                        "output_filename": f"b/{name}.css",
                    }
                    for name, files in bundles("css").items()
                },
            }
        }
    elif library == "django-compressor":
        # Its default filters are the ones configured for dj-assets below.
        apps.append("compressor")
        finders.append("compressor.finders.CompressorFinder")
        extra = {"COMPRESS_ENABLED": True, "COMPRESS_OFFLINE": True}
    elif library == "dj-assets":
        apps.append("dj_assets")
        finders.append("dj_assets.finders.CompressorFinder")
        backend = "dj_assets.backends.filters.FiltersBackend"
        filters = {
            "css": [
                "dj_assets.filters.css_default.CssAbsoluteFilter",
                "dj_assets.filters.minify.CssFilter",
            ],
            "js": ["dj_assets.filters.minify.JsFilter"],
        }
        extra = {
            "DJ_ASSETS": {
                "ENABLED": True,
                "OFFLINE": True,
                "BACKENDS": {
                    kind: {"BACKEND": backend, "FILTERS": names}
                    for kind, names in filters.items()
                },
            }
        }
    settings.configure(
        DEBUG=False,
        SECRET_KEY="benchmark",
        STATIC_URL="/static/",
        STATIC_ROOT=str(static),
        STATICFILES_DIRS=[str(root / "source")],
        STATICFILES_FINDERS=finders,
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {"BACKEND": storage},
        },
        INSTALLED_APPS=apps,
        TEMPLATES=[
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "APP_DIRS": True,
                "DIRS": [str(root / library / "templates")],
            }
        ],
        **extra,
    )
    django.setup()


def build(library, root):
    from django.core.management import call_command

    start = time.perf_counter()
    call_command("collectstatic", interactive=False, verbosity=0)
    if library in ("django-compressor", "dj-assets"):
        call_command("compress", verbosity=0)
    return {"build": time.perf_counter() - start}


def render(library, root):
    from django.template.loader import get_template

    static = root / library / "static"
    templates = [get_template(f"page{i}.html") for i in range(PAGES)]
    pages = [template.render() for template in templates]
    times = []
    for _ in range(20):
        start = time.perf_counter()
        for template in templates:
            template.render()
        times.append((time.perf_counter() - start) / PAGES)

    loaded = {}
    for i, html in enumerate(pages):
        urls = re.findall(r'(?:src|href)="/static/([^"?]+)', html)
        for url in urls:
            loaded.setdefault(url, (static / url).read_text())
        code = "\n".join(loaded[url] for url in urls)
        for name in [*SHARED_JS, *SHARED_CSS, f"page{i}.js", f"page{i}.css"]:
            stem, kind = name.split(".")
            prefix = "function " if kind == "js" else "."
            for n in (0, 199):
                assert re.search(rf"{re.escape(prefix)}{stem}_{n}\b", code), (i, name)
    return {
        "render": statistics.median(times),
        "requests": len(urls),
        "size": sum(len(text.encode()) for text in loaded.values()),
    }


def run_child(step, library, root):
    env = dict(os.environ)
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    result = subprocess.run(
        [sys.executable, __file__, "--child", step, library, str(root)],
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode:
        sys.exit(f"{library}: {step} failed\n{result.stderr}")
    return json.loads(result.stdout.splitlines()[-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--only", nargs="+", choices=LIBRARIES, default=list(LIBRARIES))
    parser.add_argument("--child", nargs=3, help=argparse.SUPPRESS)
    options = parser.parse_args()

    if options.child:
        step, library, root = options.child
        setup(library, Path(root))
        print(json.dumps({"build": build, "render": render}[step](library, Path(root))))
        return

    results = {library: [] for library in options.only}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        generate(root)
        for _ in range(options.runs):
            for library, runs in results.items():
                shutil.rmtree(root / library / "static", ignore_errors=True)
                run = run_child("build", library, root)
                runs.append(run | run_child("render", library, root))

    print(f"{'library':<20} {'build':>8} {'min-max':>13} {'render':>9}", end="")
    print(f" {'min-max':>13} {'files/page':>10} {'output':>8}")
    for library, runs in results.items():
        builds = [run["build"] for run in runs]
        renders = [run["render"] * 1e6 for run in runs]
        build_range = f"{min(builds):.2f}-{max(builds):.2f}"
        render_range = f"{min(renders):.0f}-{max(renders):.0f}"
        print(
            f"{library:<20} {statistics.median(builds):>7.2f}s {build_range:>13}"
            f" {statistics.median(renders):>7.0f}us {render_range:>13}"
            f" {runs[0]['requests']:>10} {runs[0]['size'] / 1024:>5.0f}KiB"
        )


if __name__ == "__main__":
    main()
