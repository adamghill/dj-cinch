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
