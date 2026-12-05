# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Robust access to the system clipboard.

Other programs (e.g. the clipboard history of Windows, clipboard managers or
remote desktop sessions) open the clipboard shortly after its content changed.
Meanwhile it can't be opened or flushed ('OpenClipboard Failed'). So every
access is tried several times without showing wx error messages.
"""

import time

import wx

# Number of tries and the delay between them in seconds
RETRIES = 10
DELAY = 0.025


def _retry(func):
    """Call func until it returns True. Returns False if it never did."""
    nolog = wx.LogNull()  # noqa: F841 - suppress wx error messages meanwhile
    for i in range(RETRIES):
        if func():
            return True
        time.sleep(DELAY)
    return False


def set_data(data, flush=True):
    """
    Set a wx.DataObject to the clipboard. Returns True if it was successful.
    flush = if True, the data stays in the clipboard after the application exits
    """
    clipboard = wx.TheClipboard
    if not _retry(clipboard.Open):
        return False
    try:
        result = clipboard.SetData(data)
    finally:
        clipboard.Close()
    if result and flush:
        flush_data()
    return result


def get_data(data):
    """
    Fill the wx.DataObject with the clipboard data of its format. Returns True
    if it was successful.
    """
    clipboard = wx.TheClipboard
    if not _retry(clipboard.Open):
        return False
    try:
        return clipboard.GetData(data)
    finally:
        clipboard.Close()


def set_text(text, flush=True):
    """
    Set the text to the clipboard. Returns True if it was successful.
    flush = if True, the text stays in the clipboard after the application exits
    """
    return set_data(wx.TextDataObject(text), flush)


def get_text():
    """Returns the text of the clipboard or an empty string"""
    data = wx.TextDataObject()
    if get_data(data):
        return data.GetText()
    return ""


def flush_data():
    """
    Keep the current clipboard data after the application exits. The clipboard
    must not be open, otherwise 'OleFlushClipboard' fails on Windows.
    Skipped on wxGTK: there the clipboard manager keeps the data, and Flush
    blocks for 10 seconds (until gtk_clipboard_store times out) if another
    application owns the clipboard.
    """
    if wx.Platform == "__WXGTK__":
        return True
    clipboard = wx.TheClipboard
    if clipboard.IsOpened():
        clipboard.Close()
    return _retry(clipboard.Flush)
