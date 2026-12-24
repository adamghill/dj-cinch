import json
import hashlib
import os
import socket
import time
from functools import lru_cache
from importlib import import_module

from django.core.cache import caches
from django.core.files.base import ContentFile
from django.core.signals import setting_changed
from django.utils.encoding import force_str, smart_bytes
from django.utils.functional import SimpleLazyObject

from dj_cinch.conf import settings
from dj_cinch.storage import default_offline_manifest_storage
from dj_cinch.utils import get_mod_func
from dj_cinch.utils.nonce import hide_nonce

_cachekey_func = None


def get_hexdigest(plaintext, length=None):
    digest = hashlib.sha256(smart_bytes(plaintext)).hexdigest()
    if length:
        return digest[:length]
    return digest


def simple_cachekey(key):
    return "dj_cinch.%s" % force_str(key)


def socket_cachekey(key):
    return "dj_cinch.%s.%s" % (socket.gethostname(), force_str(key))


def get_cachekey(*args, **kwargs):
    global _cachekey_func
    if _cachekey_func is None:
        try:
            mod_name, func_name = get_mod_func(settings.CACHE_KEY_FUNCTION)
            _cachekey_func = getattr(import_module(mod_name), func_name)
        except (AttributeError, ImportError, TypeError) as e:
            raise ImportError(
                "Couldn't import cache key function %s: %s"
                % (settings.CACHE_KEY_FUNCTION, e)
            )
    return _cachekey_func(*args, **kwargs)


def get_mtime_cachekey(filename):
    return get_cachekey("mtime.%s" % get_hexdigest(filename))


def get_offline_hexdigest(render_template_string, kind, mode, name=None):
    """
    Return the offline manifest key of a compress block: its rendered content
    plus the tag arguments, because each of them changes the output.
    """
    # Make the hexdigest determination independent of STATIC_URL and the nonce
    content, _ = hide_nonce(render_template_string)
    # Cast ``settings.STATIC_URL`` to a string to allow it to be
    # a string-alike object to e.g. add ``SCRIPT_NAME`` WSGI param
    # as a *path prefix* to the output URL.
    # See https://code.djangoproject.com/ticket/25598.
    return _get_offline_hexdigest(content, kind, mode, name, str(settings.STATIC_URL))


# The same blocks are rendered on every page.
@lru_cache(maxsize=1024)
def _get_offline_hexdigest(content, kind, mode, name, static_url):
    content = content.replace(static_url, "")
    return get_hexdigest(json.dumps([kind, mode, name, content]))


_offline_manifest = None


def get_offline_manifest():
    global _offline_manifest
    if _offline_manifest is None:
        filename = settings.OFFLINE_MANIFEST
        if default_offline_manifest_storage.exists(filename):
            with default_offline_manifest_storage.open(filename) as fp:
                _offline_manifest = json.loads(fp.read().decode("utf8"))
        else:
            _offline_manifest = {}
    return _offline_manifest


def flush_offline_manifest():
    global _offline_manifest
    _offline_manifest = None


def write_offline_manifest(manifest):
    content = json.dumps(manifest, indent=2).encode("utf8")
    default_offline_manifest_storage.save(
        settings.OFFLINE_MANIFEST, ContentFile(content)
    )
    flush_offline_manifest()


def get_templatetag_cachekey(compressor, mode, kind, name=None):
    key = "templatetag.%s.%s.%s" % (compressor.cachekey, mode, kind)
    if name:
        # A name can have characters that aren't allowed in a cache key
        key = "%s.%s" % (key, get_hexdigest(name, 12))
    return get_cachekey(key)


def get_mtime(filename):
    if settings.MTIME_DELAY:
        key = get_mtime_cachekey(filename)
        mtime = cache.get(key)
        if mtime is None:
            mtime = os.path.getmtime(filename)
            cache.set(key, mtime, settings.MTIME_DELAY)
        return mtime
    return os.path.getmtime(filename)


def get_mtimes(filenames):
    """
    Return the mtime of each file, in order, with one call to the cache.
    """
    if not settings.MTIME_DELAY or len(filenames) < 2:
        return [get_mtime(filename) for filename in filenames]
    keys = {filename: get_mtime_cachekey(filename) for filename in filenames}
    mtimes = cache.get_many(keys.values())
    missing = {
        key: os.path.getmtime(filename)
        for filename, key in keys.items()
        if key not in mtimes
    }
    if missing:
        cache.set_many(missing, settings.MTIME_DELAY)
        mtimes.update(missing)
    return [mtimes[keys[filename]] for filename in filenames]


class SourceFilesCache:
    """
    Remembers for a few seconds which files a block refers to. Finding them means
    parsing the HTML and checking the disk, for every render of a cached page.
    """

    max_age = 10  # seconds
    max_entries = 1024

    def __init__(self):
        self._entries = {}
        setting_changed.connect(self.clear)

    def clear(self, **kwargs):
        self._entries = {}

    def get(self, key, find):
        # In development, a file can move to another folder at any time.
        max_age = 0 if settings.DEBUG else min(settings.MTIME_DELAY or 0, self.max_age)
        if not max_age:
            return find()
        now = time.monotonic()
        entry = self._entries.get(key)
        if entry is not None and now < entry[0]:
            return entry[1]
        filenames = find()
        if len(self._entries) >= self.max_entries:
            self.clear()
        self._entries[key] = (now + max_age, filenames)
        return filenames


source_files_cache = SourceFilesCache()


def get_hashed_mtime(filename, length=12):
    try:
        mtime = str(int(get_mtime(filename)))
    except OSError:
        return None
    return get_hexdigest(mtime, length)


def get_hashed_content(filename, length=12):
    # should we make sure that file is utf-8 encoded?
    with open(filename, "rb") as file:
        return get_hexdigest(file.read(), length)


def get_precompiler_cachekey(command, contents):
    return hashlib.sha1(
        smart_bytes("precompiler.%s.%s" % (command, contents))
    ).hexdigest()


def cache_get(key):
    packed_val = cache.get(key)
    if packed_val is None:
        return None
    val, refresh_time, refreshed = packed_val
    if (time.time() > refresh_time) and not refreshed:
        # Store the stale value while the cache
        # revalidates for another MINT_DELAY seconds.
        cache_set(key, val, refreshed=True, timeout=settings.MINT_DELAY)
        return None
    return val


def cache_set(key, val, refreshed=False, timeout=None):
    if timeout is None:
        timeout = settings.REBUILD_TIMEOUT
    refresh_time = timeout + time.time()
    real_timeout = timeout + settings.MINT_DELAY
    packed_val = (val, refresh_time, refreshed)
    return cache.set(key, packed_val, real_timeout)


cache = SimpleLazyObject(lambda: caches[settings.CACHE_BACKEND])
