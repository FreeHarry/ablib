# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Logging kit for simplifying the integration of logging inside an application.
"""

import atexit
import getpass
import logging
import logging.handlers
import os
import platform
import re
import sys
import time

# Some variables
HOSTNAME = platform.node()
USERNAME = getpass.getuser()
APPNAME = os.path.abspath(sys.argv[0])
TITLE = "LOGGING OF {}".format(APPNAME)

# Default date time formatting
dt_format_str = "%Y-%m-%d %H:%M:%S"

# Nonpublic
_stderr_org = sys.stderr
_stderr_redirecting_initialized = False

# ============================================================================ #


def init_sys_stderr_redirecting():
    """
    Initialize the redirecting from sys.stderr to a logfile stored next to the
    application path.

    You can use 'ERRORLOGFILE' as environment variable for defining the logfile
    path.
    """
    global _stderr_redirecting_initialized
    if _stderr_redirecting_initialized:
        return
    _stderr_redirecting_initialized = True

    caption = "■ {{}} | {}@{}".format(USERNAME, HOSTNAME)
    header = "\n".join(
        [
            len(TITLE) * "━",
            TITLE,
            len(TITLE) * "━",
        ]
    )

    sys.stderr = RedirectStderrFileHandler(header, caption, indent=2)
    atexit.register(sys.stderr.close)


def init_logging(logstream=sys.stdout, logfile=None, level=logging.DEBUG):
    """
    Initialize logging to ``logstream`` and/or ``logfile`` with the given
    ``level``. The execution of this function will close and reject all previous
    logging handlers. It is recommended to start logging at the earliest
    possible moment of your application.
    """
    handlers = []
    if logstream:
        hdl = logging.StreamHandler(stream=logstream)
        fmt = logging.Formatter(
            "\n"
            "[%(levelname)s | %(asctime)s | "
            "%(threadName)s::%(pathname)s::%(lineno)s::%(name)s]\n"
            "%(message)s",
            dt_format_str,
        )
        hdl.setFormatter(fmt)
        handlers.append(hdl)
    if logfile:
        fmt_str = (
            "%(asctime)-19s | %(levelname)-8s | %(flat_message)s ... "
            "[%(threadName)s::%(pathname)s::%(lineno)s::%(name)s]"
        )
        fmt = MultilineFormatter(fmt_str, dt_format_str, subsequent_indent=33)
        caption = fmt_str % {
            "asctime": "DATE/TIME",
            "levelname": "LEVEL",
            "flat_message": "MESSAGE",
            "threadName": "THREAD",
            "pathname": "FILE",
            "lineno": "LINENO",
            "name": "LOGGER",
        }
        header = "\n".join(
            [
                len(TITLE) * "━",
                TITLE,
                len(TITLE) * "━",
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
            maxBytes=50 * 10**6,
            backupCount=1,
            encoding="utf-8",
        )
        hdl.setFormatter(fmt)
        hdl.addFilter(_LogfileFormatterFilter())
        handlers.append(hdl)
    if not handlers:
        # Suppress all logging messages
        handlers.append(logging.NullHandler())
    logging.basicConfig(level=level, handlers=handlers, force=True)


# ============================================================================ #


class RedirectStderrFileHandler:
    _last_time_stamp = 0
    _file = None
    _granularity = 1  # max-distance in seconds to glue error messages together

    def __init__(self, header, caption, indent=0):
        """
        Special error logging IO agent acting as a file object.
        header = The header line of the file.
        caption = The caption of each logged error.
        indent = A number; the indentation of each error message.
        """
        self.header = header
        self.caption = caption
        self.indent = indent

    def write(self, s):
        if _stderr_org:
            # Write also to default/system stderr stream.
            _stderr_org.write(s)

        lines = []
        try:
            filename = os.getenv("ERRORLOGFILE", APPNAME + ".log")
            if self._file is not None and not os.path.exists(filename):
                self._file.close()  # deleted by another program
                self._file = None
            if self._file is None:
                self._file = open(filename, "a", encoding="utf-8")
            # Also if the content was cleared by another program in between
            if not os.stat(filename).st_size:
                lines.append(self.header)
                lines.append("")

            curtime = time.time()
            if curtime > self._last_time_stamp + self._granularity:
                lines.append(self.caption.format(time.strftime(dt_format_str)))
            self._last_time_stamp = curtime

            indent = self.indent * " "
            lines.append(indent + s.replace("\n", "\n" + indent))

            self._file.write("\n".join(lines).rstrip(" "))
            self._file.flush()
        except Exception:
            pass

    def flush(self):
        if self._file:
            self._file.flush()

    def close(self):
        if self._file:
            try:
                self._file.flush()
                self._file.close()
            except (OSError, ValueError):
                pass


class RotatingFileHandlerWithHeader(logging.handlers.RotatingFileHandler):
    def __init__(self, header, *args, **kwargs):
        """
        Extend default base handler it with a file ``header`` functionality
        """
        self.header = header
        super().__init__(*args, **kwargs)

    def _open(self):
        """
        Open the current base file with the (original) mode and encoding.
        Return the resulting stream.
        """
        f = super()._open()
        if not os.stat(f.name).st_size:
            f.write(self.header)
            f.flush()
        return f

    def emit(self, record):
        """
        Write the header again, if the file was cleared or deleted by another
        program in between.
        """
        if self.stream:
            try:
                if not os.stat(self.baseFilename).st_size:
                    self.stream.write(self.header)
            except FileNotFoundError:
                self.stream.close()
                self.stream = None  # reopened by the base class with header
            except OSError:
                pass
        super().emit(record)


# ============================================================================ #


class MultilineFormatter(logging.Formatter):
    def __init__(
        self, *args, subsequent_indent=2, multiline_marker="", **kwargs
    ):
        """
        A multiline logging formatter based on logging.Formatter.

        subsequent_indent = controls the subsequent indentation. It can be a
                            number (int) that defines the indentation position
                            or a regular expression pattern that measures
                            the indentation length applying to the first line
                            of the logging message.
        multiline_marker = a marker string which should be added before each
                           subsequent multi lines.
        """
        super().__init__(*args, **kwargs)
        self.set_subsequent_indent(subsequent_indent, multiline_marker)

    @property
    def subsequent_indent(self):
        return self._subsequent_indent

    @subsequent_indent.setter
    def subsequent_indent(self, pos):
        if isinstance(pos, int):
            self._subsequent_indent = pos
        else:
            self._subsequent_indent = re.compile(pos)

    def set_subsequent_indent(self, pos, marker=""):
        """
        Set the position and the marker of the subsequent indentation at once.
        """
        self.subsequent_indent = pos
        self.multiline_marker = marker

    def format(self, record):
        """
        This method extend the logging.Formatter.format. It process its
        output and forms the multiline message according the options of this
        formatter.
        """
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
                if match:
                    pos = match.end()
                else:
                    pos = 0
            indent = " " * pos + self.multiline_marker

            lines = [indent + line for line in lines]
            lines.insert(0, firstline)
            output = "\n".join(lines).rstrip("\n")

        return output


# ============================================================================ #


class _LogfileFormatterFilter(logging.Filter):
    def filter(self, record):
        """
        Implement the attribute ``flat_message`` in the given ``record``. Inside
        the flat message all line ends are replaced with a corresponding symbol
        character.
        """
        record.flat_message = record.getMessage().replace("\n", "↵")
        return True
