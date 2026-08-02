from __future__ import annotations

from typing import Any

from django.core.exceptions import ImproperlyConfigured

from dj_assets.backends.base import BaseCompressorBackend
from dj_assets.utils import get_class


class FiltersBackend(BaseCompressorBackend):
    def __init__(self, options: dict[str, Any] | None = None) -> None:
        super().__init__(options=options)
        self.filters: list[str] = self.options.get(
            "FILTERS", self.options.get("filters", [])
        )
        self.cached_filters: list[type] = [
            get_class(f, exception=ImproperlyConfigured) for f in self.filters
        ]

    def compress(self, content: str, **kwargs: Any) -> str:
        """
        Mimics the old Compressor.filter method.
        """
        filter_type = kwargs.get("kind")  # 'css' or 'js' usually passed as kind
        method = kwargs.get("method", "input")  # 'input' or 'output'

        compression_enabled = kwargs.get("compression_enabled", True)

        for filter_cls in self.cached_filters:
            if not compression_enabled and not getattr(
                filter_cls, "run_with_compression_disabled", False
            ):
                continue
            filter_instance = filter_cls(content, filter_type=filter_type)
            # Filters might expect different kwargs, but typically just operate on initialization
            # or require specific args. The old code passed **kwargs to filter_func.
            filter_func = getattr(filter_instance, method)
            try:
                if callable(filter_func):
                    content = filter_func(**kwargs)
            except NotImplementedError:
                pass
        return content
