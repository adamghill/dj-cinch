import base64
import hashlib
import html.parser
import os
import re
import sys
from pathlib import Path
from shutil import copytree, rmtree
from tempfile import TemporaryDirectory, mkdtemp
from unittest import mock

from django.core.cache.backends import locmem
from django.test import SimpleTestCase
from django.test.utils import override_settings

from dj_cinch import cache as cachemod
from dj_cinch.backends.filters import FiltersBackend
from dj_cinch.base import SOURCE_FILE, SOURCE_HUNK
from dj_cinch.cache import get_cachekey, get_mtimes, get_precompiler_cachekey
from dj_cinch.conf import settings
from dj_cinch.css import CssCompressor
from dj_cinch.exceptions import (
    FilterDoesNotExist,
    FilterError,
    UncompressableFileError,
)
from dj_cinch.filters import FilterBase
from dj_cinch.js import JsCompressor
from dj_cinch.storage import DefaultStorage


class Tag:
    def __init__(self, tag, attrs):
        self.name = tag
        self.attrs = dict(attrs)
        self.text = ""

    def get(self, attr, default=None):
        return self.attrs.get(attr, default)

    def has_attr(self, attr):
        return attr in self.attrs

    @property
    def contents(self):
        return [self.text]


class TestHtmlParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(Tag(tag, attrs))

    def handle_data(self, data):
        if self.tags:
            self.tags[-1].text += data

    def find_all(self, tag_names):
        if isinstance(tag_names, str):
            tag_names = [tag_names]
        return [t for t in self.tags if t.name in tag_names]

    def __getattr__(self, name):
        return next((t for t in self.tags if t.name == name), None)


def parse_html(markup):
    parser = TestHtmlParser()
    parser.feed(markup)
    return parser


def css_tag(href, **kwargs):
    rendered_attrs = "".join([' %s="%s"' % (k, v) for k, v in kwargs.items()])
    template = '<link rel="stylesheet" href="%s" type="text/css"%s>'
    return template % (href, rendered_attrs)


class TestPrecompiler:
    """A filter whose output is always the string 'OUTPUT'"""

    def __init__(self, content, attrs, filter_type=None, filename=None, charset=None):
        pass

    def input(self, **kwargs):
        return "OUTPUT"


class PassthroughPrecompiler:
    """A filter whose outputs the input unmodified"""

    def __init__(self, content, attrs, filter_type=None, filename=None, charset=None):
        self.content = content

    def input(self, **kwargs):
        return self.content


class TypeRecordingFilter(FilterBase):
    """A filter that remembers which type it got in each stage"""

    run_with_compression_disabled = True
    types = []

    def input(self, **kwargs):
        self.types.append(("input", self.type))
        return self.content

    def output(self, **kwargs):
        self.types.append(("output", self.type))
        return self.content


test_dir = os.path.abspath(os.path.join(os.path.dirname(__file__)))


class PrecompilerAndAbsoluteFilterTestCase(SimpleTestCase):
    def setUp(self):
        self.html_orig = '<link rel="stylesheet" href="/static/css/relative_url.css" type="text/css" />'
        self.html_auto_close_removed = '<link rel="stylesheet" href="/static/css/relative_url.css" type="text/css">'
        self.html_link_to_precompiled_css = '<link rel="stylesheet" href="/static/CACHE/css/relative_url.e8602322bfa6.css" type="text/css">'
        self.html_link_to_absolutized_css = '<link rel="stylesheet" href="/static/CACHE/css/relative_url.376db5682982.css" type="text/css">'
        self.css_orig = (
            "p { background: url('../img/python.png'); }"  # content of relative_url.css
        )
        self.css_absolutized = (
            "p { background: url('/static/img/python.png?ccb38978f900'); }"
        )

    def helper(self, enabled, use_precompiler, use_absolute_filter, expected_output):
        precompiler = (
            (("text/css", "tests.test_base.PassthroughPrecompiler"),)
            if use_precompiler
            else ()
        )
        filters = (
            ["dj_cinch.filters.css_default.CssAbsoluteFilter"]
            if use_absolute_filter
            else []
        )
        backends = {
            "css": {
                "BACKEND": "dj_cinch.backends.filters.FiltersBackend",
                "FILTERS": filters,
            },
            "js": {
                "BACKEND": "dj_cinch.backends.filters.FiltersBackend",
                "FILTERS": [],
            },
        }

        with self.settings(
            DJ_CINCH={
                "ENABLED": enabled,
                "PRECOMPILERS": precompiler,
                "BACKENDS": backends,
                "CSS_HASHING_METHOD": settings.CSS_HASHING_METHOD,
            }
        ):
            css_node = CssCompressor("css", self.html_orig)
            output = list(css_node.hunks())[0]
            self.assertEqual(output, expected_output)

    @override_settings(DJ_CINCH={"CSS_HASHING_METHOD": "content"})
    def test_precompiler_enables_absolute(self):
        """
        Tests whether specifying a precompiler also runs the CssAbsoluteFilter even if
        compression is disabled, but only if the CssAbsoluteFilter is actually contained
        in the filters setting.
        While at it, ensure that everything runs as expected when compression is enabled.
        """
        self.helper(
            enabled=False,
            use_precompiler=False,
            use_absolute_filter=False,
            expected_output=self.html_auto_close_removed,
        )
        self.helper(
            enabled=False,
            use_precompiler=False,
            use_absolute_filter=True,
            expected_output=self.html_auto_close_removed,
        )
        self.helper(
            enabled=False,
            use_precompiler=True,
            use_absolute_filter=False,
            expected_output=self.html_link_to_precompiled_css,
        )
        self.helper(
            enabled=False,
            use_precompiler=True,
            use_absolute_filter=True,
            expected_output=self.html_link_to_absolutized_css,
        )
        self.helper(
            enabled=True,
            use_precompiler=False,
            use_absolute_filter=False,
            expected_output=self.css_orig,
        )
        self.helper(
            enabled=True,
            use_precompiler=False,
            use_absolute_filter=True,
            expected_output=self.css_absolutized,
        )
        self.helper(
            enabled=True,
            use_precompiler=True,
            use_absolute_filter=False,
            expected_output=self.css_orig,
        )
        self.helper(
            enabled=True,
            use_precompiler=True,
            use_absolute_filter=True,
            expected_output=self.css_absolutized,
        )


@override_settings(
    DJ_CINCH={"ENABLED": True, "PRECOMPILERS": (), "DEBUG_TOGGLE": "nocompress"}
)
class CompressorTestCase(SimpleTestCase):
    def setUp(self):
        self.css = """\
<link rel="stylesheet" href="/static/css/one.css" type="text/css">
<style type="text/css">p { border:5px solid green;}</style>
<link rel="stylesheet" href="/static/css/two.css" type="text/css">"""
        self.css_node = CssCompressor("css", self.css)

        self.js = """\
<script src="/static/js/one.js" type="text/javascript"></script>
<script type="text/javascript">obj.value = "value";</script>"""
        self.js_node = JsCompressor("js", self.js)

    def assertEqualCollapsed(self, a, b):
        """
        assertEqual with internal newlines collapsed to single, and
        trailing whitespace removed.
        """

        def collapse(s):
            return re.sub(r"\n+", "\n", s).rstrip()

        self.assertEqual(collapse(a), collapse(b))

    def assertEqualSplits(self, a, b):
        """
        assertEqual for splits, particularly ignoring the presence of
        a trailing newline on the content.
        """

        def mangle(split):
            return [(x[0], x[1], x[2], x[3].rstrip()) for x in split]

        self.assertEqual(mangle(a), mangle(b))

    def test_css_split(self):
        out = [
            (
                SOURCE_FILE,
                os.path.join(settings.ROOT, "css", "one.css"),
                "css/one.css",
                '<link rel="stylesheet" href="/static/css/one.css" type="text/css">',
            ),
            (
                SOURCE_HUNK,
                "p { border:5px solid green;}",
                None,
                '<style type="text/css">p { border:5px solid green;}</style>',
            ),
            (
                SOURCE_FILE,
                os.path.join(settings.ROOT, "css", "two.css"),
                "css/two.css",
                '<link rel="stylesheet" href="/static/css/two.css" type="text/css">',
            ),
        ]
        split = self.css_node.split_contents()
        split = [(x[0], x[1], x[2], self.css_node.parser.elem_str(x[3])) for x in split]
        self.assertEqualSplits(split, out)

    def test_css_hunks(self):
        out = [
            "body { background:#990; }",
            "p { border:5px solid green;}",
            "body { color:#fff; }",
        ]
        self.assertEqual(out, list(self.css_node.hunks()))

    def test_css_output(self):
        out = "body { background:#990; }\np { border:5px solid green;}\nbody { color:#fff; }"
        hunks = "\n".join([h for h in self.css_node.hunks()])
        self.assertEqual(out, hunks)

    @override_settings(DJ_CINCH={"SRI_HASHES": ("sha256", "sha384")})
    def test_integrity_hashes(self):
        content = "body { background:#990; }\np { border:5px solid green;}\nbody { color:#fff; }"
        expected_sha256 = base64.b64encode(
            hashlib.sha256(content.encode("utf-8")).digest()
        ).decode("ascii")
        expected_sha384 = base64.b64encode(
            hashlib.sha384(content.encode("utf-8")).digest()
        ).decode("ascii")
        expected = "sha256-%s sha384-%s" % (expected_sha256, expected_sha384)
        self.assertEqual(expected, self.css_node.get_integrity(content))

    def test_css_output_with_bom_input(self):
        out = "body { background:#990; }\n.compress-test {color: red;}"
        css = """<link rel="stylesheet" href="/static/css/one.css" type="text/css" />
        <link rel="stylesheet" href="/static/css/utf-8_with-BOM.css" type="text/css" />"""
        css_node_with_bom = CssCompressor("css", css)
        hunks = "\n".join([h for h in css_node_with_bom.hunks()])
        self.assertEqual(out, hunks)

    def test_css_mtimes(self):
        is_date = re.compile(r"^\d{10}[\.\d]+$")
        for date in self.css_node.mtimes:
            self.assertTrue(
                is_date.match(str(float(date))),
                "mtimes is returning something that doesn't look like a date: %s"
                % date,
            )

    @override_settings(DJ_CINCH={"ENABLED": False})
    def test_css_return_if_off(self):
        self.assertEqualCollapsed(self.css, self.css_node.output())

    def test_cachekey_changes_with_the_configuration(self):
        def cachekey(**options):
            with override_settings(DJ_CINCH={"ENABLED": True, **options}):
                return CssCompressor("css", self.css).cachekey

        minify = {"css": {"FILTERS": ["dj_cinch.filters.minify.CssFilter"]}}
        configurations = [
            {},
            {"BACKENDS": minify},
            {"PRECOMPILERS": (("text/foobar", "foobar"),)},
            {"CSS_HASHING_METHOD": "content"},
            {"OUTPUT_DIR": "other"},
            {"STORAGE": "dj_cinch.storage.GzipCompressorFileStorage"},
            {"SRI_HASHES": ("sha256",)},
            {"BACKENDS": {"css": {"OPTIONS": {"config": Path("a.json")}}}},
            {"BACKENDS": {"css": {"OPTIONS": {"config": Path("b.json")}}}},
            {"BACKENDS": {"css": {"OPTIONS": {"targets": {"es6", "es5"}}}}},
            {"BACKENDS": {"css": {"OPTIONS": {"targets": {"es6"}}}}},
        ]
        keys = [cachekey(**options) for options in configurations]
        self.assertEqual(len(set(keys)), len(configurations))
        self.assertEqual(keys, [cachekey(**options) for options in configurations])
        # The other kind's backend doesn't matter
        self.assertEqual(keys[0], cachekey(BACKENDS={"js": minify["css"]}))
        with mock.patch("dj_cinch.base.__version__", "0", create=True):
            self.assertNotEqual(keys[0], cachekey())

    def test_cachekey_is_the_same_in_every_process(self):
        """An option's repr can contain its memory address, so it isn't used."""

        def cachekey():
            backend = {"OPTIONS": {"callback": lambda: None, "option": object()}}
            with override_settings(DJ_CINCH={"BACKENDS": {"css": backend}}):
                return CssCompressor("css", self.css).cachekey

        self.assertEqual(cachekey(), cachekey())

    def test_cachekey(self):
        is_cachekey = re.compile(r"\w{12}")
        self.assertTrue(
            is_cachekey.match(self.css_node.cachekey),
            r"cachekey is returning something that doesn't look like r'\w{12}'",
        )

    def test_css_return_if_on(self):
        output = css_tag("/static/CACHE/css/58a8c0714e59.css")
        self.assertEqual(output, self.css_node.output().strip())

    def test_css_preload_output(self):
        # this needs to have the same hash as in the test above
        out = '<link rel="preload" href="/static/CACHE/css/58a8c0714e59.css" as="style" />'
        self.assertEqual(out, self.css_node.output(mode="preload"))

    def test_js_split(self):
        out = [
            (
                SOURCE_FILE,
                os.path.join(settings.ROOT, "js", "one.js"),
                "js/one.js",
                '<script src="/static/js/one.js" type="text/javascript"></script>',
            ),
            (
                SOURCE_HUNK,
                'obj.value = "value";',
                None,
                '<script type="text/javascript">obj.value = "value";</script>',
            ),
        ]
        split = self.js_node.split_contents()
        split = [(x[0], x[1], x[2], self.js_node.parser.elem_str(x[3])) for x in split]
        self.assertEqualSplits(split, out)

    def test_js_hunks(self):
        out = ["obj = {};", 'obj.value = "value";']
        self.assertEqual(out, list(self.js_node.hunks()))

    def test_js_output(self):
        out = '<script src="/static/CACHE/js/a3fe9e69140d.js"></script>'
        self.assertEqual(out, self.js_node.output())

    def test_js_preload_output(self):
        # this needs to have the same hash as in the test above
        out = (
            '<link rel="preload" href="/static/CACHE/js/a3fe9e69140d.js" as="script" />'
        )
        self.assertEqual(out, self.js_node.output(mode="preload"))

    def test_js_override_url(self):
        self.js_node.context.update({"url": "This is not a url, just a text"})
        out = '<script src="/static/CACHE/js/a3fe9e69140d.js"></script>'
        self.assertEqual(out, self.js_node.output())

    def test_css_override_url(self):
        self.css_node.context.update({"url": "This is not a url, just a text"})
        output = css_tag("/static/CACHE/css/58a8c0714e59.css")
        self.assertEqual(output, self.css_node.output().strip())

    @override_settings(DJ_CINCH={"PRECOMPILERS": (), "ENABLED": False})
    def test_js_return_if_off(self):
        self.assertEqualCollapsed(self.js, self.js_node.output())

    def test_js_return_if_on(self):
        output = '<script src="/static/CACHE/js/a3fe9e69140d.js"></script>'
        self.assertEqual(output, self.js_node.output())

    @override_settings(DJ_CINCH={"OUTPUT_DIR": "custom"})
    def test_custom_output_dir1(self):
        output = '<script src="/static/custom/js/a3fe9e69140d.js"></script>'
        self.assertEqual(output, JsCompressor("js", self.js).output())

    @override_settings(DJ_CINCH={"OUTPUT_DIR": ""})
    def test_custom_output_dir2(self):
        output = '<script src="/static/js/a3fe9e69140d.js"></script>'
        self.assertEqual(output, JsCompressor("js", self.js).output())

    @override_settings(DJ_CINCH={"OUTPUT_DIR": "/custom/nested/"})
    def test_custom_output_dir3(self):
        output = '<script src="/static/custom/nested/js/a3fe9e69140d.js"></script>'
        self.assertEqual(output, JsCompressor("js", self.js).output())

    @override_settings(
        DJ_CINCH={
            "PRECOMPILERS": (("text/foobar", "tests.test_base.TestPrecompiler"),),
            "ENABLED": True,
        }
    )
    def test_precompiler_class_used(self):
        css = '<style type="text/foobar">p { border:10px solid red;}</style>'
        css_node = CssCompressor("css", css)
        output = parse_html(css_node.output("inline"))
        self.assertEqual(output.style.contents[0], "OUTPUT")

    @override_settings(
        DJ_CINCH={
            "PRECOMPILERS": (("text/foobar", "tests.test_base.NonexistentFilter"),),
            "ENABLED": True,
        }
    )
    def test_nonexistent_precompiler_class_error(self):
        css = '<style type="text/foobar">p { border:10px solid red;}</style>'
        css_node = CssCompressor("css", css)
        self.assertRaises(FilterDoesNotExist, css_node.output, "inline")

    @override_settings(
        DJ_CINCH={
            "PRECOMPILERS": (("text/foobar", "./foo -I ./bar/baz"),),
            "ENABLED": True,
        }
    )
    def test_command_with_dot_precompiler(self):
        css = '<style type="text/foobar">p { border:10px solid red;}</style>'
        css_node = CssCompressor("css", css)
        self.assertRaises(FilterError, css_node.output, "inline")


class FilterTypeTestCase(SimpleTestCase):
    blocks = {
        "css": (
            CssCompressor,
            '<link rel="stylesheet" href="/static/css/one.css">'
            '<style type="text/foobar">p { color: red; }</style>',
        ),
        "js": (
            JsCompressor,
            '<script src="/static/js/one.js"></script>'
            '<script type="text/foobar">obj.value = "value";</script>',
        ),
    }

    def get_types(self, kind, **dj_cinch):
        backend = {
            "BACKEND": "dj_cinch.backends.filters.FiltersBackend",
            "FILTERS": ["tests.test_base.TypeRecordingFilter"],
        }
        precompiler = ("text/foobar", "tests.test_base.PassthroughPrecompiler")
        compressor, html = self.blocks[kind]
        with (
            self.settings(
                DJ_CINCH={
                    "BACKENDS": {kind: backend},
                    "PRECOMPILERS": (precompiler,),
                    **dj_cinch,
                }
            ),
            mock.patch.object(TypeRecordingFilter, "types", []) as types,
        ):
            compressor(kind, html).output("inline")
        return types

    def test_type_is_the_resource_kind(self):
        for kind in self.blocks:
            with self.subTest(kind=kind):
                self.assertEqual(
                    [("input", kind), ("input", kind), ("output", kind)],
                    self.get_types(kind, ENABLED=True),
                )

    def test_type_is_the_resource_kind_when_compress_disabled(self):
        for kind in self.blocks:
            with self.subTest(kind=kind):
                self.assertEqual([("input", kind)], self.get_types(kind, ENABLED=False))


class BackendArgumentsTestCase(SimpleTestCase):
    def test_source_kind_and_resource_kind(self):
        html = '<script src="/static/js/one.js"></script><script>two();</script>'
        with mock.patch.object(
            FiltersBackend, "compress", autospec=True, return_value="OUTPUT"
        ) as compress:
            JsCompressor("js", html).output("inline")
        calls = [call.kwargs for call in compress.call_args_list]
        self.assertEqual(
            [("input", "file"), ("input", "inline"), ("output", None)],
            [(kwargs["method"], kwargs.get("source_kind")) for kwargs in calls],
        )
        for kwargs in calls:
            self.assertEqual("js", kwargs["resource_kind"])
            self.assertNotIn("kind", kwargs)


@override_settings(
    DJ_CINCH={
        "PRECOMPILERS": (("text/foobar", "tests.test_base.PassthroughPrecompiler"),),
        "ENABLED": False,
    }
)
class AttributesWhenCompressDisabledTestCase(SimpleTestCase):
    def assertUnchanged(self, compressor, kind, html):
        self.assertEqual(html, compressor(kind, html).output())

    def test_attribute_without_value(self):
        self.assertUnchanged(
            JsCompressor, "js", '<script src="/static/js/one.js" async></script>'
        )
        self.assertUnchanged(
            CssCompressor,
            "css",
            '<link rel="stylesheet" href="/static/css/one.css" disabled>',
        )

    def test_empty_attribute(self):
        self.assertUnchanged(
            JsCompressor, "js", '<script src="/static/js/one.js" data-a=""></script>'
        )

    def test_quotes_and_ampersands_are_escaped(self):
        self.assertUnchanged(
            JsCompressor,
            "js",
            '<script src="/static/js/one.js?a=1&amp;b=2" '
            'data-a="{&quot;b&quot;: &quot;&amp;quot;&quot;}"></script>',
        )
        self.assertUnchanged(
            CssCompressor,
            "css",
            '<link rel="stylesheet" href="/static/css/one.css" title="a &quot;b&quot;">',
        )

    def test_quotes_in_single_quoted_attribute(self):
        html = """<script src="/static/js/one.js" data-a='{"b": 1}'></script>"""
        self.assertEqual(
            '<script src="/static/js/one.js" data-a="{&quot;b&quot;: 1}"></script>',
            JsCompressor("js", html).output(),
        )


class CssMediaTestCase(SimpleTestCase):
    def setUp(self):
        self.css = """\
<link rel="stylesheet" href="/static/css/one.css" type="text/css" media="screen">
<style type="text/css" media="print">p { border:5px solid green;}</style>
<link rel="stylesheet" href="/static/css/two.css" type="text/css" media="all">
<style type="text/css">h1 { border:5px solid green;}</style>"""

    def test_css_output(self):
        css_node = CssCompressor("css", self.css)
        links = parse_html(css_node.output()).find_all("link")
        media = ["screen", "print", "all", None]
        self.assertEqual(len(links), 4)
        self.assertEqual(media, [link.get("media", None) for link in links])

    def test_avoid_reordering_css(self):
        css = (
            self.css
            + '<style type="text/css" media="print">p { border:10px solid red;}</style>'
        )
        css_node = CssCompressor("css", css)
        media = ["screen", "print", "all", None, "print"]
        links = parse_html(css_node.output()).find_all("link")
        self.assertEqual(media, [link.get("media", None) for link in links])

    @override_settings(
        DJ_CINCH={
            "PRECOMPILERS": (
                (
                    "text/foobar",
                    "%s %s {infile} {outfile}"
                    % (sys.executable, os.path.join(test_dir, "precompiler.py")),
                ),
            ),
            "ENABLED": False,
        }
    )
    def test_passthough_when_compress_disabled(self):
        css = """\
<link rel="stylesheet" href="/static/css/one.css" type="text/css" media="screen">
<link rel="stylesheet" href="/static/css/two.css" type="text/css" media="screen">
<style type="text/foobar" media="screen">h1 { border:5px solid green;}</style>"""
        css_node = CssCompressor("css", css)
        output = parse_html(css_node.output()).find_all(["link", "style"])
        self.assertEqual(
            ["/static/css/one.css", "/static/css/two.css", None],
            [link.get("href", None) for link in output],
        )
        self.assertEqual(
            ["screen", "screen", "screen"], [link.get("media", None) for link in output]
        )


class CssImportTestCase(SimpleTestCase):
    def output(self, *styles, **kwargs):
        html = "".join(f"<style>{style}</style>" for style in styles)
        return CssCompressor("css", html).output("inline", **kwargs)

    def assertImportError(self, *styles):
        with self.assertRaisesMessage(UncompressableFileError, "has an @import"):
            self.output(*styles)

    def test_import_below_the_rules_of_another_stylesheet(self):
        for first in (
            "p { color: red }",
            "p {}",
            "@media print {}",
            "@layer a { p { color: red } }",
            '@namespace "a";',
            '@import "a.css"; p { color: red }',
            # Browsers don't allow an @layer between imports
            '@import "a.css"; @layer a;',
        ):
            with self.subTest(first):
                self.assertImportError(first, '@import "b.css";')

    def test_import_is_found(self):
        for second in (
            '@IMPORT"b.css"',
            "@import url(b.css) screen;",
            "@import url(https://example.com/css2?family=A:wght@400;700);",
            '/* ; p {} */ @charset "utf-8"; @layer a, b; @import "b.css";',
            "<!-- @import 'b.css'; -->",
        ):
            with self.subTest(second):
                self.assertImportError("p { color: red }", second)

    def test_error_names_the_file_and_the_import(self):
        with TemporaryDirectory(dir=settings.ROOT) as folder:
            Path(folder, "b.css").write_text('@import "c.css";')
            name = f"{os.path.basename(folder)}/b.css"
            html = f"""<link rel="stylesheet" href="/static/css/one.css">
                <link rel="stylesheet" href="/static/{name}">"""
            with self.assertRaises(UncompressableFileError) as raised:
                CssCompressor("css", html).output()
        self.assertIn(f"'{name}' has an @import", str(raised.exception))
        self.assertIn('@import "c.css";', str(raised.exception))

    def test_import_that_still_works(self):
        for styles in (
            ['@import "a.css"; p { color: red }', "h1 { color: red }"],
            ['@import "a.css";', '@import "b.css"; p { color: red }'],
            ["/* a comment */", '@import "b.css";'],
            ["@layer a, b;", '@import "b.css";'],
            ['@charset "utf-8";', '@import "b.css";'],
        ):
            with self.subTest(styles):
                self.assertIn("@import", self.output(*styles))

    def test_import_that_never_worked(self):
        # These are ignored without dj-cinch too, or aren't an @import
        for second in (
            'p { color: red } @import "b.css";',
            '/* @import "b.css"; */ p { color: red }',
            'p::before { content: "@import" }',
            "@important;",
        ):
            with self.subTest(second):
                self.output("p { color: red }", second)

    def test_stylesheets_that_are_not_combined(self):
        first, second = "<style>p { color: red }</style>", '@import "b.css";'
        html = f'{first}<style media="print">{second}</style>'
        self.assertIn(second, CssCompressor("css", html).output("inline"))
        with override_settings(DJ_CINCH={"ENABLED": False}):
            html = f"{first}<style>{second}</style>"
            self.assertIn(second, CssCompressor("css", html).output("inline"))


class CacheBackendTestCase(CompressorTestCase):
    def test_correct_backend(self):
        from dj_cinch.cache import cache

        self.assertEqual(cache.__class__, locmem.LocMemCache)


class JsAsyncDeferTestCase(SimpleTestCase):
    def setUp(self):
        self.js = """\
            <script src="/static/js/one.js" type="text/javascript"></script>
            <script src="/static/js/two.js" type="text/javascript" async></script>
            <script src="/static/js/three.js" type="text/javascript" defer></script>
            <script type="text/javascript">obj.value = "value";</script>
            <script src="/static/js/one.js" type="text/javascript" async></script>
            <script src="/static/js/two.js" type="text/javascript" async></script>
            <script src="/static/js/three.js" type="text/javascript"></script>"""

    def test_js_output(self):
        def extract_attr(tag):
            if tag.has_attr("async"):
                return "async"
            if tag.has_attr("defer"):
                return "defer"

        js_node = JsCompressor("js", self.js)
        output = [None, "async", "defer", None, "async", None]
        scripts = parse_html(js_node.output()).find_all("script")
        attrs = [extract_attr(s) for s in scripts]
        self.assertEqual(output, attrs)


class JsNoModuleTestCase(SimpleTestCase):
    js = """\
<script src="/static/js/one.js"></script>
<script src="/static/js/two.js" nomodule></script>
<script nomodule>obj.value = "old";</script>
<script src="/static/js/three.js" nomodule defer></script>
<script src="/static/js/three.js" defer></script>"""

    def scripts(self, js, mode="file"):
        output = JsCompressor("js", js).output(mode)
        return [
            {k for k in script.attrs if k != "src"}
            for script in parse_html(output).find_all("script")
        ]

    def test_attribute_is_kept_and_not_merged(self):
        self.assertEqual(
            self.scripts(self.js),
            [set(), {"nomodule"}, {"nomodule", "defer"}, {"defer"}],
        )

    def test_inline(self):
        self.assertEqual(
            self.scripts(self.js, "inline"),
            [set(), {"nomodule"}, {"nomodule"}, set()],
        )

    def test_content(self):
        output = JsCompressor("js", self.js).output("inline")
        first, second = output.split("</script>")[:2]
        self.assertIn("obj = {}", first)
        self.assertNotIn("old", first)
        self.assertIn("old", second)

    def test_preload_leaves_them_out(self):
        js = '<script src="/static/js/two.js" nomodule></script>'
        self.assertEqual(JsCompressor("js", js).output("preload"), "")
        output = JsCompressor("js", self.js).output("preload")
        self.assertEqual(len(parse_html(output).find_all("link")), 2)

    @override_settings(
        DJ_CINCH={
            "ENABLED": False,
            "PRECOMPILERS": (("text/foobar", "tests.test_base.TestPrecompiler"),),
        }
    )
    def test_precompiled_without_compression(self):
        js = '<script type="text/foobar" nomodule>a</script>'
        self.assertEqual(self.scripts(js), [{"nomodule"}])


class JSWithParensTestCase(SimpleTestCase):
    def setUp(self):
        self.js = """
        <script src="/static/js/one.js"></script>
        <script src="/static/js/two.js"></script>
        """

    def test_js_content(self):
        js_node = JsCompressor("js", self.js)

        content = js_node.filter_input()
        self.assertEqual(content[0], "obj = {};;")
        self.assertEqual(content[1], "pollos = {};")


class SourceFilesCacheTestCase(SimpleTestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name, "a.js")
        self.file.write_text("a()")
        self.assets = {"ENABLED": True, "ROOT": folder.name, "MTIME_DELAY": 5}
        cachemod.cache.clear()
        self.addCleanup(cachemod.cache.clear)

    def compressor(self, content='<script src="/static/a.js"></script>'):
        return JsCompressor("js", content)

    def lookups(self, times=3, **options):
        with (
            override_settings(DJ_CINCH=self.assets, **options),
            mock.patch.object(
                JsCompressor, "get_filename", return_value=str(self.file)
            ) as get_filename,
        ):
            for _ in range(times):
                self.compressor().cachekey
        return get_filename.call_count

    def test_files_are_looked_up_once(self):
        self.assertEqual(self.lookups(), 1)

    def test_files_are_looked_up_again_later(self):
        with mock.patch("dj_cinch.cache.time.monotonic", side_effect=[0, 4.9, 5]):
            self.assertEqual(self.lookups(), 2)

    def test_a_long_mtime_delay_is_capped(self):
        self.assets["MTIME_DELAY"] = 3600
        with mock.patch("dj_cinch.cache.time.monotonic", side_effect=[0, 9.9, 10]):
            self.assertEqual(self.lookups(), 2)

    def test_not_in_debug_or_without_mtime_delay(self):
        self.assertEqual(self.lookups(DEBUG=True), 3)
        self.assets["MTIME_DELAY"] = 0
        self.assertEqual(self.lookups(), 3)

    def test_number_of_entries_is_limited(self):
        with (
            override_settings(DJ_CINCH=self.assets),
            mock.patch.object(cachemod.source_files_cache, "max_entries", 3),
        ):
            for i in range(10):
                self.compressor(f"<script>a({i})</script>").cachekey
                self.assertLessEqual(len(cachemod.source_files_cache._entries), 3)

    def test_changed_file_changes_the_key(self):
        with override_settings(DJ_CINCH=self.assets):
            key = self.compressor().cachekey
            os.utime(self.file, (1, 1))
            cachemod.cache.clear()
            self.assertNotEqual(self.compressor().cachekey, key)

    def test_deleted_file_is_looked_up_again(self):
        with override_settings(DJ_CINCH=self.assets):
            self.compressor().cachekey
            self.file.unlink()
            cachemod.cache.clear()
            with self.assertRaises(UncompressableFileError):
                self.compressor().cachekey

    def test_css_and_js_are_kept_apart(self):
        content = '<style>a{}</style><script src="/static/a.js"></script>'
        with override_settings(DJ_CINCH=self.assets):
            self.assertEqual(CssCompressor("css", content).mtimes, [])
            self.assertEqual(len(self.compressor(content).mtimes), 1)


class CacheTestCase(SimpleTestCase):
    def setUp(self):
        cachemod._cachekey_func = None

    def test_get_cachekey_basic(self):
        self.assertEqual(get_cachekey("foo"), "dj_cinch.foo")

    @override_settings(DJ_CINCH={"CACHE_KEY_FUNCTION": ".leading.dot"})
    def test_get_cachekey_leading_dot(self):
        self.assertRaises(ImportError, lambda: get_cachekey("foo"))

    @override_settings(DJ_CINCH={"CACHE_KEY_FUNCTION": "invalid.module"})
    def test_get_cachekey_invalid_mod(self):
        self.assertRaises(ImportError, lambda: get_cachekey("foo"))

    def test_get_mtimes_makes_one_call_to_the_cache(self):
        class CountingCache(locmem.LocMemCache):
            calls = []

            def get(self, *args, **kwargs):
                self.calls.append("get")
                return super().get(*args, **kwargs)

            def get_many(self, keys, version=None):
                self.calls.append("get_many")
                values = {key: locmem.LocMemCache.get(self, key) for key in keys}
                return {k: v for k, v in values.items() if v is not None}

        cache = CountingCache("get_mtimes", {})
        self.addCleanup(cache.clear)
        with TemporaryDirectory() as folder, mock.patch.object(cachemod, "cache", cache):
            filenames = [os.path.join(folder, name) for name in "abc"]
            for i, filename in enumerate(filenames):
                Path(filename).touch()
                os.utime(filename, (i, i))
            filenames.append(filenames[0])
            for _ in range(2):
                cache.calls.clear()
                self.assertEqual(get_mtimes(filenames), [0, 1, 2, 0])
                self.assertEqual(cache.calls, ["get_many"])

            # Only the file that isn't cached is looked up again
            os.utime(filenames[0], (9, 9))
            os.utime(filenames[1], (9, 9))
            cache.delete(cachemod.get_mtime_cachekey(filenames[1]))
            self.assertEqual(get_mtimes(filenames), [0, 9, 2, 0])

            with override_settings(DJ_CINCH={"MTIME_DELAY": 0}):
                self.assertEqual(get_mtimes(filenames), [9, 9, 2, 9])

    def test_get_precompiler_cachekey(self):
        try:
            get_precompiler_cachekey("asdf", "asdf")
        except TypeError:
            self.fail("get_precompiler_cachekey raised TypeError unexpectedly")


class CompressorInDebugModeTestCase(SimpleTestCase):
    def setUp(self):
        self.css = (
            '<link rel="stylesheet" href="/static/css/one.css" type="text/css" />'
        )
        self.expected_css_hash = "64f74be417da"
        self.tmpdir = mkdtemp()
        new_static_root = os.path.join(self.tmpdir, "static")
        copytree(settings.STATIC_ROOT, new_static_root)

        self.override_settings = self.settings(
            DEBUG=True,
            STATIC_ROOT=new_static_root,
            STATICFILES_DIRS=[settings.ROOT],
            DJ_CINCH={
                "ENABLED": True,
                "PRECOMPILERS": (),
                "DEBUG_TOGGLE": "nocompress",
                "ROOT": new_static_root,
            },
        )
        self.override_settings.__enter__()

    def tearDown(self):
        rmtree(self.tmpdir)
        self.override_settings.__exit__(None, None, None)

    def test_filename_in_debug_mode(self):
        # In debug mode, compressor should look for files using staticfiles
        # finders only, and not look into the global static directory, where
        # files can be outdated. So compressor's output shouldn't change from
        # the one pre-generated if we modify the file in STATIC_ROOT.
        def compare():
            expected = (
                '<link rel="stylesheet" href="/static/CACHE/css/%s.css" type="text/css">'
                % self.expected_css_hash
            )
            compressor = CssCompressor("css", self.css)
            compressor.storage = DefaultStorage()
            output = compressor.output()
            self.assertEqual(expected, output)

        compare()

        filename = os.path.join(settings.ROOT, "css", "one.css")
        test_css_content = "p { font-family: 'test' }"
        with open(filename, "a") as css:
            css.write("\n")
            css.write(test_css_content)
        compare()

        result_filename = os.path.join(
            settings.ROOT, "CACHE", "css", "%s.css" % self.expected_css_hash
        )
        with open(result_filename, "r") as f:
            result = f.read()
        self.assertTrue(test_css_content not in result)


class GetFileContentTestCase(SimpleTestCase):
    def read(self, content, charset):
        with TemporaryDirectory() as directory:
            path = os.path.join(directory, "a.js")
            with open(path, "wb") as file:
                file.write(content)
            return JsCompressor("js").get_filecontent(path, charset)

    def test_line_endings_are_kept(self):
        self.assertEqual(self.read(b"a\r\nb\n", "utf-8"), "a\r\nb\n")

    def test_byte_order_mark_is_removed(self):
        self.assertEqual(self.read(b"\xef\xbb\xbfa", "utf-8"), "a")

    def test_charset_is_used(self):
        self.assertEqual(self.read(b"\xe9", "latin-1"), "\xe9")
