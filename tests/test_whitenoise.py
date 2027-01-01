import re

import pytest
from django.apps import apps
from django.conf import settings as django_settings
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.files.base import ContentFile
from django.core.management import call_command
from whitenoise.middleware import WhiteNoiseMiddleware

from dj_cinch.css import CssCompressor
from dj_cinch.js import JsCompressor
from dj_cinch.whitenoise import IMMUTABLE_FILE_TEST, MIDDLEWARE

PLAIN = "django.contrib.staticfiles.storage.StaticFilesStorage"
MANIFEST = "whitenoise.storage.CompressedManifestStaticFilesStorage"


def start():
    """What Django does when it starts."""
    apps.get_app_config("dj_cinch").ready()


def get_cache_control(name):
    middleware = WhiteNoiseMiddleware(lambda request: None)
    response = middleware.files[f"/static/{name}"].get_response("GET", {})
    return dict(response.headers)["Cache-Control"]


@pytest.fixture
def project(settings, tmp_path):
    settings.MIDDLEWARE = [MIDDLEWARE]
    settings.STATIC_ROOT = str(tmp_path)
    settings.DEBUG = False
    return settings


@pytest.fixture
def combined(project):
    """The name of a file that dj-cinch made."""
    compressor = CssCompressor("css")
    return compressor.storage.save(
        compressor.get_filepath("p {}", "output.css"), ContentFile("p {}")
    )


@pytest.mark.parametrize("backend", [PLAIN, MANIFEST])
def test_combined_files_are_kept_forever(project, combined, backend):
    project.STORAGES = {"staticfiles": {"BACKEND": backend}}
    assert get_cache_control(combined) == "max-age=60, public"  # why this exists

    start()

    assert get_cache_control(combined) == "max-age=315360000, public, immutable"


def test_files_that_django_renamed_are_still_kept_forever(project, tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "one.css").write_text("p {}")
    project.STATICFILES_DIRS = [str(source)]
    project.STATIC_ROOT = str(tmp_path / "root")
    project.STORAGES = {"staticfiles": {"BACKEND": MANIFEST}}
    call_command("collectstatic", interactive=False, verbosity=0)
    start()

    assert "immutable" in get_cache_control(staticfiles_storage.stored_name("one.css"))
    assert "immutable" not in get_cache_control("one.css")


def test_can_be_turned_off(project, combined):
    project.DJ_CINCH = {"WHITENOISE": False}

    start()

    assert not hasattr(django_settings, "WHITENOISE_IMMUTABLE_FILE_TEST")
    assert get_cache_control(combined) == "max-age=60, public"


@pytest.mark.parametrize("value", [r"\.mine\.", None])
def test_keeps_the_setting_of_the_project(project, value):
    project.WHITENOISE_IMMUTABLE_FILE_TEST = value

    start()

    assert value == project.WHITENOISE_IMMUTABLE_FILE_TEST


def test_does_nothing_without_whitenoise(project):
    project.MIDDLEWARE = ["django.middleware.common.CommonMiddleware"]

    start()

    assert not hasattr(django_settings, "WHITENOISE_IMMUTABLE_FILE_TEST")


@pytest.mark.parametrize("compressor", [CssCompressor("css"), JsCompressor("js")])
@pytest.mark.parametrize("basename", [None, "output.css", "base"])
def test_pattern_matches_our_names(compressor, basename):
    name = compressor.get_filepath("content", basename)

    assert re.search(IMMUTABLE_FILE_TEST, f"/static/{name}")


@pytest.mark.parametrize("name", ["css/one.css", "js/htmx.min.js", "CACHE/manifest.json"])
def test_pattern_leaves_other_names(name):
    assert not re.search(IMMUTABLE_FILE_TEST, f"/static/{name}")
