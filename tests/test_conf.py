from django.test import SimpleTestCase
from django.test.utils import override_settings

from dj_assets.conf import AssetsSettings


class ConfTestCase(SimpleTestCase):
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
