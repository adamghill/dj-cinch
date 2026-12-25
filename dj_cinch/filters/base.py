from __future__ import annotations

import logging
import os
import shlex
import signal
import subprocess
from collections.abc import Callable
from concurrent.futures import Future
from importlib import import_module
from platform import system
from typing import IO, Any

if system() != "Windows":
    from shlex import quote as shell_quote
else:
    from subprocess import list2cmdline

    def shell_quote(s: str) -> str:
        # shlex.quote/pipes.quote is not compatible with Windows
        return list2cmdline([s])


from django.core.exceptions import ImproperlyConfigured
from django.core.files.temp import NamedTemporaryFile
from django.utils.encoding import smart_str

from dj_cinch.cache import cache, get_precompiler_cachekey
from dj_cinch.conf import settings
from dj_cinch.exceptions import FilterError
from dj_cinch.offline.workers import current_workers, waiting
from dj_cinch.utils import get_mod_func

logger = logging.getLogger("dj_cinch.filters")


class FilterBase:
    """
    A base class for filters that does nothing.

    Subclasses should implement `input` and/or `output` methods which must
    return a string or raise a NotImplementedError.
    """

    # Since precompiling moves files around, it breaks url()
    # statements in css files. therefore we run the absolute and relative filter
    # on precompiled css files even if compression is disabled.
    # This flag allows those filters to do so.
    run_with_compression_disabled: bool = False

    def __init__(
        self,
        content: str,
        attrs: dict[str, str] | None = None,
        filter_type: str | None = None,
        filename: str | None = None,
        verbose: int = 0,
        charset: str | None = None,
        **kwargs: Any,
    ) -> None:
        self.type: str | None = filter_type or getattr(self, "type", None)
        self.content = content
        self.verbose: int = verbose or 0
        self.logger: logging.Logger = logger
        self.filename: str | None = filename
        self.charset: str | None = charset

    def input(self, **kwargs: Any) -> str:
        raise NotImplementedError

    def output(self, **kwargs: Any) -> str:
        raise NotImplementedError


class CallbackOutputFilter(FilterBase):
    """
    A filter which takes function path in `callback` attribute, imports it
    and uses that function to filter output string::

        class MyFilter(CallbackOutputFilter):
            callback = 'path.to.my.callback'

    Callback should be a function which takes a string as first argument and
    returns a string.
    """

    callback: str | None = None
    args: list[Any] = []
    kwargs: dict[str, Any] = {}
    dependencies: list[str] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if self.callback is None:
            raise ImproperlyConfigured(
                f"The callback filter {self.__class__.__name__} must define a 'callback' attribute."
            )
        try:
            mod_name, func_name = get_mod_func(self.callback)
            func = getattr(import_module(mod_name), func_name)
        except (ImportError, TypeError) as e:
            if self.dependencies:
                if len(self.dependencies) == 1:
                    warning = f"dependency ({self.dependencies[0]}) is"
                else:
                    warning = "dependencies ({}) are".format(", ".join(self.dependencies))
            else:
                warning = ""
            raise ImproperlyConfigured(
                f"The callback {self.callback} couldn't be imported. Make sure the {warning} "
                "correctly installed."
            ) from e
        except AttributeError as e:
            raise ImproperlyConfigured(
                f"An error occurred while importing the callback filter {self}: {e}"
            ) from e
        else:
            self._callback_func: Callable[..., str] = func

    def output(self, **kwargs: Any) -> str:
        ret = self._callback_func(self.content, *self.args, **self.kwargs)
        assert isinstance(ret, str)
        return ret


class CommandInputFilter(FilterBase):
    """
    A filter subclass that runs an external command on each input hunk
    before concatenation.

    By default commands are executed without a shell (``shell=False``).
    Set ``shell = True`` on a subclass if your command genuinely needs shell
    features such as pipes or redirection.
    """

    command: str | None = None
    options: tuple[tuple[str, Any], ...] | dict[str, Any] = ()
    default_encoding: str = getattr(settings, "FILE_CHARSET", "utf-8")
    shell: bool = False

    def __init__(self, content: str, command: str | None = None, **kwargs: Any) -> None:
        super().__init__(content, **kwargs)
        self.cwd: str | None = None

        if command:
            self.command = command
        if self.command is None:
            raise FilterError("Required attribute 'command' not given")

        if isinstance(self.options, dict):
            # turn dict into a tuple
            new_options: tuple[tuple[str, Any], ...] = ()
            for item in self.options.items():
                new_options += (item,)
            self.options = new_options

        # append kwargs to self.options
        for item in kwargs.items():
            self.options += (item,)

        self.stdout: int = subprocess.PIPE
        self.stdin: int = subprocess.PIPE
        self.stderr: int = subprocess.PIPE
        self.infile: IO[bytes] | IO[str] | None = None
        self.outfile: IO[str] | None = None

    def _build_argv(self, options: dict[str, Any]) -> list[str]:
        """
        Split the command string into an argument list and replace standalone
        ``{placeholder}`` tokens with their values.

        This avoids ``shell=True`` and prevents shell metacharacters in
        filenames/options from being interpreted.
        """
        posix = system() != "Windows"
        assert self.command is not None  # __init__ checks it
        tokens = shlex.split(self.command, posix=posix)
        argv: list[str] = []
        for token in tokens:
            replaced = False
            for key, value in options.items():
                placeholder = f"{{{key}}}"
                if token == placeholder:
                    argv.extend(self._get_arguments(key, value))
                    replaced = True
                    break
                elif placeholder in token:
                    raise FilterError(
                        f"Placeholder '{key}' must be a separate argument when "
                        "shell=False. Either restructure the command so "
                        f"'{placeholder}' is its own argument, or set shell=True on the "
                        f"filter class. Command: {self.command}"
                    )
            if not replaced:
                argv.append(token)
        return argv

    def _get_arguments(self, key: str, value: Any) -> list[str]:
        """
        Return the arguments that replace the ``{key}`` placeholder.
        """
        return [str(value)]

    def _stop(self, proc: subprocess.Popen) -> None:
        if self.shell and system() != "Windows":
            # Killing only the shell leaves its commands running
            os.killpg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
        proc.communicate()

    def _run_command(self, **kwargs: Any) -> str:
        assert self.command is not None  # __init__ checks it
        encoding = self.default_encoding
        options = dict(self.options)

        if self.infile is None and "{infile}" in self.command:
            # create temporary input file if needed
            if self.filename is None:
                self.infile = NamedTemporaryFile(mode="wb")
                self.infile.write(self.content.encode(encoding))
                self.infile.flush()
                options["infile"] = self.infile.name
            else:
                # we use source file directly, which may be encoded using
                # something different than utf8. If that's the case file will
                # be included with charset="something" html attribute and
                # charset will be available as filter's charset attribute
                encoding = self.charset or encoding
                self.infile = open(self.filename)  # noqa: SIM115 - closed below
                options["infile"] = self.filename

        if "{outfile}" in self.command and "outfile" not in options:
            # create temporary output file if needed
            ext = (self.type and f".{self.type}") or ""
            self.outfile = NamedTemporaryFile(mode="r+", suffix=ext)
            options["outfile"] = self.outfile.name

        try:
            if self.shell:
                # Quote infile and outfile for spaces etc. before formatting.
                shell_options = options.copy()
                if "infile" in shell_options:
                    shell_options["infile"] = shell_quote(shell_options["infile"])
                if "outfile" in shell_options:
                    shell_options["outfile"] = shell_quote(shell_options["outfile"])
                command = self.command.format(**shell_options)
                proc = subprocess.Popen(  # noqa: S602 - only if the filter class sets shell
                    command,
                    shell=True,
                    # The shell and its commands are stopped together
                    start_new_session=system() != "Windows",
                    cwd=self.cwd,
                    stdout=self.stdout,
                    stdin=self.stdin,
                    stderr=self.stderr,
                )
            else:
                command = self._build_argv(options)
                proc = subprocess.Popen(  # noqa: S603 - the command comes from the settings
                    command,
                    cwd=self.cwd,
                    stdout=self.stdout,
                    stdin=self.stdin,
                    stderr=self.stderr,
                )
            # if infile is None then send content to process' stdin
            content = self.content.encode(encoding) if self.infile is None else None
            timeout = settings.COMMAND_TIMEOUT
            try:
                with waiting():
                    filtered, err = proc.communicate(content, timeout=timeout)
            except subprocess.TimeoutExpired as e:
                self._stop(proc)
                raise FilterError(
                    f"{self.__class__.__name__} ({self.command!r}) was stopped because "
                    f"it took longer than {timeout} seconds. "
                    "DJ_CINCH['COMMAND_TIMEOUT'] sets the limit."
                ) from e
            filtered, err = filtered.decode(encoding), err.decode(encoding)
        except OSError as e:
            raise FilterError(
                f"Unable to apply {self.__class__.__name__} ({self.command!r}): {e}"
            ) from e
        else:
            if proc.wait() != 0:
                # command failed, raise FilterError exception
                if not err:
                    err = f"Unable to apply {self.__class__.__name__} ({self.command})"
                    if filtered:
                        err += f"\n{filtered}"
                raise FilterError(err)

            if self.verbose:
                self.logger.debug(err)

            outfile_path = options.get("outfile")
            if outfile_path:
                with open(outfile_path, encoding=encoding) as file:
                    filtered = file.read()
        finally:
            if self.infile is not None:
                self.infile.close()
            if self.outfile is not None:
                self.outfile.close()
        return smart_str(filtered)

    def input(self, **kwargs: Any) -> str:
        return self._run_command(**kwargs)


class CompilerFilter(CommandInputFilter):
    """
    A ``CommandInputFilter`` for filters that were written for django-compressor.

    Those often put several arguments in one option, such as
    ``("args", "--use autoprefixer")``, and rely on a shell to split them. This
    class splits them without a shell. File names stay one argument.
    """

    file_placeholders: tuple[str, ...] = ("infile", "outfile", "filename")

    def _get_arguments(self, key: str, value: Any) -> list[str]:
        if key in self.file_placeholders:
            return super()._get_arguments(key, value)
        return shlex.split(str(value), posix=system() != "Windows")


class CommandOutputFilter(CommandInputFilter):
    """
    A filter subclass that runs an external command on the fully assembled
    output. It shares the same command handling as ``CommandInputFilter``,
    but is invoked at the output stage of the ``FiltersBackend`` pipeline.
    """

    def input(self, **kwargs: Any) -> str:
        raise NotImplementedError

    def output(self, **kwargs: Any) -> str:
        return self._run_command(**kwargs)


class CachedCommandInputFilter(CommandInputFilter):
    def __init__(self, mimetype: str, *args: Any, **kwargs: Any) -> None:
        self.mimetype: str = mimetype
        super().__init__(*args, **kwargs)

    def start(self) -> Future | None:
        """
        Start the command, if ``manage.py compress`` runs. Blocks often share files,
        so the result is also used for the same file in other blocks.
        """
        workers = current_workers()
        if workers is None:
            return None
        key = (self.command, self.type, self.filename, self.charset, self.content)
        return workers.run_once(key, self._input)

    def input(self, **kwargs: Any) -> str:
        future = self.start()
        if future is None:
            return self._input(**kwargs)
        with waiting():
            return future.result()

    def _input(self, **kwargs: Any) -> str:
        if self.mimetype in settings.CACHEABLE_PRECOMPILERS:
            key = self.get_cache_key()
            data = cache.get(key)
            if data is not None:
                return smart_str(data)
            filtered = super().input(**kwargs)
            cache.set(key, filtered, settings.REBUILD_TIMEOUT)
            return filtered
        else:
            return super().input(**kwargs)

    def get_cache_key(self) -> str:
        return get_precompiler_cachekey(self.command, self.content)
