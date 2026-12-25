from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# PROTOTYPE of ADR 0014
@dataclass
class Source:
    """One tag of a block."""

    content: str
    path: str | None = None  # None for inline code
    basename: str | None = None
    attrs: dict[str, str | None] = field(default_factory=dict)
    charset: str = "utf-8"


@dataclass
class Output:
    content: str
    source_map: str | None = None
    files: dict[str, str | bytes] = field(default_factory=dict)
    dependencies: list[str] = field(default_factory=list)


class BaseCompressorBackend:
    # PROTOTYPE. A backend that sets compress_block to a method gets whole blocks:
    #     def compress_block(self, sources, *, resource_kind) -> Output
    compress_block = None
    # Types that it takes on top of the normal ones, such as "module"
    mimetypes: frozenset[str] = frozenset()
    # Also process each tag if ENABLED is off (the name that filters use too)
    run_with_compression_disabled = False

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
