# flake8: noqa
import io
import multiprocessing
import os
import sys
import concurrent.futures
from threading import Lock

from collections import OrderedDict
from fnmatch import fnmatch
from importlib import import_module
from weakref import WeakKeyDictionary

import django
from django.core.management.base import BaseCommand, CommandError
import django.template
from django.db import connections
from django.template import Context
from django.utils.encoding import smart_str
from django.template.loader import (
    get_template,
)  # noqa Leave this in to preload template locations
from django.template import engines

from dj_cinch.base import is_importable
from dj_cinch.cache import (
    get_offline_hexdigest,
    write_offline_manifest,
    get_offline_manifest,
)
from dj_cinch.conf import settings
from dj_cinch.exceptions import (
    OfflineGenerationError,
    TemplateSyntaxError,
    TemplateDoesNotExist,
)
from dj_cinch.offline.workers import Workers
from dj_cinch.templatetags.compress import CompressorNode
from dj_cinch.utils import get_mod_func

DEFAULT_WORKERS = 4

offline_manifest_lock = Lock()
node_locks_lock = Lock()
# Each node keeps its lock for as long as the node exists. Removing a lock after
# a render would let a new thread skip the queue of threads waiting on it.
node_locks = WeakKeyDictionary()

# What a forked process has to run. It can't be an argument, because it is not
# possible to pickle a context with, for example, a lazy object in it.
_forked = {}


def _compress_forked(share):
    return _forked["compress"](share)


def _add_place(places, key, place):
    # Several blocks can have the same key: the first one counts
    places[key] = min(places.get(key, place), place)


def _in_order(offline_manifest, places):
    return OrderedDict(sorted(offline_manifest.items(), key=lambda entry: places[entry[0]]))


class Command(BaseCommand):
    help = "Compress content outside of the request/response cycle"

    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument(
            "--extension",
            "-e",
            action="append",
            dest="extensions",
            help='The file extension(s) to examine (default: ".html", '
            "separate multiple extensions with commas, or use -e "
            "multiple times)",
        )
        parser.add_argument(
            "-f",
            "--force",
            default=False,
            action="store_true",
            help="Force the generation of compressed content even if the "
            "DJ_CINCH['ENABLED'] setting is not True.",
            dest="force",
        )
        parser.add_argument(
            "--follow-links",
            default=False,
            action="store_true",
            help="Follow symlinks when traversing the DJ_CINCH['ROOT'] "
            "(which defaults to STATIC_ROOT). Be aware that using this "
            "can lead to infinite recursion if a link points to a parent "
            "directory of itself.",
            dest="follow_links",
        )
        parser.add_argument(
            "--workers",
            type=int,
            help="The number of blocks to compress at the same time (default: "
            "DJ_CINCH['OFFLINE_WORKERS']).",
        )
        parser.add_argument(
            "--processes",
            type=int,
            default=1,
            help="Divide the templates over this many processes, each with its own "
            "workers. It helps projects with hundreds of templates, but not if "
            "many blocks share files with a precompiler command (default: 1).",
        )

    def get_loaders(self):
        loaders = []
        for backend in self.get_backends():
            loaders.extend(self.get_backend_loaders(backend))
        return loaders

    def get_backends(self):
        # Another kind of engine, such as Jinja2, has no `engine`
        return [backend for backend in engines.all() if hasattr(backend, "engine")]

    def get_backend_loaders(self, backend):
        loaders = []
        # If template loader is CachedTemplateLoader, return the loaders
        # that it wraps around. So if we have
        # TEMPLATE_LOADERS = (
        #    ('django.template.loaders.cached.Loader', (
        #        'django.template.loaders.filesystem.Loader',
        #        'django.template.loaders.app_directories.Loader',
        #    )),
        # )
        # The loaders will return django.template.loaders.filesystem.Loader
        # and django.template.loaders.app_directories.Loader
        # The cached Loader and similar ones include a 'loaders' attribute
        # so we look for that.
        for loader in backend.engine.get_template_loaders(backend.engine.loaders):
            if hasattr(loader, "loaders"):
                loaders.extend(loader.loaders)
            else:
                loaders.append(loader)
        return loaders

    def __get_parser(self):
        charset = getattr(settings, "FILE_CHARSET", "utf-8")
        from dj_cinch.offline.django import DjangoParser

        return DjangoParser(charset=charset)

    def compress(self, extensions, verbosity, follow_links, log, workers=None, processes=1):
        """
        Searches templates containing 'compress' nodes and compresses them
        "offline" -- outside of the request/response cycle.

        The result is cached with a cache-key derived from the content of the
        compress nodes (not the content of the possibly linked files!).
        """

        workers = workers or settings.OFFLINE_WORKERS

        if not self.get_loaders():
            raise OfflineGenerationError(
                "No template loaders defined. You "
                "must set TEMPLATE_LOADERS in your "
                "settings or set 'loaders' in your "
                "TEMPLATES dictionary."
            )
        # Engines can have different templates with the same name, so each engine looks
        # for the names in its own directories.
        backend_paths = [(backend, self._get_paths(backend)) for backend in self.get_backends()]
        paths = set().union(*(paths for _, paths in backend_paths))

        if not paths:
            raise OfflineGenerationError(
                "No template paths found. None of "
                "the configured template loaders "
                "provided template paths. See "
                "https://docs.djangoproject.com/en/2.1/topics/templates/ "
                "for more information on template "
                "loaders."
            )
        if verbosity >= 2:
            log.write("Considering paths:\n\t" + "\n\t".join(paths) + "\n")

        templates = []
        for index, (backend, paths) in enumerate(backend_paths):
            names = self._get_template_names(paths, extensions, follow_links)
            # The order of a set of strings is different in each run
            templates.extend((index, backend, name) for name in sorted(names))

        if not templates:
            raise OfflineGenerationError(
                "No templates found. Make sure your "
                "TEMPLATE_LOADERS and TEMPLATE_DIRS "
                "settings are correct."
            )
        if verbosity >= 2:
            names = sorted({name for _, _, name in templates})
            log.write("Found templates:\n\t" + "\n\t".join(names) + "\n")

        contexts = settings.OFFLINE_CONTEXT
        if isinstance(contexts, str):
            try:
                module, function = get_mod_func(contexts)
                contexts = getattr(import_module(module), function)()
            except (AttributeError, ImportError, TypeError) as e:
                raise ImportError(
                    "Couldn't import offline context function %s: %s"
                    % (settings.OFFLINE_CONTEXT, e)
                )
        elif not isinstance(contexts, (list, tuple)):
            contexts = [contexts]
        contexts = list(contexts)

        if verbosity >= 1:
            log.write("Compressing... ")

        args = (contexts, verbosity, log, workers, processes)
        if processes > 1:
            compress = self._compress_in_processes
        else:
            compress = self._compress_templates
        offline_manifest, places, nodes_count, errors = compress(templates, *args)
        offline_manifest = _in_order(offline_manifest, places)
        contexts_count = len(contexts)

        # If errors exist, raise the first one in the list
        if errors:
            raise errors[0]
        elif not nodes_count:
            raise OfflineGenerationError(
                "No 'compress' template tags found in templates."
                "Try running compress command with --follow-links and/or"
                "--extension=EXTENSIONS"
            )

        if verbosity >= 1:
            log.write(
                "done\nCompressed %d block(s) from %d template(s) for %d context(s).\n"
                % (len(offline_manifest), nodes_count, contexts_count)
            )
        return offline_manifest, len(offline_manifest), offline_manifest.values()

    def _get_paths(self, backend):
        """
        Return the directories with the templates of an engine.
        """
        paths = set()
        for loader in self.get_backend_loaders(backend):
            try:
                module = import_module(loader.__module__)
                get_template_sources = getattr(module, "get_template_sources", None)
                if get_template_sources is None:
                    get_template_sources = loader.get_template_sources
                paths.update(smart_str(origin) for origin in get_template_sources(""))
            except (ImportError, AttributeError, TypeError):
                # Yeah, this didn't work out so well, let's move on
                pass
        return paths

    @staticmethod
    def _get_template_names(paths, extensions, follow_links):
        names = set()
        for path in paths:
            for root, _, files in os.walk(path, followlinks=follow_links):
                names.update(
                    os.path.relpath(os.path.join(root, name), path)
                    for name in files
                    if not name.startswith(".")
                    and any(fnmatch(name, "*%s" % glob) for glob in extensions)
                )
        return names

    def _compress_in_processes(self, templates, contexts, verbosity, log, workers, processes):
        """
        Give every process a part of the templates, and merge their results.
        """
        # The children are forks: they already have the settings, the contexts and
        # everything that is imported. A database connection can't be shared.
        connections.close_all()
        log.flush()
        multiprocess = multiprocessing.get_context("fork")
        _forked["compress"] = lambda share: self._compress_share(
            templates[share::processes], contexts, verbosity, workers, processes
        )
        offline_manifest = {}
        places = {}
        nodes_count = 0
        errors = []
        try:
            with concurrent.futures.ProcessPoolExecutor(
                max_workers=processes, mp_context=multiprocess
            ) as pool:
                for manifest, share_places, count, messages, output in pool.map(
                    _compress_forked, range(processes)
                ):
                    offline_manifest.update(manifest)
                    for key, place in share_places.items():
                        _add_place(places, key, place)
                    nodes_count += count
                    errors.extend(map(CommandError, messages))
                    log.write(output)
        finally:
            _forked.clear()
        return offline_manifest, places, nodes_count, errors

    def _compress_share(self, templates, contexts, verbosity, workers, processes):
        log = io.StringIO()
        manifest, places, count, errors = self._compress_templates(
            templates, contexts, verbosity, log, workers, processes
        )
        messages = [str(error) for error in errors]
        return manifest, places, count, messages, log.getvalue()

    def _compress_templates(self, templates, contexts, verbosity, log, workers, processes):
        """
        Return the manifest entries of the templates, the place of each entry, the
        number of compress nodes and the errors.
        """
        # Threads that wait make place for others, but only up to a limit: the
        # commands they wait for need a CPU too.
        cpus = (os.cpu_count() or 1) // processes
        threads = workers or max(DEFAULT_WORKERS if processes == 1 else 1, cpus)
        slots = Workers(workers or DEFAULT_WORKERS, commands=threads)
        parser = self.__get_parser()
        fine_templates = []
        nodes_count = 0
        offline_manifest = {}
        # Threads finish in any order, so every entry needs its place: the context,
        # the engine, the template and the block.
        places = {}
        errors = []
        constant_nodes = set()
        # Commands can run while other templates are parsed. Without them, there is
        # nothing to gain: only one thread at a time runs Python code.
        has_commands = any(not is_importable(command) for _, command in settings.PRECOMPILERS)

        # One pool for all contexts, so none of them waits for the slowest block of
        # the one before.
        with (
            slots,
            concurrent.futures.ThreadPoolExecutor(max_workers=threads) as pool,
        ):

            def start(index, jobs):
                while jobs:
                    engine_index, nodes, template = jobs.pop(0)
                    pool.submit(
                        self._compress_in_slot,
                        slots,
                        offline_manifest,
                        places,
                        (index, engine_index),
                        nodes,
                        parser,
                        template,
                        errors,
                    )

            for index, context_dict in enumerate(contexts):
                jobs = []
                if index == 0:
                    parsed = self._parse_templates(parser, templates, verbosity, log)
                else:
                    parsed = fine_templates
                for engine_index, template in parsed:
                    if index == 0:
                        fine_templates.append((engine_index, template))
                    context = Context(parser.get_init_context(context_dict))

                    try:
                        nodes = list(parser.walk_nodes(template, context=context))
                    except (TemplateDoesNotExist, TemplateSyntaxError) as e:
                        # Could be an error in some base template
                        if verbosity >= 1:
                            log.write(
                                "Error parsing template %s: %s\n"
                                % (template.template_name, smart_str(e))
                            )
                        continue

                    if nodes:
                        template_nodes = OrderedDict()
                        for node in nodes:
                            nodes_count += 1
                            # Templates share the nodes they inherit, and this one
                            # has the same output in each of them
                            if type(node) is CompressorNode and node.has_constant_content():
                                if node in constant_nodes:
                                    continue
                                constant_nodes.add(node)
                            template_nodes.setdefault(node, []).append(context)

                        template._log = log
                        template._log_verbosity = verbosity

                        jobs.append((engine_index, template_nodes, template))
                    if has_commands:
                        start(index, jobs)
                start(index, jobs)

        return offline_manifest, places, nodes_count, errors

    @staticmethod
    def _parse_templates(parser, templates, verbosity, log):
        for engine_index, backend, template_name in templates:
            if not parser.can_have_blocks(template_name, backend):
                continue
            try:
                template = parser.parse(template_name, backend)
                template.template_name = template_name
            except IOError:  # unreadable file -> ignore
                if verbosity >= 1:
                    log.write("Unreadable template at: %s\n" % template_name)
                continue
            except TemplateSyntaxError as e:  # broken template -> ignore
                if verbosity >= 1:
                    log.write("Invalid template %s: %s\n" % (template_name, smart_str(e)))
                continue
            except TemplateDoesNotExist:  # non existent template -> ignore
                if verbosity >= 1:
                    log.write("Non-existent template at: %s\n" % template_name)
                continue
            except UnicodeDecodeError:
                if verbosity >= 1:
                    log.write(
                        "UnicodeDecodeError while trying to read template %s\n" % template_name
                    )
                continue
            yield engine_index, template

    @classmethod
    def _compress_in_slot(cls, slots, *args):
        with slots.work():
            cls._compress_template(*args)

    @staticmethod
    def _compress_template(offline_manifest, places, position, nodes, parser, template, errors):
        for node_index, (node, node_contexts) in enumerate(nodes.items()):
            place = (position, template.template_name, node_index)
            for context in node_contexts:
                key = None
                try:
                    with context.push():
                        if not parser.process_template(template, context):
                            continue

                        parser.process_node(template, context, node)
                        rendered = parser.render_nodelist(template, context, node)
                        node_key = get_offline_hexdigest(rendered, node.kind, node.mode, node.name)

                        # Atomically check if the key exists in offline manifest.
                        # If it doesn't, set a placeholder key (None). This is to prevent
                        # concurrent _compress_template instances from rendering the
                        # same node, and then writing to the same file.
                        with offline_manifest_lock:
                            _add_place(places, node_key, place)
                            if node_key in offline_manifest:
                                continue

                            key = node_key
                            offline_manifest[key] = None

                        with node_locks_lock:
                            node_lock = node_locks.setdefault(node, Lock())

                        with node_lock:
                            result = parser.render_node(template, context, node)

                        offline_manifest[key] = result.replace(
                            settings.URL, settings.URL_PLACEHOLDER
                        )
                except Exception as e:
                    errors.append(
                        CommandError(
                            "An error occurred during rendering %s: "
                            "%s" % (template.template_name, smart_str(e))
                        )
                    )
                    if key is not None:
                        del offline_manifest[key]
                    return

    def handle_extensions(self, extensions=("html",)):
        """
        organizes multiple extensions that are separated with commas or
        passed by using --extension/-e multiple times.

        for example: running 'django-admin compress -e js,txt -e xhtml -a'
        would result in an extension list: ['.js', '.txt', '.xhtml']

        >>> handle_extensions(['.html', 'html,js,py,py,py,.py', 'py,.py'])
        ['.html', '.js']
        >>> handle_extensions(['.html, txt,.tpl'])
        ['.html', '.tpl', '.txt']
        """
        ext_list = []
        for ext in extensions:
            ext_list.extend(ext.replace(" ", "").split(","))
        for i, ext in enumerate(ext_list):
            if not ext.startswith("."):
                ext_list[i] = ".%s" % ext_list[i]
        return set(ext_list)

    def handle(self, **options):
        self.handle_inner(**options)

    def handle_inner(self, **options):
        if not settings.ENABLED and not options.get("force"):
            raise CommandError(
                "dj-cinch is disabled. Set the DJ_CINCH['ENABLED'] "
                "setting or use --force to override."
            )
        if not settings.OFFLINE:
            if not options.get("force"):
                raise CommandError(
                    "Offline compression is disabled. Set "
                    "DJ_CINCH['OFFLINE'] or use the --force to override."
                )

        log = options.get("log", sys.stdout)
        verbosity = options.get("verbosity", 1)
        follow_links = options.get("follow_links", False)
        extensions = self.handle_extensions(options.get("extensions") or ["html"])

        workers = options.get("workers")
        if workers is None:
            workers = settings.OFFLINE_WORKERS
        if workers is not None and workers < 1:
            raise CommandError("The number of workers must be at least 1.")
        processes = options.get("processes") or 1
        if processes < 1:
            raise CommandError("The number of processes must be at least 1.")
        if processes > 1 and "fork" not in multiprocessing.get_all_start_methods():
            raise CommandError("--processes doesn't work on this operating system.")

        offline_manifest, block_count, results = self.compress(
            extensions, verbosity, follow_links, log, workers, processes
        )
        final_results = list(results)
        write_offline_manifest(offline_manifest)
        return block_count, final_results
