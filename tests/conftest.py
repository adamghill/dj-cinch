"""Pytest configuration and fixtures for the dj-assets test suite."""

import os
import sys

# Ensure the project root is on sys.path so the `tests` package is importable.
project_root = os.path.dirname(os.path.dirname(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tests.settings")
