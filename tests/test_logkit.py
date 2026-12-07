# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import io
import logging
import sys
import tempfile
import unittest
from pathlib import Path

from ablib import logkit as logkit


class InitLoggingTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.logfile = Path(self.tmpdir.name) / "test.log"
        self.stream = io.StringIO()
        self.logger = logging.getLogger("ablib.tests.logkit")

    def tearDown(self):
        # Close the file handler before the directory is removed.
        logging.basicConfig(handlers=[logging.NullHandler()], force=True)
        self.tmpdir.cleanup()

    def _logfile_text(self):
        return self.logfile.read_text(encoding="utf-8")

    def test_separate_levels(self):
        logkit.init_logging(
            self.stream,
            self.logfile,
            logstream_level=logging.INFO,
            logfile_level=logging.DEBUG,
        )
        self.logger.debug("debug-message")
        self.logger.info("info-message")
        self.assertNotIn("debug-message", self.stream.getvalue())
        self.assertIn("info-message", self.stream.getvalue())
        self.assertIn("debug-message", self._logfile_text())
        self.assertIn("info-message", self._logfile_text())

    def test_legacy_level_overrides_both(self):
        logkit.init_logging(
            self.stream,
            self.logfile,
            level=logging.WARNING,
            logstream_level=logging.DEBUG,
        )
        self.logger.info("info-message")
        self.logger.warning("warning-message")
        for text in (self.stream.getvalue(), self._logfile_text()):
            self.assertNotIn("info-message", text)
            self.assertIn("warning-message", text)

    def test_level_names(self):
        logkit.init_logging(self.stream, logstream_level="info")
        self.logger.debug("debug-message")
        self.logger.info("info-message")
        self.assertNotIn("debug-message", self.stream.getvalue())
        self.assertIn("info-message", self.stream.getvalue())

    def test_default_logs_debug(self):
        logkit.init_logging(self.stream)
        self.logger.debug("debug-message")
        self.assertIn("debug-message", self.stream.getvalue())

    def test_default_stream_is_stdout_at_call_time(self):
        stdout = sys.stdout
        sys.stdout = self.stream
        try:
            logkit.init_logging()
            self.logger.info("info-message")
        finally:
            sys.stdout = stdout
        self.assertIn("info-message", self.stream.getvalue())

    def test_initialized_flag(self):
        logkit.init_logging(None)
        self.assertTrue(logkit.LOGGING_IS_INITIALIZED)

    def test_logstream_fmt(self):
        logkit.init_logging(self.stream, logstream_fmt="%(message)s")
        self.logger.info("plain")
        self.assertEqual(self.stream.getvalue(), "plain\n")

    def test_title(self):
        logkit.init_logging(None, self.logfile, title="MY TITLE")
        self.assertTrue(self._logfile_text().startswith("━━━━━━━━\nMY TITLE\n"))

    def test_flat_message(self):
        logkit.init_logging(None, self.logfile)
        self.logger.info("line1\r\nline2\rline3\nline4  \n")
        self.assertIn("line1⮐line2⮐line3⮐line4 <--> ", self._logfile_text())

    def test_empty_message_skipped(self):
        logkit.init_logging(None, self.logfile)
        size = self.logfile.stat().st_size
        self.logger.info("  \n")
        self.assertEqual(self.logfile.stat().st_size, size)

    def test_empty_message_with_exception_kept(self):
        logkit.init_logging(None, self.logfile)
        try:
            raise ValueError("boom")
        except ValueError:
            self.logger.exception("")
        self.assertIn("ValueError: boom", self._logfile_text())

    def test_exception_indentation(self):
        logkit.init_logging(None, self.logfile)
        try:
            raise ValueError("boom")
        except ValueError:
            self.logger.exception("failed")
        lines = self._logfile_text().splitlines()
        first = next(i for i, line in enumerate(lines) if "failed" in line)
        indent = logkit.EXCEPTION_INDENTATION * " "
        self.assertTrue(lines[first + 1].startswith(indent + "Traceback"))
        self.assertEqual(lines[first].index("failed"), len(indent))

    def test_insert_before_after(self):
        logkit.init_logging(None, self.logfile)
        extra = {"insert_before": "\n", "insert_after": "\n---"}
        self.logger.info("message", extra=extra)
        text = self._logfile_text()
        self.assertIn("\n\n2", text)
        self.assertIn("\n---", text)

    def test_logfile_error(self):
        logfile = Path(self.tmpdir.name) / "missing" / "test.log"
        with self.assertRaises(logkit.LogfileError):
            logkit.init_logging(None, logfile)
        with self.assertRaises(OSError):
            logkit.init_logging(None, logfile)


class LogCollectorTests(unittest.TestCase):
    def setUp(self):
        logkit.reset_log_collector()
        self.stream = io.StringIO()
        self.logger = logging.getLogger("ablib.tests.logkit")

    def tearDown(self):
        logging.basicConfig(handlers=[logging.NullHandler()], force=True)
        logkit.reset_log_collector()

    def test_collected_once_with_two_handlers(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            logkit.init_logging(self.stream, Path(tmpdir) / "test.log")
            self.logger.error("error-message")
            logging.basicConfig(handlers=[logging.NullHandler()], force=True)
        self.assertEqual(list(logkit.log_collector["ERROR"]), ["error-message"])

    def test_collects_without_handlers(self):
        logkit.init_logging(None)
        self.logger.warning("a\nb")
        self.assertEqual(list(logkit.log_collector["WARNING"]), ["a⮐b"])

    def test_collects_below_handler_level(self):
        logkit.init_logging(self.stream, logstream_level="error")
        self.logger.debug("debug-message")
        self.assertEqual(list(logkit.log_collector["DEBUG"]), ["debug-message"])

    def test_reset_keeps_object(self):
        collector = logkit.log_collector
        logkit.init_logging(None)
        self.logger.error("error-message")
        logkit.reset_log_collector()
        self.assertIs(logkit.log_collector, collector)
        self.assertEqual(collector, {})


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
