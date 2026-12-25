class CompressorError(Exception):
    """
    A general error of the compressor
    """


class UncompressableFileError(Exception):
    """
    This exception is raised when a file cannot be compressed
    """


class FilterError(Exception):
    """
    This exception is raised when a filter fails
    """


class ParserError(Exception):
    """
    This exception is raised when the parser fails
    """


class OfflineGenerationError(Exception):
    """
    Offline compression generation related exceptions
    """


class FilterDoesNotExist(Exception):
    """
    Raised when a filter class cannot be found.
    """


class TemplateDoesNotExist(Exception):
    """
    This exception is raised when a template does not exist.
    """


class TemplateSyntaxError(Exception):
    """
    This exception is raised when a template syntax error is encountered.
    """
