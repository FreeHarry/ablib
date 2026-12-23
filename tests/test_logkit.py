"""Tests for :mod:`ablib.logkit`."""

import io
import logging
import os
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Never

import pytest

from ablib import logkit

LOGGER = logging.getLogger("ablib.tests.logkit")


@pytest.fixture(autouse=True)
def clean_logging() -> Iterator[None]:
    """Close all handlers and empty the collector after each test."""
    logkit.reset_log_collector()
    yield
    logging.basicConfig(handlers=[logging.NullHandler()], force=True)
    logkit.reset_log_collector()


@pytest.fixture
def stream() -> io.StringIO:
    return io.StringIO()


@pytest.fixture
def logfile(tmp_path: Path) -> Path:
    return tmp_path / "test.log"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ============================================================================ #
# init_logging


def test_separate_levels(stream: io.StringIO, logfile: Path) -> None:
    logkit.init_logging(
        stream, logfile, logstream_level=logging.INFO, logfile_level="debug"
    )
    LOGGER.debug("debug-message")
    LOGGER.info("info-message")
    assert "debug-message" not in stream.getvalue()
    assert "info-message" in stream.getvalue()
    assert "debug-message" in read(logfile)
    assert "info-message" in read(logfile)


def test_level_overrides_both(stream: io.StringIO, logfile: Path) -> None:
    logkit.init_logging(
        stream, logfile, level=logging.WARNING, logstream_level=logging.DEBUG
    )
    LOGGER.info("info-message")
    LOGGER.warning("warning-message")
    for text in (stream.getvalue(), read(logfile)):
        assert "info-message" not in text
        assert "warning-message" in text


def test_empty_level_name_lets_all_pass(stream: io.StringIO) -> None:
    logkit.init_logging(stream, logstream_level="")
    LOGGER.debug("debug-message")
    assert "debug-message" in stream.getvalue()


def test_default_stream_is_stdout_at_call_time(
    stream: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "stdout", stream)
    logkit.init_logging()
    LOGGER.info("info-message")
    assert "[INFO | " in stream.getvalue()
    assert "info-message" in stream.getvalue()


def test_initialized_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logkit, "LOGGING_IS_INITIALIZED", False)
    logkit.init_logging(None)
    assert logkit.LOGGING_IS_INITIALIZED


def test_logstream_fmt(stream: io.StringIO) -> None:
    logkit.init_logging(stream, logstream_fmt="%(message)s")
    LOGGER.info("plain")
    assert stream.getvalue() == "plain\n"


def test_logfile_header(logfile: Path) -> None:
    logkit.init_logging(None, logfile, title="MY TITLE")
    lines = read(logfile).splitlines()
    assert lines[:3] == ["━━━━━━━━", "MY TITLE", "━━━━━━━━"]
    assert lines[5].startswith("DATE/TIME           | LEVEL    | MESSAGE <--> ")
    logging.basicConfig(handlers=[logging.NullHandler()], force=True)
    logfile.unlink()
    logkit.init_logging(None, logfile)
    assert logkit.TITLE in read(logfile)


def test_flat_message(logfile: Path) -> None:
    logkit.init_logging(None, logfile)
    LOGGER.info("line1\r\nline2\rline3\nline4  \n")
    assert "line1⮐line2⮐line3⮐line4 <--> " in read(logfile)


def test_empty_message_skipped(logfile: Path) -> None:
    logkit.init_logging(None, logfile)
    size = logfile.stat().st_size
    LOGGER.info("  \n")
    assert logfile.stat().st_size == size


def test_empty_message_with_exception_kept(logfile: Path) -> None:
    logkit.init_logging(None, logfile)
    try:
        raise ValueError("boom")
    except ValueError:
        LOGGER.exception("")
    assert "ValueError: boom" in read(logfile)


def test_exception_indentation(logfile: Path) -> None:
    logkit.init_logging(None, logfile)
    try:
        raise ValueError("boom")
    except ValueError:
        LOGGER.exception("failed")
    lines = read(logfile).splitlines()
    first = next(i for i, line in enumerate(lines) if "failed" in line)
    indent = logkit.EXCEPTION_INDENTATION * " "
    assert lines[first + 1].startswith(indent + "Traceback")
    assert lines[first].index("failed") == len(indent)


def test_insert_before_after(logfile: Path) -> None:
    logkit.init_logging(None, logfile)
    LOGGER.info("message", extra={"insert_before": "\n", "insert_after": "\n-"})
    text = read(logfile)
    assert "\n\n2" in text
    assert "\n-" in text


def test_logfile_error(tmp_path: Path) -> None:
    logfile = tmp_path / "missing" / "test.log"
    with pytest.raises(logkit.LogfileError):
        logkit.init_logging(None, logfile)
    with pytest.raises(OSError, match=r"test\.log"):
        logkit.init_logging(None, logfile)


def test_header_rewritten_after_clearing(logfile: Path) -> None:
    logkit.init_logging(None, logfile, title="T")
    logfile.write_text("", encoding="utf-8")
    LOGGER.info("after clearing")
    assert read(logfile).startswith("━\nT\n━\n")


@pytest.mark.skipif(os.name == "nt", reason="open files can't be deleted")
def test_header_rewritten_after_deleting(logfile: Path) -> None:
    logkit.init_logging(None, logfile, title="T")
    logfile.unlink()
    LOGGER.info("after deleting")
    text = read(logfile)
    assert text.startswith("━\nT\n━\n")
    assert "after deleting" in text


def test_header_check_ignores_other_os_errors(
    logfile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    logkit.init_logging(None, logfile)
    handler = logging.getLogger().handlers[-1]

    def failing_stat(path: Path, **kwargs: object) -> Never:
        raise PermissionError(path)

    monkeypatch.setattr(logkit.Path, "stat", failing_stat)
    handler.handle(make_record("msg"))
    monkeypatch.undo()
    assert "msg" in read(logfile)


# ============================================================================ #
# Log collector


def test_collected_once_with_two_handlers(
    stream: io.StringIO, logfile: Path
) -> None:
    logkit.init_logging(stream, logfile)
    LOGGER.error("error-message")
    assert list(logkit.log_collector["ERROR"]) == ["error-message"]


def test_collects_without_handlers() -> None:
    logkit.init_logging(None)
    LOGGER.warning("a\nb")
    assert list(logkit.log_collector["WARNING"]) == ["a⮐b"]


def test_collects_below_handler_level(stream: io.StringIO) -> None:
    logkit.init_logging(stream, logstream_level="error")
    LOGGER.debug("debug-message")
    assert list(logkit.log_collector["DEBUG"]) == ["debug-message"]


def test_collector_keeps_last_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logkit, "LOG_COLLECTOR_MAXLEN", 2)
    logkit.init_logging(None)
    for number in range(3):
        LOGGER.info("%d", number)
    assert list(logkit.log_collector["INFO"]) == ["1", "2"]


def test_collector_handles_bad_records(monkeypatch: pytest.MonkeyPatch) -> None:
    logkit.init_logging(None)
    errors = []
    handler = logging.getLogger().handlers[0]
    monkeypatch.setattr(handler, "handleError", errors.append)
    LOGGER.info("%d", "not a number")
    assert len(errors) == 1
    assert "INFO" not in logkit.log_collector


def test_logfile_reports_bad_records(
    logfile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    logkit.init_logging(None, logfile)
    errors = []
    for handler in logging.getLogger().handlers:
        monkeypatch.setattr(handler, "handleError", errors.append)
    LOGGER.info("%d", "not a number")
    assert len(errors) == 2


def test_reset_keeps_object() -> None:
    collector = logkit.log_collector
    logkit.init_logging(None)
    LOGGER.error("error-message")
    logkit.reset_log_collector()
    assert logkit.log_collector is collector
    assert collector == {}


# ============================================================================ #
# Formatters


def make_record(msg: str) -> logging.LogRecord:
    return logging.LogRecord("x", logging.INFO, "f", 1, msg, (), None)


def test_multiline_formatter_number_and_marker() -> None:
    formatter = logkit.MultilineFormatter(
        "> %(message)s", subsequent_indent=2, multiline_marker="| "
    )
    assert formatter.format(make_record("a\nb\n")) == "> a\n  | b"
    assert formatter.format(make_record("single")) == "> single"
    formatter.set_subsequent_indent(0)
    assert formatter.format(make_record("a\nb")) == "> a\nb"


def test_multiline_formatter_regex() -> None:
    formatter = logkit.MultilineFormatter(
        "%(levelname)s: %(message)s", subsequent_indent=r"^\w+: "
    )
    assert isinstance(formatter.subsequent_indent, re.Pattern)
    assert formatter.subsequent_indent.pattern == r"^\w+: "
    assert formatter.format(make_record("a\nb")) == "INFO: a\n      b"
    formatter.subsequent_indent = "nomatch"
    assert formatter.format(make_record("a\nb")) == "INFO: a\nb"


def test_flatten_message() -> None:
    assert logkit.flatten_message("a\r\nb\rc\n \n") == "a⮐b⮐c"


# ============================================================================ #
# Stderr redirecting


@pytest.fixture
def errorlog(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "errors.log"
    monkeypatch.setenv("ERRORLOGFILE", str(path))
    monkeypatch.setattr(logkit, "_stderr_org", io.StringIO())
    return path


def test_redirect_stderr_file_handler(
    errorlog: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stderr = io.StringIO()
    monkeypatch.setattr(logkit, "_stderr_org", stderr)
    times = iter([100.0, 100.5, 200.0])
    monkeypatch.setattr(logkit.time, "time", lambda: next(times))
    handler = logkit.RedirectStderrFileHandler("HEAD", "- {}", indent=2)
    handler.write("first\nsecond")
    handler.write("\nglued")
    handler.flush()
    lines = read(errorlog).splitlines()
    assert lines[:3] == ["HEAD", "", lines[2]]
    assert lines[2].startswith("- ")
    assert lines[3:] == ["  first", "  second", "  glued"]
    if os.name == "nt":  # open files can't be deleted
        errorlog.write_text("", encoding="utf-8")
    else:
        errorlog.unlink()
    handler.write("again")
    handler.close()
    assert read(errorlog).startswith("HEAD\n\n- ")
    assert stderr.getvalue() == "first\nsecond\ngluedagain"


def test_redirect_stderr_keeps_the_lines_of_several_writes(
    errorlog: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    times = iter([100.0, 100.1, 100.2, 200.0])
    monkeypatch.setattr(logkit.time, "time", lambda: next(times))
    handler = logkit.RedirectStderrFileHandler("HEAD", "- caption", indent=2)
    for text in ("one ", "line\n", "unfinished", "later\n"):
        handler.write(text)
    handler.close()
    assert read(errorlog).splitlines()[2:] == [
        "- caption",
        "  one line",
        "  unfinished",
        "- caption",
        "  later",
    ]


def test_redirect_stderr_never_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ERRORLOGFILE", str(tmp_path / "missing" / "e.log"))
    monkeypatch.setattr(logkit, "_stderr_org", None)
    handler = logkit.RedirectStderrFileHandler("HEAD", "{}")
    handler.write("lost")
    handler.flush()
    handler.close()


def test_redirect_stderr_close_errors(errorlog: Path) -> None:
    handler = logkit.RedirectStderrFileHandler("HEAD", "{}")
    handler.write("x")
    file = handler._file
    assert file is not None
    file.close()
    handler.close()


def test_init_sys_stderr_redirecting(
    errorlog: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registered = []
    monkeypatch.setattr(logkit.atexit, "register", registered.append)
    monkeypatch.setattr(logkit, "_stderr_redirecting_initialized", False)
    monkeypatch.setattr(sys, "stderr", sys.stderr)
    logkit.init_sys_stderr_redirecting()
    handler = sys.stderr
    assert isinstance(handler, logkit.RedirectStderrFileHandler)
    assert registered == [handler.close]
    assert handler.header.splitlines()[1] == logkit.TITLE
    logkit.init_sys_stderr_redirecting()
    assert sys.stderr is handler
