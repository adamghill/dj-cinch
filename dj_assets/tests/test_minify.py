from django.test import SimpleTestCase, override_settings
from unittest import mock

from dj_assets.filters.minify import CssFilter, JsFilter


class MinifyFilterTestCase(SimpleTestCase):
    def test_css_minify_filter(self):
        content = "p { border: 5px solid green; }\n"
        filter = CssFilter(content)

        with override_settings(ASSETS={"MINIFY": False}):
            self.assertEqual(filter.output(), content)

        with override_settings(ASSETS={"MINIFY": True}):
            output = filter.output()
            self.assertEqual(output, "p{border:5px solid green}")

    def test_js_minify_filter(self):
        content = '\nobj = {};\nobj.value = "value";\n'
        filter = JsFilter(content)

        with override_settings(ASSETS={"MINIFY": False}):
            self.assertEqual(filter.output(), content)

        with override_settings(ASSETS={"MINIFY": True}):
            output = filter.output()
            self.assertEqual(output, 'obj={};obj.value="value";')

    @override_settings(ASSETS={"MINIFY": True})
    def test_css_minify_missing_dependency(self):
        filter = CssFilter("p { color: red; }")
        with mock.patch.dict("sys.modules", {"rcssmin": None}):
            with self.assertRaisesMessage(
                Exception, "CSS minification requires rcssmin"
            ):
                filter.output()

    @override_settings(ASSETS={"MINIFY": True})
    def test_js_minify_missing_dependency(self):
        filter = JsFilter("var x = 1;")
        with mock.patch.dict("sys.modules", {"rjsmin": None}):
            with self.assertRaisesMessage(
                Exception, "JavaScript minification requires rjsmin"
            ):
                filter.output()
