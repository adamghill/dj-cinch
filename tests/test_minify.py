from django.test import SimpleTestCase
from unittest import mock

from dj_assets.filters.minify import CssFilter, JsFilter


class MinifyFilterTestCase(SimpleTestCase):
    def test_license_comments_are_kept(self):
        for filter_cls, code in ((CssFilter, "a{b:c}"), (JsFilter, "a()")):
            with self.subTest(filter_cls):
                output = filter_cls(f"/*! MIT */ /* no */ {code}").output()
                self.assertIn("/*! MIT */", output)
                self.assertNotIn("no", output)

    def test_css_minify_filter(self):
        content = "p { border: 5px solid green; }\n"
        filter = CssFilter(content)
        output = filter.output()
        self.assertEqual(output, "p{border:5px solid green}")

    def test_js_minify_filter(self):
        content = '\nobj = {};\nobj.value = "value";\n'
        filter = JsFilter(content)
        output = filter.output()
        self.assertEqual(output, 'obj={};obj.value="value";')

    def test_css_minify_missing_dependency(self):
        filter = CssFilter("p { color: red; }")
        with mock.patch.dict("sys.modules", {"rcssmin": None}):
            with self.assertRaisesMessage(
                Exception, "CSS minification requires rcssmin"
            ):
                filter.output()

    def test_js_minify_missing_dependency(self):
        filter = JsFilter("var x = 1;")
        with mock.patch.dict("sys.modules", {"rjsmin": None}):
            with self.assertRaisesMessage(
                Exception, "JavaScript minification requires rjsmin"
            ):
                filter.output()
