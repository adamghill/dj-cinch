import fnmatch
import io
import os

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from dj_assets.conf import settings


class TestMtimeCacheCommand(TestCase):
    # FIXME: add actual tests, improve the existing ones.

    exclusion_patterns = [
        "*CACHE*",
        "*custom*",
        "*066cd253eada.js",
        "*d728fc7f9301.js",
        "*8a0fed36c317.js",
        "test.txt*",
        "*.br",
        "*.gz",
        "*.zst",
        "*test_zstd*",
        "*a3fe9e69140d.js*",
    ]

    def default_ignore(self):
        return ["--ignore=%s" % pattern for pattern in self.exclusion_patterns]

    def _expected_count(self):
        """Count files the same way ``mtime_cache`` does."""
        default_ignore_patterns = ["CVS", ".*", "*~"]
        ignore_patterns = self.exclusion_patterns + default_ignore_patterns
        count = 0
        for root, dirs, files in os.walk(settings.COMPRESS_ROOT):
            for dir_ in list(dirs):
                if any(
                    fnmatch.fnmatchcase(dir_, pattern) for pattern in ignore_patterns
                ):
                    dirs.remove(dir_)
            for filename in files:
                common = "".join(root.split(settings.COMPRESS_ROOT))
                if common.startswith(os.sep):
                    common = common[len(os.sep) :]
                path = os.path.join(common, filename)
                if any(
                    fnmatch.fnmatchcase(path, pattern) for pattern in ignore_patterns
                ):
                    continue
                count += 1
        return count

    def test_handle_no_args(self):
        with self.assertRaises(CommandError):
            call_command("mtime_cache")

    def test_handle_add(self):
        out = io.StringIO()
        expected = self._expected_count()
        with self.settings(CACHES={}):
            call_command("mtime_cache", "--add", *self.default_ignore(), stdout=out)
        output = out.getvalue()
        self.assertIn("Deleted mtimes of %d files from the cache." % expected, output)
        self.assertIn("Added mtimes of %d files to cache." % expected, output)

    def test_handle_clean(self):
        out = io.StringIO()
        expected = self._expected_count()
        with self.settings(CACHES={}):
            call_command("mtime_cache", "--clean", *self.default_ignore(), stdout=out)
        output = out.getvalue()
        self.assertIn("Deleted mtimes of %d files from the cache." % expected, output)
        self.assertNotIn("Added mtimes of", output)
