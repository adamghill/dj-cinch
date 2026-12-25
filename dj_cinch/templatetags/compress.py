from functools import lru_cache

from django import template
from django.conf import settings as django_settings
from django.contrib.staticfiles.storage import staticfiles_storage
from django.template.base import TextNode
from django.templatetags.static import StaticNode
from django.utils.module_loading import import_string
from django.utils.safestring import SafeString

from dj_cinch.cache import (
    cache_get,
    cache_set,
    get_offline_hexdigest,
    get_offline_manifest,
    get_templatetag_cachekey,
)
from dj_cinch.conf import settings
from dj_cinch.css import CssCompressor
from dj_cinch.exceptions import OfflineGenerationError
from dj_cinch.js import JsCompressor
from dj_cinch.utils.nonce import hide_nonce, show_nonce

register = template.Library()

OUTPUT_FILE = "file"
OUTPUT_INLINE = "inline"
OUTPUT_PRELOAD = "preload"
OUTPUT_MODES = (OUTPUT_FILE, OUTPUT_INLINE, OUTPUT_PRELOAD)


COMPRESSOR_CLASSES = {"css": CssCompressor, "js": JsCompressor}


class CompressorMixin:
    def get_original_content(self, context):
        raise NotImplementedError

    def compressor_cls(self, kind):
        if kind not in COMPRESSOR_CLASSES:
            raise template.TemplateSyntaxError(
                "The compress tag's argument must be one of: %s."
                % ", ".join(map(repr, COMPRESSOR_CLASSES.keys()))
            )
        return COMPRESSOR_CLASSES[kind]

    def get_compressor(self, context, kind, log, verbosity, content=None):
        cls = self.compressor_cls(kind)
        if content is None:
            content = self.get_original_content(context)
        return cls(
            kind,
            content=content,
            context=context,
            log=log,
            verbosity=verbosity,
        )

    def debug_mode(self, context):
        if settings.DEBUG_TOGGLE:
            # Only check for the debug parameter if a RequestContext was used
            request = context.get("request", None)
            if request is not None:
                return settings.DEBUG_TOGGLE in request.GET

    def is_offline_compression_enabled(self, forced):
        """
        Check if offline compression is enabled or forced

        Defaults to just checking the settings and forced argument,
        but can be overridden to completely disable compression for
        a subclass, for instance.
        """
        return (settings.ENABLED and settings.OFFLINE) or forced

    def render_offline(self, context, kind, mode, name=None):
        """
        If enabled and in offline mode, and not forced check the offline cache
        and return the result if given
        """
        original_content = self.get_original_content(context)
        key = get_offline_hexdigest(original_content, kind, mode, name)
        offline_manifest = get_offline_manifest()
        if key in offline_manifest:
            _, nonce = hide_nonce(original_content)
            return show_nonce(offline_manifest[key], nonce).replace(
                settings.URL_PLACEHOLDER,
                # Cast ``settings.URL`` to a string to allow it to be
                # a string-alike object to e.g. add ``SCRIPT_NAME`` WSGI param
                # as a *path prefix* to the output URL.
                # See https://code.djangoproject.com/ticket/25598.
                str(settings.URL),
            )
        else:
            raise OfflineGenerationError(
                "You have offline compression "
                'enabled but key "%s" is missing from offline manifest. '
                'You may need to run "python manage.py compress". Here '
                "is the original content:\n\n%s" % (key, original_content)
            )

    def backend_always_runs(self, kind):
        """PROTOTYPE: bundling can't be skipped, a browser can't run JSX."""
        conf = settings.BACKENDS.get(kind)
        return bool(
            conf
            and getattr(
                import_string(conf["BACKEND"]), "run_with_compression_disabled", False
            )
        )

    def render_cached(self, compressor, kind, mode, name=None):
        """
        If enabled checks the cache for the given compressor's cache key
        and return a tuple of cache key and output
        """
        cache_key = get_templatetag_cachekey(compressor, mode, kind, name)
        cache_content = cache_get(cache_key)
        return cache_key, cache_content

    def render_compressed(
        self, context, kind, mode, name=None, forced=False, log=None, verbosity=0
    ):
        name = name or getattr(self, "name", None)

        # See if it has been rendered offline
        if self.is_offline_compression_enabled(forced) and not forced:
            return self.render_offline(context, kind, mode, name)

        # Take a shortcut if we really don't have anything to do
        if (
            not settings.ENABLED
            and not settings.PRECOMPILERS
            and not forced
            and not self.backend_always_runs(kind)
        ):
            return self.get_original_content(context)

        context["compressed"] = {"name": name}
        content, nonce = hide_nonce(self.get_original_content(context))
        if forced:
            # The output goes to the offline manifest, which keeps the placeholder
            nonce = None
        compressor = self.get_compressor(context, kind, log, verbosity, content)

        file_basename = name or getattr(self, "basename", None)

        # Check cache
        cache_key = None
        if settings.ENABLED and not forced:
            cache_key, cache_content = self.render_cached(
                compressor, kind, mode, file_basename
            )
            if cache_content is not None:
                return show_nonce(cache_content, nonce)

        if file_basename is None:
            file_basename = "output"

        rendered_output = compressor.output(mode, forced=forced, basename=file_basename)
        assert isinstance(rendered_output, str)
        if cache_key and compressor.remember_dependencies():
            # PROTOTYPE: the key has the times of the files that the backend read
            cache_key = get_templatetag_cachekey(compressor, mode, kind, name)
        if cache_key:
            cache_set(cache_key, rendered_output)
        return show_nonce(rendered_output, nonce)


def is_constant(node):
    """
    Return True for text and for ``{% static %}`` with a literal path.
    """
    if type(node) is TextNode:
        return True
    return (
        type(node) is StaticNode
        and node.varname is None
        and not node.path.filters
        and isinstance(node.path.var, SafeString)
    )


@lru_cache(maxsize=None)
def has_constant_urls(storage_class):
    """
    Return True if Django's own code makes the URLs of a static files storage. A
    storage with its own can return another URL for each tenant, or a signed one.
    """
    for name in ("url", "_url", "base_url", "stored_name"):
        for cls in storage_class.__mro__:
            if name in vars(cls):
                if not cls.__module__.startswith("django."):
                    return False
                break
    return True


class CompressorNode(CompressorMixin, template.Node):
    # The content and what it depends on, if it is the same in every render
    _constant_content = (None, None)

    def __init__(self, nodelist, kind=None, mode=OUTPUT_FILE, name=None):
        self.nodelist = nodelist
        self.kind = kind
        self.mode = mode
        self.name = name
        self.is_constant = bool(nodelist) and all(map(is_constant, nodelist))

    def has_constant_content(self):
        """
        Return True if the content is the same in every render.
        """
        return (
            self.is_constant
            and not django_settings.DEBUG
            and has_constant_urls(staticfiles_storage.__class__)
        )

    def get_original_content(self, context):
        if not self.has_constant_content():
            return self.nodelist.render(context)
        # Cast the URLs to strings, because a string-alike object can add the
        # SCRIPT_NAME WSGI param of the current request.
        key = (
            staticfiles_storage._wrapped,
            str(staticfiles_storage.base_url),
            str(django_settings.STATIC_URL),
            context.autoescape,
        )
        constant_key, content = self._constant_content
        if constant_key != key:
            content = self.nodelist.render(context)
            self._constant_content = (key, content)
        return content

    def render(self, context, forced=False):
        # Check if in debug mode
        if self.debug_mode(context):
            return self.get_original_content(context)

        # pass logger to compressor object
        try:
            log, verbosity = context.template._log, context.template._log_verbosity
        except AttributeError:
            log, verbosity = None, 0

        return self.render_compressed(
            context, self.kind, self.mode, forced=forced, log=log, verbosity=verbosity
        )


@register.tag
def compress(parser, token):
    """
    Compresses linked and inline javascript or CSS into a single cached file.

    Syntax::

        {% compress <js/css> [<file/inline> [block_name]] %}
        <html of inline or linked JS/CSS>
        {% endcompress %}

    Examples::

        See docs/usage.rst

    """

    nodelist = parser.parse(("endcompress",))
    parser.delete_first_token()

    args = token.split_contents()

    if len(args) not in (2, 3, 4):
        raise template.TemplateSyntaxError(
            "%r tag requires either one, two or three arguments." % args[0]
        )

    kind = args[1]

    if len(args) >= 3:
        mode = args[2]
        if mode not in OUTPUT_MODES:
            raise template.TemplateSyntaxError(
                "%r's second argument must be '%s' or '%s'."
                % (args[0], OUTPUT_FILE, OUTPUT_INLINE)
            )
    else:
        mode = OUTPUT_FILE
    if len(args) == 4:
        name = args[3]
    else:
        name = None
    return CompressorNode(nodelist, kind, mode, name)
