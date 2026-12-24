from __future__ import annotations

from typing import Any

from dj_assets.base import Compressor, SOURCE_HUNK, SOURCE_FILE
from dj_assets.conf import settings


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

    def output(self, *args: Any, **kwargs: Any) -> str:
        if settings.ENABLED or settings.PRECOMPILERS or kwargs.get("forced", False):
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
