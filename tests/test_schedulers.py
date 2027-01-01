"""Tests for the lrtscheduler, echo and progressbar modules."""

import atexit
import io
import sys
import threading
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, Never, TextIO, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

if TYPE_CHECKING:
    import wx

from ablib import echo, lrtscheduler, progressbar

# ============================================================================ #
# Long running task scheduler


@pytest.fixture
def scheduler_factory() -> Iterator[Callable[..., lrtscheduler.LrtScheduler]]:
    schedulers = []

    def create(
        skip_preceding: bool = True, interval: float = 0.1
    ) -> lrtscheduler.LrtScheduler:
        sched = lrtscheduler.LrtScheduler(skip_preceding, interval)
        schedulers.append(sched)
        return sched

    yield create
    for sched in schedulers:
        sched.terminate(timeout=2)


def test_scheduler_runs_all_tasks_in_order(
    scheduler_factory: Callable[..., lrtscheduler.LrtScheduler],
    caplog: pytest.LogCaptureFixture,
) -> None:
    sched = scheduler_factory(skip_preceding=False)
    done, calls = threading.Event(), []

    def interrupted() -> Never:
        raise lrtscheduler.TaskInterruptionError

    def failing() -> Never:
        raise RuntimeError("task failed")

    sched.add(calls.append, 1)
    sched.add(interrupted)
    with caplog.at_level("DEBUG", logger="ablib.lrtscheduler"):
        sched.add(failing)
        sched.add(calls.append, 2)
        sched.add(done.set)
        assert done.wait(2)
    assert calls == [1, 2]
    assert "task failed" in caplog.text
    sched.terminate(timeout=2)
    assert sched.is_terminated


def test_scheduler_skips_preceding_tasks(
    scheduler_factory: Callable[..., lrtscheduler.LrtScheduler],
) -> None:
    sched = scheduler_factory(interval=0.3)
    done, calls = threading.Event(), []
    for number in range(3):
        sched.add(calls.append, number)
    sched.add(done.set)
    assert done.wait(2)
    assert calls == []
    sched.add(calls.append, 9)
    sched.terminate(timeout=2)
    assert sched.is_terminated
    assert calls in ([], [9])


def test_scheduler_stops_at_queued_termination(
    scheduler_factory: Callable[..., lrtscheduler.LrtScheduler],
) -> None:
    sched = scheduler_factory(interval=0.3)
    calls = []
    sched.taskqueue.put(None)
    sched.add(calls.append, 1)
    sched.join(2)
    assert sched.is_terminated
    assert calls == []


def test_scheduler_wx_tasks(
    scheduler_factory: Callable[..., lrtscheduler.LrtScheduler],
    wx_app: "wx.App",
    caplog: pytest.LogCaptureFixture,
) -> None:
    wx = pytest.importorskip("wx")
    sched = scheduler_factory(skip_preceding=False)
    calls = []

    def interrupted() -> Never:
        raise lrtscheduler.TaskInterruptionError

    def failing() -> Never:
        raise RuntimeError("wx task failed")

    with caplog.at_level("DEBUG", logger="ablib.lrtscheduler"):
        for func, args in [
            (calls.append, (1,)),
            (interrupted, ()),
            (failing, ()),
        ]:
            sched.add_wx(func, *args)
        sched.add_wx(calls.append, 2)
        for _i in range(200):
            wx_app.ProcessPendingEvents()
            if calls == [1, 2]:
                break
            threading.Event().wait(0.01)
        wx.Yield()
    assert calls == [1, 2]
    assert "wx task failed" in caplog.text


def test_scheduler_interrupt(
    scheduler_factory: Callable[..., lrtscheduler.LrtScheduler],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    sched = scheduler_factory(skip_preceding=False)
    sched.interrupt()
    with pytest.raises(lrtscheduler.TaskInterruptionError):
        sched.interrupt(always=True)
    sched.taskqueue.put(["queued"])
    assert not sched.empty()
    with pytest.raises(lrtscheduler.TaskInterruptionError):
        sched.interrupt()
    wx = pytest.importorskip("wx")
    monkeypatch.setattr(wx, "GetApp", lambda: None)
    sched.is_terminated = False
    with (
        caplog.at_level("DEBUG", logger="ablib.lrtscheduler"),
        pytest.raises(lrtscheduler.TaskInterruptionError),
    ):
        sched.interrupt(always=True, wx_yield=True)
    assert "Yield" in caplog.text
    sched.is_terminated = True
    sched.interrupt(always=True)


def test_scheduler_interrupt_yields(
    scheduler_factory: Callable[..., lrtscheduler.LrtScheduler],
    wx_app: "wx.App",
) -> None:
    sched = scheduler_factory(skip_preceding=False)
    sched.interrupt(wx_yield=True)


# ============================================================================ #
# Echo


def test_file_wrapper_replaces_unencodable_chars() -> None:
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="ascii")
    echo.FileWrapper(stream).write("Größe")
    stream.flush()
    assert raw.getvalue() == b"Gr\\xf6\\xdfe"


class Terminal(io.StringIO):
    """Terminal that overwrites single characters like a real one."""

    def isatty(self) -> bool:
        return True

    def get_lines(self) -> list[str]:
        """Return the visible lines without blanks at their ends."""
        lines = []
        for line in self.getvalue().split("\n"):
            cells: dict[int, str] = {}
            col = 0
            for char in line:
                if char == "\r":
                    col = 0
                elif char == "\b":
                    col -= 1
                else:
                    cells[col] = char
                    col += 1
            lines.append("".join(cells[i] for i in sorted(cells)).rstrip())
        return lines


@given(st.lists(st.text("ab\r\n", max_size=8), max_size=6))
def test_text_after_carriage_return_replaces_the_line(
    strings: list[str],
) -> None:
    terminal = Terminal()
    wrapper = echo.TerminalWrapper(terminal)
    for s in strings:
        assert wrapper.write(s) == len(s)
    expected = [
        next((part for part in reversed(line.split("\r")) if part), "")
        for line in "".join(strings).split("\n")
    ]
    assert terminal.get_lines() == expected


def test_text_is_appended_after_a_replaced_line() -> None:
    terminal = Terminal()
    wrapper = echo.TerminalWrapper(terminal)
    for s in ("long message", "\rab", "cd"):
        wrapper.write(s)
    assert terminal.get_lines() == ["abcd"]


@pytest.mark.parametrize(
    ("text", "width"),
    [
        ("abc", 3),
        ("Größe", 5),
        ("e\u0301", 1),
        ("漢字", 4),
        ("\x1b[31mred\x1b[0m", 3),
    ],
)
def test_columns_of_replaced_text(text: str, width: int) -> None:
    terminal = Terminal()
    wrapper = echo.TerminalWrapper(terminal)
    wrapper.write(f"{text}\r")
    wrapper.write("x")
    rest = width - 1
    assert terminal.getvalue() == f"{text}\rx" + " " * rest + "\b" * rest


def test_wrap_stdout(monkeypatch: pytest.MonkeyPatch) -> None:
    terminal = Terminal()
    monkeypatch.setattr(sys, "stdout", terminal)
    echo.wrap_stdout()
    wrapper = sys.stdout
    echo.wrap_stdout()
    assert sys.stdout is wrapper
    print("long message", end="\r")
    print("short")
    echo.iecho("long message", end="\r", flush=True)
    sys.stdout.write("short\n")
    progressbar.Bar(1, width=3, bar="#>-", prefix="\rlonger ").set(0.5)
    progressbar.Bar(1, width=3, bar="#>-").set(1)
    assert terminal.get_lines() == ["short", "short", "|###| 100% |", ""]


def test_wrap_stdout_keeps_files(monkeypatch: pytest.MonkeyPatch) -> None:
    for file in (io.StringIO(), None):
        monkeypatch.setattr(sys, "stdout", file)
        echo.wrap_stdout()
        assert sys.stdout is file


def test_wrap_stdout_can_be_forced(monkeypatch: pytest.MonkeyPatch) -> None:
    file = io.StringIO()
    monkeypatch.setattr(sys, "stdout", file)
    echo.wrap_stdout(force=True)
    wrapper = sys.stdout
    echo.wrap_stdout(force=True)
    assert sys.stdout is wrapper
    print("long\rab")
    assert file.getvalue() == "long\rab  \b\b\n"
    monkeypatch.setattr(sys, "stdout", None)
    echo.wrap_stdout(force=True)
    assert sys.stdout is None


def test_wrapped_terminal_escapes_missing_characters() -> None:
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="ascii", newline="")
    wrapper = echo.TerminalWrapper(stream)
    echo.iecho("ö", end="\r", file=cast("TextIO", wrapper))
    echo.iecho("a", end="", file=cast("TextIO", wrapper), flush=True)
    assert raw.getvalue() == b"\\xf6\ra   \b\b\b"


def test_iecho(capsys: pytest.CaptureFixture[str]) -> None:
    out = io.StringIO()
    echo.iecho("a", 1, sep="-", file=out)
    echo.iecho("b")
    assert out.getvalue() == "a-1\n"
    assert capsys.readouterr().out == "b\n"


@pytest.mark.parametrize(
    ("objects", "sep", "end"),
    [
        ((), None, None),
        (("a", None, 1.5), None, None),
        (("a", "b"), "", ""),
        (("a", "b"), "\n", "\r"),
    ],
)
def test_iecho_writes_like_print_but_at_once(
    monkeypatch: pytest.MonkeyPatch,
    objects: tuple[object, ...],
    sep: str | None,
    end: str | None,
) -> None:
    out, expected = io.StringIO(), io.StringIO()
    print(*objects, sep=sep, end=end, file=expected)
    written = []
    monkeypatch.setattr(out, "write", written.append)
    echo.iecho(*objects, sep=sep, end=end, file=out)
    assert written == [expected.getvalue()]


def test_iecho_escapes_only_missing_characters() -> None:
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252", newline="")
    echo.iecho("Größe", "→", end="\r", file=stream, flush=True)
    assert raw.getvalue() == "Größe \\u2192\r".encode("cp1252")


def test_iecho_without_stdout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    echo.iecho("a")


def test_iecho_flush() -> None:
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="utf-8", newline="")
    echo.iecho("a", file=stream, flush=True)
    assert raw.getvalue() == b"a\n"


class ManualScheduler(echo.EchoingScheduler):
    """Run the loop in the test thread, not at initialisation."""

    def start(self) -> None:
        pass


def test_echoing_scheduler_reduces_carriage_return_messages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    printed = []
    sched = ManualScheduler()

    def record(*objects: object, **kwargs: object) -> None:
        if objects == ("boom",):
            raise RuntimeError("boom")
        printed.append(objects[0])
        if objects == ("d",):
            sched.stop.set()

    monkeypatch.setattr(echo, "iecho", record)
    queued: list[tuple[tuple[object, ...], echo.PrintKwargs]] = [
        (("boom",), {}),
        (("a",), {"end": "\r"}),
        (("b",), {"end": "\r"}),
        (("c",), {}),
        (("d",), {"end": "\r"}),
    ]
    for objects, kwargs in queued:
        sched.echo_queue.put((objects, kwargs))
    sched.run()
    assert printed == ["b", "c", "d"]


def test_echoing_scheduler_marks_messages_done_after_printing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unfinished = []
    sched = ManualScheduler()

    def record(*objects: object, **kwargs: object) -> None:
        unfinished.append(sched.echo_queue.unfinished_tasks)
        sched.stop.set()

    monkeypatch.setattr(echo, "iecho", record)
    sched.echo_queue.put((("a",), {}))
    sched.run()
    assert unfinished == [1]
    assert sched.echo_queue.unfinished_tasks == 0


def test_qecho_join_and_terminate(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    registered = []
    monkeypatch.setattr(atexit, "register", registered.append)
    monkeypatch.setattr(echo, "_echoingscheduler", None)
    echo.join()
    echo.qecho("queued", end="!\n")
    echo.qecho("more")
    echo.join()
    echo.join()
    scheduler = echo._echoingscheduler
    assert scheduler is not None
    assert registered == [scheduler.terminate]
    scheduler.terminate()
    assert echo._echoingscheduler is None
    assert capsys.readouterr().out == "queued!\nmore\n"


# ============================================================================ #
# Progress bar


def test_value_units() -> None:
    value = progressbar.Value(3 * 10**12)
    assert (value.b, value.kb, value.mb, value.gb, value.tb) == (
        3e12,
        3e9,
        3e6,
        3e3,
        3,
    )


def test_bar_prints_progress() -> None:
    printed = []
    bar = progressbar.Bar(10, scope=10, width=10, printer=printed.append)
    assert bar.set(0.5) is None
    assert bar.set(4.5)
    assert bar.get() == 5
    assert bar.set(5)
    assert bar.set(1) is None
    assert printed == [
        "\r|▒▒▒▒▒-----|  50% |",
        "\r|▒▒▒▒▒▒▒▒▒▒| 100% |",
        "\n",
    ]


def test_bar_absolute_values_and_overflow() -> None:
    printed = []
    bar = progressbar.Bar(
        100,
        width=4,
        template="{bar} {c.kb:.2f} {m:.0f}",
        printer=printed.append,
    )
    bar.set(0, enforce=True)
    bar.set(250, incremental=False)
    assert printed == ["\r---- 0.00 100", "\r▒▒▒▒ 0.10 100", "\n"]
    assert bar.get() == 100


def test_bar_without_maximum_and_gui_values() -> None:
    printed = []
    bar = progressbar.Bar(printer=printed.append, end="", width=3)
    bar.set(1)
    gui = progressbar.Bar(10, scope=50, width=0, printer=printed.append)
    gui.set(5)
    assert printed == ["\r|▒▒▒| 100% |", 25.0]


def test_bar_reset_and_finalize() -> None:
    printed = []
    bar = progressbar.Bar(10, width=2, end="done", printer=printed.append)
    bar.reset(20, 5, suffix="!")
    assert printed == ["\r|▒-|  25% |!"]
    assert bar.get() == 5
    bar.finalize("aborted")
    bar.finalize("again")
    assert printed[-1] == "aborted"
    bar.reset(10, 0)
    bar.finalize()
    assert printed[-1] == "done"
    bar.reset(1, 0, end="")
    bar.finalize()
    assert printed[-1] == "\r|--|   0% |!"


def test_bar_reset_applies_new_scope_to_the_first_step() -> None:
    printed = []
    bar = progressbar.Bar(100, scope=100, printer=printed.append)
    bar.reset(100, scope=2)
    assert bar.set(10) is None
    assert bar.set(40)


def test_std_printer(capsys: pytest.CaptureFixture[str]) -> None:
    progressbar.std_printer("x")
    assert capsys.readouterr().out == "x"


class FakeGauge:
    def __init__(self) -> None:
        self.values, self.ranges = [], []

    def SetValue(self, value: int) -> None:  # noqa: N802 - mirrors the wx API
        self.values.append(value)

    def SetRange(self, value: int) -> None:  # noqa: N802 - mirrors the wx API
        self.ranges.append(value)


def test_gui_bar(wx_app: "wx.App") -> None:
    gauge = FakeGauge()
    bar = progressbar.GuiBar(10, scope=20, wxgauge=gauge)
    bar.reset(10)
    bar.set(5)
    assert gauge.ranges == [20]
    assert gauge.values == [0, 10]


def test_gui_bar_stays_in_range_at_the_end(wx_app: "wx.App") -> None:
    gauge = FakeGauge()
    bar = progressbar.GuiBar(5000, scope=20, wxgauge=gauge)
    bar.set(5000)
    assert max(gauge.values) == 20
    gauge.values.clear()
    bar.reset(5000, scope=50)
    bar.finalize()
    assert gauge.ranges == [50]
    assert gauge.values[-1] == max(gauge.values) == 50


def test_gui_bar_without_gauge(monkeypatch: pytest.MonkeyPatch) -> None:
    bar = progressbar.GuiBar(4)
    assert bar.set(4)

    def failing(value: int) -> Never:
        raise AttributeError("deleted gauge")

    bar.set_guibar(None, str, failing)
    bar.reset(4)
    assert bar.rangesetter is None


def test_gui_bar_yield_errors_are_logged(
    wx_app: "wx.App",
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def failing_yield(onlyIfNeeded: bool) -> Never:  # noqa: N803 - mirrors the wx API
        raise RuntimeError("yield failed")

    monkeypatch.setattr(wx_app, "Yield", failing_yield, raising=False)
    bar = progressbar.GuiBar(2, wxgauge=FakeGauge())
    with caplog.at_level("DEBUG", logger="ablib.progressbar"):
        bar.set(2)
    assert "yield failed" in caplog.text
