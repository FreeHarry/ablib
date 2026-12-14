"""Helpers to drive wx windows headless."""

import time

import wx

# Seconds after which `modal` ends a dialog that its actions left open
MODAL_TIMEOUT = 5


def click(window, event_type=None, value=0):
    """Send a command event, by default a button click, from ``window``."""
    evt = wx.CommandEvent(event_type or wx.wxEVT_BUTTON, window.GetId())
    evt.SetEventObject(window)
    evt.SetInt(value)
    return window.GetEventHandler().ProcessEvent(evt)


def pump(condition=lambda: False, timeout=2.0):
    """Process wx events until ``condition`` is true or the time is up."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        wx.GetApp().Yield(onlyIfNeeded=False)
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def gone(win):
    """Return True if the top window ``win`` is destroyed or about to be."""
    return not win or win not in wx.GetTopLevelWindows() or win.IsBeingDeleted()


def modal(dlg, *actions):
    """Show ``dlg`` modally, run ``actions`` in it; return the modal result.

    A failing action or a dialog left open ends the dialog with -99, so a
    test never hangs.
    """
    errors = []

    def abort():
        if dlg and dlg.IsModal():
            dlg.EndModal(-99)

    def run():
        try:
            for action in actions:
                action()
        except Exception as err:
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


def private(obj, name):
    """Return the private attribute ``__name`` of ``obj``'s own class."""
    return getattr(obj, f"_{type(obj).__name__}__{name}")


class FakeEvent:
    """An event with fixed values for handlers that only read them."""

    def __init__(self, **values):
        self.values = values
        self.skipped = False

    def __getattr__(self, name):
        if name in self.values:
            return lambda *args: self.values[name]
        raise AttributeError(name)

    def Skip(self, skip=True):
        self.skipped = skip
