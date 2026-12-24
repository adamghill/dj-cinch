from dj_assets.utils import staticfiles
from dj_assets.storage import CompressorFileStorage


class CompressorFinder(staticfiles.finders.BaseStorageFinder):
    """
    A staticfiles finder that looks in DJ_ASSETS['ROOT']
    for compressed files, to be used during development
    with staticfiles development file server or during
    deployment.
    """

    storage = CompressorFileStorage

    def list(self, ignore_patterns):
        return []
