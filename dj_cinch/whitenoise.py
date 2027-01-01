from django.conf import settings as django_settings

from dj_cinch.conf import settings

MIDDLEWARE = "whitenoise.middleware.WhiteNoiseMiddleware"

# Matches the names of `BaseCompressor.get_filepath`, and the ones from Django's
# ManifestStaticFilesStorage, because the setting replaces WhiteNoise's own test for those
IMMUTABLE_FILE_TEST = r"[./][0-9a-f]{12}\.\w+$"


def set_immutable_file_test() -> None:
    """
    Make WhiteNoise let browsers keep the combined files forever.

    It only recognizes names that are in Django's static files manifest. Does nothing if the
    project has a WHITENOISE_IMMUTABLE_FILE_TEST, or turned this off.
    """
    if (
        MIDDLEWARE in django_settings.MIDDLEWARE
        and not hasattr(django_settings, "WHITENOISE_IMMUTABLE_FILE_TEST")
        and settings.WHITENOISE
    ):
        django_settings.WHITENOISE_IMMUTABLE_FILE_TEST = IMMUTABLE_FILE_TEST
