"""Print messages encoding-safe, instantly or via a timed output scheduler."""

import atexit
import logging
import queue
import sys
import threading
import time
from typing import TextIO, TypedDict, Unpack

logger = logging.getLogger(__name__)

#: Interval in seconds of :class:`EchoingScheduler`; don't set it too small.
ECHO_INTERVAL = 0.1
_echoingscheduler: "EchoingScheduler | None" = None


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
