from unittest import mock

from django.contrib.staticfiles.storage import StaticFilesStorage
from django.template import Context, Template
from django.test import SimpleTestCase, override_settings

from dj_assets.templatetags.compress import CompressorNode

STATIC = "{% load static compress %}{% compress js %}<script src=\"{% static 'js/one.js' %}\"></script>{% endcompress %}"
OWN_URL = {
    "staticfiles": {"BACKEND": "tests.test_constant_blocks.TenantStorage"},
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
}


class TenantStorage(StaticFilesStorage):
    tenant = "a"

    def url(self, name):
        return f"/static/{self.tenant}/{name}"


def get_node(source):
    return Template(source).nodelist.get_nodes_by_type(CompressorNode)[0]


def count_renders(node, context=None):
    """Get the content twice and return it, and how often it was rendered."""
    node.nodelist = mock.Mock(wraps=node.nodelist)
    contents = [node.get_original_content(context or Context()) for _ in range(2)]
    assert contents[0] == contents[1]
    return contents[0], node.nodelist.render.call_count


@override_settings(DEBUG=False)
class ConstantBlockTestCase(SimpleTestCase):
    def test_rendered_once(self):
        content, count = count_renders(get_node(STATIC))
        self.assertEqual(content, '<script src="/static/js/one.js"></script>')
        self.assertEqual(count, 1)

    def test_variables_are_rendered_every_time(self):
        for tag in (
            "{{ name }}",
            "{% static name %}",
            "{% static 'js/one.js' as url %}",
            "{% if name %}a{% endif %}",
            "{% block js %}{% endblock %}",
        ):
            with self.subTest(tag):
                node = get_node(STATIC.replace("<script", f"{tag}<script"))
                _, count = count_renders(node, Context({"name": "x"}))
                self.assertEqual(count, 2)

    @override_settings(DEBUG=True)
    def test_debug(self):
        self.assertEqual(count_renders(get_node(STATIC))[1], 2)

    def test_storage_with_its_own_urls(self):
        with override_settings(STORAGES=OWN_URL):
            node = get_node(STATIC)
            self.assertIn("/static/a/", node.get_original_content(Context()))
            with mock.patch.object(TenantStorage, "tenant", "b"):
                self.assertIn("/static/b/", node.get_original_content(Context()))

    def test_changed_static_url(self):
        node = get_node(STATIC)
        self.assertIn('"/static/', node.get_original_content(Context()))
        with override_settings(STATIC_URL="/other/"):
            self.assertIn('"/other/', node.get_original_content(Context()))

    def test_autoescape(self):
        storage = "django.contrib.staticfiles.storage.StaticFilesStorage"
        options = {"BACKEND": storage, "OPTIONS": {"base_url": "/a&b/"}}
        with override_settings(STORAGES={**OWN_URL, "staticfiles": options}):
            node = get_node(STATIC)
            self.assertIn("/a&amp;b/", node.get_original_content(Context()))
            content = node.get_original_content(Context(autoescape=False))
            self.assertIn("/a&b/", content)
