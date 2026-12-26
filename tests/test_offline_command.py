import io
import tempfile
import threading
import time
import types
from pathlib import Path
from unittest.mock import patch

from django.conf import settings as django_settings
from django.core.management import CommandError
from django.template import Context, Library
from django.template.loader import get_template
from django.test import SimpleTestCase

from dj_cinch.cache import flush_offline_manifest, get_offline_manifest
from dj_cinch.exceptions import (
    FilterError,
    OfflineGenerationError,
    TemplateDoesNotExist,
)
from dj_cinch.filters.base import CommandInputFilter
from dj_cinch.management.commands.compress import Command
from dj_cinch.offline.django import DjangoParser
from dj_cinch.storage import CompressorFileStorage
from dj_cinch.templatetags.compress import CompressorNode


class OfflineProjectTestCase(SimpleTestCase):
    """Runs the command on templates written to a temporary directory."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.templates = Path(tmp.name, "templates")
        self.templates.mkdir()
        overrides = self.settings(
            TEMPLATES=[
                {
                    "BACKEND": "django.template.backends.django.DjangoTemplates",
                    "APP_DIRS": True,
                    "DIRS": [str(self.templates)],
                }
            ],
            DJ_CINCH={
                "ENABLED": True,
                "OFFLINE": True,
                "ROOT": str(Path(tmp.name, "static")),
            },
        )
        overrides.enable()
        self.addCleanup(overrides.disable)
        flush_offline_manifest()
        self.addCleanup(flush_offline_manifest)

    def write(self, name, body):
        (self.templates / name).write_text("{% load compress %}" + body)

    def compress(self):
        return Command().handle_inner(verbosity=0, log=io.StringIO())

    def render(self, name):
        return get_template(name).template.render(Context())


class SwallowedErrorTestCase(OfflineProjectTestCase):
    def test_error_in_block_content_fails_the_command(self):
        self.write(
            "bad.html",
            "{% compress js %}<script>var u = \"{% url 'missing' %}\";</script>{% endcompress %}",
        )
        self.write(
            "good.html",
            "{% compress js %}<script>var a = 1;</script>{% endcompress %}",
        )
        with self.assertRaisesMessage(CommandError, "bad.html"):
            self.compress()


class ManifestKeyTestCase(OfflineProjectTestCase):
    script = "<script>var a = 1;</script>{% endcompress %}"

    def test_file_and_inline_blocks_keep_their_own_output(self):
        self.write("file.html", "{% compress js %}" + self.script)
        self.write("inline.html", "{% compress js inline %}" + self.script)
        self.compress()
        self.assertIn("src=", self.render("file.html"))
        self.assertNotIn("src=", self.render("inline.html"))
        self.assertIn("var a = 1;", self.render("inline.html"))

    def test_block_names_keep_their_own_output(self):
        self.write("one.html", "{% compress js file one %}" + self.script)
        self.write("two.html", "{% compress js file two %}" + self.script)
        self.compress()
        self.assertIn("/one.", self.render("one.html"))
        self.assertIn("/two.", self.render("two.html"))

    def test_kinds_keep_their_own_output(self):
        content = "<style>p { color: red; }</style><script>var a = 1;</script>{% endcompress %}"
        self.write("css.html", "{% compress css %}" + content)
        self.write("js.html", "{% compress js %}" + content)
        self.compress()
        self.assertIn("CACHE/css/", self.render("css.html"))
        self.assertIn("CACHE/js/", self.render("js.html"))

    def test_identical_blocks_share_one_entry(self):
        self.write("a.html", "{% compress js %}" + self.script)
        self.write("b.html", "{% compress js %}" + self.script)
        count, _ = self.compress()
        self.assertEqual(count, 1)


class MultipleEnginesTestCase(OfflineProjectTestCase):
    """Engines "a" and "b" have their own templates, and both have the shared templates."""

    def setUp(self):
        super().setUp()
        engines = []
        for name in ("a", "b"):
            directory = self.templates.parent / name
            directory.mkdir()
            engines.append(
                {
                    "BACKEND": "django.template.backends.django.DjangoTemplates",
                    "NAME": name,
                    "APP_DIRS": True,
                    "DIRS": [str(directory), str(self.templates)],
                    "OPTIONS": {"builtins": ["dj_cinch.templatetags.compress"]},
                }
            )
        overrides = self.settings(TEMPLATES=engines)
        overrides.enable()
        self.addCleanup(overrides.disable)

    def write_to(self, engine, name, body):
        (self.templates.parent / engine / name).write_text(body)

    def block(self, content):
        return "{% compress js inline %}<script>" + content + "()</script>{% endcompress %}"

    def render_with(self, engine, name):
        return get_template(name, using=engine).template.render(Context())

    def test_templates_with_the_same_name(self):
        for engine in ("a", "b"):
            self.write_to(engine, "index.html", self.block(engine))
        count, _ = self.compress()
        self.assertEqual(count, 2)
        for engine in ("a", "b"):
            self.assertEqual(
                self.render_with(engine, "index.html"), f"<script>{engine}();</script>"
            )

    def test_only_the_second_engine_has_a_block(self):
        self.write_to("a", "index.html", "no block")
        self.write_to("b", "index.html", self.block("b"))
        count, _ = self.compress()
        self.assertEqual(count, 1)
        self.assertEqual(self.render_with("b", "index.html"), "<script>b();</script>")

    def test_shared_parent_and_include(self):
        self.write("base.html", self.block("{% block js %}{% endblock %}{% include 'part.html' %}"))
        for engine in ("a", "b"):
            self.write_to(engine, "part.html", f"_{engine}")
            self.write_to(
                engine, "index.html", "{% extends 'base.html' %}{% block js %}x{% endblock %}"
            )
        self.compress()
        for engine in ("a", "b"):
            self.assertEqual(
                self.render_with(engine, "index.html"), f"<script>x_{engine}();</script>"
            )

    def test_shared_template_has_one_entry(self):
        self.write("shared.html", self.block("shared"))
        count, _ = self.compress()
        self.assertEqual(count, 1)

    def test_manifest_order_is_the_same_each_time(self):
        for name in ("one", "two", "three"):
            for engine in ("a", "b"):
                self.write_to(engine, f"{name}.html", self.block(f"{engine}_{name}"))
        self.compress()
        keys = list(get_offline_manifest())
        self.assertEqual(len(keys), 6)
        for _ in range(5):
            flush_offline_manifest()
            self.compress()
            self.assertEqual(list(get_offline_manifest()), keys)

    def test_processes(self):
        for engine in ("a", "b"):
            self.write_to(engine, "index.html", self.block(engine))
        count, _ = Command().handle_inner(verbosity=0, log=io.StringIO(), processes=2)
        self.assertEqual(count, 2)


class SharedParentTestCase(OfflineProjectTestCase):
    def test_children_of_a_parent_with_the_block_inside_an_if(self):
        self.write(
            "base.html",
            "{% if not x %}{% compress js inline %}<script>"
            "{% block js %}base{% endblock %}()</script>{% endcompress %}{% endif %}",
        )
        names = ("a", "b", "c")
        for name in names:
            (self.templates / f"{name}.html").write_text(
                '{% extends "base.html" %}{% block js %}child_' + name + "{% endblock %}"
            )
        count, _ = self.compress()
        self.assertEqual(count, 4)
        self.assertEqual(self.render("base.html"), "<script>base();</script>")
        for name in names:
            self.assertEqual(self.render(f"{name}.html"), f"<script>child_{name}();</script>")


class WorkersTestCase(OfflineProjectTestCase):
    def setUp(self):
        super().setUp()
        for i in range(6):
            self.write(
                f"page{i}.html",
                "{% compress js inline %}<script>var a = '"
                + str(i)
                + "{{ theme }}';</script>{% endcompress %}",
            )
        self.contexts = [{"theme": f"t{i}"} for i in range(4)]

    def run_with(self, assets=None, delay=0.005, **options):
        """Return the number of blocks, and what was rendered at the same time."""
        lock = threading.Lock()
        active, moments = [], []
        render_node = DjangoParser.render_node

        def slow_render_node(parser, template, context, node):
            block = (node, context["theme"])
            with lock:
                active.append(block)
                moments.append(list(active))
            time.sleep(delay)
            try:
                return render_node(parser, template, context, node)
            finally:
                with lock:
                    active.remove(block)

        settings = {**django_settings.DJ_CINCH, "OFFLINE_CONTEXT": self.contexts}
        with (
            self.settings(DJ_CINCH={**settings, **(assets or {})}),
            patch.object(DjangoParser, "render_node", slow_render_node),
        ):
            count, _ = Command().handle_inner(verbosity=0, log=io.StringIO(), **options)
        return count, moments

    def test_worker_count(self):
        for assets, options, workers in (
            ({}, {}, 4),
            ({}, {"workers": 1}, 1),
            ({"OFFLINE_WORKERS": 2}, {}, 2),
            ({"OFFLINE_WORKERS": 2}, {"workers": 3}, 3),
        ):
            with self.subTest(assets=assets, options=options):
                count, moments = self.run_with(assets, **options)
                self.assertEqual(count, 24)
                self.assertEqual(max(map(len, moments)), workers)

    def test_contexts_overlap_but_a_node_never_does(self):
        # Long enough for the contexts to overlap on a busy machine
        _, moments = self.run_with(workers=12, delay=0.05)
        self.assertTrue(any(len({theme for _, theme in moment}) > 1 for moment in moments))
        for moment in moments:
            nodes = [node for node, _ in moment]
            self.assertEqual(len(nodes), len(set(nodes)))

    def test_every_context_gets_its_own_output(self):
        """The contexts share the nodes of the templates."""
        self.run_with(workers=12)
        for context in self.contexts:
            for i in range(6):
                output = get_template(f"page{i}.html").template.render(Context(context))
                self.assertEqual(output, f"<script>var a = '{i}{context['theme']}';;</script>")

    def test_invalid_worker_count(self):
        with self.assertRaisesMessage(CommandError, "at least 1"):
            self.run_with(workers=0)


class NodeLockTestCase(OfflineProjectTestCase):
    def test_late_thread_waits_for_the_lock_others_are_queued_on(self):
        """
        One thread renders, a second waits for the lock, and a third arrives
        when the first is done. The third must not overlap the second.
        """

        class Node(types.SimpleNamespace):
            __hash__ = object.__hash__

        node = Node(kind="js", mode="file", name=None)
        state_lock = threading.Lock()
        active, max_active, calls = 0, 0, 0
        first_started = threading.Event()
        release_first = threading.Event()
        second_started = threading.Event()

        def render_node(template, context, node):
            nonlocal active, max_active, calls
            with state_lock:
                calls += 1
                call = calls
                active += 1
                max_active = max(max_active, active)
            if call == 1:
                first_started.set()
                release_first.wait(5)
            elif call == 2:
                second_started.set()
                time.sleep(0.3)
            with state_lock:
                active -= 1
            return ""

        parser = types.SimpleNamespace(
            process_template=lambda template, context: True,
            process_node=lambda template, context, node: None,
            render_nodelist=lambda template, context, node: "content",
            render_node=render_node,
        )
        template = types.SimpleNamespace(template_name="dummy.html")
        errors = []

        def start():
            thread = threading.Thread(
                target=Command._compress_template,
                args=({}, {}, 0, {node: [Context()]}, parser, template, errors),
            )
            thread.start()
            return thread

        threads = [start()]
        self.assertTrue(first_started.wait(5))
        threads.append(start())
        time.sleep(0.1)  # let the second thread queue on the lock
        release_first.set()
        self.assertTrue(second_started.wait(5))
        threads.append(start())
        for thread in threads:
            thread.join(5)

        self.assertEqual(errors, [])
        self.assertEqual(calls, 3)
        self.assertEqual(max_active, 1)


class ForcedSaveTestCase(OfflineProjectTestCase):
    def test_forced_output_does_not_ask_if_the_file_exists(self):
        self.write("a.html", "{% compress js %}<script>var a = 1;</script>{% endcompress %}")
        with (
            patch.object(CompressorFileStorage, "exists") as exists,
            patch.object(CompressorFileStorage, "save") as save,
        ):
            self.compress()
        exists.assert_not_called()
        self.assertTrue(save.called)


register = Library()


@register.tag("js-bundle")
def bundle(parser, token):
    """A project's own tag that builds a compress node under another name."""
    nodelist = parser.parse(("endbundle",))
    parser.delete_first_token()
    return CompressorNode(nodelist, "js", "file", None)


class SkippedTemplateTestCase(OfflineProjectTestCase):
    script = "<script>var a = 1;</script>"

    def parsed(self):
        with patch.object(DjangoParser, "parse", autospec=True) as parse:
            parse.side_effect = TemplateDoesNotExist("not parsed in this test")
            with self.assertRaises(OfflineGenerationError):
                self.compress()
        return {call.args[1] for call in parse.call_args_list}

    def test_only_templates_that_can_have_a_block_are_parsed(self):
        (self.templates / "plain.html").write_text(
            "{% load static %}{% if a %}{% static 'a.js' %}{% else %}b{% endif %}"
        )
        self.write("block.html", "{% compress js %}{% endcompress %}")
        (self.templates / "child.html").write_text("{% extends 'block.html' %}")
        parsed = self.parsed()
        self.assertNotIn("plain.html", parsed)
        self.assertLessEqual({"block.html", "child.html"}, parsed)

    def test_child_that_fills_its_parents_block(self):
        self.write(
            "base.html",
            "{% compress js %}{% block js %}{% endblock %}{% endcompress %}",
        )
        (self.templates / "child.html").write_text(
            "{% extends 'base.html' %}{% block js %}" + self.script + "{% endblock %}"
        )
        self.compress()
        self.assertIn("CACHE/js/", self.render("child.html"))

    def test_tags_without_spaces(self):
        (self.templates / "a.html").write_text(
            "{%load compress%}{%compress js%}" + self.script + "{%endcompress%}"
        )
        self.compress()
        self.assertIn("CACHE/js/", self.render("a.html"))

    def test_custom_tag_that_builds_a_compress_node(self):
        engine = {
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "APP_DIRS": True,
            "DIRS": [str(self.templates)],
            "OPTIONS": {"libraries": {"bundles": "tests.test_offline_command"}},
        }
        (self.templates / "a.html").write_text(
            "{% load bundles %}{% js-bundle %}" + self.script + "{% endbundle %}"
        )
        with self.settings(TEMPLATES=[engine]):
            self.compress()
            self.assertIn("CACHE/js/", self.render("a.html"))

    def test_first_template_directory_wins(self):
        other = self.templates.parent / "other"
        other.mkdir()
        (other / "a.html").write_text("no block here")
        (self.templates / "b.html").write_text("no block here")
        block = "{% load compress %}{% compress js %}{% endcompress %}"
        (self.templates / "a.html").write_text(block)
        (other / "b.html").write_text(block)
        engine = {
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "APP_DIRS": True,
            "DIRS": [str(self.templates), str(other)],
        }
        with self.settings(TEMPLATES=[engine]):
            parsed = self.parsed()
        self.assertIn("a.html", parsed)
        self.assertNotIn("b.html", parsed)


class ProcessesTestCase(OfflineProjectTestCase):
    def setUp(self):
        super().setUp()
        for i in range(7):
            self.write(
                f"page{i}.html",
                "{% compress js %}<script>shared()</script>{% endcompress %}"
                f"{{% compress js inline %}}<script>a({i})</script>{{% endcompress %}}",
            )

    def run_with(self, processes, log=None):
        return Command().handle_inner(verbosity=1, log=log or io.StringIO(), processes=processes)

    def test_same_manifest(self):
        self.run_with(1)
        expected = dict(get_offline_manifest())
        self.assertEqual(len(expected), 8)
        # Also with more processes than templates
        for processes in (2, 9):
            with self.subTest(processes):
                log = io.StringIO()
                self.run_with(processes, log)
                self.assertEqual(get_offline_manifest(), expected)
                self.assertIn(
                    "Compressed 8 block(s) from 14 template(s) for 1 context(s)",
                    log.getvalue(),
                )

    def test_error_in_a_process(self):
        self.write(
            "broken.html",
            '{% compress js %}<script src="/static/none.js"></script>{% endcompress %}',
        )
        with self.assertRaisesMessage(CommandError, "none.js"):
            self.run_with(3)

    def test_messages_of_a_process(self):
        self.write("invalid.html", "{% compress js %}{% if %}")
        log = io.StringIO()
        self.run_with(3, log)
        self.assertIn("Invalid template invalid.html", log.getvalue())

    def test_invalid_process_count(self):
        with self.assertRaisesMessage(CommandError, "at least 1"):
            self.run_with(-1)


class ManifestOrderTestCase(OfflineProjectTestCase):
    def test_order_does_not_depend_on_which_block_is_ready_first(self):
        def context(name, delay):
            # Django calls it when a block is rendered
            return {"name": name, "wait": lambda: time.sleep(delay) or ""}

        contexts = [context("x", 0.1), context("y", 0.05), context("z", 0)]
        for template in "cab":
            self.write(
                f"{template}.html",
                "{% compress js inline %}<script>{{ wait }}shared()</script>"
                "{% endcompress %}{% compress js inline %}<script>{{ wait }}"
                f"{template}.{{{{ name }}}}</script>{{% endcompress %}}",
            )
        expected = ["shared()"] + [f"{t}.{c}" for c in "xyz" for t in "abc"]
        assets = {**django_settings.DJ_CINCH, "OFFLINE_CONTEXT": contexts}
        with self.settings(DJ_CINCH=assets):
            for processes in (1, 2):
                with self.subTest(processes):
                    Command().handle_inner(verbosity=0, log=io.StringIO(), processes=processes)
                    self.assertEqual(
                        list(get_offline_manifest().values()),
                        [f"<script>{script};</script>" for script in expected],
                    )


class InheritedBlockTestCase(OfflineProjectTestCase):
    def write_children(self, script):
        self.write(
            "base.html",
            f"{{% if x %}}{{% endif %}}{{% compress js inline %}}<script>{script}"
            "</script>{% endcompress %}{% block body %}{% endblock %}",
        )
        for name in "abc":
            (self.templates / f"{name}.html").write_text(
                '{% extends "base.html" %}{% block js %}'
                + name
                + "{% endblock %}{% block body %}{% endblock %}"
            )

    def rendered_nodes(self):
        with patch.object(DjangoParser, "render_nodelist", autospec=True) as render_nodelist:
            render_nodelist.side_effect = lambda self, template, context, node: (
                node.nodelist.render(context)
            )
            count, _ = self.compress()
        return count, render_nodelist.call_count

    def test_constant_block_is_rendered_once(self):
        self.write_children("base()")
        self.assertEqual(self.rendered_nodes(), (1, 1))
        for name in ("base", "a", "b", "c"):
            self.assertEqual(self.render(f"{name}.html"), "<script>base();</script>")

    def test_block_that_children_change(self):
        self.write_children("{% block js %}base{% endblock %}()")
        self.assertEqual(self.rendered_nodes(), (4, 4))
        for name in ("base", "a", "b", "c"):
            self.assertEqual(self.render(f"{name}.html"), f"<script>{name}();</script>")


class CommandsTestCase(OfflineProjectTestCase):
    """How often, and when, the command of a precompiler runs."""

    def setUp(self):
        super().setUp()
        self.runs = []
        self.lock = threading.Lock()

    def compress_with(self, run, **options):
        def _run_command(command_filter, **kwargs):
            with self.lock:
                self.runs.append(command_filter.content)
            return run(command_filter.content)

        settings = {**django_settings.DJ_CINCH, "PRECOMPILERS": [("text/x", "tool")]}
        with (
            self.settings(DJ_CINCH=settings),
            patch.object(CommandInputFilter, "_run_command", _run_command),
        ):
            return Command().handle_inner(verbosity=0, log=io.StringIO(), **options)

    def write_block(self, name, *scripts):
        tags = "".join(f'<script type="text/x">{script}</script>' for script in scripts)
        self.write(name, f"{{% compress js inline %}}{tags}{{% endcompress %}}")

    def test_same_content_in_several_blocks_is_compiled_once(self):
        for i in range(4):
            self.write_block(f"page{i}.html", "shared", f"own{i}")
        count, _ = self.compress_with(str.upper)
        self.assertEqual(count, 4)
        self.assertEqual(sorted(self.runs), ["own0", "own1", "own2", "own3", "shared"])
        self.assertEqual(self.render("page2.html"), "<script>SHARED;\nOWN2;</script>")

    def test_nothing_is_kept_for_the_next_run(self):
        self.write_block("page.html", "a")
        self.compress_with(str.upper)
        self.compress_with(str.upper)
        self.assertEqual(self.runs, ["a", "a"])

    def test_files_of_a_block_are_compiled_at_the_same_time(self):
        self.write_block("page.html", "a", "b", "c")
        # Fails if the three commands don't overlap
        barrier = threading.Barrier(3, timeout=5)

        def run(content):
            barrier.wait()
            return content

        with patch("dj_cinch.management.commands.compress.os.cpu_count", lambda: 4):
            self.compress_with(run)
        self.assertEqual(self.render("page.html"), "<script>a;\nb;\nc;</script>")

    def test_workers_limit_the_commands(self):
        self.write_block("page.html", *"abcdef")
        active, most = [], []

        def run(content):
            with self.lock:
                active.append(content)
                most.append(len(active))
            time.sleep(0.01)
            with self.lock:
                active.remove(content)
            return content

        self.compress_with(run, workers=2)
        self.assertEqual(max(most), 2)

    def test_error(self):
        self.write_block("a.html", "shared")
        self.write_block("b.html", "shared", "b")

        def run(content):
            raise FilterError("broken tool")

        with self.assertRaisesMessage(CommandError, "broken tool"):
            self.compress_with(run)
