import os
import sys
from unittest.mock import Mock

from dj_cinch.conf import settings
from django.template import Context, Template, TemplateSyntaxError
from django.test import TestCase, override_settings

from dj_cinch.filters import FilterBase
from dj_cinch.signals import post_compress
from tests.test_base import css_tag, test_dir

COFFEESCRIPT_PRECOMPILERS = (
    (
        "text/coffeescript",
        "%s %s" % (sys.executable, os.path.join(test_dir, "precompiler.py")),
    ),
    ("text/less", "%s %s" % (sys.executable, os.path.join(test_dir, "precompiler.py"))),
)


def render(template_string, context_dict=None, context=None):
    """
    A shortcut for testing template output.
    """
    if context_dict is None:
        context_dict = {}
    if context is None:
        context = Context
    c = context(context_dict)
    t = Template(template_string)
    return t.render(c).strip()


@override_settings(DJ_CINCH={"ENABLED": True})
class TemplatetagTestCase(TestCase):
    def setUp(self):
        self.context = {"STATIC_URL": settings.URL}

    def test_empty_tag(self):
        template = """{% load compress %}{% compress js %}{% block js %}
        {% endblock %}{% endcompress %}"""
        self.assertEqual("", render(template, self.context))

    def test_css_tag(self):
        template = """{% load compress %}{% compress css %}
<link rel="stylesheet" href="{{ STATIC_URL }}css/one.css" type="text/css">
<style type="text/css">p { border:5px solid green;}</style>
<link rel="stylesheet" href="{{ STATIC_URL }}css/two.css" type="text/css">
{% endcompress %}"""
        out = css_tag("/static/CACHE/css/output.58a8c0714e59.css")
        self.assertEqual(out, render(template, self.context))

    @override_settings(DJ_CINCH={"SRI_HASHES": ("sha256",)})
    def test_css_tag_with_integrity(self):
        template = """{% load compress %}{% compress css %}
<link rel="stylesheet" href="{{ STATIC_URL }}css/one.css" type="text/css">
<style type="text/css">p { border:5px solid green;}</style>
<link rel="stylesheet" href="{{ STATIC_URL }}css/two.css" type="text/css">
{% endcompress %}"""
        integrity = "sha256-WKjAcU5ZTuUnIO1EG4JiuuNqJYppZp1BlV2fICOt/d0="
        out = css_tag("/static/CACHE/css/output.58a8c0714e59.css", integrity=integrity)
        self.assertEqual(out, render(template, self.context))

    def test_css_tag_with_block(self):
        template = """{% load compress %}{% compress css file block_name %}
<link rel="stylesheet" href="{{ STATIC_URL }}css/one.css" type="text/css">
<style type="text/css">p { border:5px solid blue;}</style>
<link rel="stylesheet" href="{{ STATIC_URL }}css/two.css" type="text/css">
{% endcompress %}"""
        out = css_tag("/static/CACHE/css/block_name.393dbcddb48e.css")
        self.assertEqual(out, render(template, self.context))

    def test_same_content_with_another_block_name(self):
        names = []

        def listener(sender, context, **kwargs):
            names.append(context["compressed"]["name"])

        post_compress.connect(listener)
        self.addCleanup(post_compress.disconnect, listener)
        content = "<script>same_content_with_another_block_name()</script>"
        for tag, filename in (
            ("js file first", "first"),
            ("js file second", "second"),
            ("js", "output"),
        ):
            template = "{% load compress %}{% compress TAG %}CONTENT{% endcompress %}"
            template = template.replace("TAG", tag).replace("CONTENT", content)
            for _ in range(2):
                self.assertIn(f"/js/{filename}.", render(template, self.context))
        # The second render of each one comes from the cache
        self.assertEqual(names, ["first", "second", None])

    def test_missing_rel_leaves_empty_result(self):
        template = """{% load compress %}{% compress css %}
<link href="{{ STATIC_URL }}css/one.css" type="text/css">
{% endcompress %}"""
        out = ""
        self.assertEqual(out, render(template, self.context))

    def test_missing_rel_only_on_one_resource(self):
        template = """{% load compress %}{% compress css %}
<link href="{{ STATIC_URL }}css/wontmatter.css" type="text/css">
<link rel="stylesheet" href="{{ STATIC_URL }}css/one.css" type="text/css">
<style type="text/css">p { border:5px solid green;}</style>
<link rel="stylesheet" href="{{ STATIC_URL }}css/two.css" type="text/css">
{% endcompress %}"""
        out = css_tag("/static/CACHE/css/output.58a8c0714e59.css")
        self.assertEqual(out, render(template, self.context))

    def test_uppercase_rel(self):
        template = """{% load compress %}{% compress css %}
<link rel="StyleSheet" href="{{ STATIC_URL }}css/one.css" type="text/css">
<style type="text/css">p { border:5px solid green;}</style>
<link rel="StyleSheet" href="{{ STATIC_URL }}css/two.css" type="text/css">
{% endcompress %}"""
        out = css_tag("/static/CACHE/css/output.58a8c0714e59.css")
        self.assertEqual(out, render(template, self.context))

    def test_nonascii_css_tag(self):
        template = """{% load compress %}{% compress css %}
        <link rel="stylesheet" href="{{ STATIC_URL }}css/nonasc.css" type="text/css">
        <style type="text/css">p { border:5px solid green;}</style>
        {% endcompress %}
        """
        out = css_tag("/static/CACHE/css/output.4263023f49d6.css")
        self.assertEqual(out, render(template, self.context))

    def test_js_tag(self):
        template = """{% load compress %}{% compress js %}
        <script src="{{ STATIC_URL }}js/one.js" type="text/javascript"></script>
        <script type="text/javascript">obj.value = "value";</script>
        {% endcompress %}
        """
        out = '<script src="/static/CACHE/js/output.a3fe9e69140d.js"></script>'
        self.assertEqual(out, render(template, self.context))

    @override_settings(DJ_CINCH={"SRI_HASHES": ("sha256",)})
    def test_js_tag_with_integrity(self):
        template = """{% load compress %}{% compress js %}
        <script src="{{ STATIC_URL }}js/one.js" type="text/javascript"></script>
        <script type="text/javascript">obj.value = "value";</script>
        {% endcompress %}
        """
        integrity = "sha256-o/6eaRQNxHwtXtmnz1gEljYZwyMukQyZPJWw/3CixXc="
        out = (
            '<script src="/static/CACHE/js/output.a3fe9e69140d.js"'
            ' integrity="%s"></script>' % integrity
        )
        self.assertEqual(out, render(template, self.context))

    def test_nonascii_js_tag(self):
        template = """{% load compress %}{% compress js %}
        <script src="{{ STATIC_URL }}js/nonasc.js" type="text/javascript"></script>
        <script type="text/javascript">var test_value = "\u2014";</script>
        {% endcompress %}
        """
        out = '<script src="/static/CACHE/js/output.eab60a119b5e.js"></script>'
        self.assertEqual(out, render(template, self.context))

    def test_nonascii_latin1_js_tag(self):
        template = """{% load compress %}{% compress js %}
        <script src="{{ STATIC_URL }}js/nonasc-latin1.js" type="text/javascript" charset="latin-1"></script>
        <script type="text/javascript">var test_value = "\u2014";</script>
        {% endcompress %}
        """
        out = '<script src="/static/CACHE/js/output.e3a2f0bf6c54.js"></script>'
        self.assertEqual(out, render(template, self.context))

    def test_compress_tag_with_illegal_arguments(self):
        template = """{% load compress %}{% compress pony %}
        <script type="pony/application">unicorn</script>
        {% endcompress %}"""
        self.assertRaises(TemplateSyntaxError, render, template, {})

    @override_settings(DJ_CINCH={"DEBUG_TOGGLE": "togglecompress"})
    def test_debug_toggle(self):
        template = """{% load compress %}{% compress js %}
        <script src="{{ STATIC_URL }}js/one.js" type="text/javascript"></script>
        <script type="text/javascript">obj.value = "value";</script>
        {% endcompress %}
        """

        class MockDebugRequest:
            GET = {settings.DEBUG_TOGGLE: "true"}

        context = dict(self.context, request=MockDebugRequest())
        out = """<script src="/static/js/one.js" type="text/javascript"></script>
        <script type="text/javascript">obj.value = "value";</script>"""
        self.assertEqual(out, render(template, context))

    def test_inline(self):
        template = """{% load compress %}{% compress js inline %}
        <script src="{{ STATIC_URL }}js/one.js" type="text/javascript"></script>
        <script type="text/javascript">obj.value = "value";</script>
        {% endcompress %}{% compress css inline %}
        <link rel="stylesheet" href="{{ STATIC_URL }}css/one.css" type="text/css">
        <style type="text/css">p { border:5px solid green;}</style>
        <link rel="stylesheet" href="{{ STATIC_URL }}css/two.css" type="text/css">
        {% endcompress %}"""
        out_js = '<script>obj = {};;\nobj.value = "value";;</script>'
        out_css = (
            '<style type="text/css">body { background:#990; }\n'
            "p { border:5px solid green;}\n"
            "body { color:#fff; }</style>"
        )
        self.assertEqual(out_js + out_css, render(template, self.context))

    def test_named_compress_tag(self):
        template = """{% load compress %}{% compress js inline foo %}
        <script type="text/javascript">obj.value = "value";</script>
        {% endcompress %}
        """

        def listener(sender, **kwargs):
            pass

        callback = Mock(wraps=listener)
        post_compress.connect(callback)
        render(template)
        args, kwargs = callback.call_args
        context = kwargs["context"]
        self.assertEqual("foo", context["compressed"]["name"])


class PrecompilerTemplatetagTestCase(TestCase):
    def setUp(self):
        override_settings = {
            "DJ_CINCH": {
                "ENABLED": True,
                "PRECOMPILERS": COFFEESCRIPT_PRECOMPILERS,
            }
        }
        self.override_settings = self.settings(**override_settings)
        self.override_settings.__enter__()

        self.context = {"STATIC_URL": settings.URL}

    def tearDown(self):
        self.override_settings.__exit__(None, None, None)

    def test_compress_coffeescript_tag(self):
        template = """{% load compress %}{% compress js %}
            <script type="text/coffeescript"># this is a comment.</script>
            {% endcompress %}"""
        out = script(src="/static/CACHE/js/output.d2046c4436d6.js")
        self.assertEqual(out, render(template, self.context))

    def test_compress_coffeescript_tag_and_javascript_tag(self):
        template = """{% load compress %}{% compress js %}
            <script type="text/coffeescript"># this is a comment.</script>
            <script type="text/javascript"># this too is a comment.</script>
            {% endcompress %}"""
        out = script(src="/static/CACHE/js/output.33d7674f8119.js")
        self.assertEqual(out, render(template, self.context))

    @override_settings(
        DJ_CINCH={"ENABLED": False, "PRECOMPILERS": COFFEESCRIPT_PRECOMPILERS}
    )
    def test_coffeescript_and_js_tag_with_compress_enabled_equals_false(self):
        template = """{% load compress %}{% compress js %}
            <script type="text/coffeescript"># this is a comment.</script>
            <script type="text/javascript"># this too is a comment.</script>
            {% endcompress %}"""
        out = (
            script("# this is a comment.\n")
            + "\n"
            + script("# this too is a comment.", scripttype="text/javascript")
        )
        self.assertEqual(out, render(template, self.context))

    @override_settings(
        DJ_CINCH={"ENABLED": False, "PRECOMPILERS": COFFEESCRIPT_PRECOMPILERS}
    )
    def test_compress_coffeescript_tag_compress_enabled_is_false(self):
        template = """{% load compress %}{% compress js %}
            <script type="text/coffeescript"># this is a comment.</script>
            {% endcompress %}"""
        out = script("# this is a comment.\n")
        self.assertEqual(out, render(template, self.context))

    @override_settings(
        DJ_CINCH={"ENABLED": False, "PRECOMPILERS": COFFEESCRIPT_PRECOMPILERS}
    )
    def test_compress_coffeescript_file_tag_compress_enabled_is_false(self):
        template = """
        {% load compress %}{% compress js %}
        <script type="text/coffeescript" src="{{ STATIC_URL }}js/one.coffee">
        </script>
        {% endcompress %}"""

        out = script(src="/static/CACHE/js/one.4b3570601b8c.js")
        self.assertEqual(out, render(template, self.context))

    @override_settings(
        DJ_CINCH={"ENABLED": False, "PRECOMPILERS": COFFEESCRIPT_PRECOMPILERS}
    )
    def test_multiple_file_order_conserved(self):
        template = """
        {% load compress %}{% compress js %}
        <script type="text/coffeescript" src="{{ STATIC_URL }}js/one.coffee">
        </script>
        <script src="{{ STATIC_URL }}js/one.js"></script>
        <script type="text/coffeescript" src="{{ STATIC_URL }}js/one.js">
        </script>
        {% endcompress %}"""

        out = "\n".join(
            [
                script(src="/static/CACHE/js/one.4b3570601b8c.js"),
                script(scripttype="", src="/static/js/one.js"),
                script(src="/static/CACHE/js/one.8ab93aace8fa.js"),
            ]
        )

        self.assertEqual(out, render(template, self.context))

    @override_settings(
        DJ_CINCH={"ENABLED": False, "PRECOMPILERS": COFFEESCRIPT_PRECOMPILERS}
    )
    def test_css_multiple_files_disabled_compression(self):
        assert settings.PRECOMPILERS
        template = """
        {% load compress %}{% compress css %}
        <link rel="stylesheet" type="text/css" href="{{ STATIC_URL }}css/one.css"></link>
        <link rel="stylesheet" type="text/css" href="{{ STATIC_URL }}css/two.css"></link>
        {% endcompress %}"""

        out = "".join(
            [
                '<link rel="stylesheet" type="text/css" href="/static/css/one.css">',
                '<link rel="stylesheet" type="text/css" href="/static/css/two.css">',
            ]
        )

        self.assertEqual(out, render(template, self.context))

    @override_settings(
        DJ_CINCH={"ENABLED": False, "PRECOMPILERS": COFFEESCRIPT_PRECOMPILERS}
    )
    def test_css_multiple_files_mixed_precompile_disabled_compression(self):
        assert settings.PRECOMPILERS
        template = """
        {% load compress %}{% compress css %}
        <link rel="stylesheet" type="text/css" href="{{ STATIC_URL }}css/one.css"/>
        <link rel="stylesheet" type="text/css" href="{{ STATIC_URL }}css/two.css"/>
        <link rel="stylesheet" type="text/less" href="{{ STATIC_URL }}css/url/test.css"/>
        {% endcompress %}"""

        out = "".join(
            [
                '<link rel="stylesheet" type="text/css" href="/static/css/one.css">',
                '<link rel="stylesheet" type="text/css" href="/static/css/two.css">',
                '<link rel="stylesheet" href="/static/CACHE/css/test.222f958fb191.css" type="text/css">',
            ]
        )
        self.assertEqual(out, render(template, self.context))


def script(content="", src="", scripttype=""):
    """
    returns a unicode text html script element.

    >>> script('#this is a comment', scripttype="text/applescript")
    '<script type="text/applescript">#this is a comment</script>'
    """
    out_script = "<script "
    if scripttype:
        out_script += 'type="%s" ' % scripttype
    if src:
        out_script += 'src="%s" ' % src
    return out_script[:-1] + ">%s</script>" % content


@override_settings(DJ_CINCH={"ENABLED": True})
class OtherScriptTypesTestCase(TestCase):
    """Scripts that aren't JavaScript, or are modules, can't be combined."""

    module = """<script type="module" async src='/not/found.js' data-a='"b"'></script>"""

    def compress(self, content, mode="inline"):
        return render(
            "{%% load compress %%}{%% compress js %s %%}%s{%% endcompress %%}"
            % (mode, content)
        )

    def test_tag_stays_as_it_is(self):
        for tag in (
            self.module,
            '<script type="module" nonce="n">import "./a.js"; a("</b>")</script>',
            '<script type="importmap">{"imports": {}}</script>',
            '<script type="application/json" id="data">{"a": "&amp;"}</script>',
            '<script type="application/ld+json">{}</script>',
            '<script type="text/template"><p class="a">{}</p></script>',
        ):
            for mode in ("inline", "file"):
                with self.subTest(tag=tag, mode=mode):
                    self.assertEqual(self.compress(tag, mode), tag)

    def test_order_is_kept(self):
        output = self.compress(
            f"<script>a()</script>{self.module}<script>b()</script><script>c()</script>"
        )
        self.assertEqual(
            output,
            f"<script>a();</script>\n{self.module}\n<script>b();\nc();</script>",
        )

    def test_preload_leaves_it_out(self):
        """The same block is there again without preload, so it would run twice."""
        self.assertEqual(self.compress(self.module, "preload"), "")

    def test_javascript_types_are_combined(self):
        output = self.compress(
            "<script>a()</script>"
            '<script type="">b()</script>'
            '<script type="Text/JavaScript">c()</script>'
            '<script type="application/javascript">d()</script>'
        )
        self.assertEqual(output, "<script>a();\nb();\nc();\nd();</script>")

    def test_with_precompilers(self):
        for enabled in (True, False):
            with (
                self.subTest(enabled=enabled),
                override_settings(
                    DJ_CINCH={
                        "ENABLED": enabled,
                        "PRECOMPILERS": COFFEESCRIPT_PRECOMPILERS,
                    }
                ),
            ):
                self.assertEqual(self.compress(self.module), self.module)
                output = self.compress(
                    '<script type="application/javascript">a()</script>'
                )
                self.assertIn("a()", output)

    def test_type_with_a_precompiler_is_compiled(self):
        precompilers = (("module", "tests.test_templatetags.UpperCaseFilter"),)
        with override_settings(
            DJ_CINCH={"ENABLED": True, "PRECOMPILERS": precompilers}
        ):
            output = self.compress('<script type="module">a()</script>')
        self.assertEqual(output, "<script>A();</script>")


class UpperCaseFilter(FilterBase):
    def input(self, **kwargs):
        return self.content.upper()
