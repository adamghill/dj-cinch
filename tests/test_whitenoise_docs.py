import re
from pathlib import Path

import pytest

from dj_cinch.css import CssCompressor
from dj_cinch.js import JsCompressor

DOCS = Path(__file__).parent.parent / "docs" / "scenarios.md"


def is_immutable(name):
    """Whether the pattern in the docs matches, the way WhiteNoise applies it."""
    [pattern] = re.findall(
        r'^WHITENOISE_IMMUTABLE_FILE_TEST = r"(.+)"$', DOCS.read_text(), re.MULTILINE
    )
    return bool(re.search(pattern, f"/static/{name}"))


@pytest.mark.parametrize("compressor", [CssCompressor("css"), JsCompressor("js")])
@pytest.mark.parametrize("basename", [None, "output.css", "base"])
def test_matches_our_files(compressor, basename):
    assert is_immutable(compressor.get_filepath("content", basename))


@pytest.mark.parametrize("name", ["css/one.c4ab3ba1e353.css", "fonts/a.min.c4ab3ba1e353.woff2"])
def test_matches_files_that_django_renamed(name):
    assert is_immutable(name)


@pytest.mark.parametrize("name", ["css/one.css", "js/htmx.min.js", "CACHE/manifest.json"])
def test_leaves_other_files(name):
    assert not is_immutable(name)
