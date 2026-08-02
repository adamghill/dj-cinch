from __future__ import annotations

from typing import Any

from dj_assets.backends.base import BaseCompressorBackend


class SimpleCompressorBackend(BaseCompressorBackend):
    """
    A simple backend that performs no compression, just returning the content as-is.
    Used for simple concatenation of files.
    """

    def compress(self, content: str, **kwargs: Any) -> str:
        return content
