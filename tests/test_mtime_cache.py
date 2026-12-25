import fnmatch
import io
import os

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from dj_cinch.conf import settings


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
        return [f"--ignore={pattern}" for pattern in self.exclusion_patterns]

    def _expected_count(self):
        """Count files the same way ``mtime_cache`` does."""
        default_ignore_patterns = ["CVS", ".*", "*~"]
        ignore_patterns = self.exclusion_patterns + default_ignore_patterns
        count = 0
        for root, dirs, files in os.walk(settings.ROOT):
            for dir_ in list(dirs):
                if any(fnmatch.fnmatchcase(dir_, pattern) for pattern in ignore_patterns):
                    dirs.remove(dir_)
            for filename in files:
                common = "".join(root.split(settings.ROOT))
                common = common.removeprefix(os.sep)
                path = os.path.join(common, filename)
                if any(fnmatch.fnmatchcase(path, pattern) for pattern in ignore_patterns):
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
        self.assertIn(f"Deleted mtimes of {expected} files from the cache.", output)
        self.assertIn(f"Added mtimes of {expected} files to cache.", output)

    def test_handle_clean(self):
        out = io.StringIO()
        expected = self._expected_count()
        with self.settings(CACHES={}):
            call_command("mtime_cache", "--clean", *self.default_ignore(), stdout=out)
        output = out.getvalue()
        self.assertIn(f"Deleted mtimes of {expected} files from the cache.", output)
        self.assertNotIn("Added mtimes of", output)
