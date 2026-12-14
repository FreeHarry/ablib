"""Tests for the schedulers ``lrtscheduler``, ``echo`` and ``progressbar``."""

import atexit
import io
import threading

import pytest

from ablib import echo, lrtscheduler, progressbar

# ============================================================================ #
# Long running task scheduler


@pytest.fixture
def scheduler_factory():
    schedulers = []

    def create(**kwargs):
        sched = lrtscheduler.LrtScheduler(**kwargs)
        schedulers.append(sched)
        return sched

    yield create
    for sched in schedulers:
        sched.terminate(timeout=2)


def test_scheduler_runs_all_tasks_in_order(scheduler_factory, caplog):
    sched = scheduler_factory(skip_preceding=False)
    done, calls = threading.Event(), []

    def interrupted():
        raise lrtscheduler.TaskInterruption

    def failing():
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


def test_scheduler_skips_preceding_tasks(scheduler_factory):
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


def test_scheduler_stops_at_queued_termination(scheduler_factory):
    sched = scheduler_factory(interval=0.3)
    calls = []
    sched.taskqueue.put(None)
    sched.add(calls.append, 1)
    sched.join(2)
    assert sched.is_terminated
    assert calls == []


def test_scheduler_wx_tasks(scheduler_factory, wx_app, caplog):
    wx = pytest.importorskip("wx")
    sched = scheduler_factory(skip_preceding=False)
    calls = []

    def interrupted():
        raise lrtscheduler.TaskInterruption

    def failing():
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


def test_scheduler_interrupt(scheduler_factory, monkeypatch, caplog):
    sched = scheduler_factory(skip_preceding=False)
    sched.interrupt()
    with pytest.raises(lrtscheduler.TaskInterruption):
        sched.interrupt(always=True)
    sched.taskqueue.put(["queued"])
    assert not sched.empty()
    with pytest.raises(lrtscheduler.TaskInterruption):
        sched.interrupt()
    monkeypatch.setattr(lrtscheduler.wx, "GetApp", lambda: None)
    sched.is_terminated = False
    with (
        caplog.at_level("DEBUG", logger="ablib.lrtscheduler"),
        pytest.raises(lrtscheduler.TaskInterruption),
    ):
        sched.interrupt(always=True, wx_yield=True)
    assert "Yield" in caplog.text
    sched.is_terminated = True
    sched.interrupt(always=True)


def test_scheduler_interrupt_yields(scheduler_factory, wx_app):
    sched = scheduler_factory(skip_preceding=False)
    sched.interrupt(wx_yield=True)


# ============================================================================ #
# Echo


def test_file_wrapper_replaces_unencodable_chars():
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="ascii")
    echo.FileWrapper(stream).write("Größe")
    stream.flush()
    assert raw.getvalue() == b"Gr\\xf6\\xdfe"


def test_iecho(capsys):
    out = io.StringIO()
    echo.iecho("a", 1, sep="-", file=out)
    echo.iecho("b")
    assert out.getvalue() == "a-1\n"
    assert capsys.readouterr().out == "b\n"


class ManualScheduler(echo.EchoingScheduler):
    """Run the loop in the test thread, not at initialization."""

    def start(self):
        pass


def test_echoing_scheduler_reduces_carriage_return_messages(monkeypatch):
    printed = []
    sched = ManualScheduler()

    def record(*objects, **kwargs):
        if objects == ("boom",):
            raise RuntimeError("boom")
        printed.append(objects[0])
        if objects == ("d",):
            sched.stop.set()

    monkeypatch.setattr(echo, "iecho", record)
    for objects, kwargs in [
        (("boom",), {}),
        (("a",), {"end": "\r"}),
        (("b",), {"end": "\r"}),
        (("c",), {}),
        (("d",), {"end": "\r"}),
    ]:
        sched.echo_queue.put((objects, kwargs))
    sched.run()
    assert printed == ["b", "c", "d"]


def test_qecho_join_and_terminate(monkeypatch, capsys):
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


def test_value_units():
    value = progressbar.Value(3 * 10**12)
    assert (value.b, value.kb, value.mb, value.gb, value.tb) == (
        3e12,
        3e9,
        3e6,
        3e3,
        3,
    )


def test_bar_prints_progress():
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


def test_bar_absolute_values_and_overflow():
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


def test_bar_without_maximum_and_gui_values():
    printed = []
    bar = progressbar.Bar(printer=printed.append, end="", width=3)
    bar.set(1)
    gui = progressbar.Bar(10, scope=50, width=0, printer=printed.append)
    gui.set(5)
    assert printed == ["\r|▒▒▒| 100% |", 25.0]


def test_bar_reset_and_finalize():
    printed = []
    bar = progressbar.Bar(10, width=2, end="done", printer=printed.append)
    # The reset adds the current value once more
    bar.reset(20, 5, suffix="!")
    assert printed == ["\r|▒-|  50% |!"]
    bar.finalize("aborted")
    bar.finalize("again")
    assert printed[-1] == "aborted"
    bar.reset(10, 0)
    bar.finalize()
    assert printed[-1] == "done"
    bar.reset(1, 0, end="")
    bar.finalize()
    assert printed[-1] == "\r|--|   0% |!"


def test_std_printer(capsys):
    progressbar.std_printer("x")
    assert capsys.readouterr().out == "x"


class FakeGauge:
    def __init__(self):
        self.values, self.ranges = [], []

    def SetValue(self, value):
        self.values.append(value)

    def SetRange(self, value):
        self.ranges.append(value)


def test_gui_bar(wx_app):
    gauge = FakeGauge()
    bar = progressbar.GuiBar(10, scope=20, wxgauge=gauge)
    bar.reset(10)
    bar.set(5)
    assert gauge.ranges == [20]
    assert gauge.values == [0, 10]


def test_gui_bar_without_gauge(monkeypatch):
    bar = progressbar.GuiBar(4)
    assert bar.set(4)

    def failing(value):
        raise AttributeError("deleted gauge")

    bar.set_guibar(None, str, failing)
    bar.reset(4)
    assert bar.rangesetter is None


def test_gui_bar_yield_errors_are_logged(wx_app, monkeypatch, caplog):
    def failing_yield(onlyIfNeeded):
        raise RuntimeError("yield failed")

    monkeypatch.setattr(wx_app, "Yield", failing_yield, raising=False)
    bar = progressbar.GuiBar(2, wxgauge=FakeGauge())
    with caplog.at_level("DEBUG", logger="ablib.progressbar"):
        bar.set(2)
    assert "yield failed" in caplog.text
