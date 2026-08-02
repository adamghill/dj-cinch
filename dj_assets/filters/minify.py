from __future__ import annotations

from django.core.exceptions import ImproperlyConfigured

from dj_assets.conf import settings
from dj_assets.filters.base import FilterBase


class CssFilter(FilterBase):
    """
    Minify CSS output using rcssmin.

    This filter is a no-op unless ``COMPRESS_MINIFY`` is ``True``. Enable it
    by installing the optional ``minify`` extra:

        pip install dj-assets[minify]
    """

    def output(self, **kwargs):
        if not settings.MINIFY:
            return self.content

        try:
            from rcssmin import cssmin
        except ImportError as exc:
            raise ImproperlyConfigured(
                "CSS minification requires rcssmin. "
                "Install with: pip install dj-assets[minify]"
            ) from exc

        return cssmin(self.content)


class JsFilter(FilterBase):
    """
    Minify JavaScript output using rjsmin.

    This filter is a no-op unless ``COMPRESS_MINIFY`` is ``True``. Enable it
    by installing the optional ``minify`` extra:

        pip install dj-assets[minify]
    """

    def output(self, **kwargs):
        if not settings.MINIFY:
            return self.content

        try:
            from rjsmin import jsmin
        except ImportError as exc:
            raise ImproperlyConfigured(
                "JavaScript minification requires rjsmin. "
                "Install with: pip install dj-assets[minify]"
            ) from exc

        return jsmin(self.content)
