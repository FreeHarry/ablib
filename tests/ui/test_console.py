"""Tests for :mod:`ablib.ui.console`."""

import sys
import threading
import time
from collections.abc import Callable

import pytest
import wx

from ablib import progressbar
from ablib.ui import console
from tests.ui.conftest import FakeEvent, as_event, pump


@pytest.fixture
def ctrl(frame: wx.Frame) -> console.Console:
    return console.Console(frame, "", size=(400, 200))


def test_default_font(wx_app: wx.App) -> None:
    assert console.get_default_font().GetFaceName() == "Consolas"
    assert console.get_default_font(12, "Mono").GetPointSize() == 12


def test_lines(ctrl: console.Console) -> None:
    ctrl.SetValue("first\nsecond line")
    ctrl.SetInsertionPoint(9)
    assert ctrl.get_cur_line() == ("second line", 3)
    assert ctrl.get_cur_line_start_pos() == 6
    assert ctrl.get_cur_line_end_pos() == 17
    ctrl.show_last_line()
    assert ctrl.GetInsertionPoint() == ctrl.GetLastPosition()
    assert ctrl.get_correct_width(10) < ctrl.get_correct_width()


def test_mouse_input(ctrl: console.Console) -> None:
    evt = FakeEvent()
    ctrl.mouse_op(as_event(wx.MouseEvent, evt))
    assert evt.skipped
    ctrl.accept_mouse_input(False)
    evt = FakeEvent()
    ctrl.mouse_op(as_event(wx.MouseEvent, evt))
    assert not evt.skipped


def test_redirect_text(ctrl: console.Console) -> None:
    out = console.RedirectTextOut(ctrl)
    out.writelines(["Hello\n", "1", "\r", "22\r", "333\r", "\n", "done"])
    out.write("")
    assert ctrl.GetValue() == "Hello\n333\ndone"


@pytest.mark.parametrize(
    ("strings", "expected"),
    [
        (["a\n", "long message\r", "short\r"], "a\nshort"),
        (["a\n", "short\r", "long message\r"], "a\nlong message"),
        (["a\n", "long message\r", "\r"], "a\nlong message"),
        (["a\n", "long message", "\rshort"], "a\nshort"),
        (["a\n", "long message", "\r", "short"], "a\nshort"),
        (["a\n", "long message\rshort\rlast\n"], "a\nlast\n"),
        (["a", "b\nc\rd\n\re"], "ab\nd\ne"),
        (["a\r\n", "b\r", "\r\n", "c"], "a\nb\nc"),
        (["a\n", "long message\r", ""], "a\nlong message"),
        (["a\n", "long message\r", "done\n", "b"], "a\ndone\nb"),
        (["a\n", "long message\r", "b\nc\r", "d"], "a\nb\nd"),
    ],
)
def test_text_after_carriage_return_replaces_the_line(
    ctrl: console.Console, strings: list[str], expected: str
) -> None:
    console.RedirectTextOut(ctrl).writelines(strings)
    assert ctrl.GetValue() == expected
    # The splitting into strings doesn't matter
    for parts in (["".join(strings)], "".join(strings)):
        ctrl.Clear()
        console.RedirectTextOut(ctrl).writelines(parts)
        assert ctrl.GetValue() == expected


def test_flush_changes_nothing(ctrl: console.Console) -> None:
    out = console.RedirectTextOut(ctrl)
    out.write("abc")
    out.flush()
    out.write("def")
    assert ctrl.GetValue() == "abcdef"


def test_console_is_no_terminal(ctrl: console.Console) -> None:
    assert not console.RedirectTextOut(ctrl).isatty()


@pytest.mark.parametrize("thread_save", [True, False])
def test_progress_on_stdout_stays_on_one_line(
    ctrl: console.Console, monkeypatch: pytest.MonkeyPatch, thread_save: bool
) -> None:
    out = console.RedirectTextOut(ctrl, thread_save)
    monkeypatch.setattr(sys, "stdout", out)
    print("start")
    for i in range(12, 7, -1):
        print(f"\r{i} files left", end="", flush=True)
    print()
    progress = progressbar.Bar(3, width=3, scope=3, bar="#>-")
    for _i in range(3):
        progress.set(1)
    print("end")
    assert ctrl.GetValue() == "start\n8 files left\n|###| 100% |\nend\n"


def test_redirect_text_in_gui_thread(
    ctrl: console.Console, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = console.RedirectTextOut(ctrl, thread_save=True)
    # It must not wait for itself
    monkeypatch.setattr(wx, "CallAfter", lambda *args: pytest.fail("waits"))
    out.write("direct")
    assert ctrl.GetValue() == "direct"


def test_writing_from_thread_does_not_yield(
    ctrl: console.Console, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = console.RedirectTextOut(ctrl, thread_save=True)
    monkeypatch.setattr(wx, "GetApp", lambda: pytest.fail("yields"))
    out.write("x")
    assert ctrl.GetValue() == "x"


def write_in_thread(
    out: console.RedirectTextOut, *strings: str
) -> threading.Thread:
    """Write the strings in a thread, which never blocks the end of pytest."""
    worker = threading.Thread(
        target=out.writelines, args=(strings,), daemon=True
    )
    worker.start()
    return worker


def run_main_loop(wx_app: wx.App, *actions: Callable[[], object]) -> None:
    """Run the real main loop, the actions in it, and end it."""
    for action in actions:
        wx.CallLater(50, action)
    wx.CallLater(300, wx_app.ExitMainLoop)
    wx_app.MainLoop()


def test_thread_does_not_wait_after_the_main_loop(
    wx_app: wx.App, frame: wx.Frame, ctrl: console.Console
) -> None:
    out = console.RedirectTextOut(ctrl, thread_save=True)
    frame.Show()
    run_main_loop(wx_app)
    worker = write_in_thread(out, "a", "b", "c")
    worker.join(2)
    assert not worker.is_alive()
    pump(timeout=0.1)
    assert ctrl.GetValue() == "abc"  # still shown if events are processed


@pytest.mark.parametrize("in_main_loop", [True, False])
def test_creation_in_a_thread_leaves_the_control_to_the_gui_thread(
    wx_app: wx.App,
    frame: wx.Frame,
    ctrl: console.Console,
    monkeypatch: pytest.MonkeyPatch,
    in_main_loop: bool,
) -> None:
    threads: list[threading.Thread] = []
    bind = ctrl.Bind

    def spy_bind(
        event: "wx.PyEventBinder[wx.IdleEvent]",
        handler: Callable[[wx.IdleEvent], None],
    ) -> None:
        threads.append(threading.current_thread())
        bind(event, handler)

    monkeypatch.setattr(ctrl, "Bind", spy_bind)
    outs: list[console.RedirectTextOut] = []

    def create() -> None:
        worker = threading.Thread(
            target=lambda: outs.append(console.RedirectTextOut(ctrl, True))
        )
        worker.start()
        worker.join()

    frame.Show()
    if in_main_loop:
        run_main_loop(wx_app, create)
    else:
        create()
        run_main_loop(wx_app)
    assert set(threads) <= {threading.main_thread()}
    # The end of the main loop is noticed, too
    worker = write_in_thread(outs[0], "a")
    worker.join(2)
    assert not worker.is_alive()


def test_thread_stops_waiting_when_the_main_loop_ends(
    wx_app: wx.App,
    frame: wx.Frame,
    ctrl: console.Console,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    out = console.RedirectTextOut(ctrl, thread_save=True)
    frame.Show()
    run_main_loop(wx_app, lambda: None)
    monkeypatch.setattr(wx_app, "IsMainLoopRunning", lambda: True)
    worker = write_in_thread(out, "a")
    worker.join(0.5)
    assert worker.is_alive()
    monkeypatch.setattr(wx_app, "IsMainLoopRunning", lambda: False)
    worker.join(2)
    assert not worker.is_alive()


def test_thread_waits_for_a_busy_gui(
    wx_app: wx.App,
    frame: wx.Frame,
    ctrl: console.Console,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(console, "_CHECK_INTERVAL", 0.01)
    out = console.RedirectTextOut(ctrl, thread_save=True)
    frame.Show()
    workers = []
    alive = []
    dlg = wx.Dialog(frame)

    def work() -> None:
        workers.append(write_in_thread(out, "1", "2\r", "3", "4\n", "5"))
        time.sleep(0.1)  # blocks the GUI
        alive.append(workers[0].is_alive())
        alive.append(ctrl.GetValue())
        wx.CallLater(100, dlg.EndModal, 0)
        dlg.ShowModal()
        alive.append(workers[0].is_alive())
        alive.append(ctrl.GetValue())

    run_main_loop(wx_app, work)
    assert alive == [True, "", False, "34\n5"]


def test_redirect_text_from_thread(ctrl: console.Console) -> None:
    out = console.RedirectTextOut(ctrl, thread_save=True)
    worker = threading.Thread(
        target=print, args=("threaded",), kwargs={"file": out}
    )
    worker.start()
    assert pump(lambda: not worker.is_alive())
    assert ctrl.GetValue() == "threaded\n"


def test_yield_errors_are_logged(
    ctrl: console.Console,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    out = console.RedirectTextOut(ctrl)
    monkeypatch.setattr(wx, "GetApp", lambda: None)
    with caplog.at_level("DEBUG", logger="ablib.ui.console"):
        out.write("x")
    assert "Yield" in caplog.text


def test_thread_continues_if_the_console_is_destroyed(
    ctrl: console.Console, capsys: pytest.CaptureFixture[str]
) -> None:
    out = console.RedirectTextOut(ctrl, thread_save=True)
    ctrl.Destroy()
    worker = write_in_thread(out, "x")
    assert pump(lambda: not worker.is_alive())
    pump(timeout=0.1)
    assert "RuntimeError" in capsys.readouterr().err
