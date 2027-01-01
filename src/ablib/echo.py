"""Print encoding-safe, instantly or timed; replace whole lines in terminals."""

import atexit
import logging
import os
import queue
import re
import sys
import threading
import time
import unicodedata
from collections.abc import Iterable
from typing import TextIO, TypedDict, Unpack, cast

logger = logging.getLogger(__name__)

#: Interval in seconds of :class:`EchoingScheduler`; don't set it too small.
ECHO_INTERVAL = 0.1
_echoingscheduler: "EchoingScheduler | None" = None
# Codes of a terminal that take no space, e.g. for colours
_ESCAPE_CODES = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
# Windows consoles go to the next row after the last column, other terminals
# before the next character
_WRAPS_AT_ONCE = sys.platform == "win32"


# ============================================================================ #


class PrintKwargs(TypedDict, total=False):
    """Keyword arguments of :func:`print`."""

    sep: str | None
    end: str | None
    file: TextIO
    flush: bool


# The arguments of a print call
type Message = tuple[tuple[object, ...], PrintKwargs]


class EchoingScheduler(threading.Thread):
    r"""Print queued messages at timed intervals.

    Of consecutive messages ending with ``\r`` within an interval, only the last
    one is printed. That reduces the output and the time it takes.
    """

    def __init__(self) -> None:
        super().__init__()

        # Set controlling objects
        self.stop = threading.Event()
        self.echo_queue: queue.Queue[Message] = queue.Queue()

        # Set the start parameter
        self.daemon = True
        self.start()

    # ========== #

    def __echo(self, message: Message) -> None:
        """Print the message; an error is only logged."""
        try:
            iecho(*message[0], **message[1])
        except Exception as err:  # the thread must go on
            logger.debug(err, exc_info=True)

    # ========== #

    def run(self) -> None:
        """Run the scheduler loop."""
        remain_interval = 0.0
        while not self.stop.wait(remain_interval):
            pending: Message | None = None
            count = 0
            tstamp = time.perf_counter() + ECHO_INTERVAL
            while not self.echo_queue.empty() and time.perf_counter() < tstamp:
                message = self.echo_queue.get()
                count += 1
                if (message[1].get("end") or "").endswith("\r"):
                    pending = message
                else:
                    if pending:
                        self.__echo(pending)
                        pending = None
                    self.__echo(message)
            if pending:
                self.__echo(pending)
            # Not earlier, as join() waits for the output
            for _i in range(count):
                self.echo_queue.task_done()
            remain_interval = max(tstamp - time.perf_counter(), 0.0)

    def terminate(self) -> None:
        """Print the remaining messages and stop the scheduler."""
        global _echoingscheduler
        self.echo_queue.join()
        self.stop.set()
        self.join()
        _echoingscheduler = None


class FileWrapper:
    """Text file that escapes characters its encoding lacks."""

    def __init__(self, file: TextIO) -> None:
        self.file = file

    def write(self, s: str) -> None:
        """Write the string to the file."""
        try:
            self.file.write(s)
        except UnicodeEncodeError:
            s_bytes = s.encode(self.file.encoding, "backslashreplace")
            s = s_bytes.decode(self.file.encoding)
            self.file.write(s)

    def flush(self) -> None:
        """Flush the file."""
        self.file.flush()


# ============================================================================ #


def _get_width(text: str) -> int:
    """Return the number of columns of the text in a terminal."""
    if text.isascii() and "\x1b" not in text:
        return len(text)  # much faster for the usual text
    return sum(
        0
        if unicodedata.combining(char)
        else 1 + (unicodedata.east_asian_width(char) in "WF")
        for char in _ESCAPE_CODES.sub("", text)
    )


class TerminalWrapper:
    r"""Terminal in which text after ``\r`` replaces the whole line.

    Otherwise the end of a longer line stays visible. Everything else is passed
    on to the wrapped file.
    """

    def __init__(self, file: TextIO) -> None:
        self.file = file
        self._width = 0  # columns of the current line
        self._returned = False  # the cursor is at its start

    def __getattr__(self, name: str) -> object:
        return getattr(self.file, name)

    # ========== #

    def __get_columns(self) -> int:
        """Return the current width of the terminal, 0 if it is unknown."""
        try:
            return os.get_terminal_size(self.file.fileno()).columns
        except (AttributeError, OSError, ValueError):
            return 0

    def __replace(self, text: str, width: int) -> str:
        """Return the text with blanks for the rest of a line of ``width``."""
        columns = self.__get_columns() if width else 0
        if columns and width >= columns:
            if not _WRAPS_AT_ONCE:
                # Blanks first: backspaces after the last column differ between
                # terminals, and a wide character may leave that column empty
                return " " * columns + "\r" + text
            width = columns - 1
        rest = max(width - _get_width(text), 0)
        return text + " " * rest + "\b" * rest

    # ========== #

    def write(self, s: str) -> int:
        """Write the string and blank the rest of a replaced line."""
        width, returned = self._width, self._returned
        output = []
        for i, part in enumerate(s.split("\r")):
            if i:
                output.append("\r")
                returned = True
            if not part:
                continue
            first, newline, others = part.partition("\n")
            if returned and first:
                output.append(self.__replace(first, width))
                width = 0
            else:
                output.append(first)
            width += _get_width(first)
            if newline:
                output.append(newline + others)
                width = _get_width(others.rpartition("\n")[2])
            returned = False
        self.file.write("".join(output))
        # Not if it failed, e.g. because of the encoding
        self._width, self._returned = width, returned
        return len(s)

    def writelines(self, lines: Iterable[str]) -> None:
        """Write the strings like :meth:`write`."""
        for line in lines:
            self.write(line)


def wrap_stdout(force: bool = False) -> None:
    r"""Let text after ``\r`` replace the whole line in a terminal.

    Call it once at the start of an application. Then all output to
    :data:`sys.stdout`, e.g. of :func:`print`, looks as in a
    :class:`ablib.ui.console.RedirectTextOut`. Files and pipes aren't changed.

    ``force`` is for terminals that aren't recognised, e.g. of some IDEs. Files
    and a :class:`~ablib.ui.console.RedirectTextOut` would get extra blanks and
    backspaces.
    """
    file = sys.stdout
    if not file or isinstance(file, TerminalWrapper):
        return
    if force or file.isatty():
        sys.stdout = cast("TextIO", TerminalWrapper(file))


# ============================================================================ #


def iecho(*objects: object, **kwargs: Unpack[PrintKwargs]) -> None:
    """Print the objects instantly.

    The arguments are those of :func:`print`. Characters the encoding of the
    output lacks are escaped.
    """
    file = kwargs.get("file")
    if file is None:
        file = sys.stdout
        if file is None:
            return  # like print, e.g. a windowed application
    sep, end = kwargs.get("sep"), kwargs.get("end")
    text = (" " if sep is None else sep).join(map(str, objects))
    wrapper = FileWrapper(file)
    # At once, unlike print: each write to a console may wait for the GUI
    wrapper.write(text + ("\n" if end is None else end))
    if kwargs.get("flush"):
        wrapper.flush()


def qecho(*objects: object, **kwargs: Unpack[PrintKwargs]) -> None:
    """Print the objects via the queue of the echoing scheduler.

    The arguments are those of :func:`print`; see :class:`EchoingScheduler`.
    """
    global _echoingscheduler
    if _echoingscheduler is None:
        _echoingscheduler = EchoingScheduler()
        atexit.register(_echoingscheduler.terminate)
    _echoingscheduler.echo_queue.put((objects, kwargs))


def join() -> None:
    """Block until the echoing scheduler has processed all messages."""
    if _echoingscheduler is not None:
        _echoingscheduler.echo_queue.join()
