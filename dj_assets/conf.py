import os

from django.conf import settings as django_settings
from django.core.exceptions import ImproperlyConfigured
from django.template.utils import InvalidTemplateEngineError


def _default_jinja2_get_environment():
    """Returns the Jinja2 environment to use in offline compression."""
    alias = "jinja2"
    try:
        from django.template import engines

        return engines[alias].env
    except InvalidTemplateEngineError:
        raise InvalidTemplateEngineError(
            "Could not find config for '{}' "
            "in settings.TEMPLATES. "
            "COMPRESS_JINJA2_GET_ENVIRONMENT() may "
            "need to be defined in settings".format(alias)
        )
    except ImportError:
        return None


class CompressorSettings:
    """
    Lazy settings accessor for django-dj_assets.
    Reads from django.conf.settings with COMPRESS_ prefix, falling back to defaults.
    """

    # Default values for all compressor settings.
    # Use lambda for values that depend on Django settings at runtime.
    _defaults = {
        # Main switch
        "ENABLED": lambda: not django_settings.DEBUG,
        # Allows changing verbosity from the settings.
        "VERBOSE": False,
        # GET variable that disables compressor e.g. "nocompress"
        "DEBUG_TOGGLE": None,
        # the backend to use when parsing the JavaScript or Stylesheet files
        "PARSER": "dj_assets.parser.AutoSelectParser",
        "OUTPUT_DIR": "CACHE",
        "STORAGE_ALIAS": "dj_assets",
        "STORAGE": "dj_assets.storage.CompressorFileStorage",
        "COMPRESSORS": {
            "css": "dj_assets.css.CssCompressor",
            "js": "dj_assets.js.JsCompressor",
        },
        "URL": None,
        "ROOT": None,
        "FILTERS": {},
        "BACKENDS": {
            "css": {
                "BACKEND": "dj_assets.backends.filters.FiltersBackend",
                "FILTERS": [
                    "dj_assets.filters.css_default.CssAbsoluteFilter",
                ],
            },
            "js": {
                "BACKEND": "dj_assets.backends.filters.FiltersBackend",
                "FILTERS": [],
            },
        },
        "CSS_HASHING_METHOD": "mtime",
        "PRECOMPILERS": (),
        "CACHEABLE_PRECOMPILERS": (),
        # Subresource Integrity (SRI) settings for compiled assets.
        "SRI_HASHES": (),
        "SRI_CROSSORIGIN": None,
        # the cache backend to use
        "CACHE_BACKEND": None,
        # the dotted path to the function that creates the cache key
        "CACHE_KEY_FUNCTION": "dj_assets.cache.simple_cachekey",
        # rebuilds the cache every 30 days if nothing has changed.
        "REBUILD_TIMEOUT": 60 * 60 * 24 * 30,  # 30 days
        # the upper bound on how long any compression should take to be generated
        # (used against dog piling, should be a lot smaller than REBUILD_TIMEOUT)
        "MINT_DELAY": 30,  # seconds
        # check for file changes only after a delay
        "MTIME_DELAY": 10,  # seconds
        # enables the offline cache -- also filled by the compress command
        "OFFLINE": False,
        # invalidates the offline cache after one year
        "OFFLINE_TIMEOUT": 60 * 60 * 24 * 365,  # 1 year
        # The context to be used when compressing the files "offline"
        "OFFLINE_CONTEXT": {},
        # The name of the manifest file (e.g. filename.ext)
        "OFFLINE_MANIFEST": "manifest.json",
        "OFFLINE_MANIFEST_STORAGE_ALIAS": "dj_assets-offline",
        "OFFLINE_MANIFEST_STORAGE": "dj_assets.storage.OfflineManifestFileStorage",
        # Placeholder to be used instead of settings.COMPRESS_URL during offline compression.
        # Affects manifest file contents only.
        "URL_PLACEHOLDER": "/__compressor_url_placeholder__/",
        # Returns the Jinja2 environment to use in offline compression.
        "JINJA2_GET_ENVIRONMENT": _default_jinja2_get_environment,
    }

    def __getattr__(self, name):
        # Handle COMPRESS_FOO access patterns - strip and look up
        if name.startswith("COMPRESS_"):
            setting_key = name[9:]  # Strip COMPRESS_ prefix
            full_name = name
        else:
            setting_key = name
            full_name = f"COMPRESS_{setting_key}"

        # Check if this is a compressor setting (either has COMPRESS_ prefix or is in defaults)
        is_compressor_setting = (
            name.startswith("COMPRESS_")
            or setting_key in self._defaults
            or hasattr(django_settings, full_name)
        )

        if is_compressor_setting:
            # Check if Django settings has this value
            if hasattr(django_settings, full_name):
                value = getattr(django_settings, full_name)
            else:
                # Fall back to default
                default = self._defaults.get(setting_key)
                if default is None and setting_key not in self._defaults:
                    raise AttributeError(
                        f"'{type(self).__name__}' object has no attribute '{name}'"
                    )
                value = default() if callable(default) else default

            # Apply configure_* transformation if exists
            configure_method = getattr(self, f"_configure_{setting_key.lower()}", None)
            if configure_method:
                value = configure_method(value)

            return value
        else:
            # Delegate to Django settings for non-compressor settings
            return getattr(django_settings, name)

    def _configure_root(self, value):
        """Uses Django's STATIC_ROOT by default."""
        if value is None:
            value = django_settings.STATIC_ROOT
        if value is None:
            raise ImproperlyConfigured(
                "COMPRESS_ROOT defaults to STATIC_ROOT, please define either"
            )
        return os.path.normcase(os.path.abspath(value))

    def _configure_url(self, value):
        """Uses Django's STATIC_URL by default."""
        if value is None:
            value = django_settings.STATIC_URL
        if not value.endswith("/"):
            raise ImproperlyConfigured(
                "URL settings (e.g. COMPRESS_URL) must have a trailing slash"
            )
        return value

    def _configure_cache_backend(self, value):
        if value is None:
            value = "default"
        return value

    def _configure_offline_context(self, value):
        if not value:
            value = {"STATIC_URL": django_settings.STATIC_URL}
        return value

    def _configure_precompilers(self, value):
        if not isinstance(value, (list, tuple)):
            raise ImproperlyConfigured(
                "The COMPRESS_PRECOMPILERS setting "
                "must be a list or tuple. Check for "
                "missing commas."
            )
        return value

    def _configure_sri_hashes(self, value):
        if not value:
            return ()
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, (list, tuple)):
            raise ImproperlyConfigured(
                "The COMPRESS_SRI_HASHES setting must be a list, tuple, or string."
            )
        allowed = {"sha256", "sha384", "sha512"}
        normalized = []
        for algo in value:
            algo = str(algo).lower()
            if algo not in allowed:
                raise ImproperlyConfigured(
                    "The COMPRESS_SRI_HASHES setting only supports %s."
                    % ", ".join(sorted(allowed))
                )
            normalized.append(algo)
        return tuple(normalized)

    def _configure_sri_crossorigin(self, value):
        if value in (None, ""):
            return None
        return str(value)

    def _configure_backends(self, value):
        if not isinstance(value, dict):
            raise ImproperlyConfigured("COMPRESS_BACKENDS must be a dictionary.")
        return value


# Singleton settings instance
settings = CompressorSettings()


def _register_defaults():
    """
    Register compressor defaults into Django's settings.

    This mimics AppConf behavior where default values are set on Django's
    global settings object, allowing code to access COMPRESS_* settings
    via django.conf.settings directly.

    Each setting goes through the configure_* method if one exists.
    """
    # Guard against unconfigured Django settings
    try:
        configured = django_settings.configured
    except Exception:
        return

    if not configured:
        return

    for key, default in CompressorSettings._defaults.items():
        full_name = f"COMPRESS_{key}"
        if not hasattr(django_settings, full_name):
            # Skip callable defaults - they need to be evaluated lazily
            # (e.g., JINJA2_GET_ENVIRONMENT depends on template engine state)
            if callable(default):
                continue

            # Apply any transformation via the settings singleton
            # This ensures configure_* methods are applied
            try:
                value = getattr(settings, key)
            except Exception:
                # Some settings (like ROOT, URL) require other settings to be defined
                # Skip these - they will be validated on first access
                continue
            setattr(django_settings, full_name, value)


# Register defaults on module import (will be a no-op if settings aren't configured yet)
_register_defaults()
