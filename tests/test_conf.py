from unittest.mock import patch

from django.conf import settings as django_settings
from django.test import SimpleTestCase
from django.test.utils import override_settings

from dj_assets.conf import AssetsSettings, settings


class ConfTestCase(SimpleTestCase):
    def test_sri_hashes_defaults(self):
        conf = AssetsSettings()
        self.assertEqual(conf.SRI_HASHES, ())

    @override_settings(DJ_ASSETS={"SRI_HASHES": ("sha256", "SHA384")})
    def test_sri_hashes_normalized(self):
        conf = AssetsSettings()
        self.assertEqual(conf.SRI_HASHES, ("sha256", "sha384"))

    @override_settings(DJ_ASSETS={"SRI_HASHES": "sha512"})
    def test_sri_hashes_string(self):
        conf = AssetsSettings()
        self.assertEqual(conf.SRI_HASHES, ("sha512",))

    @override_settings(DJ_ASSETS={"SRI_HASHES": ("md5",)})
    def test_sri_hashes_invalid(self):
        conf = AssetsSettings()
        with self.assertRaisesMessage(
            Exception, "DJ_ASSETS['SRI_HASHES'] setting only supports"
        ):
            _ = conf.SRI_HASHES

    @override_settings(DJ_ASSETS={"SRI_CROSSORIGIN": "anonymous"})
    def test_sri_crossorigin(self):
        conf = AssetsSettings()
        self.assertEqual(conf.SRI_CROSSORIGIN, "anonymous")


class CachedSettingsTestCase(SimpleTestCase):
    def test_value_is_worked_out_once(self):
        conf = AssetsSettings()
        with patch.object(
            conf, "_configure_url", wraps=conf._configure_url
        ) as configure:
            self.assertEqual(conf.URL, conf.URL)
        self.assertEqual(configure.call_count, 1)

    def test_override_settings_replaces_cached_values(self):
        self.assertEqual(settings.OUTPUT_DIR, "CACHE")
        with override_settings(DJ_ASSETS={"OUTPUT_DIR": "other"}):
            self.assertEqual(settings.OUTPUT_DIR, "other")
        self.assertEqual(settings.OUTPUT_DIR, "CACHE")

    def test_default_that_follows_a_django_setting(self):
        with override_settings(DEBUG=False):
            self.assertIs(settings.ENABLED, True)
            with override_settings(DEBUG=True):
                self.assertIs(settings.ENABLED, False)
            self.assertIs(settings.ENABLED, True)

    @override_settings(DJ_ASSETS={}, DEBUG=True)
    def test_default_follows_debug_when_no_signal_is_sent(self):
        self.assertIs(settings.ENABLED, False)
        django_settings.DEBUG = False
        self.assertIs(settings.ENABLED, True)

    @override_settings(DJ_ASSETS={})
    def test_assigning_and_deleting_replaces_cached_values(self):
        self.assertEqual(settings.OUTPUT_DIR, "CACHE")
        settings.OUTPUT_DIR = "other"
        self.assertEqual(settings.OUTPUT_DIR, "other")
        del settings.OUTPUT_DIR
        self.assertEqual(settings.OUTPUT_DIR, "CACHE")
