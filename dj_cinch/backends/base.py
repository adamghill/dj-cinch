from __future__ import annotations

from typing import Any


class BaseCompressorBackend:
    def __init__(self, options: dict[str, Any] | None = None) -> None:
        self.options: dict[str, Any] = options or {}

    def compress(self, content: str, **kwargs: Any) -> str:
        """
        Process the content and return the compressed string.

        :param content: The content to compress (str).
        :param kwargs: Additional context (e.g., resource_kind, filename, charset).
        :return: Compressed content (str).
        """
        raise NotImplementedError
