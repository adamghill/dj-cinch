from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings

from dj_assets.cache import _get_offline_hexdigest, get_offline_hexdigest
from dj_assets.templatetags.compress import CompressorNode
from dj_assets.utils.nonce import NONCE_PLACEHOLDER, hide_nonce, show_nonce
from tests.test_templatetags import COFFEESCRIPT_PRECOMPILERS, render


class HideNonceTestCase(SimpleTestCase):
    def test_round_trip(self):
        content = (
            '<link href="a.css" nonce="Ab+/_-9=="><style nonce="Ab+/_-9==">a{}</style>'
        )
        hidden, nonce = hide_nonce(content)
        self.assertEqual(nonce, "Ab+/_-9==")
        self.assertEqual(hidden.count(NONCE_PLACEHOLDER), 2)
        self.assertNotIn(nonce, hidden)
        self.assertEqual(show_nonce(hidden, nonce), content)

    def test_content_is_left_alone(self):
        for content in (
            "<script>var nonce = 1;</script>",
            """<script>write('<link nonce="a">')</script>""",
            '<!-- <script nonce="a"></script> -->',
            '<script data-nonce="a"></script>',
            # Two nonces: only one of them can be right
            '<script nonce="a"></script><script nonce="b"></script>',
            """<script nonce='a" onload="x'></script>""",
        ):
            with self.subTest(content):
                self.assertEqual(hide_nonce(content), (content, None))


@override_settings(DJ_ASSETS={"ENABLED": True})
class NonceTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def compress(self, content, kind="js", mode="inline", nonce="first"):
        template = "{%% load compress %%}{%% compress %s %s %%}%s{%% endcompress %%}"
        return render(template % (kind, mode, content), {"csp_nonce": nonce})

    def test_output_has_the_nonce(self):
        script = '<script nonce="{{ csp_nonce }}">a()</script>'
        style = '<style nonce="{{ csp_nonce }}">a{}</style>'
        self.assertEqual(self.compress(script), '<script nonce="first">a();</script>')
        self.assertEqual(
            self.compress(style, "css"),
            '<style type="text/css" nonce="first">a{}</style>',
        )
        for mode in ("file", "preload"):
            for kind, content in (("js", script), ("css", style)):
                with self.subTest(mode=mode, kind=kind):
                    output = self.compress(content, kind, mode)
                    self.assertEqual(output.count('nonce="first"'), 1)

    def test_cached_output_gets_the_new_nonce(self):
        script = '<script nonce="{{ csp_nonce }}">a()</script>'
        self.compress(script)
        with mock.patch("dj_assets.js.JsCompressor.output", side_effect=AssertionError):
            self.assertEqual(
                self.compress(script, nonce="second"),
                '<script nonce="second">a();</script>',
            )

    def test_script_without_nonce_does_not_get_one(self):
        self.assertEqual(
            self.compress(
                '<script nonce="{{ csp_nonce }}">a()</script><script>b()</script>'
            ),
            '<script nonce="first">a();</script>\n<script>b();</script>',
        )

    def test_other_scripts_get_the_new_nonce(self):
        module = '<script type="module" nonce="{{ csp_nonce }}">a()</script>'
        for nonce in ("first", "second"):
            self.assertEqual(
                self.compress(module, nonce=nonce),
                f'<script type="module" nonce="{nonce}">a()</script>',
            )

    def test_disabled_with_precompilers(self):
        with override_settings(
            DJ_ASSETS={"ENABLED": False, "PRECOMPILERS": COFFEESCRIPT_PRECOMPILERS}
        ):
            self.assertEqual(
                self.compress('<script nonce="{{ csp_nonce }}">a()</script>'),
                '<script nonce="first">a()</script>',
            )

    def test_offline_key_is_worked_out_once(self):
        """Neither the nonce nor STATIC_URL is part of it."""
        content = '<script nonce="%s" src="%sa.js"></script>'
        with mock.patch(
            "dj_assets.cache.get_hexdigest", side_effect=["one", "two", "three"]
        ):
            _get_offline_hexdigest.cache_clear()
            self.addCleanup(_get_offline_hexdigest.cache_clear)
            for nonce in ("first", "second"):
                key = get_offline_hexdigest(content % (nonce, "/static/"), "js", "file")
                self.assertEqual(key, "one")
            key = get_offline_hexdigest(content % ("first", "/static/"), "js", "inline")
            self.assertEqual(key, "two")

        _get_offline_hexdigest.cache_clear()
        key = get_offline_hexdigest(content % ("a", "/static/"), "js", "file")
        with override_settings(STATIC_URL="/other/"):
            other = get_offline_hexdigest(content % ("a", "/other/"), "js", "file")
        self.assertEqual(key, other)

    def test_offline(self):
        """The nonce isn't known when the manifest is written."""

        def node(nonce):
            node = CompressorNode(None, "js", "inline")
            node.get_original_content = lambda context: (
                f'<script nonce="{nonce}">a()</script>'
            )
            return node

        key = get_offline_hexdigest(node("").get_original_content(None), "js", "inline")
        output = node("").render_compressed({}, "js", "inline", forced=True)
        with (
            override_settings(DJ_ASSETS={"ENABLED": True, "OFFLINE": True}),
            mock.patch(
                "dj_assets.templatetags.compress.get_offline_manifest",
                return_value={key: output},
            ),
        ):
            for nonce in ("first", "second", ""):
                self.assertEqual(
                    node(nonce).render_compressed({}, "js", "inline"),
                    f'<script nonce="{nonce}">a();</script>',
                )
