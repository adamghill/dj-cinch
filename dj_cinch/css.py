from __future__ import annotations

import re
from typing import Any

from dj_cinch.base import Compressor, SOURCE_HUNK, SOURCE_FILE
from dj_cinch.conf import settings
from dj_cinch.exceptions import UncompressableFileError

# What can be above the first rule without counting as one
CSS_SPACE = re.compile(r"(?:\s+|/\*.*?(?:\*/|\Z)|<!--|-->)*+", re.DOTALL)
# The statements that can be above an @import, and @import itself
CSS_STATEMENT = re.compile(
    r"""
    @(?P<name>charset|import|layer)(?![\w-])
    (?:
        /\*.*?(?:\*/|\Z)                         # comment
        | "(?:\\.|[^"\\\n])*+"?                 # strings
        | '(?:\\.|[^'\\\n])*+'?
        | url\(\s*+(?!["'])(?:\\.|[^)\\])*+\)?  # a URL without quotes can have a ;
        | \\.
        | [^;{"'\\]
    )*+
    (?:;|\Z)
    """,
    re.VERBOSE | re.DOTALL | re.IGNORECASE,
)


class ImportPosition:
    """
    Follows the statements at the top of a stylesheet, to know if an @import is
    still allowed. Only @charset, @layer without a block and other imports can be
    above it, and browsers don't allow an @layer between two imports.
    """

    def __init__(self) -> None:
        self.has_import = False
        self.is_allowed = True

    def add(self, name: str | None) -> None:
        if name == "import":
            self.has_import = True
        elif name is None or (name == "layer" and self.has_import):
            self.is_allowed = False


class CssCompressor(Compressor):
    output_mimetypes: set[str] = {"text/css"}

    def split_contents(self) -> list[tuple[str, str, str | None, Any]]:
        if self.split_content:
            return self.split_content
        self.media_nodes = []
        for elem in self.parser.css_elems():
            data = None
            elem_name = self.parser.elem_name(elem)
            elem_attribs = self.parser.elem_attribs(elem)
            if (
                elem_name == "link"
                and "rel" in elem_attribs
                and elem_attribs["rel"].lower() == "stylesheet"
            ):
                basename = self.get_basename(elem_attribs["href"])
                filename = self.get_filename(basename)
                data = (SOURCE_FILE, filename, basename, elem)
            elif elem_name == "style":
                data = (SOURCE_HUNK, self.parser.elem_content(elem), None, elem)
            if data:
                self.split_content.append(data)
                media = elem_attribs.get("media", None)
                nonce = elem_attribs.get("nonce")
                # Append to the previous node if it had the same media type
                append_to_previous = (
                    self.media_nodes
                    and self.media_nodes[-1][0] == media
                    and self.media_nodes[-1][1].extra_context["nonce"] == nonce
                )
                # and we are not just precompiling, otherwise create a new node.
                if append_to_previous and settings.ENABLED:
                    self.media_nodes[-1][1].split_content.append(data)
                else:
                    node = self.copy(content=self.parser.elem_str(elem))
                    node.split_content.append(data)
                    node.extra_context["nonce"] = nonce
                    self.media_nodes.append((media, node))
        return self.split_content

    def filter_input(self, forced: bool = False) -> list[str]:
        """
        Raise an error for an @import that works in its own stylesheet, but ends
        up below the rules of the stylesheets before it. Browsers ignore it there.
        """
        content = super().filter_input(forced)
        if not settings.ENABLED and not forced:
            # The stylesheets aren't combined
            return content
        combined = ImportPosition()
        for (_, _, basename, _), hunk in zip(self.split_contents(), content):
            own = ImportPosition()
            end = 0
            while own.is_allowed:
                start = CSS_SPACE.match(hunk, end).end()
                if start == len(hunk):
                    break
                statement = CSS_STATEMENT.match(hunk, start)
                name = statement["name"].lower() if statement else None
                if name == "import" and not combined.is_allowed:
                    source = f"'{basename}'" if basename else "A <style> element"
                    raise UncompressableFileError(
                        f"{source} has an @import that would end up below the rules "
                        "of the stylesheets before it, where browsers ignore it: "
                        f"{statement[0]} Replace the @import with a <link>, or give "
                        "this stylesheet its own {% compress css %} block."
                    )
                own.add(name)
                combined.add(name)
                end = statement.end() if statement else start
        return content

    def output(self, *args: Any, **kwargs: Any) -> str:
        if (
            settings.ENABLED
            or settings.PRECOMPILERS
            or kwargs.get("forced", False)
            or getattr(self.backend, "run_with_compression_disabled", False)
        ):
            # Populate self.split_content
            self.split_contents()
            if hasattr(self, "media_nodes"):
                self.start_commands()
                ret = []
                for media, subnode in self.media_nodes:
                    subnode.extra_context.update({"media": media})
                    ret.append(subnode.output(*args, **kwargs))
                return "".join(ret)
        return super().output(*args, **kwargs)
