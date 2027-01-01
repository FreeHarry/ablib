"""Logging kit that simplifies the logging setup of an application."""

import atexit
import contextlib
import getpass
import logging
import logging.handlers
import os
import platform
import re
import sys
import time
from collections import deque
from collections.abc import Mapping
from io import TextIOWrapper
from pathlib import Path
from typing import Any, Literal, TextIO

from ablib.etc import StrPath

# Some variables
HOSTNAME = platform.node()
USERNAME = getpass.getuser()
APPNAME = str(Path(sys.argv[0]).absolute())
#: Default title in the header of the logfile; it names the running script.
TITLE = f"LOGGING OF {APPNAME}"

# Logfile settings
LOGFILE_ENCODING = "utf-8"
#: Size in bytes at which the logfile is rotated (50 MB).
LOGFILE_MAX_BYTES = 50 * 10**6
#: Number of old logfiles kept when the logfile is rotated.
LOGFILE_BACKUP_COUNT = 1
EXCEPTION_INDENTATION = 33  # column of the message in a logfile line
#: Replaces the newlines of a message in the logfile.
NEWLINE_SYMBOL = "⮐"  # Alternatives: ⮐ ⮒ ␊ ␤ ⏎ ↵ ␍

#: Maximum number of messages per level kept in :data:`log_collector`.
LOG_COLLECTOR_MAXLEN = 10000

#: Set to `True` by the first successful call of :func:`init_logging`.
LOGGING_IS_INITIALIZED = False

#: Logged messages by level name, e.g. ``log_collector.get("ERROR")``. Each
#: value is a deque of the flat messages (see :func:`flatten_message`).
log_collector: dict[str, deque[str]] = {}

#: Date and time format of the log messages, see :func:`time.strftime`.
dt_format_str = "%Y-%m-%d %H:%M:%S"

# Regular expression for the different newline representations.
REPLACE_NL_REGEX = re.compile(r"\r\n|\r|\n")

# Nonpublic
_stderr_org = sys.stderr
_stderr_redirecting_initialized = False
# Default of `init_logging`: sys.stdout at call time
_STDOUT: Any = object()

# ============================================================================ #


def init_sys_stderr_redirecting() -> None:
    """Redirect :data:`sys.stderr` also to a logfile.

    The file is given by the environment variable :code:`ERRORLOGFILE`; by
    default it is the application path with the suffix ``.log`` appended.
    """
    global _stderr_redirecting_initialized
    if _stderr_redirecting_initialized:
        return
    _stderr_redirecting_initialized = True

    caption = f"■ {{}} | {USERNAME}@{HOSTNAME}"
    header = "\n".join(
        [
            len(TITLE) * "━",
            TITLE,
            len(TITLE) * "━",
        ]
    )

    sys.stderr = RedirectStderrFileHandler(header, caption, indent=2)
    atexit.register(sys.stderr.close)


def init_logging(
    logstream: TextIO | None = _STDOUT,
    logfile: StrPath | None = None,
    level: int | str | None = None,
    logstream_level: int | str = logging.DEBUG,
    logfile_level: int | str = logging.DEBUG,
    logstream_fmt: str | None = None,
    title: str | None = None,
) -> None:
    r"""Initialise logging to ``logstream`` and/or ``logfile``.

    ``logstream`` defaults to :data:`sys.stdout`. A value of `None` disables the
    respective output; if both are `None`, only the :data:`log_collector` gets
    the messages.

    ``logstream_level`` and ``logfile_level`` set the loglevel separately,
    either as number or as level name (e.g. "info"); ``level`` overrides both.

    ``logstream_fmt`` replaces the default format of the logstream, e.g.
    "%(message)s" for plain messages. ``title`` replaces :data:`TITLE` in the
    logfile header.

    The logfile is utf-8 encoded and rotated at :data:`LOGFILE_MAX_BYTES`. Each
    message takes one line: its newlines are replaced by :data:`NEWLINE_SYMBOL`.
    Exception tracebacks follow indented to the message column. Empty messages
    are not written to the logfile. The extra attributes :code:`insert_before`
    and :code:`insert_after` of a log call add text around the logfile line,
    e.g. ``extra={"insert_before": "\n"}`` for an empty line before.

    Every message also goes into the :data:`log_collector`, whatever the levels
    are.

    All previous logging handlers are closed and removed, so call it as early as
    possible in the application. Raise :exc:`LogfileError` if the logfile can't
    be opened. After the first successful call :data:`LOGGING_IS_INITIALIZED` is
    `True`.
    """
    global LOGGING_IS_INITIALIZED
    if level is not None:
        logstream_level = logfile_level = level
    if logstream is _STDOUT:
        logstream = sys.stdout
    handlers: list[logging.Handler] = [LogCollectorHandler()]
    if logstream:
        hdl = logging.StreamHandler(stream=logstream)
        hdl.setLevel(_normalize_level(logstream_level))
        if logstream_fmt is None:
            logstream_fmt = (
                "\n"
                "[%(levelname)s | %(asctime)s | "
                "%(threadName)s::%(pathname)s::%(lineno)s::%(name)s]\n"
                "%(message)s"
            )
        hdl.setFormatter(logging.Formatter(logstream_fmt, dt_format_str))
        handlers.append(hdl)
    if logfile:
        fmt_str = (
            "%(asctime)-19s | %(levelname)-8s | %(flat_message)s <--> "
            "[%(threadName)s::%(filename)s::%(lineno)s::%(funcName)s::%(name)s]"
        )
        caption = fmt_str % {
            "asctime": "DATE/TIME",
            "levelname": "LEVEL",
            "flat_message": "MESSAGE",
            "threadName": "THREAD",
            "filename": "FILE",
            "lineno": "LINENO",
            "funcName": "FUNCTION",
            "name": "LOGGER",
        }
        if title is None:
            title = TITLE
        header = "\n".join(
            [
                len(title) * "━",
                title,
                len(title) * "━",
                "",
                len(caption) * "─",
                caption,
                len(caption) * "─",
                "",
            ]
        )
        hdl = RotatingFileHandlerWithHeader(
            header=header,
            filename=logfile,
            max_bytes=LOGFILE_MAX_BYTES,
            backup_count=LOGFILE_BACKUP_COUNT,
            encoding=LOGFILE_ENCODING,
        )
        hdl.setLevel(_normalize_level(logfile_level))
        hdl.setFormatter(
            LogfileFormatter(
                fmt_str, dt_format_str, subsequent_indent=EXCEPTION_INDENTATION
            )
        )
        hdl.addFilter(_LogfileFormatterFilter())
        handlers.append(hdl)
    # The root logger lets everything pass; the handlers filter by their own
    # level.
    logging.basicConfig(level=logging.NOTSET, handlers=handlers, force=True)
    LOGGING_IS_INITIALIZED = True


def reset_log_collector() -> None:
    """Remove all messages from the :data:`log_collector`.

    The dict object stays the same, so references to it remain valid.
    """
    log_collector.clear()


def flatten_message(message: str) -> str:
    """Return ``message`` as one line, stripped at the end.

    Newlines are replaced by :data:`NEWLINE_SYMBOL`.
    """
    return REPLACE_NL_REGEX.sub(NEWLINE_SYMBOL, message.rstrip())


def _normalize_level(level: int | str) -> int | str:
    """Return ``level`` as accepted by :meth:`logging.Handler.setLevel`.

    A number stays as it is, a level name is upper-cased.
    """
    if isinstance(level, str):
        return level.upper() or "NOTSET"
    return level


# ============================================================================ #


class LogfileError(OSError):
    """Raised if the logfile can't be opened.

    For example, its directory doesn't exist or isn't writable. It's an
    :exc:`OSError`, so existing handlers still catch it.
    """


class RedirectStderrFileHandler:
    """File-like object that writes to stderr and an error logfile."""

    _granularity = 1  # max-distance in seconds to glue error messages together

    def __init__(self, header: str, caption: str, indent: int = 0) -> None:
        """Set the texts of the logfile.

        :param header: Text at the start of the file.
        :param caption: Caption of each error, a format string for the time.
        :param indent: Indentation of the error messages in characters.
        """
        self.header = header
        self.caption = caption
        self.indent = indent
        self._file: TextIO | None = None
        self._last_time_stamp = 0.0
        self._at_line_start = True

    def write(self, s: str) -> None:
        """Write the text; errors of the logfile are ignored."""
        if _stderr_org:
            # Write also to default/system stderr stream.
            _stderr_org.write(s)

        # Writing to stderr must never raise
        with contextlib.suppress(Exception):
            filename = Path(os.getenv("ERRORLOGFILE", APPNAME + ".log"))
            if self._file is not None and not filename.exists():
                self._file.close()  # deleted by another program
                self._file = None
            if self._file is None:
                # Kept open for later writes; closed by 'close'
                self._file = filename.open("a", encoding="utf-8")
            text = ""
            # Also if the content was cleared by another program in between
            if not filename.stat().st_size:
                text = f"{self.header}\n\n"
                self._at_line_start = True

            curtime = time.time()
            if curtime > self._last_time_stamp + self._granularity:
                if not self._at_line_start:
                    text += "\n"
                caption = self.caption.format(time.strftime(dt_format_str))
                text += f"{caption}\n"
                self._at_line_start = True
            self._last_time_stamp = curtime

            # A write may continue the line of the previous one
            for line in s.splitlines(keepends=True):
                if self._at_line_start and line.strip("\r\n"):
                    text += self.indent * " "
                text += line
                self._at_line_start = line.endswith("\n")

            self._file.write(text)
            self._file.flush()

    def flush(self) -> None:
        """Flush stderr and the logfile."""
        if _stderr_org:
            _stderr_org.flush()
        if self._file:
            self._file.flush()

    def close(self) -> None:
        """Close the logfile, ignoring errors."""
        if self._file:
            try:
                self._file.flush()
                self._file.close()
            except (OSError, ValueError):
                pass


class RotatingFileHandlerWithHeader(logging.handlers.RotatingFileHandler):
    """Rotating file handler with a header at the start of each file."""

    def __init__(
        self,
        header: str,
        filename: StrPath,
        mode: str = "a",
        max_bytes: int = 0,
        backup_count: int = 0,
        encoding: str | None = None,
        delay: bool = False,
        errors: str | None = None,
    ) -> None:
        """Set the ``header``; the rest is as in the base class."""
        self.header = header
        super().__init__(
            filename, mode, max_bytes, backup_count, encoding, delay, errors
        )

    def _open(self) -> TextIOWrapper:
        """Return the opened logfile, a new one with header.

        Raise :exc:`LogfileError` if opening fails.
        """
        try:
            f = super()._open()
            if not Path(f.name).stat().st_size:
                f.write(self.header)
                f.flush()
        except OSError as err:
            raise LogfileError(err) from err
        return f

    def emit(self, record: logging.LogRecord) -> None:
        """Write the record, also if the file was cleared or deleted."""
        if self.stream:
            try:
                if not Path(self.baseFilename).stat().st_size:
                    self.stream.write(self.header)
            except FileNotFoundError:
                self.stream.close()
                self.stream = None  # reopened by the base class with header
            except OSError:
                pass
        super().emit(record)


class LogCollectorHandler(logging.Handler):
    """Collect the flat messages of all records by level name.

    They go to the module's :data:`log_collector`, e.g. to count errors at the
    end of a run.
    """

    def emit(self, record: logging.LogRecord) -> None:
        """Add the message of the record to :data:`log_collector`."""
        try:
            message = flatten_message(record.getMessage())
        except Exception:  # noqa: BLE001 - as in logging
            self.handleError(record)
            return
        messages = log_collector.get(record.levelname)
        if messages is None:
            messages = deque(maxlen=LOG_COLLECTOR_MAXLEN)
            log_collector[record.levelname] = messages
        messages.append(message)


# ============================================================================ #


class MultilineFormatter(logging.Formatter):
    """Formatter for multiline messages."""

    def __init__(
        self,
        fmt: str | None = None,
        datefmt: str | None = None,
        style: Literal["%", "{", "$"] = "%",
        validate: bool = True,
        *,
        defaults: Mapping[str, object] | None = None,
        subsequent_indent: int | str = 2,
        multiline_marker: str = "",
    ) -> None:
        """Set the format of subsequent lines.

        ``subsequent_indent`` is their indentation: a number for the position,
        or a regex pattern that measures the indentation on the first line of
        the message. ``multiline_marker`` is added before each of them. The
        other parameters are those of :class:`logging.Formatter`.
        """
        super().__init__(fmt, datefmt, style, validate, defaults=defaults)
        self.set_subsequent_indent(subsequent_indent, multiline_marker)

    @property
    def subsequent_indent(self) -> int | re.Pattern[str]:
        """The indentation of subsequent lines, a number or a regex."""
        return self._subsequent_indent

    @subsequent_indent.setter
    def subsequent_indent(self, pos: int | str) -> None:
        self._subsequent_indent: int | re.Pattern[str]
        if isinstance(pos, int):
            self._subsequent_indent = pos
        else:
            self._subsequent_indent = re.compile(pos)

    def set_subsequent_indent(self, pos: int | str, marker: str = "") -> None:
        """Set the indentation and the marker of subsequent lines at once."""
        self.subsequent_indent = pos
        self.multiline_marker = marker

    def format(self, record: logging.LogRecord) -> str:
        """Return the formatted record with its subsequent lines indented."""
        output = super().format(record)
        if "\n" in output and (self.subsequent_indent or self.multiline_marker):
            lines = output.splitlines()
            firstline = lines.pop(0)

            if isinstance(self._subsequent_indent, int):
                pos = self._subsequent_indent
            else:
                # If indentation is a regex use it to find the right indentation
                # position (the end of the search match).
                match = self._subsequent_indent.search(firstline)
                pos = match.end() if match else 0
            indent = " " * pos + self.multiline_marker

            lines = [indent + line for line in lines]
            lines.insert(0, firstline)
            output = "\n".join(lines).rstrip("\n")

        return output


class LogfileFormatter(MultilineFormatter):
    """Format logfile messages with text around the output.

    The text comes from the extra attributes :code:`insert_before` and
    :code:`insert_after` of a record.
    """

    def format(self, record: logging.LogRecord) -> str:
        """Return the formatted record with the extra text around it."""
        output = super().format(record)
        insert_before = getattr(record, "insert_before", None)
        if insert_before:
            output = insert_before + output
        insert_after = getattr(record, "insert_after", None)
        if insert_after:
            output += insert_after
        return output


# ============================================================================ #


class _LogfileFormatterFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        """Set the attribute :code:`flat_message` in ``record``.

        See :func:`flatten_message`. Records with an empty message are skipped,
        unless they carry an exception or stack info.
        """
        try:
            message = flatten_message(record.getMessage())
        except (KeyError, TypeError, ValueError):
            # Arguments not fitting the message; the handler reports it
            message = flatten_message(str(record.msg))
        record.flat_message = message
        return bool(message or record.exc_info or record.stack_info)
