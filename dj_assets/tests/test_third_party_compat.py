import shutil
import sys

from django.test import SimpleTestCase
from django.test.utils import override_settings

from dj_assets.backends.base import BaseCompressorBackend
from dj_assets.css import CssCompressor
from dj_assets.filters import CallbackOutputFilter, CommandInputFilter, FilterBase


def add_banner_css(content):
    return "/* banner */\n" + content


class UppercaseCssFilter(FilterBase):
    """A third-party-style filter that uppercases CSS."""

    def input(self, **kwargs):
        return self.content.upper()


class BannerCssFilter(CallbackOutputFilter):
    """A third-party-style callback filter."""

    callback = "dj_assets.tests.test_third_party_compat.add_banner_css"


class CatFilter(CommandInputFilter):
    """A third-party-style compiler filter (uses ``cat`` for the test)."""

    command = "cat"


class StripDollarFilter(FilterBase):
    """A third-party-style precompiler filter."""

    def input(self, **kwargs):
        return self.content.replace("$", "")


class AnnotatingBackend(BaseCompressorBackend):
    """A third-party-style custom backend."""

    def compress(self, content, **kwargs):
        return content + "\n/* custom backend */\n"


@override_settings(ASSETS={"ENABLED": True, "URL": "/static/", "ROOT": None})
class ThirdPartyFilterCompatTestCase(SimpleTestCase):
    """Verify that third-party filters written for django-compressor still work."""

    def _backend(self, filters):
        return {
            "css": {
                "BACKEND": "dj_assets.backends.filters.FiltersBackend",
                "FILTERS": filters,
            },
            "js": {
                "BACKEND": "dj_assets.backends.filters.FiltersBackend",
                "FILTERS": [],
            },
        }

    def test_filter_base_subclass_applies_input(self):
        css = "<style>body { color: red; }</style>"
        with self.settings(
            ASSETS={
                "BACKENDS": self._backend(
                    ["dj_assets.tests.test_third_party_compat.UppercaseCssFilter"]
                )
            }
        ):
            output = CssCompressor("css", css).output("inline")
        self.assertIn("BODY { COLOR: RED; }", output)

    def test_callback_output_filter_works(self):
        css = "<style>body { color: red; }</style>"
        with self.settings(
            ASSETS={
                "BACKENDS": self._backend(
                    ["dj_assets.tests.test_third_party_compat.BannerCssFilter"]
                )
            }
        ):
            output = CssCompressor("css", css).output("inline")
        self.assertIn("/* banner */", output)

    def test_compiler_filter_subclass_works(self):
        if sys.platform == "win32" or not shutil.which("cat"):
            self.skipTest("`cat` not available on this platform")

        css = "<style>body { color: red; }</style>"
        with self.settings(
            ASSETS={
                "BACKENDS": self._backend(
                    ["dj_assets.tests.test_third_party_compat.CatFilter"]
                )
            }
        ):
            output = CssCompressor("css", css).output("inline")
        self.assertIn("body { color: red; }", output)

    def test_precompiler_filter_class_works(self):
        css = '<style type="text/x-scss">$color: red; body { color: $color; }</style>'
        with self.settings(
            ASSETS={
                "PRECOMPILERS": (
                    (
                        "text/x-scss",
                        "dj_assets.tests.test_third_party_compat.StripDollarFilter",
                    ),
                ),
                "BACKENDS": {
                    "css": {
                        "BACKEND": "dj_assets.backends.default.SimpleCompressorBackend",
                    },
                    "js": {
                        "BACKEND": "dj_assets.backends.default.SimpleCompressorBackend",
                    },
                },
            }
        ):
            output = CssCompressor("css", css).output("inline")
        self.assertIn("color: red; body { color: color; }", output)

    def test_custom_backend_class_works(self):
        css = "<style>body { color: red; }</style>"
        with self.settings(
            ASSETS={
                "BACKENDS": {
                    "css": {
                        "BACKEND": "dj_assets.tests.test_third_party_compat.AnnotatingBackend",
                    },
                    "js": {
                        "BACKEND": "dj_assets.backends.default.SimpleCompressorBackend",
                    },
                }
            }
        ):
            output = CssCompressor("css", css).output("inline")
        self.assertIn("/* custom backend */", output)
