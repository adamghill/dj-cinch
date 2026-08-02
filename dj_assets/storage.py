import gzip
import os
import sys
import time
from datetime import datetime
from urllib.parse import urljoin

from django.core.files.storage import FileSystemStorage, InvalidStorageError, storages
from django.utils.functional import LazyObject, SimpleLazyObject

from dj_assets.conf import settings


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
    Standard file system storage for files handled by django-dj_assets.

    The defaults for ``location`` and ``base_url`` are ``COMPRESS_ROOT`` and
    ``COMPRESS_URL``.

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

    def save(self, filename, content):
        temp_filename = super().save(filename, content)
        # If a file already exists  in the target location, FileSystemStorage
        # will generate an unique filename and save content there instead.
        # When that happens, we move the file to the intended location using
        # os.replace() (which is an atomic operation):
        if temp_filename != filename:
            os.replace(self.path(temp_filename), self.path(filename))

        return filename


compressor_file_storage = SimpleLazyObject(
    lambda: storages.create_storage(
        {"BACKEND": "dj_assets.storage.CompressorFileStorage"}
    )
)


class GzipCompressorFileStorage(CompressorFileStorage):
    """
    File system storage that stores gzipped files in addition to the usual files.
    """

    def save(self, filename, content):
        filename = super().save(filename, content)
        orig_path = self.path(filename)
        compressed_path = "%s.gz" % orig_path

        with open(orig_path, "rb") as f_in, open(compressed_path, "wb") as f_out:
            with gzip.GzipFile(fileobj=f_out, mode="wb") as gz_out:
                gz_out.write(f_in.read())

        # Ensure the file timestamps match.
        # os.stat() returns nanosecond resolution on Linux, but os.utime()
        # only sets microsecond resolution.  Set times on both files to
        # ensure they are equal.
        stamp = time.time()
        os.utime(orig_path, (stamp, stamp))
        os.utime(compressed_path, (stamp, stamp))

        return filename


if sys.version_info >= (3, 14):
    from compression import zstd

    class ZstdCompressorFileStorage(CompressorFileStorage):
        """
        File system storage that stores zstd-compressed files in addition to the usual files.

        Requires Python 3.14+ (uses stdlib compression.zstd module).
        """

        def save(self, filename, content):
            filename = super().save(filename, content)
            orig_path = self.path(filename)
            compressed_path = f"{orig_path}.zst"

            with open(orig_path, "rb") as f_in:
                with open(compressed_path, "wb") as f_out:
                    f_out.write(zstd.compress(f_in.read()))

            # Ensure the file timestamps match.
            stamp = time.time()
            os.utime(orig_path, (stamp, stamp))
            os.utime(compressed_path, (stamp, stamp))

            return filename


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
