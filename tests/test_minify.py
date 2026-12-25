from unittest import mock

from django.test import SimpleTestCase

from dj_cinch.filters.minify import CssFilter, JsFilter


class MinifyFilterTestCase(SimpleTestCase):
    def test_license_comments_are_kept(self):
        for filter_cls, code in ((CssFilter, "a{b:c}"), (JsFilter, "a()")):
            with self.subTest(filter_cls):
                output = filter_cls(f"/*! MIT */ /* no */ {code}").output()
                self.assertIn("/*! MIT */", output)
                self.assertNotIn("no", output)

    def test_css_minify_filter(self):
        content = "p { border: 5px solid green; }\n"
        filter_ = CssFilter(content)
        output = filter_.output()
        self.assertEqual(output, "p{border:5px solid green}")

    def test_js_minify_filter(self):
        content = '\nobj = {};\nobj.value = "value";\n'
        filter_ = JsFilter(content)
        output = filter_.output()
        self.assertEqual(output, 'obj={};obj.value="value";')

    def test_css_minify_missing_dependency(self):
        filter_ = CssFilter("p { color: red; }")
        with (
            mock.patch.dict("sys.modules", {"rcssmin": None}),
            self.assertRaisesMessage(Exception, "CSS minification requires rcssmin"),
        ):
            filter_.output()

    def test_js_minify_missing_dependency(self):
        filter_ = JsFilter("var x = 1;")
        with (
            mock.patch.dict("sys.modules", {"rjsmin": None}),
            self.assertRaisesMessage(Exception, "JavaScript minification requires rjsmin"),
        ):
            filter_.output()
