class BaseCompressorBackend:
    def __init__(self, options=None):
        self.options = options or {}

    def compress(self, content, **kwargs):
        """
        Process the content and return the compressed string.

        :param content: The content to compress (str).
        :param kwargs: Additional context (e.g., filename, charset).
        :return: Compressed content (str).
        """
        raise NotImplementedError
