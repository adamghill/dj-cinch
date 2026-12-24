from django import template

from dj_assets.cache import (
    cache_get,
    cache_set,
    get_offline_hexdigest,
    get_offline_manifest,
    get_templatetag_cachekey,
)
from dj_assets.conf import settings
from dj_assets.css import CssCompressor
from dj_assets.exceptions import OfflineGenerationError
from dj_assets.js import JsCompressor
from dj_assets.utils.nonce import hide_nonce, show_nonce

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

    def render_cached(self, compressor, kind, mode):
        """
        If enabled checks the cache for the given compressor's cache key
        and return a tuple of cache key and output
        """
        cache_key = get_templatetag_cachekey(compressor, mode, kind)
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
        if not settings.ENABLED and not settings.PRECOMPILERS and not forced:
            return self.get_original_content(context)

        context["compressed"] = {"name": name}
        content, nonce = hide_nonce(self.get_original_content(context))
        if forced:
            # The output goes to the offline manifest, which keeps the placeholder
            nonce = None
        compressor = self.get_compressor(context, kind, log, verbosity, content)

        # Check cache
        cache_key = None
        if settings.ENABLED and not forced:
            cache_key, cache_content = self.render_cached(compressor, kind, mode)
            if cache_content is not None:
                return show_nonce(cache_content, nonce)

        file_basename = name or getattr(self, "basename", None)
        if file_basename is None:
            file_basename = "output"

        rendered_output = compressor.output(mode, forced=forced, basename=file_basename)
        assert isinstance(rendered_output, str)
        if cache_key:
            cache_set(cache_key, rendered_output)
        return show_nonce(rendered_output, nonce)


class CompressorNode(CompressorMixin, template.Node):
    def __init__(self, nodelist, kind=None, mode=OUTPUT_FILE, name=None):
        self.nodelist = nodelist
        self.kind = kind
        self.mode = mode
        self.name = name

    def get_original_content(self, context):
        return self.nodelist.render(context)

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
