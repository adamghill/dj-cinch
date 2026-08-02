from dj_assets.tests.test_base import CompressorTestCase


class ParserTestCase:
    def setUp(self):
        self.override_settings = self.settings(ASSETS={"PARSER": self.parser_cls})
        self.override_settings.__enter__()
        super().setUp()

    def tearDown(self):
        self.override_settings.__exit__(None, None, None)


class HtmlParserTests(ParserTestCase, CompressorTestCase):
    parser_cls = "dj_assets.parser.HtmlParser"
