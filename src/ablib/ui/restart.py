"""Restart an application on request, e.g. after a language or theme change.

The question is asked at a quiet moment only: not while a long process runs (it
handles pending events by yielding) or a modal dialog is open. If the user
chooses to restart, the application closes its main window as usual (with all
its queries, e.g. for saving) and sets the restart request with :func:`request`.
The launcher restarts it after the main loop has ended (see :func:`main_loop`).
"""

from collections.abc import Callable

import wx

import ablib.ospath
from ablib.etc import _  # init gettext translation


def is_quiet(
    frame: wx.Window | None, is_busy: Callable[[], bool] | None = None
) -> bool:
    """Return `True` if the application is quiet.

    Quiet means: the main window is usable, no process is running (yielding),
    no modal dialog or menu is open and no busy cursor is shown.

    :param frame: Main window.
    :param is_busy: Optional function returning `True` if the application is
        busy in another way (e.g. a running thread).
    """
    app = wx.GetApp()
    if not frame or not frame.IsShown() or not frame.IsEnabled():
        return False
    mainloop = app.GetMainLoop()
    if mainloop is None or wx.EventLoopBase.GetActive() is not mainloop:
        return False  # e.g. a modal dialog runs its own event loop
    if mainloop.IsYielding() or wx.IsBusy():
        return False  # e.g. a long process handles pending events
    return not (is_busy and is_busy())


def call_when_quiet(
    frame: wx.Window,
    func: Callable[[], object],
    is_busy: Callable[[], bool] | None = None,
) -> None:
    """Call the function without arguments at the next quiet moment.

    For the moment and ``is_busy`` see :func:`is_quiet`.
    """

    def idle(evt: wx.IdleEvent) -> None:
        evt.Skip()
        if not frame:
            return  # destroyed meanwhile
        if is_quiet(frame, is_busy):
            frame.Unbind(wx.EVT_IDLE, handler=idle)
            func()

    frame.Bind(wx.EVT_IDLE, idle)
    wx.WakeUpIdle()  # cause an idle event, if the application is quiet now


def ask(parent: wx.Window | None, msg: str) -> bool:
    """Show the message and return `True` if the user wants to restart now."""
    dlg = wx.MessageDialog(
        parent, msg, _("Information"), wx.YES_NO | wx.ICON_INFORMATION
    )
    dlg.SetYesNoLabels(_("Restart now"), _("Later"))
    answer = dlg.ShowModal()
    dlg.Destroy()
    return answer == wx.ID_YES


def offer(
    frame: wx.Window,
    msg: str,
    restart_func: Callable[[], object],
    is_busy: Callable[[], bool] | None = None,
) -> None:
    """Show the message at the next quiet moment and offer to restart now.

    Only one message is pending at a time.

    :param frame: Main window.
    :param msg: Message, e.g. "The new theme is used after a restart".
    :param restart_func: Function without arguments that closes the main window
        and calls :func:`request` right before it is destroyed; if the user
        cancels the closing (e.g. a query for saving), there is no restart.
    :param is_busy: See :func:`is_quiet`.
    """
    if getattr(frame, "restart_offer_pending", False):
        return
    # Own flag attribute on the window
    frame.restart_offer_pending = True  # ty: ignore[missing-attribute]

    def show() -> None:
        frame.restart_offer_pending = False  # ty: ignore[missing-attribute]
        if ask(frame, msg):
            restart_func()

    call_when_quiet(frame, show, is_busy)


def request() -> None:
    """Request the restart.

    Call it while closing the main window, right before it is destroyed.
    """
    # A flag attribute of the app, read by 'main_loop'
    wx.GetApp().restart = True  # ty: ignore[missing-attribute]


def main_loop(app: wx.App) -> None:
    """Run the main loop, then restart the application if requested.

    See :func:`request`. The application's attribute :code:`instance` (a
    :class:`wx.SingleInstanceChecker`, if existing) is released before, so the
    restarted application doesn't see the old one still running.
    """
    app.MainLoop()
    if getattr(app, "restart", False):
        # Own attribute of the app, see 'main_loop'
        app.instance = None  # release the single instance lock  # ty: ignore[missing-attribute]
        ablib.ospath.restart_app()
