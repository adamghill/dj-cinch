"""
Time real projects with dj-cinch and django-compressor.

    uv run python benchmarks/real_sites.py [--runs 3] [--only NAME ...] [--processes 1 4]

- pretix: 467 templates and 31 blocks, with Sass compiled in Python
- eventyay: 724 templates and 108 blocks, with Sass and JavaScript modules that go
  through `npx esbuild`. It needs Node.
- healthchecks: 198 templates and 27 blocks, without precompilers
- byro and helfertool: 5 and 4 blocks, with Sass compiled in Python
- ephios: 3 blocks that are compressed in the first request, not by `manage.py compress`

It measures:

- compress: `manage.py compress`, without the start of the project
- page: a request for one page with Django's test client, when everything is compressed
- tags: the part of that request that renders the `{% compress %}` tags

It also checks that both libraries write the same CSS and JavaScript, apart from the
`?hash` in the URLs of images, which depends on the time of the file.

The first run downloads the projects and their dependencies (about 2 GB) to --dir and
installs them there, which means that it runs their code. It needs msgfmt (gettext), and
the headers of OpenLDAP and SASL for helfertool. The projects aren't changed: a settings
module next to them imports their settings and replaces the library. DJ_CINCH gets the
values of the project's own COMPRESS_* settings.

To time another version of dj-cinch, give its folder with --tree.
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
from pathlib import Path

# Dependencies that the projects don't pin are the newest ones of this day
EXCLUDE_NEWER = "2026-12-24T00:00:00Z"
COMPRESSOR = "django-compressor==4.7.0"

SITES = {
    "pretix": {
        "repository": "https://github.com/pretix/pretix",
        "commit": "8dcb625506a15b14844488c6c48b9198f7b8dfb3",
        "python": "3.13",
        "requirements": "pyproject.toml",
        "source": "src",
        "settings": "pretix.settings",
        "page": "/control/login",
        "env": {},
    },
    "eventyay": {
        "repository": "https://github.com/fossasia/eventyay",
        "commit": "931f4adfbafcd33732b439f5049389432a207ed6",
        "python": "3.12",
        "requirements": "app/pyproject.toml",
        "source": "app",
        "settings": "eventyay.config.settings",
        # Its pages need PostgreSQL
        "page": None,
        # The production settings use the cached template loader
        "env": {"EVY_DOCS_BUILD": "1", "EVY_RUNNING_ENVIRONMENT": "production"},
    },
    "healthchecks": {
        "repository": "https://github.com/healthchecks/healthchecks",
        "commit": "54c16e9243a4e43a695ca24b1d547f266aa7fe17",
        "python": "3.13",
        "requirements": "requirements.txt",
        "source": "",
        "settings": "hc.settings",
        "page": "/accounts/login/",
        "env": {"DEBUG": "False", "SECRET_KEY": "benchmark"},
    },
    "byro": {
        "repository": "https://github.com/byro/byro",
        "commit": "79565f6654c4e601a024b0abf2559ff5eb39a775",
        "python": "3.13",
        "requirements": "src/setup.py",
        "source": "src",
        "settings": "byro.settings",
        "page": "/login/",
        "env": {"BYRO_DEBUG": "False"},
    },
    "helfertool": {
        "repository": "https://github.com/helfertool/helfertool",
        "commit": "cb7a2c3ffab1f7c0252c254adc4a2aa9aa2c0b83",
        "python": "3.13",
        "requirements": "src/requirements.txt",
        "source": "src",
        "settings": "helfertool.settings",
        "page": "/",
        "env": {},
    },
    "ephios": {
        "repository": "https://github.com/ephios-dev/ephios",
        "commit": "a9e5ddcd9666e700bf5b1f8da8286eb5acea478d",
        "python": "3.13",
        "requirements": "pyproject.toml",
        "source": "src",
        "settings": "ephios.settings",
        "page": "/accounts/login/",
        "offline": False,
        # Its JavaScript translations have to be there before collectstatic
        "prepare": ["compilejsi18n"],
        "env": {
            "DEBUG": "False",
            "DATABASE_URL": "sqlite://:memory:",
            "ALLOWED_HOSTS": "*",
            "SITE_URL": "http://localhost",
            "EMAIL_URL": "consolemail://",
            "DEFAULT_FROM_EMAIL": "benchmark@localhost",
            "SERVER_EMAIL": "benchmark@localhost",
            "ADMINS": "Benchmark <benchmark@localhost>",
        },
    },
}

SETTINGS = """
import os
from {settings} import *

VITE_IGNORE = True
DEBUG = False
ALLOWED_HOSTS = ["*"]
STATIC_ROOT = type(STATIC_ROOT)(os.environ["BENCH_STATIC"])
STATICFILES_DIRS = [
    path for path in globals().get("STATICFILES_DIRS", []) if os.path.isdir(path)
]
DATABASES = {{
    "default": {{
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ["BENCH_DATABASE"],
    }}
}}
CACHES = {{
    name: {{"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": name}}
    for name in ["default", *globals().get("CACHES", {{}})]
}}
SESSION_ENGINE = "django.contrib.sessions.backends.db"

COMPRESS_ENABLED = True
COMPRESS_OFFLINE = {offline}
CSS, JS = "compressor.filters.cssmin.", "compressor.filters.jsmin."
# Some projects minify CSS with csscompressor, which dj-cinch doesn't have
SAME = {{
    CSS + "CSSCompressorFilter": CSS + "rCSSMinFilter",
    JS + "JSMinFilter": JS + "rJSMinFilter",
}}
COMPRESS_FILTERS = {{
    "css": ["compressor.filters.css_default.CssAbsoluteFilter", CSS + "rCSSMinFilter"],
    "js": [JS + "rJSMinFilter"],
    **globals().get("COMPRESS_FILTERS", {{}}),
}}
COMPRESS_FILTERS = {{
    kind: [SAME.get(name, name) for name in names]
    for kind, names in COMPRESS_FILTERS.items()
}}

if os.environ["BENCH_LIBRARY"] == "dj-cinch":
    INSTALLED_APPS = [
        "dj_cinch" if app == "compressor" else app for app in INSTALLED_APPS
    ]
    STATICFILES_FINDERS = [
        finder.replace("compressor.", "dj_cinch.") for finder in STATICFILES_FINDERS
    ]
    MINIFIERS = {{
        CSS + "rCSSMinFilter": "dj_cinch.filters.minify.CssFilter",
        JS + "rJSMinFilter": "dj_cinch.filters.minify.JsFilter",
    }}
    DJ_CINCH = {{
        "BACKENDS": {{
            kind: {{
                "BACKEND": "dj_cinch.backends.filters.FiltersBackend",
                "FILTERS": [
                    MINIFIERS.get(name, name.replace("compressor.", "dj_cinch."))
                    for name in names
                ],
            }}
            for kind, names in COMPRESS_FILTERS.items()
        }},
    }}
    for name in (
        "ENABLED",
        "OFFLINE",
        "OFFLINE_CONTEXT",
        "OFFLINE_MANIFEST_STORAGE_ALIAS",
        "OUTPUT_DIR",
        "PRECOMPILERS",
        "CSS_HASHING_METHOD",
        "STORAGE",
        "STORAGE_ALIAS",
    ):
        if "COMPRESS_" + name in globals():
            value = globals()["COMPRESS_" + name]
            if isinstance(value, str):
                value = value.replace("compressor.", "dj_cinch.")
            DJ_CINCH[name] = value
"""

COMPRESS = """
import sys, time, django
from django.core.management import call_command
django.setup()
processes = int(sys.argv[1])
options = {"processes": processes} if processes > 1 else {}
start = time.perf_counter()
call_command("compress", verbosity=0, **options)
print(time.perf_counter() - start)
"""

PAGE = """
import json, logging, os, statistics, sys, time, django
django.setup()
logging.disable(logging.CRITICAL)
from django.test import Client
if os.environ["BENCH_LIBRARY"] == "dj-cinch":
    from dj_cinch.templatetags.compress import CompressorNode
else:
    from compressor.templatetags.compress import CompressorNode

client = Client()
tags = 0
render = CompressorNode.render

def timed_render(*args, **kwargs):
    global tags
    start = time.perf_counter()
    try:
        return render(*args, **kwargs)
    finally:
        tags += time.perf_counter() - start

def request():
    global tags
    tags = 0
    start = time.perf_counter()
    response = client.get(sys.argv[1], follow=True)
    return time.perf_counter() - start, tags, response

for _ in range(20):
    response = request()[2]
assert response.status_code == 200, response.status_code
page = statistics.median(request()[0] for _ in range(150))
CompressorNode.render = timed_render
tags_time = statistics.median(request()[1] for _ in range(150))
assert tags_time, "the page has no compress tag"
print(json.dumps([page, tags_time]))
"""


def run(command, **options):
    result = subprocess.run(command, capture_output=True, text=True, check=False, **options)
    if result.returncode:
        sys.exit(f"{command[0]} failed\n{result.stdout[-1000:]}{result.stderr[-3000:]}")
    return result.stdout


def install(name, folder):
    """Download the project and install its dependencies, unless that is done."""
    site = SITES[name]
    done = folder / site["commit"]
    if done.exists():
        return
    print(f"Installing {name} in {folder}", file=sys.stderr)
    shutil.rmtree(folder, ignore_errors=True)
    project = folder / "project"
    project.mkdir(parents=True)
    git = ["git", "-C", str(project)]
    run([*git, "init", "-q"])
    run([*git, "fetch", "-q", "--depth=1", site["repository"], site["commit"]])
    run(
        [*git, "checkout", "-q", "FETCH_HEAD"],
        env={**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"},
    )
    # helfertool asks for django-compressor 4.6
    override = folder / "override.txt"
    override.write_text(COMPRESSOR)
    run(["uv", "venv", "-q", "-p", site["python"], str(folder / "venv")])
    run(
        ["uv", "pip", "install", "-q", "-p", str(folder / "venv")]
        + ["--exclude-newer", EXCLUDE_NEWER, "--override", str(override)]
        + ["-r", str(project / site["requirements"])]
        + [COMPRESSOR, "rcssmin", "rjsmin"]
    )
    if name == "eventyay":
        run(["npm", "install", "--silent", "--prefix", str(folder), "esbuild@0.25"])
    done.touch()


def python(name, folder, library, tree, *args):
    site = SITES[name]
    path = [tree, folder / "project" / site["source"], folder]
    data = folder / "data"
    data.mkdir(exist_ok=True)
    env = {
        **os.environ,
        **site["env"],
        "BENCH_LIBRARY": library,
        "BENCH_STATIC": str(folder / f"static-{library}"),
        "BENCH_DATABASE": str(folder / "benchmark.sqlite3"),
        "DATA_DIR": str(data),
        "DJANGO_SETTINGS_MODULE": "bench_settings",
        "PYTHONPATH": os.pathsep.join(map(str, path)),
    }
    return run([str(folder / "venv/bin/python"), *args], env=env, cwd=folder)


def output_dir(folder, library):
    """helfertool sets OUTPUT_DIR to "compressed"."""
    static = folder / f"static-{library}"
    compressed = static / "compressed"
    return compressed if compressed.exists() else static / "CACHE"


def written(folder, library):
    """The different CSS and JavaScript files, without the ?hash of image URLs."""
    return {
        re.sub(r"\?&?[0-9a-f]{12}", "?", path.read_text())
        for path in output_dir(folder, library).rglob("*")
        if path.suffix in (".css", ".js")
    }


def report(name, what, times, unit, scale):
    for (library, processes), runs in times.items():
        if not runs:
            continue
        label = f"{library} ({processes} processes)" if processes > 1 else library
        scaled = [value * scale for value in runs]
        spread = f"{min(scaled):.2f}-{max(scaled):.2f}"
        print(
            f"{name:<13} {what:<9} {label:<24} {statistics.median(scaled):>8.2f} {unit} {spread:>16}"
        )


def main():
    default_dir = Path(tempfile.gettempdir(), "dj-cinch-sites")
    parser = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", nargs="+", choices=SITES, default=list(SITES))
    parser.add_argument("--processes", type=int, nargs="+", default=[1])
    parser.add_argument("--dir", type=Path, default=default_dir)
    parser.add_argument("--tree", type=Path, default=Path(__file__).parents[1])
    options = parser.parse_args()
    tree = options.tree.resolve()

    libraries = ["django-compressor", "dj-cinch"]
    variants = [("django-compressor", 1)]
    variants += [("dj-cinch", count) for count in options.processes]
    print(f"{'site':<13} {'time':<9} {'library':<24} {'median':>11} {'min-max':>16}")
    for name in options.only:
        site = SITES[name]
        offline = site.get("offline", True)
        folder = options.dir.resolve() / name
        install(name, folder)
        settings = SETTINGS.format(settings=site["settings"], offline=offline)
        (folder / "bench_settings.py").write_text(settings)
        for library in libraries:
            shutil.rmtree(folder / f"static-{library}", ignore_errors=True)
            for command in site.get("prepare", []):
                python(name, folder, library, tree, "-m", "django", command)
            collect = ["-m", "django", "collectstatic", "--noinput", "-v0"]
            python(name, folder, library, tree, *collect)
        if site["page"]:
            migrate = ["-m", "django", "migrate", "-v0"]
            python(name, folder, "django-compressor", tree, *migrate)

        compress = {variant: [] for variant in variants}
        pages = {(library, 1): [] for library in libraries}
        tags = {(library, 1): [] for library in libraries}
        # The first run reads the files from a cold disk, so it doesn't count
        for i in range(options.runs + 1):
            # Take turns, so that neither library always goes first
            step = 1 if i % 2 else -1
            for library, processes in variants[::step] if offline else []:
                shutil.rmtree(output_dir(folder, library), ignore_errors=True)
                args = ["-c", COMPRESS, str(processes)]
                output = python(name, folder, library, tree, *args)
                if i:
                    compress[library, processes].append(float(output.split()[-1]))
            for library in libraries[::step] if site["page"] else []:
                args = ["-c", PAGE, site["page"]]
                output = python(name, folder, library, tree, *args)
                page, tag = json.loads(output.splitlines()[-1])
                if i:
                    pages[library, 1].append(page)
                    tags[library, 1].append(tag)
        report(name, "compress", compress, "s ", 1)
        report(name, "page", pages, "ms", 1e3)
        report(name, "tags", tags, "us", 1e6)
        old, new = (written(folder, library) for library in libraries)
        if not old or old != new:
            sys.exit(f"{name}: the libraries wrote different files")


if __name__ == "__main__":
    main()
