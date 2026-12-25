import contextlib
import gzip
import os
import sys
import time
import uuid
from datetime import datetime
from urllib.parse import urljoin

from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, InvalidStorageError, storages
from django.utils.functional import LazyObject, SimpleLazyObject

from dj_cinch.conf import settings


def get_storage(alias=None, storage_class=None):
    alias = alias or settings.STORAGE_ALIAS
    storage_class = storage_class or settings.STORAGE

    try:
        return storages[alias]
    except InvalidStorageError:
        storages.backends[alias] = {"BACKEND": storage_class}
        return storages[alias]


class CompressorFileStorage(FileSystemStorage):
    """
    Standard file system storage for files handled by dj-cinch.

    The defaults for ``location`` and ``base_url`` are ``DJ_CINCH['ROOT']`` and
    ``DJ_CINCH['URL']``.

    """

    def __init__(self, location=None, base_url=None, *args, **kwargs):
        if location is None:
            location = settings.ROOT
        if base_url is None:
            base_url = settings.URL
        super().__init__(location, base_url, *args, **kwargs)

    @property
    def base_url(self):
        return settings.URL

    @base_url.setter
    def base_url(self, value):
        pass

    @property
    def location(self):
        return settings.ROOT

    @location.setter
    def location(self, value):
        pass

    def accessed_time(self, name):
        return datetime.fromtimestamp(os.path.getatime(self.path(name)))

    def created_time(self, name):
        return datetime.fromtimestamp(os.path.getctime(self.path(name)))

    def modified_time(self, name):
        return datetime.fromtimestamp(os.path.getmtime(self.path(name)))

    # ty: ignore[incompatible-method-override] - django-compressor's signature
    def save(self, filename, content):
        # An existing file is never written again, because its name contains a hash
        # of its content. So it must not be visible before it is complete: write it
        # under another name, then move it with os.replace(), which is atomic.
        temp_filename = f"{filename}.{uuid.uuid4().hex}.tmp"
        try:
            temp_filename = super().save(temp_filename, content)
            os.replace(self.path(temp_filename), self.path(filename))
        except BaseException:
            with contextlib.suppress(OSError):
                os.remove(self.path(temp_filename))
            raise

        return filename

    def save_with_copy(self, filename, content, suffix, compress):
        """
        Save the file and a compressed copy of it, with the same timestamps.
        """
        data = content.read()
        if isinstance(data, str):
            data = data.encode()
        # The copy goes first: if the file exists, its copy has to exist too.
        copy = CompressorFileStorage.save(self, f"{filename}{suffix}", ContentFile(compress(data)))
        filename = CompressorFileStorage.save(self, filename, ContentFile(data))

        # os.stat() returns nanosecond resolution on Linux, but os.utime()
        # only sets microsecond resolution.  Set times on both files to
        # ensure they are equal.
        stamp = time.time()
        os.utime(self.path(filename), (stamp, stamp))
        os.utime(self.path(copy), (stamp, stamp))

        return filename


compressor_file_storage = SimpleLazyObject(
    lambda: storages.create_storage({"BACKEND": "dj_cinch.storage.CompressorFileStorage"})
)


class GzipCompressorFileStorage(CompressorFileStorage):
    """
    File system storage that stores gzipped files in addition to the usual files.
    """

    def save(self, filename, content):
        return self.save_with_copy(filename, content, ".gz", gzip.compress)


if sys.version_info >= (3, 14):
    from compression import zstd

    class ZstdCompressorFileStorage(CompressorFileStorage):
        """
        File system storage that stores zstd-compressed files in addition to the usual files.

        Requires Python 3.14+ (uses stdlib compression.zstd module).
        """

        def save(self, filename, content):
            return self.save_with_copy(filename, content, ".zst", zstd.compress)


class DefaultStorage(LazyObject):
    def _setup(self):
        self._wrapped = get_storage()


default_storage = DefaultStorage()


class OfflineManifestFileStorage(CompressorFileStorage):
    def __init__(self, location=None, base_url=None, *args, **kwargs):
        if location is None:
            location = os.path.join(settings.ROOT, settings.OUTPUT_DIR)
        if base_url is None:
            base_url = urljoin(settings.URL, settings.OUTPUT_DIR)
        super().__init__(location, base_url, *args, **kwargs)

    @property
    def base_url(self):
        return urljoin(settings.URL, settings.OUTPUT_DIR)

    @base_url.setter
    def base_url(self, value):
        pass

    @property
    def location(self):
        return os.path.join(settings.ROOT, settings.OUTPUT_DIR)

    @location.setter
    def location(self, value):
        pass


class DefaultOfflineManifestStorage(LazyObject):
    def _setup(self):
        self._wrapped = get_storage(
            alias=settings.OFFLINE_MANIFEST_STORAGE_ALIAS,
            storage_class=settings.OFFLINE_MANIFEST_STORAGE,
        )


default_offline_manifest_storage = DefaultOfflineManifestStorage()
