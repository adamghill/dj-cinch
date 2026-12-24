"""
Time `manage.py compress` on real projects, with dj-assets and django-compressor.

    uv run python benchmarks/real_sites.py [--runs 3] [--only NAME ...] [--processes 1 4]

- pretix: 467 templates and 31 blocks, with Sass compiled in Python
- eventyay: 724 templates and 108 blocks, with Sass and JavaScript modules that go
  through `npx esbuild`. It needs Node.

The first run downloads the projects and their dependencies (about 1 GB) to --dir and
installs them there, which means that it runs their code. The projects aren't changed:
a settings module next to them imports their settings and replaces the library.

Only the command is timed, not the start of the project. To time another version of
dj-assets, give its folder with --tree.
"""

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

SITES = {
    "pretix": {
        "repository": "https://github.com/pretix/pretix",
        "commit": "8dcb625506a15b14844488c6c48b9198f7b8dfb3",
        "python": "3.13",
        "requirements": "pyproject.toml",
        "source": "src",
        "settings": "pretix._build_settings",
        "css": ["dj_assets.filters.minify.CssFilter"],
        "env": {},
    },
    "eventyay": {
        "repository": "https://github.com/fossasia/eventyay",
        "commit": "931f4adfbafcd33732b439f5049389432a207ed6",
        "python": "3.12",
        "requirements": "app/pyproject.toml",
        "source": "app",
        "settings": "eventyay.config.settings",
        # Its COMPRESS_CSS_FILTERS setting has no effect in django-compressor 4
        "css": [
            "dj_assets.filters.css_default.CssAbsoluteFilter",
            "dj_assets.filters.minify.CssFilter",
        ],
        # The production settings use the cached template loader
        "env": {"EVY_DOCS_BUILD": "1", "EVY_RUNNING_ENVIRONMENT": "production"},
    },
}

SETTINGS = """
import os
from {settings} import *

VITE_IGNORE = True
STATIC_ROOT = type(STATIC_ROOT)(os.environ["BENCH_STATIC"])
STATICFILES_DIRS = [path for path in STATICFILES_DIRS if os.path.isdir(path)]
DATABASES = {{"default": {{"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}}}
COMPRESS_OFFLINE = True
if os.environ["BENCH_LIBRARY"] == "dj-assets":
    INSTALLED_APPS = [
        "dj_assets" if app == "compressor" else app for app in INSTALLED_APPS
    ]
    STATICFILES_FINDERS = [
        finder.replace("compressor.", "dj_assets.") for finder in STATICFILES_FINDERS
    ]
    BACKEND = "dj_assets.backends.filters.FiltersBackend"
    DJ_ASSETS = {{
        "ENABLED": True,
        "OFFLINE": True,
        "PRECOMPILERS": COMPRESS_PRECOMPILERS,
        "OFFLINE_CONTEXT": COMPRESS_OFFLINE_CONTEXT,
        "BACKENDS": {{
            "css": {{"BACKEND": BACKEND, "FILTERS": {css}}},
            "js": {{
                "BACKEND": BACKEND,
                "FILTERS": ["dj_assets.filters.minify.JsFilter"],
            }},
        }},
    }}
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


def run(command, **options):
    result = subprocess.run(command, capture_output=True, text=True, **options)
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
    run(["uv", "venv", "-q", "-p", site["python"], str(folder / "venv")])
    run(
        ["uv", "pip", "install", "-q", "-p", str(folder / "venv")]
        + ["-r", str(project / site["requirements"]), "rcssmin", "rjsmin"]
    )
    if name == "eventyay":
        run(["npm", "install", "--silent", "--prefix", str(folder), "esbuild@0.25"])
    done.touch()


def python(name, folder, library, tree, *args):
    site = SITES[name]
    path = [tree, folder / "project" / site["source"], folder]
    static = folder / f"static-{library}"
    env = {
        **os.environ,
        **site["env"],
        "BENCH_LIBRARY": library,
        "BENCH_STATIC": str(static),
        "DJANGO_SETTINGS_MODULE": "bench_settings",
        "PYTHONPATH": os.pathsep.join(map(str, path)),
    }
    return run([str(folder / "venv/bin/python"), *args], env=env, cwd=folder)


def main():
    default_dir = Path(tempfile.gettempdir(), "dj-assets-sites")
    parser = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", nargs="+", choices=SITES, default=list(SITES))
    parser.add_argument("--processes", type=int, nargs="+", default=[1])
    parser.add_argument("--dir", type=Path, default=default_dir)
    parser.add_argument("--tree", type=Path, default=Path(__file__).parents[1])
    options = parser.parse_args()
    tree = options.tree.resolve()

    variants = [("django-compressor", 1)]
    variants += [("dj-assets", count) for count in options.processes]
    print(f"{'site':<10} {'library':<18} {'processes':>9} {'blocks':>6}", end="")
    print(f" {'median':>8} {'min-max':>13}")
    for name in options.only:
        folder = options.dir.resolve() / name
        install(name, folder)
        settings = SETTINGS.format(**SITES[name])
        (folder / "bench_settings.py").write_text(settings)
        for library in ("django-compressor", "dj-assets"):
            shutil.rmtree(folder / f"static-{library}", ignore_errors=True)
            collect = ["-m", "django", "collectstatic", "--noinput", "-v0"]
            python(name, folder, library, tree, *collect)
        times = {variant: [] for variant in variants}
        blocks = {}
        for _ in range(options.runs):
            for (library, processes), runs in times.items():
                cache = folder / f"static-{library}" / "CACHE"
                shutil.rmtree(cache, ignore_errors=True)
                args = ["-c", COMPRESS, str(processes)]
                output = python(name, folder, library, tree, *args)
                runs.append(float(output.split()[-1]))
                manifest = json.loads((cache / "manifest.json").read_text())
                blocks[library, processes] = len(manifest)
        for (library, processes), runs in times.items():
            spread = f"{min(runs):.2f}-{max(runs):.2f}"
            print(
                f"{name:<10} {library:<18} {processes:>9}"
                f" {blocks[library, processes]:>6}"
                f" {statistics.median(runs):>7.2f}s {spread:>13}"
            )


if __name__ == "__main__":
    main()
