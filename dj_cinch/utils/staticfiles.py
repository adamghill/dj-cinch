from django.apps import apps
from django.core.exceptions import ImproperlyConfigured

from dj_cinch.conf import settings


if apps.is_installed("django.contrib.staticfiles"):
    from django.contrib.staticfiles import finders  # noqa

    if "dj_cinch.finders.CompressorFinder" not in settings.STATICFILES_FINDERS:
        raise ImproperlyConfigured(
            "When using dj-cinch together with staticfiles, "
            "please add 'dj_cinch.finders.CompressorFinder' to the "
            "STATICFILES_FINDERS setting."
        )
else:
    finders = None  # noqa
