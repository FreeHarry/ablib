"""Helpers to drive wx windows headless."""

import time
from collections.abc import Callable
from typing import cast

import wx

# Seconds after which `modal` ends a dialog that its actions left open
MODAL_TIMEOUT = 5


def click(
    window: wx.Window, event_type: int | None = None, value: int = 0
) -> bool:
    """Send a command event, by default a button click, from ``window``."""
    evt = wx.CommandEvent(event_type or wx.wxEVT_BUTTON, window.GetId())
    evt.SetEventObject(window)
    evt.SetInt(value)
    return window.GetEventHandler().ProcessEvent(evt)


def pump(
    condition: Callable[[], object] = lambda: False, timeout: float = 2.0
) -> bool:
    """Process wx events until ``condition`` is true or the time is up."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        wx.GetApp().Yield(onlyIfNeeded=False)
        if condition():
            return True
        time.sleep(0.01)
    return bool(condition())


def gone(win: wx.Window | None) -> bool:
    """Return `True` if the top window ``win`` is destroyed or about to be."""
    return not win or win not in wx.GetTopLevelWindows() or win.IsBeingDeleted()


def modal(dlg: wx.Dialog, *actions: Callable[[], object]) -> int:
    """Show ``dlg`` modally, run ``actions`` in it; return the modal result.

    A failing action or a dialog left open ends the dialog with -99, so a
    test never hangs.
    """
    errors: list[Exception] = []

    def abort() -> None:
        if dlg and dlg.IsModal():
            dlg.EndModal(-99)

    def run() -> None:
        try:
            for action in actions:
                action()
        except Exception as err:  # noqa: BLE001 - raised later
            errors.append(err)
            abort()

    watchdog = wx.CallLater(MODAL_TIMEOUT * 1000, abort)
    wx.CallAfter(run)
    try:
        result = dlg.ShowModal()
    finally:
        watchdog.Stop()
    if errors:
        raise errors[0]
    return result


def private(obj: object, name: str) -> Callable[..., object]:
    """Return the private attribute ``name`` of ``obj``'s own class."""
    return getattr(obj, f"_{type(obj).__name__}__{name}")


class FakeEvent:
    """An event with fixed values for handlers that only read them."""

    def __init__(self, **values: object) -> None:
        self.values = values
        self.skipped = False

    def __getattr__(self, name: str) -> Callable[..., object]:
        if name in self.values:
            return lambda *args: self.values[name]
        raise AttributeError(name)

    def Skip(self, skip: bool = True) -> None:  # noqa: N802 - mirrors the wx API
        self.skipped = skip


def fake_event[E: wx.Event](cls: type[E], **values: object) -> E:
    """Return a FakeEvent, typed as the event class the handler takes."""
    return cast("E", FakeEvent(**values))


def as_event[E: wx.Event](cls: type[E], evt: FakeEvent) -> E:
    """Return evt typed as the event class; the test still reads its fields."""
    return cast("E", evt)
