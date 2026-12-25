from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
from importlib import import_module
from typing import Any, Generator
from urllib.request import url2pathname

from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.template.loader import render_to_string
from django.utils.functional import Promise, cached_property
from django.utils.module_loading import import_string
from django.utils.safestring import mark_safe

from dj_cinch import __version__
from dj_cinch.backends.base import BaseCompressorBackend, Source
from dj_cinch.cache import (
    cache,
    get_cachekey,
    get_hexdigest,
    get_mtimes,
    source_files_cache,
)
from dj_cinch.conf import settings
from dj_cinch.exceptions import (
    CompressorError,
    FilterDoesNotExist,
    UncompressableFileError,
)
from dj_cinch.filters import CachedCommandInputFilter
from dj_cinch.offline.workers import current_workers, waiting
from dj_cinch.parser.html_parser import HtmlParser
from dj_cinch.signals import post_compress
from dj_cinch.storage import compressor_file_storage
from dj_cinch.utils import get_mod_func, staticfiles

# Some constants for nicer handling.
SOURCE_HUNK, SOURCE_FILE = "inline", "file"
METHOD_INPUT, METHOD_OUTPUT = "input", "output"

# The last configuration of each kind and its JSON, for the cache key
_configurations: dict[str, tuple[list[Any], str]] = {}


def is_importable(precompiler: str) -> bool:
    """
    Return True for the path of a filter class, and False for a command.
    """
    try:
        import_module(get_mod_func(precompiler)[0])
    except (ImportError, TypeError):
        return False
    return True


class Compressor:
    """
    Base compressor object to be subclassed for content type
    depending implementations details.
    """

    output_mimetypes: set[str] = set()

    def __init__(
        self,
        resource_kind: str,
        content: str | None = None,
        output_prefix: str | None = None,
        context: dict[str, Any] | None = None,
        filters: list[str] | None = None,
        log: Any | None = None,
        verbosity: int = 1,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        self.resource_kind = resource_kind

        # Load Backend
        backend_conf = settings.BACKENDS.get(resource_kind)
        if not backend_conf:
            raise ImproperlyConfigured(
                f"No DJ_CINCH['BACKENDS'] defined for '{resource_kind}'"
            )

        backend_options = backend_conf.get("OPTIONS", backend_conf).copy()
        # If filters passed explicitly (legacy support), override options
        if filters:
            backend_options["FILTERS"] = filters

        self.backend_conf = [backend_conf["BACKEND"], backend_options]

        if output_prefix is None:
            self.output_prefix = resource_kind
        else:
            self.output_prefix = output_prefix
        self.content = content or ""  # rendered contents of {% compress %} tag
        self.output_dir = settings.OUTPUT_DIR.strip("/")
        self.charset = settings.DEFAULT_CHARSET
        self.split_content: list[tuple[str, Any, Any, Any]] = []
        self.context = context or {}
        self.extra_context: dict[str, Any] = {}
        self.precompiler_mimetypes = dict(settings.PRECOMPILERS)
        self.finders = staticfiles.finders
        self._storage = None
        self.log = log
        self.verbosity = verbosity
        # PROTOTYPE: files that the backend read, shared with the subnodes
        self.dependencies: set[str] = set()

    @cached_property
    def backend(self) -> BaseCompressorBackend:
        # Not needed if the output is in the cache
        backend, options = self.backend_conf
        return import_string(backend)(options=options)

    def copy(self, **kwargs: Any) -> Compressor:
        keywords: dict[str, Any] = dict(
            content=self.content,
            context=self.context,
            output_prefix=self.output_prefix,
            # filters=self.filters,  # No longer passing filters directly
        )
        keywords.update(kwargs)
        node = self.__class__(self.resource_kind, **keywords)
        node.dependencies = self.dependencies
        return node

    @cached_property
    def storage(self) -> Any:
        from dj_cinch.storage import default_storage

        return default_storage

    def split_contents(self) -> list[tuple[str, Any, Any, Any]]:
        """
        To be implemented in a subclass, should return an
        iterable with four values: kind, value, basename, element
        """
        raise NotImplementedError

    def get_template_name(self, mode: str) -> str:
        """
        Returns the template path for the given mode.
        """
        try:
            template = getattr(self, "template_name_%s" % mode)
            if template:
                return template
        except AttributeError:
            pass
        return "dj_cinch/%s_%s.html" % (self.resource_kind, mode)

    def get_basename(self, url: str) -> str:
        """
        Takes full path to a static file (eg. "/static/css/style.css") and
        returns path with storage's base url removed (eg. "css/style.css").
        """
        try:
            base_url = self.storage.base_url
        except AttributeError:
            base_url = settings.URL

        # Cast ``base_url`` to a string to allow it to be
        # a string-alike object to e.g. add ``SCRIPT_NAME``
        # WSGI param as a *path prefix* to the output URL.
        # See https://code.djangoproject.com/ticket/25598.
        base_url = str(base_url)

        if not url.startswith(base_url):
            raise UncompressableFileError(
                "'%s' isn't accessible via "
                "DJ_CINCH['URL'] ('%s') and can't be "
                "compressed" % (url, base_url)
            )
        basename = url.replace(base_url, "", 1)
        # drop the querystring, which is used for non-compressed cache-busting.
        return basename.split("?", 1)[0]

    def get_filepath(self, content: str, basename: str | None = None) -> str:
        """
        Returns file path for an output file based on contents.

        Returned path is relative to compressor storage's base url, for
        example "CACHE/css/58a8c0714e59.css".

        When `basename` argument is provided then file name (without extension)
        will be used as a part of returned file name, for example:

        get_filepath(content, "my_file.css") -> 'CACHE/css/my_file.58a8c0714e59.css'
        """
        parts = []
        if basename:
            filename = os.path.split(basename)[1]
            parts.append(os.path.splitext(filename)[0])
        parts.extend([get_hexdigest(content, 12), self.resource_kind])
        return os.path.join(self.output_dir, self.output_prefix, ".".join(parts))

    def get_filename(self, basename: str) -> str:
        """
        Returns full path to a file, for example:

        get_filename('css/one.css') -> '/full/path/to/static/css/one.css'
        """
        filename = None
        # First try finding the file using the storage class.
        # This is skipped in DEBUG mode as files might be outdated in
        # compressor's final destination (DJ_CINCH['ROOT']) during development
        if not settings.DEBUG:
            try:
                # call path first so remote storages don't make it to exists,
                # which would cause network I/O
                if self.log and self.verbosity >= 2:
                    self.log.write("Looking for '{}' in storage\n".format(basename))
                filename = self.storage.path(basename)
                if not self.storage.exists(basename):
                    filename = None
            except NotImplementedError:
                # remote storages don't implement path, access the file locally
                if self.log and self.verbosity >= 2:
                    self.log.write(
                        "Remote storages don't implement path, looking for the file locally\n"
                    )
                if compressor_file_storage.exists(basename):
                    filename = compressor_file_storage.path(basename)
        # secondly try to find it with staticfiles
        if not filename and self.finders:
            if self.log and self.verbosity >= 2:
                if not settings.DEBUG:
                    self.log.write(
                        "'{}' was not found in storage, using static finders\n".format(
                            basename
                        )
                    )
                else:
                    self.log.write(
                        "DEBUG mode: using static finders for '{}\n".format(basename)
                    )
            filename = self.finders.find(url2pathname(basename))
        if filename:
            return filename
        # or just raise an exception as the last resort
        raise UncompressableFileError(
            "'%s' could not be found in the DJ_CINCH['ROOT'] '%s'%s"
            % (
                basename,
                settings.ROOT,
                self.finders and " or with staticfiles." or ".",
            )
        )

    def get_filecontent(self, filename: str, charset: str) -> str:
        """
        Reads file contents using given `charset` and returns it as text.
        """
        if charset == "utf-8":
            # Removes BOM
            charset = "utf-8-sig"
        # Keep line endings as they are: changing them would change the output hash.
        with open(filename, encoding=charset, newline="") as fd:
            try:
                return fd.read()
            except IOError as e:
                raise UncompressableFileError(
                    "IOError while processing '%s': %s" % (filename, e)
                )
            except UnicodeDecodeError as e:
                raise UncompressableFileError(
                    "UnicodeDecodeError while "
                    "processing '%s' with "
                    "charset %s: %s" % (filename, charset, e)
                )

    @cached_property
    def parser(self) -> Any:
        return HtmlParser(self.content)

    @cached_property
    def mtimes(self) -> list[str]:
        filenames = source_files_cache.get(
            (type(self), self.storage, get_hexdigest(self.content)),
            self.get_source_files,
        )
        try:
            mtimes = get_mtimes(filenames)
        except FileNotFoundError:
            # A file was moved or deleted after it was remembered
            source_files_cache.clear()
            mtimes = get_mtimes(self.get_source_files())
        return [str(mtime) for mtime in mtimes]

    def get_source_files(self) -> list[str]:
        return [
            value
            for kind, value, basename, elem in self.split_contents()
            if kind == SOURCE_FILE
        ] + self.known_dependencies()

    # PROTOTYPE of ADR 0014, from here to get_block_output()

    @property
    def takes_blocks(self) -> bool:
        return getattr(self.backend, "compress_block", None) is not None

    @property
    def dependencies_key(self) -> str:
        return get_cachekey(
            "dependencies.%s"
            % get_hexdigest(json.dumps([self.content, self.configuration]))
        )

    def known_dependencies(self) -> list[str]:
        if not self.takes_blocks:
            return []
        found = cache.get(self.dependencies_key) or []
        return [path for path in found if os.path.exists(path)]

    def remember_dependencies(self) -> bool:
        """
        Store what the backend read. Returns True if the cache key changed.
        """
        if not self.dependencies:
            return False
        cache.set(
            self.dependencies_key, sorted(self.dependencies), settings.REBUILD_TIMEOUT
        )
        source_files_cache.clear()
        for name in ("mtimes", "cachekey"):
            self.__dict__.pop(name, None)
        return True

    def get_block_output(self, mode: str, forced: bool, basename: str | None) -> str:
        sources = []
        for kind, value, name, elem in self.split_contents():
            attrs = self.parser.elem_attribs(elem)
            charset = attrs.get("charset") or self.charset
            path = value if kind == SOURCE_FILE else None
            if path:
                value = self.get_filecontent(path, charset)
            sources.append(Source(value, path, name, dict(attrs), charset))
        output = self.backend.compress_block(sources, resource_kind=self.resource_kind)
        self.dependencies.update(map(os.path.abspath, output.dependencies))
        if mode == "inline" and output.files:
            raise CompressorError("A block with extra files can't be inline")
        folder = os.path.join(self.output_dir, self.output_prefix)
        for name, content in output.files.items():
            self.save_file(os.path.join(folder, name), content, forced)
        content = output.content
        if output.source_map and mode != "inline":
            # The map is named after its own content. Its name is in the comment, so
            # the name and SRI hash of the output change if only the map does.
            name = "%s.%s.map" % (
                get_hexdigest(output.source_map, 12),
                self.resource_kind,
            )
            self.save_file(os.path.join(folder, name), output.source_map, forced)
            comment = "/*# %s */" if self.resource_kind == "css" else "//# %s"
            content = "%s\n%s\n" % (
                content.rstrip(),
                comment % f"sourceMappingURL={name}",
            )
        return self.handle_output(mode, content, forced, basename)

    def save_file(self, name: str, content: str | bytes, forced: bool) -> None:
        if isinstance(content, str):
            content = content.encode(self.charset)
        if forced or not self.storage.exists(name):
            self.storage.save(name, ContentFile(content))

    @cached_property
    def cachekey(self) -> str:
        """
        The content plus everything else that changes the output, so an upgrade
        or a changed setting doesn't return the old output.
        """
        return get_hexdigest(
            json.dumps([self.content, self.mtimes, self.configuration]), 12
        )

    @property
    def configuration(self) -> str:
        """
        Every setting that changes the output, as JSON. It is the same for every
        block until a setting changes.
        """
        values = [
            __version__,
            self.backend_conf,
            settings.PRECOMPILERS,
            settings.CSS_HASHING_METHOD,
            settings.SRI_HASHES,
            settings.SRI_CROSSORIGIN,
            settings.OUTPUT_DIR,
            settings.STORAGE,
            settings.STORAGE_ALIAS,
            str(settings.URL),
        ]
        known = _configurations.get(self.resource_kind)
        if known is None or known[0] != values:
            dumped = json.dumps(values, default=self._cachekey_value, skipkeys=True)
            known = _configurations[self.resource_kind] = (values, dumped)
        return known[1]

    @staticmethod
    def _cachekey_value(value: Any) -> Any:
        """
        Convert an option that isn't plain data. Its repr isn't used, because it
        could contain a memory address, which differs in every process.
        """
        if isinstance(value, (set, frozenset)):
            return sorted(value, key=str)
        if isinstance(value, (os.PathLike, Promise)):
            return str(value)
        named = value if hasattr(value, "__qualname__") else type(value)
        return f"{named.__module__}.{named.__qualname__}"

    def hunks(self, forced: bool = False) -> Generator[str, None, None]:
        """
        The heart of content parsing, iterates over the
        list of split contents and looks at its kind
        to decide what to do with it. Should yield a
        bunch of precompiled and/or rendered hunks.
        """
        enabled = settings.ENABLED or forced

        for kind, value, basename, elem in self.split_contents():
            precompiled = False
            attribs = self.parser.elem_attribs(elem)
            charset = attribs.get("charset", self.charset)
            options: dict[str, Any] = {
                "method": METHOD_INPUT,
                "elem": elem,
                "kind": kind,
                "resource_kind": self.resource_kind,
                "basename": basename,
                "charset": charset,
            }

            if kind == SOURCE_FILE:
                options = dict(options, filename=value)
                value = self.get_filecontent(value, charset)

            if self.precompiler_mimetypes:
                precompiled, value = self.precompile(value, **options)

            if enabled:
                yield self.backend.compress(value, **options)
            elif precompiled:
                # If precompiled but compression disabled, we might still want to run some filters?
                # The old code ran filters that had `run_with_compression_disabled = True`.
                # This is tricky with the new backend.
                # We can assume the backend handles this logic if we pass a flag or just call it?
                # Or we explicitly ask the backend if it wants to run?
                # For FiltersBackend, it needs to check run_with_compression_disabled.
                # Let's pass 'compression_enabled=False' to backend?
                # Or just rely on the backend to know?
                # The old code did:
                # for filter_cls in self.cached_filters:
                #    if filter_cls.run_with_compression_disabled:
                #        value = self.filter(value, [filter_cls], **options)

                # We can call compress even if disabled, but tell it?
                # Or just trust the backend configuration?
                # Since enabled=False here, we are in the elif.
                # Let's call compress with disabled flag.
                options["compression_enabled"] = False
                value = self.backend.compress(value, **options)
                yield self.handle_output(kind, value, forced=True, basename=basename)
            else:
                yield self.parser.elem_str(elem)

    def filter_output(self, content: str) -> str:
        """
        Passes the concatenated content to the 'output' methods
        of the compressor filters.
        """
        return self.backend.compress(
            content, method=METHOD_OUTPUT, resource_kind=self.resource_kind
        )

    def filter_input(self, forced: bool = False) -> list[str]:
        """
        Passes each hunk (file or code) to the 'input' methods
        of the compressor filters.
        """
        content = []
        for hunk in self.hunks(forced):
            content.append(hunk)
        return content

    def precompile(
        self,
        content: str,
        kind: str | None = None,
        elem: Any = None,
        filename: str | None = None,
        charset: str | None = None,
        **kwargs: Any,
    ) -> tuple[bool, str]:
        """
        Processes file using a pre compiler.

        This is the place where files like coffee script are processed.
        """
        if not kind:
            return False, content
        attrs = self.parser.elem_attribs(elem)
        mimetype = attrs.get("type", None)
        if mimetype is None:
            return False, content

        filter_or_command = self.precompiler_mimetypes.get(mimetype)
        if filter_or_command is None:
            if mimetype in self.output_mimetypes:
                return False, content
            raise CompressorError(
                "Couldn't find any precompiler in "
                "DJ_CINCH['PRECOMPILERS'] setting for "
                "mimetype '%s'." % mimetype
            )

        mod_name, cls_name = get_mod_func(filter_or_command)
        try:
            mod = import_module(mod_name)
        except (ImportError, TypeError):
            filter = self.command_filter(content, mimetype, filename, charset)
            return True, filter.input(**kwargs)
        try:
            precompiler_class = getattr(mod, cls_name)
        except AttributeError:
            raise FilterDoesNotExist('Could not find "%s".' % filter_or_command)
        filter = precompiler_class(
            content,
            attrs=attrs,
            filter_type=self.resource_kind,
            charset=charset,
            filename=filename,
        )
        return True, filter.input(**kwargs)

    def command_filter(
        self, content: str, mimetype: str, filename: str | None, charset: str | None
    ) -> CachedCommandInputFilter:
        return CachedCommandInputFilter(
            content=content,
            filter_type=self.resource_kind,
            filename=filename,
            charset=charset,
            command=self.precompiler_mimetypes[mimetype],
            mimetype=mimetype,
        )

    def start_commands(self) -> None:
        """
        Start the precompilers of every file, so they don't wait for each other.
        """
        if current_workers() is None or self.takes_blocks:
            return
        for kind, value, basename, elem in self.split_content:
            attribs = self.parser.elem_attribs(elem)
            mimetype = attribs.get("type")
            command = self.precompiler_mimetypes.get(mimetype)
            if command is None or is_importable(command):
                continue
            charset = attribs.get("charset", self.charset)
            filename = None
            if kind == SOURCE_FILE:
                filename, value = value, self.get_filecontent(value, charset)
            self.command_filter(value, mimetype, filename, charset).start()

    def output(
        self, mode: str = "file", forced: bool = False, basename: str | None = None
    ) -> str:
        """
        The general output method, override in subclass if you need to do
        any custom modification. Calls other mode specific methods or simply
        returns the content directly.
        """
        if self.takes_blocks:
            return self.get_block_output(mode, forced or not settings.ENABLED, basename)
        output = "\n".join(self.filter_input(forced))

        if not output:
            return ""

        if settings.ENABLED or forced:
            filtered_output = self.filter_output(output)
            return self.handle_output(mode, filtered_output, forced, basename)

        return output

    def handle_output(
        self,
        mode: str,
        content: str,
        forced: bool,
        basename: str | None = None,
    ) -> str:
        # Then check for the appropriate output method and call it
        output_func = getattr(self, "output_%s" % mode, None)
        if callable(output_func):
            return output_func(mode, content, forced, basename)
        # Total failure, raise a general exception
        raise CompressorError("Couldn't find output method for mode '%s'" % mode)

    def output_file(
        self,
        mode: str,
        content: str,
        forced: bool = False,
        basename: str | None = None,
    ) -> str:
        """
        The output method that saves the content to a file and renders
        the appropriate template with the file's URL.
        """
        new_filepath = self.get_filepath(content, basename=basename)
        # A local file is written too quickly for another thread to be of use
        is_local = isinstance(self.storage, FileSystemStorage)
        with contextlib.nullcontext() if is_local else waiting():
            if forced or not self.storage.exists(new_filepath):
                self.storage.save(
                    new_filepath, ContentFile(content.encode(self.charset))
                )
        url = mark_safe(self.storage.url(new_filepath))
        context = {
            "url": url,
        }
        integrity = self.get_integrity(content)
        if integrity:
            context["integrity"] = integrity
            crossorigin = settings.SRI_CROSSORIGIN
            if crossorigin:
                context["crossorigin"] = crossorigin
        return self.render_output(mode, context)

    def output_inline(
        self,
        mode: str,
        content: str,
        forced: bool = False,
        basename: str | None = None,
    ) -> str:
        """
        The output method that directly returns the content for inline
        display.
        """
        return self.render_output(mode, {"content": content})

    def output_preload(
        self,
        mode: str,
        content: str,
        forced: bool = False,
        basename: str | None = None,
    ) -> str:
        """
        The output method that returns <link> with rel="preload" and
        proper href attribute for given file.
        """
        return self.output_file(mode, content, forced, basename)

    def render_output(self, mode: str, context: dict[str, Any] | None = None) -> str:
        """
        Renders the compressor output with the appropriate template for
        the given mode and template context.
        """
        # Just in case someone renders the compressor outside
        # the usual template rendering cycle
        if "compressed" not in self.context:
            self.context["compressed"] = {}

        self.context["compressed"].update(context or {})
        self.context["compressed"].update(self.extra_context)

        if hasattr(self.context, "flatten"):
            # Passing Contexts to Template.render is deprecated since Django 1.8.
            final_context = self.context.flatten()
        else:
            final_context = self.context

        post_compress.send(
            sender=self.__class__,
            type=self.resource_kind,
            mode=mode,
            context=final_context,
        )
        template_name = self.get_template_name(mode)
        return render_to_string(template_name, context=final_context)

    def get_integrity(self, content: str) -> str:
        """
        Returns the Subresource Integrity (SRI) string for the given content.
        """
        hashes = settings.SRI_HASHES
        if not hashes:
            return ""
        content_bytes = content.encode(self.charset)
        integrity_parts = []
        for algo in hashes:
            digest = hashlib.new(algo, content_bytes).digest()
            encoded = base64.b64encode(digest).decode("ascii")
            integrity_parts.append("%s-%s" % (algo, encoded))
        return " ".join(integrity_parts)
