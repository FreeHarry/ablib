"""Tests for :mod:`ablib.ui.console`."""

import threading

import pytest
import wx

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
    out.flush()
    assert out.linebuffer == "\r"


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
    worker = threading.Thread(target=out.write, args=("x",), daemon=True)
    worker.start()
    assert pump(lambda: not worker.is_alive())
    assert "RuntimeError" in capsys.readouterr().err
