# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Restarts an application on the user's request, e.g. after the language or the
theme was changed.

The question is asked at a quiet moment only: not while a long process runs
(it handles pending events by yielding) or a modal dialog is open. If the user
chooses to restart, the application closes its main window as usual (with all
its queries, e.g. for saving) and sets the restart request with 'request'. The
launcher restarts it after the main loop has ended (see 'main_loop').
"""

import wx

import ablib.ospath
from ablib.etc import _  # init gettext translation


def is_quiet(frame, is_busy=None):
    """
    Returns True if the application is quiet: the main window is usable, no
    process is running (yielding), no modal dialog or menu is open and no busy
    cursor is shown.
    frame = the main window
    is_busy = an optional function, which returns True if the application is
        busy in another way (e.g. a running thread)
    """
    app = wx.GetApp()
    if not frame or not frame.IsShown() or not frame.IsEnabled():
        return False
    mainloop = app.GetMainLoop()
    if mainloop is None or wx.EventLoopBase.GetActive() is not mainloop:
        return False  # e.g. a modal dialog runs its own event loop
    if mainloop.IsYielding() or wx.IsBusy():
        return False  # e.g. a long process handles pending events
    if is_busy and is_busy():
        return False
    return True


def call_when_quiet(frame, func, is_busy=None):
    """
    Call the function (without arguments) at the next quiet moment of the
    application (see 'is_quiet').
    """

    def idle(evt):
        evt.Skip()
        if not frame:
            return  # destroyed meanwhile
        if is_quiet(frame, is_busy):
            frame.Unbind(wx.EVT_IDLE, handler=idle)
            func()

    frame.Bind(wx.EVT_IDLE, idle)
    wx.WakeUpIdle()  # cause an idle event, if the application is quiet now


def ask(parent, msg):
    """Show the message and return True if the user wants to restart now"""
    dlg = wx.MessageDialog(
        parent, msg, _("Information"), wx.YES_NO | wx.ICON_INFORMATION
    )
    dlg.SetYesNoLabels(_("Restart now"), _("Later"))
    answer = dlg.ShowModal()
    dlg.Destroy()
    return answer == wx.ID_YES


def offer(frame, msg, restart_func, is_busy=None):
    """
    Show the message at the next quiet moment and offer to restart now. Only
    one message is pending at the same time.
    frame = the main window
    msg = the message, e.g. "The new theme is used after restarting the app."
    restart_func = the function (without arguments), which closes the main
        window and calls 'request' right before it is destroyed; if the user
        cancels the closing (e.g. a query for saving), there is no restart
    is_busy = see 'is_quiet'
    """
    if getattr(frame, "restart_offer_pending", False):
        return
    frame.restart_offer_pending = True

    def show():
        frame.restart_offer_pending = False
        if ask(frame, msg):
            restart_func()

    call_when_quiet(frame, show, is_busy)


def request():
    """
    Request the restart. Call it while closing the main window, right before
    it is destroyed.
    """
    wx.GetApp().restart = True


def main_loop(app):
    """
    Run the main loop of the application and restart it afterwards, if it was
    requested (see 'request'). The application's attribute 'instance' (a
    wx.SingleInstanceChecker, if existing) is released before, so the
    restarted application doesn't see the old one still running.
    """
    app.MainLoop()
    if getattr(app, "restart", False):
        app.instance = None  # release the single instance lock
        ablib.ospath.restart_app()
