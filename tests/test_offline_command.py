import io
import tempfile
from pathlib import Path

from django.core.management import CommandError
from django.template import Context
from django.template.loader import get_template
from django.test import SimpleTestCase

from dj_assets.cache import flush_offline_manifest
from dj_assets.management.commands.compress import Command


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
            ASSETS={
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
            "{% compress js %}<script>var u = \"{% url 'missing' %}\";</script>"
            "{% endcompress %}",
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
        content = (
            "<style>p { color: red; }</style><script>var a = 1;</script>"
            "{% endcompress %}"
        )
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
