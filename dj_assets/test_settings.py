import os

TEST_DIR = os.path.join(os.path.abspath(os.path.dirname(__file__)), "tests")


CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "unique-snowflake",
    }
}

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "dj_assets",
]

STATICFILES_FINDERS = [
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
    "dj_assets.finders.CompressorFinder",
]

STATIC_URL = "/static/"


STATIC_ROOT = os.path.join(TEST_DIR, "static")

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "NAME": "django",
        "APP_DIRS": True,
        "DIRS": [
            # Specifically choose a name that will not be considered
            # by app_directories loader, to make sure each test uses
            # a specific template without considering the others.
            os.path.join(TEST_DIR, "test_templates"),
        ],
    },
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "NAME": "jinja2",
        "APP_DIRS": True,
        "DIRS": [
            os.path.join(TEST_DIR, "test_templates"),
        ],
    },
]

SECRET_KEY = "iufoj=mibkpdz*%bob952x(%49rqgv8gg45k36kjcg76&-y5=!"

PASSWORD_HASHERS = ("django.contrib.auth.hashers.UnsaltedMD5PasswordHasher",)

MIDDLEWARE_CLASSES = []

USE_TZ = True

COMPRESS_BACKENDS = {
    "css": {
        "BACKEND": "dj_assets.backends.default.SimpleCompressorBackend",
    },
    "js": {
        "BACKEND": "dj_assets.backends.default.SimpleCompressorBackend",
    },
}
