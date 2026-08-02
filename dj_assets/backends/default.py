from dj_assets.backends.base import BaseCompressorBackend


class SimpleCompressorBackend(BaseCompressorBackend):
    """
    A simple backend that performs no compression, just returning the content as-is.
    Used for simple concatenation of files.
    """

    def compress(self, content, **kwargs):
        return content
