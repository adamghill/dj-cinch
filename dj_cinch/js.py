from __future__ import annotations

from typing import Any

from dj_cinch.conf import settings
from dj_cinch.base import Compressor, SOURCE_HUNK, SOURCE_FILE


# The types that make a browser run a script as JavaScript:
# https://mimesniff.spec.whatwg.org/#javascript-mime-type
JAVASCRIPT_MIMETYPES = {
    "",
    "application/ecmascript",
    "application/javascript",
    "application/x-ecmascript",
    "application/x-javascript",
    "text/ecmascript",
    "text/javascript",
    "text/javascript1.0",
    "text/javascript1.1",
    "text/javascript1.2",
    "text/javascript1.3",
    "text/javascript1.4",
    "text/javascript1.5",
    "text/jscript",
    "text/livescript",
    "text/x-ecmascript",
    "text/x-javascript",
}


class JsCompressor(Compressor):
    output_mimetypes: set[str] = JAVASCRIPT_MIMETYPES

    def can_combine(self, attribs: dict[str, str | None]) -> bool:
        """
        Return False for modules, import maps, JSON, templates and anything else
        that isn't a classic script, unless a precompiler handles its type.
        """
        mimetype = attribs.get("type") or ""
        return (
            mimetype.strip().lower() in JAVASCRIPT_MIMETYPES
            or mimetype in self.precompiler_mimetypes
            or mimetype in getattr(self.backend, "mimetypes", ())
        )

    def split_contents(self) -> list[tuple[str, str, str | None, Any]]:
        if self.split_content:
            return self.split_content
        self.extra_nodes = []
        for elem in self.parser.js_elems():
            attribs = self.parser.elem_attribs(elem)
            if not self.can_combine(attribs):
                self.extra_nodes.append((None, self.parser.elem_source(elem)))
                continue
            if "src" in attribs:
                basename = self.get_basename(attribs["src"])
                filename = self.get_filename(basename)
                content = (SOURCE_FILE, filename, basename, elem)
            else:
                content = (SOURCE_HUNK, self.parser.elem_content(elem), None, elem)
            self.split_content.append(content)
            if "async" in attribs:
                extra = " async"
            elif "defer" in attribs:
                extra = " defer"
            else:
                extra = ""
            if "nomodule" in attribs:
                extra += " nomodule"
            if attribs.get("type") == "module":
                extra += " type=module"
            nonce = attribs.get("nonce")
            # Append to the previous node if it had the same attributes
            append_to_previous = (
                self.extra_nodes
                and self.extra_nodes[-1][0] == extra
                and self.extra_nodes[-1][1].extra_context["nonce"] == nonce
            )
            if append_to_previous and settings.ENABLED:
                self.extra_nodes[-1][1].split_content.append(content)
            else:
                node = self.copy(content=self.parser.elem_str(elem))
                node.split_content.append(content)
                node.extra_context["nonce"] = nonce
                node.extra_context["nomodule"] = "nomodule" in attribs
                self.extra_nodes.append((extra, node))
        return self.split_content

    def output(self, mode: str = "file", *args: Any, **kwargs: Any) -> str:
        if (
            settings.ENABLED
            or settings.PRECOMPILERS
            or kwargs.get("forced", False)
            or getattr(self.backend, "run_with_compression_disabled", False)
        ):
            self.split_contents()
            if hasattr(self, "extra_nodes"):
                self.start_commands()
                ret = []
                for extra, subnode in self.extra_nodes:
                    if isinstance(subnode, str):
                        # The block is also on the page without preload, so the
                        # tag would be there twice.
                        if mode != "preload":
                            ret.append(subnode)
                        continue
                    if mode == "preload" and subnode.extra_context["nomodule"]:
                        # Browsers that support preload don't run these scripts
                        continue
                    subnode.extra_context.update({"extra": extra})
                    ret.append(subnode.output(mode, *args, **kwargs))
                return "\n".join(ret)
        return super().output(mode, *args, **kwargs)

    def filter_input(self, forced: bool = False) -> list[str]:
        """
        Passes each hunk (file or code) to the 'input' methods
        of the compressor filters.
        """
        content = []
        for hunk in self.hunks(forced):
            # If a file ends with a function call, say, console.log()
            # but doesn't have a semicolon, and the next file starts with
            # a (, the individual files are ok, but when combined you get an
            # error like TypeError...
            # Forcing a semicolon in between fixes it.
            if settings.ENABLED or forced:
                hunk += ";"
            content.append(hunk)
        return content
