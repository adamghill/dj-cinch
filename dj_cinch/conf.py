import os
from typing import Any

from django.conf import settings as django_settings
from django.core.exceptions import ImproperlyConfigured
from django.core.signals import setting_changed


class CinchSettings:
    """
    Lazy settings accessor for dj-cinch.

    Reads from ``django.conf.settings.DJ_CINCH`` and falls back to the defaults
    below. A value is kept in the instance's ``__dict__`` after its first use, so
    ``__getattr__`` isn't called for it again until a setting changes.

    Any attribute not in the dj-cinch settings is delegated to Django's
    global settings object, so ``settings.STATIC_URL`` continues to work.
    """

    _defaults: dict[str, Any] = {
        # Main switch
        "ENABLED": lambda: not django_settings.DEBUG,
        # GET variable that disables compressor e.g. "nocompress"
        "DEBUG_TOGGLE": None,
        "OUTPUT_DIR": "CACHE",
        "STORAGE_ALIAS": "dj_cinch",
        "STORAGE": "dj_cinch.storage.CompressorFileStorage",
        "URL": None,
        "ROOT": None,
        "BACKENDS": {
            "css": {
                "BACKEND": "dj_cinch.backends.filters.FiltersBackend",
                "FILTERS": [
                    "dj_cinch.filters.css_default.CssAbsoluteFilter",
                ],
            },
            "js": {
                "BACKEND": "dj_cinch.backends.filters.FiltersBackend",
                "FILTERS": [],
            },
        },
        "CSS_HASHING_METHOD": "mtime",
        "PRECOMPILERS": (),
        "CACHEABLE_PRECOMPILERS": (),
        # stop an external command that takes longer; None waits forever
        "COMMAND_TIMEOUT": 60,  # seconds
        # Subresource Integrity (SRI) settings for compiled assets.
        "SRI_HASHES": (),
        "SRI_CROSSORIGIN": None,
        # the cache backend to use
        "CACHE_BACKEND": None,
        # the dotted path to the function that creates the cache key
        "CACHE_KEY_FUNCTION": "dj_cinch.cache.simple_cachekey",
        # rebuilds the cache every 30 days if nothing has changed.
        "REBUILD_TIMEOUT": 60 * 60 * 24 * 30,  # 30 days
        # the upper bound on how long any compression should take to be generated
        # (used against dog piling, should be a lot smaller than REBUILD_TIMEOUT)
        "MINT_DELAY": 30,  # seconds
        # check for file changes only after a delay
        "MTIME_DELAY": 10,  # seconds
        # enables the offline cache -- also filled by the compress command
        "OFFLINE": False,
        # The context to be used when compressing the files "offline"
        "OFFLINE_CONTEXT": {},
        # The number of blocks to compress at the same time when "offline". By default
        # 4, plus one for each block that waits for a command or remote storage,
        # up to the number of CPUs.
        "OFFLINE_WORKERS": None,
        # The name of the manifest file (e.g. filename.ext)
        "OFFLINE_MANIFEST": "manifest.json",
        "OFFLINE_MANIFEST_STORAGE_ALIAS": "dj_cinch-offline",
        "OFFLINE_MANIFEST_STORAGE": "dj_cinch.storage.OfflineManifestFileStorage",
        # Placeholder used instead of DJ_CINCH["URL"] during offline compression.
        # Affects manifest file contents only.
        "URL_PLACEHOLDER": "/__cinch_url_placeholder__/",
        # Sets WHITENOISE_IMMUTABLE_FILE_TEST when Django starts, if the project doesn't
        "WHITENOISE": True,
    }

    def __init__(self):
        setting_changed.connect(self._clear_cache)

    def _clear_cache(self, **kwargs):
        for name in self._defaults:
            self.__dict__.pop(name, None)

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)

        try:
            configured = django_settings.configured
        except Exception:  # noqa: BLE001 - a broken settings module counts as not configured
            configured = False

        if not configured:
            raise AttributeError(name)

        # Delegate to Django settings for anything that isn't a dj-cinch setting.
        if name not in self._defaults:
            return getattr(django_settings, name)

        user_settings = getattr(django_settings, "DJ_CINCH", None) or {}
        if not isinstance(user_settings, dict):
            raise ImproperlyConfigured("The DJ_CINCH setting must be a dictionary.")

        cacheable = True
        if name in user_settings:
            value = user_settings[name]
        else:
            value = self._defaults[name]
            if callable(value):
                # It follows a Django setting, which can change without a signal:
                # Django's test runner assigns DEBUG directly.
                cacheable = False
                value = value()

        # Deep merge BACKENDS so users can override one kind without copying
        # the entire default dictionary.
        if name == "BACKENDS" and isinstance(value, dict):
            value = self._merge_backends(value)

        configure_method = getattr(self, f"_configure_{name.lower()}", None)
        if configure_method:
            value = configure_method(value)

        if cacheable:
            self.__dict__[name] = value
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

        user_settings = getattr(django_settings, "DJ_CINCH", None)
        if user_settings is None:
            user_settings = {}
            django_settings.DJ_CINCH = user_settings
        user_settings[name] = value
        self.__dict__.pop(name, None)

    def __delattr__(self, name):
        if name.startswith("_"):
            object.__delattr__(self, name)
            return

        user_settings = getattr(django_settings, "DJ_CINCH", None)
        if user_settings and name in user_settings:
            del user_settings[name]
            self.__dict__.pop(name, None)
            return

        raise AttributeError(name)

    def _configure_root(self, value):
        """Uses Django's STATIC_ROOT by default."""
        if value is None:
            value = django_settings.STATIC_ROOT
        if value is None:
            raise ImproperlyConfigured(
                "DJ_CINCH['ROOT'] defaults to STATIC_ROOT, please define either"
            )
        return os.path.normcase(os.path.abspath(value))

    def _configure_url(self, value):
        """Uses Django's STATIC_URL by default."""
        if value is None:
            value = django_settings.STATIC_URL
        if not value.endswith("/"):
            raise ImproperlyConfigured(
                "URL settings (e.g. DJ_CINCH['URL']) must have a trailing slash"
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
                "The DJ_CINCH['PRECOMPILERS'] setting "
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
                "The DJ_CINCH['SRI_HASHES'] setting must be a list, tuple, or string."
            )
        allowed = {"sha256", "sha384", "sha512"}
        normalized = []
        for algo in (str(name).lower() for name in value):
            if algo not in allowed:
                raise ImproperlyConfigured(
                    "The DJ_CINCH['SRI_HASHES'] setting only supports {}.".format(
                        ", ".join(sorted(allowed))
                    )
                )
            normalized.append(algo)
        return tuple(normalized)

    def _configure_sri_crossorigin(self, value):
        if value in (None, ""):
            return None
        return str(value)

    def _configure_backends(self, value):
        if not isinstance(value, dict):
            raise ImproperlyConfigured("DJ_CINCH['BACKENDS'] must be a dictionary.")
        return value


# Singleton settings instance
settings = CinchSettings()
