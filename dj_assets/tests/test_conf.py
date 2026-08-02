from django.test import SimpleTestCase
from django.test.utils import override_settings

from dj_assets.conf import AssetsSettings, settings


class ConfTestCase(SimpleTestCase):
    def test_filter_defaults(self):
        # This uses the settings from dj_assets/test_settings.py
        # which contains no values for filters and therefore uses the defaults.
        self.assertEqual(settings.FILTERS, {})

    @override_settings(ASSETS={"FILTERS": dict(css=["ham"], js=["spam"])})
    def test_filters_by_main_setting(self):
        # Create a fresh settings instance to pick up the override
        conf = AssetsSettings()
        self.assertEqual(conf.FILTERS["css"], ["ham"])
        self.assertEqual(conf.FILTERS["js"], ["spam"])

    def test_sri_hashes_defaults(self):
        conf = AssetsSettings()
        self.assertEqual(conf.SRI_HASHES, ())

    @override_settings(ASSETS={"SRI_HASHES": ("sha256", "SHA384")})
    def test_sri_hashes_normalized(self):
        conf = AssetsSettings()
        self.assertEqual(conf.SRI_HASHES, ("sha256", "sha384"))

    @override_settings(ASSETS={"SRI_HASHES": "sha512"})
    def test_sri_hashes_string(self):
        conf = AssetsSettings()
        self.assertEqual(conf.SRI_HASHES, ("sha512",))

    @override_settings(ASSETS={"SRI_HASHES": ("md5",)})
    def test_sri_hashes_invalid(self):
        conf = AssetsSettings()
        with self.assertRaisesMessage(
            Exception, "ASSETS['SRI_HASHES'] setting only supports"
        ):
            _ = conf.SRI_HASHES

    @override_settings(ASSETS={"SRI_CROSSORIGIN": "anonymous"})
    def test_sri_crossorigin(self):
        conf = AssetsSettings()
        self.assertEqual(conf.SRI_CROSSORIGIN, "anonymous")
