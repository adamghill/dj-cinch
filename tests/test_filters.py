import io
import json
import os
import shlex
import sys
import tempfile
import time
from collections import defaultdict
from unittest import mock

from dj_cinch.conf import settings
from django.test import TestCase, override_settings
from django.utils.encoding import smart_str

from dj_cinch.cache import cache, get_hashed_content, get_hashed_mtime
from dj_cinch.css import CssCompressor
from dj_cinch.exceptions import FilterError
from dj_cinch.filters import (
    CachedCommandInputFilter,
    CommandInputFilter,
    CompilerFilter,
)
from dj_cinch.filters.css_default import CssAbsoluteFilter, CssRelativeFilter
from tests.test_base import test_dir


def blankdict(*args, **kwargs):
    return defaultdict(lambda: "", *args, **kwargs)


@override_settings(DJ_CINCH={"CACHEABLE_PRECOMPILERS": ("text/css",)})
class PrecompilerTestCase(TestCase):
    CHARSET = "utf-8"

    def setUp(self):
        self.test_precompiler = os.path.join(test_dir, "precompiler.py")
        self.setup_infile()
        self.cached_precompiler_args = dict(
            content=self.content,
            charset=self.CHARSET,
            filename=self.filename,
            mimetype="text/css",
        )

    def setup_infile(self, filename="static/css/one.css"):
        self.filename = os.path.join(test_dir, filename)
        with io.open(self.filename, encoding=self.CHARSET) as file:
            self.content = file.read()

    def test_precompiler_dict_options(self):
        command = "%s %s {option}" % (sys.executable, self.test_precompiler)
        option = (
            "option",
            "option",
        )
        CommandInputFilter.options = dict([option])
        compiler = CommandInputFilter(
            content=self.content,
            filename=self.filename,
            charset=self.CHARSET,
            command=command,
        )
        self.assertIn(option, compiler.options)

    def test_precompiler_infile_outfile(self):
        command = "%s %s -f {infile} -o {outfile}" % (
            sys.executable,
            self.test_precompiler,
        )
        compiler = CommandInputFilter(
            content=self.content,
            filename=self.filename,
            charset=self.CHARSET,
            command=command,
        )
        self.assertEqual("body { color:#990; }", compiler.input())

    def test_precompiler_infile_with_spaces(self):
        self.setup_infile("static/css/filename with spaces.css")
        command = "%s %s -f {infile} -o {outfile}" % (
            sys.executable,
            self.test_precompiler,
        )
        compiler = CommandInputFilter(
            content=self.content,
            filename=self.filename,
            charset=self.CHARSET,
            command=command,
        )
        self.assertEqual("body { color:#424242; }", compiler.input())

    def test_precompiler_infile_stdout(self):
        command = "%s %s -f {infile}" % (sys.executable, self.test_precompiler)
        compiler = CommandInputFilter(
            content=self.content, filename=None, charset=None, command=command
        )
        self.assertEqual("body { color:#990; }%s" % os.linesep, compiler.input())

    def test_precompiler_stdin_outfile(self):
        command = "%s %s -o {outfile}" % (sys.executable, self.test_precompiler)
        compiler = CommandInputFilter(
            content=self.content, filename=None, charset=None, command=command
        )
        self.assertEqual("body { color:#990; }", compiler.input())

    def test_precompiler_stdin_stdout(self):
        command = "%s %s" % (sys.executable, self.test_precompiler)
        compiler = CommandInputFilter(
            content=self.content, filename=None, charset=None, command=command
        )
        self.assertEqual("body { color:#990; }%s" % os.linesep, compiler.input())

    def test_precompiler_stdin_stdout_filename(self):
        command = "%s %s" % (sys.executable, self.test_precompiler)
        compiler = CommandInputFilter(
            content=self.content,
            filename=self.filename,
            charset=self.CHARSET,
            command=command,
        )
        self.assertEqual("body { color:#990; }%s" % os.linesep, compiler.input())

    def test_precompiler_output_unicode(self):
        command = "%s %s" % (sys.executable, self.test_precompiler)
        compiler = CommandInputFilter(
            content=self.content, filename=self.filename, command=command
        )
        self.assertEqual(type(compiler.input()), str)

    def test_precompiler_cache(self):
        # The cache may already have data in it depending on the order the tests are
        # run, so start by clearing it:
        cache.clear()
        command = "%s %s -f {infile} -o {outfile}" % (
            sys.executable,
            self.test_precompiler,
        )
        compiler = CachedCommandInputFilter(
            command=command, **self.cached_precompiler_args
        )
        self.assertEqual("body { color:#990; }", compiler.input())
        # We tell whether the precompiler actually ran by inspecting compiler.infile. If not None, the compiler had to
        # write the input out to the file for the external command. If None, it was in the cache and thus skipped.
        self.assertIsNotNone(compiler.infile)  # Not cached

        compiler = CachedCommandInputFilter(
            command=command, **self.cached_precompiler_args
        )
        self.assertEqual("body { color:#990; }", compiler.input())
        self.assertIsNone(compiler.infile)  # Cached

        self.cached_precompiler_args["content"] += (
            " "  # Invalidate cache by slightly changing content
        )
        compiler = CachedCommandInputFilter(
            command=command, **self.cached_precompiler_args
        )
        self.assertEqual("body { color:#990; }", compiler.input())
        self.assertIsNotNone(compiler.infile)  # Not cached

    @mock.patch("django.core.cache.backends.locmem.LocMemCache.get")
    def test_precompiler_cache_issue750(self, mock_cache):
        # emulate memcached and return string
        mock_cache.side_effect = lambda key: str("body { color:#990; }")
        command = "%s %s -f {infile} -o {outfile}" % (
            sys.executable,
            self.test_precompiler,
        )
        compiler = CachedCommandInputFilter(
            command=command, **self.cached_precompiler_args
        )
        self.assertEqual("body { color:#990; }", compiler.input())
        self.assertEqual(
            type(compiler.input()), type(smart_str("body { color:#990; }"))
        )

    def test_precompiler_not_cacheable(self):
        command = "%s %s -f {infile} -o {outfile}" % (
            sys.executable,
            self.test_precompiler,
        )
        self.cached_precompiler_args["mimetype"] = "text/different"
        compiler = CachedCommandInputFilter(
            command=command, **self.cached_precompiler_args
        )
        self.assertEqual("body { color:#990; }", compiler.input())
        self.assertIsNotNone(compiler.infile)  # Not cached

        compiler = CachedCommandInputFilter(
            command=command, **self.cached_precompiler_args
        )
        self.assertEqual("body { color:#990; }", compiler.input())
        self.assertIsNotNone(compiler.infile)  # Not cached

    def test_precompiler_caches_empty_files(self):
        command = "%s %s -f {infile} -o {outfile}" % (
            sys.executable,
            self.test_precompiler,
        )
        compiler = CachedCommandInputFilter(
            command=command, **self.cached_precompiler_args
        )
        self.assertEqual("body { color:#990; }", compiler.input())

        cache.set(compiler.get_cache_key(), "")
        compiler = CachedCommandInputFilter(
            command=command, **self.cached_precompiler_args
        )
        self.assertEqual("", compiler.input())


class CommandInputFilterSecurityTests(TestCase):
    def test_shell_false_prevents_command_injection_from_filename(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix="; touch pwned", delete=False
        ) as infile:
            infile.write("body { background: red; }")
            infile_name = infile.name

        command = "%s %s -f {infile}" % (
            sys.executable,
            os.path.join(test_dir, "precompiler.py"),
        )
        try:
            compiler = CommandInputFilter(
                content="",
                filename=infile_name,
                charset="utf-8",
                command=command,
            )
            self.assertEqual("body { color: red; }%s" % os.linesep, compiler.input())
            self.assertFalse(os.path.exists("pwned"))
        finally:
            os.unlink(infile_name)

    def test_shell_false_rejects_embedded_placeholders(self):
        compiler = CommandInputFilter(
            content="",
            filename=None,
            charset="utf-8",
            command="echo {infile}.bak",
        )
        with self.assertRaises(FilterError):
            compiler.input()

    def test_command_that_hangs_is_stopped(self):
        class ShellFilter(CommandInputFilter):
            shell = True

        sleep = '%s -c "import time; time.sleep(30)"' % sys.executable
        for filter_class, command in (
            (CommandInputFilter, sleep),
            # The shell starts a second process, which has to be stopped too
            (ShellFilter, f"{sleep}; true"),
        ):
            with (
                self.subTest(filter_class.__name__),
                override_settings(DJ_CINCH={"COMMAND_TIMEOUT": 0.2}),
            ):
                start = time.monotonic()
                with self.assertRaisesMessage(FilterError, "COMMAND_TIMEOUT"):
                    filter_class("content", command=command).input()
                self.assertLess(time.monotonic() - start, 10)

    @mock.patch.object(CommandInputFilter, "shell", True)
    def test_shell_true_still_executes_command(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".css", delete=False
        ) as infile:
            infile.write("body { background: red; }")
            infile_name = infile.name

        outfile = tempfile.NamedTemporaryFile(mode="w", delete=False)
        outfile.close()
        try:
            compiler = CommandInputFilter(
                content="",
                filename=infile_name,
                charset="utf-8",
                command="cat {infile} > {outfile}",
            )
            self.assertEqual("body { background: red; }", compiler.input())
        finally:
            os.unlink(infile_name)
            os.unlink(outfile.name)


@override_settings(DJ_CINCH={"ENABLED": True, "URL": "/static/"})
class CompilerFilterTests(TestCase):
    def get_arguments(self, command, options, **kwargs):
        """
        Return the arguments that the command gets.
        """
        script = "import json, sys; print(json.dumps(sys.argv[1:]))"
        ported_filter = type(
            "PortedFilter",
            (CompilerFilter,),
            {
                "command": "{python} -c {script} " + command,
                "options": (
                    ("python", shlex.quote(sys.executable)),
                    ("script", shlex.quote(script)),
                    *options,
                ),
            },
        )
        return json.loads(ported_filter("", charset="utf-8", **kwargs).input())

    def test_splits_options(self):
        self.assertEqual(
            self.get_arguments(
                "{args} {plugins} -",
                (("args", " "), ("plugins", "--use autoprefixer --use 'a b' ")),
            ),
            ["--use", "autoprefixer", "--use", "a b", "-"],
        )

    def test_keeps_file_names_whole(self):
        with tempfile.TemporaryDirectory() as directory:
            filename = os.path.join(directory, "a b; $(touch pwned).css")
            with open(filename, "w"):
                pass
            self.assertEqual(
                self.get_arguments("{infile} {filename}", (), filename=filename),
                [filename, filename],
            )
        self.assertFalse(os.path.exists("pwned"))

    def test_does_not_run_a_shell(self):
        self.assertEqual(
            self.get_arguments("{args}", (("args", "$(touch pwned) ; *"),)),
            ["$(touch", "pwned)", ";", "*"],
        )
        self.assertFalse(os.path.exists("pwned"))

    def test_command_input_filter_keeps_options_whole(self):
        class Filter(CommandInputFilter):
            command = "tool {args}"

        self.assertEqual(
            Filter("")._build_argv({"args": "--use autoprefixer"}),
            ["tool", "--use autoprefixer"],
        )


class CssAbsolutizingTestCase(TestCase):
    hashing_method = "mtime"
    hashing_func = staticmethod(get_hashed_mtime)
    template = (
        "p { background: url('%(url)simg/python.png%(query)s%(hash)s%(frag)s') }"
        "p { filter: Alpha(src='%(url)simg/python.png%(query)s%(hash)s%(frag)s') }"
    )
    filter_class = CssAbsoluteFilter
    backend_conf = {
        "css": {
            "BACKEND": "dj_cinch.backends.filters.FiltersBackend",
            "FILTERS": ["dj_cinch.filters.css_default.CssAbsoluteFilter"],
        }
    }

    @property
    def expected_url_prefix(self):
        return settings.URL

    def setUp(self):
        self._old_backends = getattr(settings, "BACKENDS", None)
        self._old_hashing = getattr(settings, "CSS_HASHING_METHOD", None)

        filter_path = f"{self.filter_class.__module__}.{self.filter_class.__name__}"
        settings.BACKENDS = {
            "css": {
                "BACKEND": "dj_cinch.backends.filters.FiltersBackend",
                "FILTERS": [filter_path],
            }
        }
        settings.CSS_HASHING_METHOD = self.hashing_method

    def tearDown(self):
        if self._old_backends:
            settings.BACKENDS = self._old_backends
        else:
            if hasattr(settings, "BACKENDS"):
                del settings.BACKENDS

        if self._old_hashing:
            settings.CSS_HASHING_METHOD = self._old_hashing
        else:
            if hasattr(settings, "CSS_HASHING_METHOD"):
                del settings.CSS_HASHING_METHOD

    @override_settings(DJ_CINCH={"CSS_HASHING_METHOD": None})
    def test_css_no_hash(self):
        filename = os.path.join(settings.ROOT, "css/url/test.css")
        content = self.template % blankdict(url="../../")
        params = blankdict(
            {
                "url": self.expected_url_prefix,
            }
        )
        output = self.template % params
        filter = self.filter_class(content)
        self.assertEqual(
            output, filter.input(filename=filename, basename="css/url/test.css")
        )

    def test_css_absolute_filter(self):
        filename = os.path.join(settings.ROOT, "css/url/test.css")
        imagefilename = os.path.join(settings.ROOT, "img/python.png")
        content = self.template % blankdict(url="../../")
        params = blankdict(
            {
                "url": self.expected_url_prefix,
                "hash": "?" + self.hashing_func(imagefilename),
            }
        )
        output = self.template % params
        filter = self.filter_class(content)
        self.assertEqual(
            output, filter.input(filename=filename, basename="css/url/test.css")
        )

    def test_css_absolute_filter_url_fragment(self):
        filename = os.path.join(settings.ROOT, "css/url/test.css")
        imagefilename = os.path.join(settings.ROOT, "img/python.png")
        content = self.template % blankdict(url="../../", frag="#foo")
        params = blankdict(
            {
                "url": self.expected_url_prefix,
                "hash": "?" + self.hashing_func(imagefilename),
                "frag": "#foo",
            }
        )
        output = self.template % params
        filter = self.filter_class(content)
        self.assertEqual(
            output, filter.input(filename=filename, basename="css/url/test.css")
        )

    def test_css_absolute_filter_only_url_fragment(self):
        filename = os.path.join(settings.ROOT, "css/url/test.css")
        content = "p { background: url('#foo') }"
        filter = self.filter_class(content)
        self.assertEqual(
            content, filter.input(filename=filename, basename="css/url/test.css")
        )

    def test_css_absolute_filter_only_url_fragment_wrap_double_quotes(self):
        filename = os.path.join(settings.ROOT, "css/url/test.css")
        content = 'p { background: url("#foo") }'
        filter = self.filter_class(content)
        self.assertEqual(
            content, filter.input(filename=filename, basename="css/url/test.css")
        )

    def test_css_absolute_filter_querystring(self):
        filename = os.path.join(settings.ROOT, "css/url/test.css")
        imagefilename = os.path.join(settings.ROOT, "img/python.png")
        content = self.template % blankdict(url="../../", query="?foo")
        params = blankdict(
            {
                "url": self.expected_url_prefix,
                "query": "?foo",
                "hash": "&" + self.hashing_func(imagefilename),
            }
        )
        output = self.template % params
        filter = self.filter_class(content)
        self.assertEqual(
            output, filter.input(filename=filename, basename="css/url/test.css")
        )

    def test_css_absolute_filter_https(self):
        with self.settings(
            DJ_CINCH={
                "URL": "https://static.example.com/",
                "CSS_HASHING_METHOD": settings.CSS_HASHING_METHOD,
            }
        ):
            self.test_css_absolute_filter()

    def test_css_absolute_filter_relative_path(self):
        filename = os.path.join(
            settings.TEST_DIR,
            "whatever",
            "..",
            "static",
            "whatever/../css/url/test.css",
        )
        imagefilename = os.path.join(settings.ROOT, "img/python.png")
        content = self.template % blankdict(url="../../")
        params = blankdict(
            {
                "url": self.expected_url_prefix,
                "hash": "?" + self.hashing_func(imagefilename),
            }
        )
        output = self.template % params
        filter = self.filter_class(content)
        self.assertEqual(
            output, filter.input(filename=filename, basename="css/url/test.css")
        )

    def test_css_absolute_filter_filename_outside_compress_root(self):
        filename = "/foo/bar/baz/test.css"
        content = self.template % blankdict(url="../qux/")
        params = blankdict(
            {
                "url": self.expected_url_prefix + "bar/qux/",
            }
        )
        output = self.template % params
        filter = self.filter_class(content)
        self.assertEqual(
            output, filter.input(filename=filename, basename="bar/baz/test.css")
        )

    def test_css_hunks(self):
        hash_python_png = self.hashing_func(
            os.path.join(settings.ROOT, "img/python.png")
        )
        hash_add_png = self.hashing_func(os.path.join(settings.ROOT, "img/add.png"))

        css1 = """\
p { background: url('%(compress_url)simg/python.png?%(hash)s'); }
p { background: url(%(compress_url)simg/python.png?%(hash)s); }
p { background: url(%(compress_url)simg/python.png?%(hash)s); }
p { background: url('%(compress_url)simg/python.png?%(hash)s'); }
p { filter: progid:DXImageTransform.Microsoft.AlphaImageLoader(src='%(compress_url)simg/python.png?%(hash)s'); }
""" % dict(compress_url=self.expected_url_prefix, hash=hash_python_png)

        css2 = """\
p { background: url('%(compress_url)simg/add.png?%(hash)s'); }
p { background: url(%(compress_url)simg/add.png?%(hash)s); }
p { background: url(%(compress_url)simg/add.png?%(hash)s); }
p { background: url('%(compress_url)simg/add.png?%(hash)s'); }
p { filter: progid:DXImageTransform.Microsoft.AlphaImageLoader(src='%(compress_url)simg/add.png?%(hash)s'); }
""" % dict(compress_url=self.expected_url_prefix, hash=hash_add_png)

        css = """
        <link rel="stylesheet" href="%(compress_url)scss/url/url1.css" type="text/css">
        <link rel="stylesheet" href="%(compress_url)scss/url/2/url2.css" type="text/css">
        """ % dict(compress_url=settings.URL)
        css_node = CssCompressor("css", css)

        self.assertEqual([css1, css2], list(css_node.hunks()))

    def test_symlink_has_the_hash_of_its_target(self):
        with tempfile.TemporaryDirectory() as folder:
            target, link = os.path.join(folder, "a.png"), os.path.join(folder, "b.png")
            with open(target, "wb") as f:
                f.write(b"png")
            os.utime(target, (1000, 1000))
            os.symlink(target, link)
            self.assertEqual(self.hashing_func(link), self.hashing_func(target))

    def test_repeated_url_is_resolved_once_per_file(self):
        filename = os.path.join(settings.ROOT, "css/url/test.css")
        content = self.template % blankdict(url="../../")
        filter = self.filter_class(content * 3)
        with mock.patch.object(
            filter, "guess_filename", wraps=filter.guess_filename
        ) as guess_filename:
            output = filter.input(filename=filename, basename="css/url/test.css")
            self.assertEqual(guess_filename.call_count, 1)
            # The same URL means another file when the CSS is in another folder
            other = filter.input(filename=filename, basename="css/test.css")
            self.assertEqual(guess_filename.call_count, 2)
        single = self.filter_class(content)
        self.assertEqual(
            output, single.input(filename=filename, basename="css/url/test.css") * 3
        )
        self.assertNotEqual(output, other)

    def test_guess_filename(self):
        url = "%s/img/python.png" % settings.URL.rstrip("/")
        path = os.path.join(settings.ROOT, "img/python.png")
        content = "p { background: url('%s') }" % url
        filter = self.filter_class(content)
        self.assertEqual(path, filter.guess_filename(url))

    def test_filenames_with_space(self):
        filename = os.path.join(settings.ROOT, "css/url/test.css")
        imagefilename = os.path.join(settings.ROOT, "img/add with spaces.png")

        template = "p { background: url('%(url)simg/add with spaces.png%(query)s%(hash)s%(frag)s') }"

        content = template % blankdict(url="../../")
        params = blankdict(
            {
                "url": self.expected_url_prefix,
                "hash": "?" + self.hashing_func(imagefilename),
            }
        )
        output = template % params
        filter = self.filter_class(content)
        self.assertEqual(
            output, filter.input(filename=filename, basename="css/url/test.css")
        )

    def test_does_not_change_nested_urls(self):
        css = """body { background-image: url("data:image/svg+xml;utf8,<svg><rect fill='url(%23gradient)'/></svg>");}"""
        filter = self.filter_class(css, filename="doesntmatter")
        self.assertEqual(
            css, filter.input(filename="doesntmatter", basename="doesntmatter")
        )

    def test_does_not_change_quotes_in_src(self):
        filename = os.path.join(settings.ROOT, "css/url/test.css")
        hash_add_png = self.hashing_func(os.path.join(settings.ROOT, "img/add.png"))
        css = """p { filter: Alpha(src="/img/add.png%(hash)s") }"""
        filter = self.filter_class(css % dict(hash=""))
        expected = css % dict(hash="?" + hash_add_png)
        self.assertEqual(
            expected, filter.input(filename=filename, basename="css/url/test.css")
        )


@override_settings(DJ_CINCH={"URL": "http://static.example.com/"})
class CssAbsolutizingTestCaseWithDifferentURL(CssAbsolutizingTestCase):
    pass


class CssAbsolutizingTestCaseWithHash(CssAbsolutizingTestCase):
    hashing_method = "content"
    hashing_func = staticmethod(get_hashed_content)


@override_settings(
    DJ_CINCH={
        "ENABLED": True,
        "URL": "/static/",
        "FILTERS": {"css": ["dj_cinch.filters.css_default.CssRelativeFilter"]},
    }
)
class CssRelativizingTestCase(CssAbsolutizingTestCase):
    filter_class = CssRelativeFilter
    expected_url_prefix = "../../"

    @override_settings(
        DJ_CINCH={"CSS_HASHING_METHOD": None, "OUTPUT_DIR": "CACHE/in/depth"}
    )
    def test_nested_cache_dir(self):
        filename = os.path.join(settings.ROOT, "css/url/test.css")
        content = self.template % blankdict(url="../../")
        params = blankdict(
            {
                "url": "../../../../",
            }
        )
        output = self.template % params
        filter = self.filter_class(content)
        self.assertEqual(
            output, filter.input(filename=filename, basename="css/url/test.css")
        )
