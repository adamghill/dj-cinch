"""
PROTOTYPE of ADR 0014, throwaway. Can a backend get whole blocks after 0.1.0, without
a change to settings, templates or existing backends?

    npm install --prefix /tmp/esbuild esbuild@0.25
    ESBUILD=/tmp/esbuild/node_modules/.bin/esbuild uv run python prototype_adr_0014.py

Prints the state after each step.
"""

import json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(tempfile.mkdtemp(prefix="PROTOTYPE-wipe-me-"))
SRC, OUT = ROOT / "src", ROOT / "out"
SRC.mkdir()
from django.conf import settings


def conf(**extra):
    return {
        "BACKENDS": {"js": {"BACKEND": "__main__.EsbuildBackend"}},
        "MTIME_DELAY": 0,
        **extra,
    }


settings.configure(
    DEBUG=False,
    SECRET_KEY="x",
    STATIC_URL="/static/",
    STATIC_ROOT=OUT,
    STATICFILES_DIRS=[SRC],
    INSTALLED_APPS=["django.contrib.staticfiles", "dj_cinch"],
    STATICFILES_FINDERS=[
        "django.contrib.staticfiles.finders.FileSystemFinder",
        "dj_cinch.finders.CompressorFinder",
    ],
    TEMPLATES=[
        {
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "APP_DIRS": True,
            "DIRS": [ROOT / "templates"],
        }
    ],
    DJ_CINCH=conf(),
)
import django

django.setup()
from django.core.management import call_command
from django.template import Context, Template
from django.test import override_settings
from dj_cinch.backends.base import BaseCompressorBackend, Output


class EsbuildBackend(BaseCompressorBackend):
    mimetypes = frozenset({"module", "text/jsx"})
    run_with_compression_disabled = True
    calls = 0

    def compress_block(self, sources, *, resource_kind):
        type(self).calls += 1
        self.seen = [s.basename for s in sources]
        module = any(s.attrs.get("type") == "module" for s in sources)
        entry = "\n".join(
            f"import {json.dumps(s.path)};" if s.path else s.content for s in sources
        )
        with tempfile.TemporaryDirectory() as folder:
            meta = Path(folder, "meta.json")
            args = [
                os.environ["ESBUILD"],
                "--bundle",
                "--minify",
                "--sourcemap=external",
                f"--outdir={folder}/out",
                f"--metafile={meta}",
                "--loader=jsx",
                "--jsx-factory=h",
                "--log-level=error",
            ]
            args += ["--format=esm", "--splitting"] if module else ["--format=iife"]
            subprocess.run(args, input=entry, text=True, check=True, cwd=SRC)
            built = {p.name: p.read_text() for p in Path(folder, "out").iterdir()}
            inputs = [
                n for n in json.loads(meta.read_text())["inputs"] if n != "<stdin>"
            ]
        return Output(
            built.pop("stdin.js"),
            built.pop("stdin.js.map"),
            built,
            [str(SRC / n) for n in inputs],
        )


class OldBackend(BaseCompressorBackend):
    """Written for 0.1.0: it only has compress()."""

    def compress(self, content, **kwargs):
        return content + f"/*{kwargs['method']}*/"


class DuckBackend:
    """Doesn't subclass the base class, against the docs."""

    def __init__(self, options=None):
        pass

    def compress(self, content, **kwargs):
        return content


def write(name, text):
    (SRC / name).write_text(text)


def render(body, kind="js", args=""):
    return Template(
        "{% load compress %}{% compress "
        + kind
        + args
        + " %}"
        + body
        + "{% endcompress %}"
    ).render(Context())


def files():
    return sorted(p.name for p in OUT.rglob("*") if p.is_file())


def node(tag):
    path = OUT / re.search(r'/static/([^"]+)', tag)[1]
    run = path.with_suffix(".mjs")
    shutil.copy(path, run)
    out = subprocess.run(["node", str(run)], capture_output=True, text=True)
    run.unlink()
    return (out.stdout + out.stderr[-500:]).split("\n")[:-1]


failed = []


def check(what, ok, state=""):
    print(
        ("ok    " if ok else "FAIL  ") + what + (f"\n        {state}" if state else "")
    )
    if not ok:
        failed.append(what)


write("lib.js", "export const shared = 'shared v1';")
write("a.js", "import {shared} from './lib.js'; console.log('a', shared);")
write(
    "b.js",
    "import {shared} from './lib.js'; console.log('b', shared); import('./lazy.js').then(m => console.log(m.default));",
)
write("lazy.js", "export default 'lazy loaded';")
write(
    "app.jsx",
    "globalThis.h = (t, p, ...c) => `<${t}>${c.join('')}</${t}>`; console.log(<b>jsx</b>);",
)
A, B = ('<script type="module" src="/static/%s.js"></script>' % n for n in "ab")

tag = render(A + B)
check(
    "two modules become one tag that keeps type=module",
    tag.count("<script") == 1 and "type=module" in tag,
    tag,
)
check(
    "they run, share lib.js, and load a chunk",
    node(tag) == ["a shared v1", "b shared v1", "lazy loaded"],
    node(tag),
)
js = (OUT / re.search(r'/static/([^"]+)', tag)[1]).read_text()
name = re.search(r"sourceMappingURL=(.+)", js)[1]
check(
    "the source map exists and knows the sources",
    "lib.js" in str(json.loads((OUT / "CACHE/js" / name).read_text())["sources"]),
    files(),
)

calls = EsbuildBackend.calls
check(
    "a second render comes from the cache",
    render(A + B) == tag and EsbuildBackend.calls == calls,
)
time.sleep(0.02)
write("lib.js", "export const shared = 'shared v2';")
new = render(A + B)
check(
    "a change to an imported file is noticed",
    new != tag and node(new)[0] == "a shared v2",
    new,
)
calls = EsbuildBackend.calls
check(
    "and that is cached again", render(A + B) == new and EsbuildBackend.calls == calls
)
before = files()
time.sleep(0.02)
write("lib.js", "// only a comment\nexport const shared = 'shared v2';")
third = render(A + B)
check(
    "if only the map changes, the output gets a new name too",
    third != new,
    sorted(set(files()) - set(before)),
)

tag = render(
    '<script src="/static/a.js"></script><script>console.log("inline")</script>' + B
)
check(
    "classic scripts and modules stay apart",
    tag.count("<script") == 2 and tag.count("type=module") == 1,
    tag,
)

with override_settings(DJ_CINCH=conf(ENABLED=False)):
    tag = render('<script type="text/jsx" src="/static/app.jsx"></script>' + A)
    check(
        "with ENABLED off, JSX still runs, as one tag each",
        tag.count("<script") == 2 and node(tag) == ["<b>jsx</b>"],
        tag,
    )
with override_settings(DJ_CINCH=conf(SRI_HASHES=["sha384"])):
    import base64, hashlib

    tag = render(A)
    data = (OUT / re.search(r'src="/static/([^"]+)', tag)[1]).read_bytes()
    want = "sha384-" + base64.b64encode(hashlib.sha384(data).digest()).decode()
    check("the SRI hash matches the saved file", want in tag)

(ROOT / "templates").mkdir()
(ROOT / "templates/p.html").write_text(
    "{% load compress %}{% compress js %}" + A + B + "{% endcompress %}"
)
with override_settings(DJ_CINCH=conf(OFFLINE=True)):
    shutil.rmtree(OUT)
    call_command("compress", verbosity=0)
    tag = render(A + B)
    check("offline compression works", node(tag)[-1] == "lazy loaded", tag)

inline = render("<script>console.log(1)</script>", args=" inline")
check(
    "inline mode works, without a map",
    "sourceMapping" not in inline and "console.log(1)" in inline,
    inline.strip(),
)
inline = render(A, args=" inline")
print(
    "note  an inline module: " + inline.strip()[:60],
    "-> type is " + ("kept" if "module" in inline.split(">")[0] else "LOST"),
)

for name in ("OldBackend", "DuckBackend"):
    with override_settings(
        DJ_CINCH={"BACKENDS": {"js": {"BACKEND": f"__main__.{name}"}}}
    ):
        try:
            out = render("<script>x</script>", args=" inline").strip()
            check(f"{name} still works", "x" in out, out)
        except Exception as e:
            check(f"{name} still works", False, repr(e))
shutil.rmtree(ROOT)
print(f"\n{len(failed)} failed: {failed}")
