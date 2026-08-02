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
            "ASSETS['JINJA2_GET_ENVIRONMENT'] may "
            "need to be defined in settings".format(alias)
        )
    except ImportError:
        return None


class AssetsSettings:
    """
    Lazy settings accessor for dj-assets.

    Reads from ``django.conf.settings.ASSETS`` and falls back to the defaults
    below. Any attribute not in the assets settings is delegated to Django's
    global settings object, so ``settings.STATIC_URL`` continues to work.
    """

    _defaults = {
        # Main switch
        "ENABLED": lambda: not django_settings.DEBUG,
        # Allows changing verbosity from the settings.
        "VERBOSE": False,
        # GET variable that disables compressor e.g. "nocompress"
        "DEBUG_TOGGLE": None,
        # Enable CSS/JS minification via the optional minify extra.
        "MINIFY": False,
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
                    "dj_assets.filters.minify.CssFilter",
                ],
            },
            "js": {
                "BACKEND": "dj_assets.backends.filters.FiltersBackend",
                "FILTERS": [
                    "dj_assets.filters.minify.JsFilter",
                ],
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
        # Placeholder used instead of ASSETS["URL"] during offline compression.
        # Affects manifest file contents only.
        "URL_PLACEHOLDER": "/__compressor_url_placeholder__/",
        # Returns the Jinja2 environment to use in offline compression.
        "JINJA2_GET_ENVIRONMENT": _default_jinja2_get_environment,
    }

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        try:
            configured = django_settings.configured
        except Exception:
            configured = False

        if not configured:
            raise AttributeError(name)

        # Delegate to Django settings for anything that isn't an assets setting.
        if name not in self._defaults:
            return getattr(django_settings, name)

        user_assets = getattr(django_settings, "ASSETS", None) or {}
        if not isinstance(user_assets, dict):
            raise ImproperlyConfigured("The ASSETS setting must be a dictionary.")

        if name in user_assets:
            value = user_assets[name]
        else:
            default = self._defaults[name]
            value = default() if callable(default) else default

        # Deep merge BACKENDS so users can override one kind without copying
        # the entire default dictionary.
        if name == "BACKENDS" and isinstance(value, dict):
            value = self._merge_backends(value)

        configure_method = getattr(self, f"_configure_{name.lower()}", None)
        if configure_method:
            value = configure_method(value)

        return value

    def _merge_backends(self, user_backends):
        default_backends = self._defaults["BACKENDS"]
        merged = {}
        for kind in set(default_backends) | set(user_backends):
            if kind in user_backends and kind in default_backends:
                default_kind = default_backends[kind]
                user_kind = user_backends[kind]
                merged[kind] = {**default_kind, **user_kind}
                if "FILTERS" in default_kind and "FILTERS" not in user_kind:
                    merged[kind]["FILTERS"] = list(default_kind["FILTERS"])
            elif kind in user_backends:
                merged[kind] = user_backends[kind]
            else:
                merged[kind] = default_backends[kind]
        return merged

    def __setattr__(self, name, value):
        if name.startswith("_"):
            object.__setattr__(self, name, value)
            return

        if name not in self._defaults:
            object.__setattr__(self, name, value)
            return

        user_assets = getattr(django_settings, "ASSETS", None)
        if user_assets is None:
            user_assets = {}
            setattr(django_settings, "ASSETS", user_assets)
        user_assets[name] = value

    def __delattr__(self, name):
        if name.startswith("_"):
            object.__delattr__(self, name)
            return

        user_assets = getattr(django_settings, "ASSETS", None)
        if user_assets and name in user_assets:
            del user_assets[name]
            return

        raise AttributeError(name)

    def _configure_root(self, value):
        """Uses Django's STATIC_ROOT by default."""
        if value is None:
            value = django_settings.STATIC_ROOT
        if value is None:
            raise ImproperlyConfigured(
                "ASSETS['ROOT'] defaults to STATIC_ROOT, please define either"
            )
        return os.path.normcase(os.path.abspath(value))

    def _configure_url(self, value):
        """Uses Django's STATIC_URL by default."""
        if value is None:
            value = django_settings.STATIC_URL
        if not value.endswith("/"):
            raise ImproperlyConfigured(
                "URL settings (e.g. ASSETS['URL']) must have a trailing slash"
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
                "The ASSETS['PRECOMPILERS'] setting "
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
                "The ASSETS['SRI_HASHES'] setting must be a list, tuple, or string."
            )
        allowed = {"sha256", "sha384", "sha512"}
        normalized = []
        for algo in value:
            algo = str(algo).lower()
            if algo not in allowed:
                raise ImproperlyConfigured(
                    "The ASSETS['SRI_HASHES'] setting only supports %s."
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
            raise ImproperlyConfigured("ASSETS['BACKENDS'] must be a dictionary.")
        return value


# Singleton settings instance
settings = AssetsSettings()
