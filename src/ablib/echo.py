# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Print messages encoding save. It is also possible to printing during a time
controlled output scheduler.
"""

import atexit
import logging
import os
import queue
import sys
import threading
import time

if os.name == "nt":
    _timer = time.perf_counter
else:
    _timer = time.time

logger = logging.getLogger(__name__)

ECHO_INTERVAL = 0.1  # do not set it to small!
_echoingscheduler = None


# ============================================================================ #


class EchoingScheduler(threading.Thread):
    """
    This thread controls the output of messages, presented as a time controlled
    echoing scheduler. It works during a queue and outputs only what is
    necessary within a time interval (messages printed with argument end='\r'
    will collected and reduced before printing). That minimizes the output
    and process time.
    """

    def __init__(self):
        super().__init__()

        # Set controlling objects
        self.stop = threading.Event()
        self.echo_queue = queue.Queue()

        # Set the start parameter
        self.daemon = True
        self.start()

    def run(self):
        """Presents the scheduler loop"""
        remain_interval = 0.0
        while not self.stop.wait(remain_interval):
            try:
                buf = []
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

            except Exception as err:
                logger.debug(err)

    def terminate(self):
        """Terminate the echoing scheduler"""
        global _echoingscheduler
        self.echo_queue.join()
        self.stop.set()
        self.join()
        _echoingscheduler = None


class FileWrapper:
    def __init__(self, file):
        """
        Wraps the file writing inside a try-except clause for catching and
        solving potential UnicodeEncodeErrors.
        """
        self.file = file

    def write(self, s):
        """Write the string to the file object."""
        try:
            self.file.write(s)
        except UnicodeEncodeError:
            s_bytes = s.encode(self.file.encoding, "backslashreplace")
            s = s_bytes.decode(self.file.encoding)
            self.file.write(s)


# ============================================================================ #


def iecho(*objects, **kwargs):
    """
    Print the given objects instantly.
    It uses python's standard print function, but encoded depending on the
    stdout encoding. All arguments are equal to the standard print function.
    """
    kwargs["file"] = FileWrapper(kwargs.get("file", sys.stdout))
    print(*objects, **kwargs)


def qecho(*objects, **kwargs):
    """
    Print the given objects queued.
    It pipes the messages to the echoing scheduler and prints it combined and
    scheduled. All arguments are equal to the standard print function.
    """
    global _echoingscheduler
    if _echoingscheduler is None:
        _echoingscheduler = EchoingScheduler()
        atexit.register(_echoingscheduler.terminate)
    _echoingscheduler.echo_queue.put((objects, kwargs))


def join():
    """
    Blocks until all unfinished messages in the echoing scheduler have been
    processed.
    """
    if _echoingscheduler is None:
        return
    if not _echoingscheduler.echo_queue.empty():
        _echoingscheduler.echo_queue.join()
