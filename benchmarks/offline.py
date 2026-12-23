"""
Time `manage.py compress` on generated projects.

    uv run python benchmarks/offline.py [--workers 1 4 14] [--runs 3] [--only NAME ...]

Every run is a new process with an empty output directory, so no template, asset or
file is cached from the run before. Runs are never parallel, and the scenarios take
turns, so a slow moment on the machine doesn't land on one of them.
"""

import argparse
import concurrent.futures
import io
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from django.core.files.storage import Storage

NETWORK_DELAY = 0.02
COMMAND_DELAY = 0.1

SCENARIOS = {
    "plain": "1,000 templates without blocks, 50 with one",
    "inherited": "300 pages that override a block in their parent's compress tag",
    "contexts": "50 templates in 10 contexts, each with its own output",
    "precompiler": "40 files through a command that takes 0.1 s",
    "remote": "40 blocks, storage that takes 20 ms per call",
}

PLAIN = "".join(
    "<div>{%% if a%d %%}{{ x%d|default:'-' }}{%% endif %%}</div>\n" % (i, i)
    for i in range(40)
)
SCRIPT = "function f%d(a, b) {\n  // add\n  return a + b;\n}\n"


def style(i):
    """One rule. In a file of 300: 30 use a sprite, 20 their own image, 10 a data URI."""
    if i % 10 == 0:
        background = " background: url(img/sprite.png);"
    elif i % 15 == 1:
        background = f" background: url('img/{i}.png');"
    elif i % 30 == 2:
        background = " background: url(data:image/gif;base64,R0lGODlhAQABAAAAACw=);"
    else:
        background = ""
    return f".c{i} {{ color: red;{background} }}\n"


class RemoteStorage(Storage):
    """The local storage behind a fixed delay. Like S3, it has no path()."""

    def _call(self, method, *args):
        from dj_assets.storage import compressor_file_storage

        time.sleep(NETWORK_DELAY)
        return getattr(compressor_file_storage, method)(*args)

    def exists(self, name):
        return self._call("exists", name)

    def save(self, name, content, max_length=None):
        return self._call("save", name, content)

    def url(self, name):
        return "/static/" + name


def generate(scenario, root):
    templates, static = root / "templates", root / "static"
    templates.mkdir(parents=True)
    static.mkdir()
    (static / "img").mkdir()
    for name in ["sprite", *range(300)]:
        (static / "img" / f"{name}.png").write_bytes(b"png")

    def assets(name):
        (static / f"{name}.js").write_text("".join(SCRIPT % i for i in range(300)))
        (static / f"{name}.css").write_text("".join(map(style, range(300))))

    def page(name, body):
        (templates / f"{name}.html").write_text("{% load compress %}" + body)

    def block(name, extra=""):
        return (
            f'{{% compress js %}}<script src="/static/{name}.js"></script>'
            f"<script>var page = '{name}{extra}';</script>{{% endcompress %}}"
            f'{{% compress css %}}<link rel="stylesheet" href="/static/{name}.css">'
            f"<style>.p-{name}{extra} {{ top: 0 }}</style>{{% endcompress %}}"
        )

    if scenario == "plain":
        for i in range(1000):
            (templates / f"plain{i}.html").write_text(PLAIN)
        for i in range(50):
            assets(f"a{i}")
            page(f"page{i}", PLAIN + block(f"a{i}"))
    elif scenario == "inherited":
        assets("base")
        page(
            "base",
            PLAIN + '{% compress js %}<script src="/static/base.js"></script>'
            "{% block js %}{% endblock %}{% endcompress %}{% block body %}{% endblock %}",
        )
        for i in range(300):
            (templates / f"page{i}.html").write_text(
                '{% extends "base.html" %}{% block js %}<script>var page = '
                f"{i};</script>{{% endblock %}}{{% block body %}}{PLAIN}{{% endblock %}}"
            )
    elif scenario == "contexts":
        for i in range(50):
            assets(f"a{i}")
            page(f"page{i}", PLAIN + block(f"a{i}", "{{ theme }}"))
    elif scenario == "precompiler":
        for i in range(40):
            (static / f"a{i}.js").write_text(f"var a = {i};")
            page(
                f"page{i}",
                f'{{% compress js %}}<script type="text/slow" src="/static/a{i}.js">'
                "</script>{% endcompress %}",
            )
        command = root / "slow"
        command.write_text(f"#!/bin/sh\nsleep {COMMAND_DELAY}\nexec cat\n")
        command.chmod(0o755)
    elif scenario == "remote":
        for i in range(20):
            assets(f"a{i}")
            page(f"page{i}", block(f"a{i}"))


def setup(scenario, root):
    import django
    from django.conf import settings

    assets = {"ENABLED": True, "OFFLINE": True}
    if scenario == "contexts":
        assets["OFFLINE_CONTEXT"] = [{"theme": f"t{i}"} for i in range(10)]
    if scenario == "precompiler":
        assets["PRECOMPILERS"] = (("text/slow", str(root / "slow")),)
    if scenario == "remote":
        assets["STORAGE"] = "offline.RemoteStorage"
    settings.configure(
        SECRET_KEY="benchmark",
        STATIC_URL="/static/",
        STATIC_ROOT=str(root / "static"),
        INSTALLED_APPS=["django.contrib.staticfiles", "dj_assets"],
        STATICFILES_FINDERS=[
            "django.contrib.staticfiles.finders.AppDirectoriesFinder",
            "dj_assets.finders.CompressorFinder",
        ],
        TEMPLATES=[
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "APP_DIRS": True,
                "DIRS": [str(root / "templates")],
            }
        ],
        DJ_ASSETS=assets,
    )
    django.setup()


def measure(scenario, root, workers, prepare=None):
    """Run the command once in this process and return the seconds per phase."""
    setup(scenario, root)
    from dj_assets.management.commands.compress import Command
    from dj_assets.offline.django import DjangoParser

    # The worker count isn't configurable yet (docs/adr/0007).
    executor = concurrent.futures.ThreadPoolExecutor
    concurrent.futures.ThreadPoolExecutor = lambda max_workers=None: executor(
        workers or max_workers
    )
    if prepare:
        prepare()

    times = {"parse": 0.0}
    parse = DjangoParser.parse

    def timed_parse(self, name):
        start = time.perf_counter()
        try:
            return parse(self, name)
        finally:
            times["parse"] += time.perf_counter() - start

    DjangoParser.parse = timed_parse
    start = time.perf_counter()
    count, _ = Command().handle_inner(verbosity=0, log=io.StringIO())
    times["total"] = time.perf_counter() - start
    times["blocks"] = count
    return times


def run_child(command, root):
    """Run a command that prints measure()'s result, with an empty output directory."""
    shutil.rmtree(root / "static" / "CACHE", ignore_errors=True)
    env = dict(os.environ)
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    result = subprocess.run(command, capture_output=True, text=True, env=env)
    if result.returncode:
        sys.exit(result.stderr)
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--workers", type=int, nargs="+", default=[4])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", nargs="+", choices=SCENARIOS, default=list(SCENARIOS))
    parser.add_argument("--child", nargs=3, help=argparse.SUPPRESS)
    options = parser.parse_args()

    if options.child:
        scenario, root, workers = options.child
        print(json.dumps(measure(scenario, Path(root), int(workers))))
        return

    with tempfile.TemporaryDirectory() as tmp:
        roots = {name: Path(tmp, name) for name in options.only}
        for name, root in roots.items():
            generate(name, root)
        results = {(n, w): [] for n in options.only for w in options.workers}
        for _ in range(options.runs):
            for (name, workers), runs in results.items():
                child = [name, str(roots[name]), str(workers)]
                runs.append(
                    run_child(
                        [sys.executable, __file__, "--child", *child], roots[name]
                    )
                )

    print(f"{'scenario':<12} {'workers':>7} {'blocks':>6} {'median':>8}", end="")
    print(f" {'min-max':>15} {'parse':>8}")
    for (name, workers), runs in results.items():
        totals = [run["total"] for run in runs]
        spread = f"{min(totals):.3f}-{max(totals):.3f}"
        parse = statistics.median(run["parse"] for run in runs)
        print(
            f"{name:<12} {workers:>7} {runs[0]['blocks']:>6}"
            f" {statistics.median(totals):>7.3f}s {spread:>15} {parse:>7.3f}s"
        )


if __name__ == "__main__":
    main()
