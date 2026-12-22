"""Print messages encoding-safe, instantly or via a timed output scheduler."""

import atexit
import logging
import os
import queue
import sys
import threading
import time
from typing import Any, TextIO, TypedDict, Unpack

_timer = time.perf_counter if os.name == "nt" else time.time

logger = logging.getLogger(__name__)

ECHO_INTERVAL = 0.1  # do not set it to small!
_echoingscheduler: "EchoingScheduler | None" = None


# ============================================================================ #


class PrintKwargs(TypedDict, total=False):
    """Keyword arguments of :func:`print`."""

    sep: str | None
    end: str
    file: TextIO
    flush: bool


class EchoingScheduler(threading.Thread):
    r"""Control the output of messages as a time-controlled echoing scheduler.

    It works during a queue and outputs only what is
    necessary within a time interval (messages printed with argument end='\r'
    are collected and reduced before printing). That minimizes the output
    and process time.
    """

    def __init__(self) -> None:
        super().__init__()

        # Set controlling objects
        self.stop = threading.Event()
        self.echo_queue: queue.Queue[tuple[tuple[object, ...], PrintKwargs]] = (
            queue.Queue()
        )

        # Set the start parameter
        self.daemon = True
        self.start()

    def run(self) -> None:
        """Presents the scheduler loop."""
        remain_interval = 0.0
        while not self.stop.wait(remain_interval):
            try:
                buf: list[Any] = []
                tstamp = _timer() + ECHO_INTERVAL
                while not self.echo_queue.empty() and _timer() < tstamp:
                    objects, kwargs = self.echo_queue.get()
                    self.echo_queue.task_done()
                    if kwargs.get("end", "").endswith("\r"):
                        buf = [objects, kwargs]
                    else:
                        if buf:
                            iecho(*buf[0], **buf[1])
                            buf = []
                        iecho(*objects, **kwargs)

                if buf:
                    iecho(*buf[0], **buf[1])
                remain_interval = max(tstamp - _timer(), 0.0)

            except Exception as err:  # noqa: BLE001 - thread must go on
                logger.debug(err)

    def terminate(self) -> None:
        """Terminate the echoing scheduler."""
        global _echoingscheduler
        self.echo_queue.join()
        self.stop.set()
        self.join()
        _echoingscheduler = None


class FileWrapper:
    def __init__(self, file: TextIO) -> None:
        """Write to the file, resolving UnicodeEncodeErrors."""
        self.file = file

    def write(self, s: str) -> None:
        """Write the string to the file object."""
        try:
            self.file.write(s)
        except UnicodeEncodeError:
            s_bytes = s.encode(self.file.encoding, "backslashreplace")
            s = s_bytes.decode(self.file.encoding)
            self.file.write(s)

    def flush(self) -> None:
        """Flush the file object."""
        self.file.flush()


# ============================================================================ #


def iecho(*objects: object, **kwargs: Unpack[PrintKwargs]) -> None:
    """Print the given objects instantly.

    It uses Python's print function, encoded for the stdout encoding. The
    arguments are those of print.
    """
    wrapper = FileWrapper(kwargs.get("file", sys.stdout))
    # Forwards print's own options as given; ty can't pick an overload
    print(  # ty: ignore[no-matching-overload]
        *objects, **{**kwargs, "file": wrapper}
    )


def qecho(*objects: object, **kwargs: Unpack[PrintKwargs]) -> None:
    """Print the given objects queued.

    It pipes the messages to the echoing scheduler, which prints them combined
    and scheduled. The arguments are those of print.
    """
    global _echoingscheduler
    if _echoingscheduler is None:
        _echoingscheduler = EchoingScheduler()
        atexit.register(_echoingscheduler.terminate)
    _echoingscheduler.echo_queue.put((objects, kwargs))


def join() -> None:
    """Block until the echoing scheduler has processed all messages."""
    if _echoingscheduler is None:
        return
    if not _echoingscheduler.echo_queue.empty():
        _echoingscheduler.echo_queue.join()
