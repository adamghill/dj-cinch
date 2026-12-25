import html.parser

from django.utils.encoding import smart_str

from dj_cinch.exceptions import ParserError
from dj_cinch.parser.base import ParserBase

# The HTMLParser constructor takes a 'convert_charrefs'
# argument which raises a warning if we don't pass it.
HTML_PARSER_ARGS = {
    "convert_charrefs": False,
}


def attribute_str(name, value):
    """
    Return an attribute as HTML. The parser has unescaped the value, and it is
    None for an attribute without one, such as async.
    """
    if value is None:
        return name
    return '{}="{}"'.format(name, value.replace("&", "&amp;").replace('"', "&quot;"))


class HtmlParser(ParserBase, html.parser.HTMLParser):
    def __init__(self, content):
        html.parser.HTMLParser.__init__(self, **HTML_PARSER_ARGS)
        self.content = content
        self._css_elems = []
        self._js_elems = []
        self._current_tag = None
        try:
            self.feed(self.content)
            self.close()
        except Exception as err:
            lineno, _ = self.getpos()
            line = "".join(self.content.splitlines()[lineno - 1 : lineno])
            raise ParserError(
                f"Error while initializing HtmlParser: {err} (line: {line!r})"
            ) from err

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in ("style", "script"):
            if tag == "style":
                tags = self._css_elems
            elif tag == "script":
                tags = self._js_elems
            tags.append(
                {
                    "tag": tag,
                    "attrs": attrs,
                    "attrs_dict": dict(attrs),
                    "text": "",
                    "start": self.get_starttag_text(),
                }
            )
            self._current_tag = tag
        elif tag == "link":
            self._css_elems.append(
                {"tag": tag, "attrs": attrs, "attrs_dict": dict(attrs), "text": None}
            )

    def handle_endtag(self, tag):
        if self._current_tag and self._current_tag == tag.lower():
            self._current_tag = None

    def handle_data(self, data):
        if self._current_tag == "style":
            self._css_elems[-1]["text"] = data
        elif self._current_tag == "script":
            self._js_elems[-1]["text"] = data

    def css_elems(self):
        return self._css_elems

    def js_elems(self):
        return self._js_elems

    def elem_name(self, elem):
        return elem["tag"]

    def elem_attribs(self, elem):
        return elem["attrs_dict"]

    def elem_content(self, elem):
        return smart_str(elem["text"])

    def elem_source(self, elem):
        return "{start}{text}</{tag}>".format(**elem)

    def elem_str(self, elem):
        tag = {}
        tag.update(elem)
        tag["attrs"] = ""
        if len(elem["attrs"]):
            tag["attrs"] = " {}".format(
                " ".join([attribute_str(name, value) for name, value in elem["attrs"]])
            )
        if elem["tag"] == "link":
            return "<{tag}{attrs}>".format(**tag)
        else:
            return "<{tag}{attrs}>{text}</{tag}>".format(**tag)
