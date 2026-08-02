# support legacy parser module usage
from dj_assets.parser.base import ParserBase  # noqa
from dj_assets.parser.html_parser import DefaultHtmlParser as HtmlParser


class AutoSelectParser(HtmlParser):
    pass
