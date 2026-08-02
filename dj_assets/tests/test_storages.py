import os
import sys
import unittest

from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.core.files.storage.base import Storage
from django.test import TestCase
from django.test.utils import override_settings
from django.utils.functional import LazyObject

from dj_assets import storage
from dj_assets.conf import settings
from dj_assets.css import CssCompressor
from dj_assets.tests.test_base import css_tag
from dj_assets.tests.test_templatetags import render


class GzipStorage(LazyObject):
    def _setup(self):
        self._wrapped = storages.create_storage(
            {"BACKEND": "dj_assets.storage.GzipCompressorFileStorage"}
        )


if sys.version_info >= (3, 14):
    from compression import zstd

    class ZstdStorage(LazyObject):
        def _setup(self):
            self._wrapped = storages.create_storage(
                {"BACKEND": "dj_assets.storage.ZstdCompressorFileStorage"}
            )


class DummyPathNotImplementedStorage(Storage):
    """
    A dummy storage backend that mimics a remote storage that does not implement
    `.path()` e.g. `storages.backends.s3.S3Storage`.
    """

    def exists(self, name):
        return True

    def path(self, name):
        raise NotImplementedError


@override_settings(COMPRESS_ENABLED=True)
class StorageTestCase(TestCase):
    def setUp(self):
        self.default_storage = storage.default_storage
        storage.default_storage = GzipStorage()

    def tearDown(self):
        storage.default_storage = self.default_storage

    def test_gzip_storage(self):
        storage.default_storage.save("test.txt", ContentFile("yeah yeah"))
        self.assertTrue(
            os.path.exists(os.path.join(settings.COMPRESS_ROOT, "test.txt"))
        )
        self.assertTrue(
            os.path.exists(os.path.join(settings.COMPRESS_ROOT, "test.txt.gz"))
        )

    @unittest.skipUnless(sys.version_info >= (3, 14), "Requires Python 3.14+")
    def test_zstd_storage(self):
        payload = ",".join([str(i) for i in range(1000)]).encode()
        zstd_storage = ZstdStorage()
        zstd_storage.save("test_zstd.txt", ContentFile(payload))
        self.assertTrue(
            os.path.exists(os.path.join(settings.COMPRESS_ROOT, "test_zstd.txt"))
        )
        self.assertTrue(
            os.path.exists(os.path.join(settings.COMPRESS_ROOT, "test_zstd.txt.zst"))
        )
        with open(os.path.join(settings.COMPRESS_ROOT, "test_zstd.txt.zst"), "rb") as f:
            decompressed_data = zstd.decompress(f.read())
        self.assertEqual(payload, decompressed_data)

    def test_css_tag_with_storage(self):
        template = """{% load compress %}{% compress css %}
        <link rel="stylesheet" href="{{ STATIC_URL }}css/one.css" type="text/css">
        <style type="text/css">p { border:5px solid white;}</style>
        <link rel="stylesheet" href="{{ STATIC_URL }}css/two.css" type="text/css">
        {% endcompress %}
        """
        context = {"STATIC_URL": settings.COMPRESS_URL}
        out = css_tag("/static/CACHE/css/output.aca9bcd16bee.css")
        self.assertEqual(out, render(template, context))

    def test_duplicate_save_overwrites_same_file(self):
        filename1 = self.default_storage.save("test.txt", ContentFile("yeah yeah"))
        filename2 = self.default_storage.save("test.txt", ContentFile("yeah yeah"))
        self.assertEqual(filename1, filename2)
        self.assertNotIn("_", filename2)

    def test_offline_manifest_storage(self):
        storage.default_offline_manifest_storage.save(
            "test.txt", ContentFile("yeah yeah")
        )
        self.assertTrue(
            os.path.exists(os.path.join(settings.COMPRESS_ROOT, "CACHE", "test.txt"))
        )
        # Check that the file is stored at the same default location as before
        # the new manifest storage.
        self.assertTrue(self.default_storage.exists(os.path.join("CACHE", "test.txt")))


class CompressorFileNameTestCase(TestCase):
    @override_settings(
        COMPRESS_ENABLED=True,
        DEBUG=False,
        COMPRESS_STORAGE=(
            "dj_assets.tests.test_storages.DummyPathNotImplementedStorage"
        ),
    )
    def test_storage_without_path_fallback(self):
        """
        Remote storages not implementing path need a fallback to a private
        instance of CompressorFileStorage. This must not be dependent on
        project settings.
        """
        old_default_storage = storage.default_storage
        storage.default_storage = storage.DefaultStorage()

        css = '<link rel="stylesheet" href="/static/css/one.css" type="text/css" />'
        compressor = CssCompressor("css", css)
        try:
            # Remote storage would raise NotImplementedError if fallback is
            # unsuccessful.
            compressor.get_filename("css/one.css")
        finally:
            storage.default_storage = old_default_storage
