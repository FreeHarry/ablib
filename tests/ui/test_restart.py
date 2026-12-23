"""Tests for ablib.ui.restart."""

import types
from typing import cast

import pytest
import wx

from ablib import ospath
from ablib.ui import restart


class FakeLoop:
    """The main loop of a running application."""

    yielding = False

    def IsYielding(self) -> bool:  # noqa: N802 - mirrors the wx API
        return self.yielding


@pytest.fixture
def loop(frame: wx.Frame, monkeypatch: pytest.MonkeyPatch) -> FakeLoop:
    """Let the application look quiet."""
    loop = FakeLoop()
    app = types.SimpleNamespace(GetMainLoop=lambda: loop)
    active = types.SimpleNamespace(GetActive=lambda: loop)
    monkeypatch.setattr(wx, "GetApp", lambda: app)
    monkeypatch.setattr(wx, "EventLoopBase", active)
    monkeypatch.setattr(wx, "IsBusy", lambda: False)
    monkeypatch.setattr(frame, "IsShown", lambda: True)
    return loop


def idle(frame: wx.Frame) -> None:
    frame.GetEventHandler().ProcessEvent(wx.IdleEvent())


def test_is_quiet(frame: wx.Frame, loop: FakeLoop) -> None:
    assert restart.is_quiet(frame)
    assert restart.is_quiet(frame, lambda: False)
    assert not restart.is_quiet(frame, lambda: True)
    assert not restart.is_quiet(None)


def test_not_quiet_if_disabled(frame: wx.Frame, loop: FakeLoop) -> None:
    frame.Disable()
    assert not restart.is_quiet(frame)


def test_not_quiet_while_yielding(frame: wx.Frame, loop: FakeLoop) -> None:
    loop.yielding = True
    assert not restart.is_quiet(frame)


def test_not_quiet_in_modal_dialog(
    frame: wx.Frame, loop: FakeLoop, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = types.SimpleNamespace(GetActive=FakeLoop)
    monkeypatch.setattr(wx, "EventLoopBase", other)
    assert not restart.is_quiet(frame)


@pytest.mark.parametrize("answer", [True, False])
def test_offer(
    frame: wx.Frame,
    loop: FakeLoop,
    monkeypatch: pytest.MonkeyPatch,
    answer: bool,
) -> None:
    asked, restarted, busy = [], [], [True]

    def ask(parent: wx.Window, msg: str) -> bool:
        asked.append(msg)
        return answer

    monkeypatch.setattr(restart, "ask", ask)
    for msg in ("first", "second"):  # only one is pending at a time
        restart.offer(frame, msg, lambda: restarted.append(1), lambda: busy[0])
    idle(frame)
    assert asked == []
    busy[0] = False
    idle(frame)
    idle(frame)
    assert asked == ["first"]
    assert len(restarted) == answer


@pytest.mark.parametrize(
    ("result", "expected"), [(wx.ID_YES, True), (wx.ID_NO, False)]
)
def test_ask(
    frame: wx.Frame,
    monkeypatch: pytest.MonkeyPatch,
    result: int,
    expected: bool,
) -> None:
    monkeypatch.setattr(wx.MessageDialog, "ShowModal", lambda _self: result)
    assert restart.ask(frame, "Restart?") is expected


@pytest.mark.parametrize("requested", [True, False])
def test_main_loop(monkeypatch: pytest.MonkeyPatch, requested: bool) -> None:
    calls = []
    app = types.SimpleNamespace(instance="lock")
    app.MainLoop = restart.request if requested else lambda: None
    monkeypatch.setattr(wx, "GetApp", lambda: app)
    monkeypatch.setattr(
        ospath, "restart_app", lambda: calls.append(app.instance)
    )
    restart.main_loop(cast("wx.App", app))
    # The lock is released before the restart
    assert calls == ([None] if requested else [])
