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

from ablib import ospath

if ospath.IS_WIN32:
    from ablib import winnt

# Number of tries and the delay between them in seconds
RETRIES = 10
DELAY = 0.025

# Cut paths of the file clipboard (posix only)
_cut_paths = []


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


# ============================================================================ #
# File paths; on windows the windows shell clipboard formats are used


def get_paths():
    """Return the list of paths in the clipboard"""
    if ospath.IS_WIN32:
        return winnt.get_paths_from_clipbrd()
    data = wx.FileDataObject()
    if get_data(data):
        return list(data.GetFilenames())
    return []


def set_paths(paths, cut=False):
    """
    Set the paths to the clipboard.
    paths = list of paths
    cut = if True, the paths will be moved when inserted
    """
    if ospath.IS_WIN32:
        winnt.set_paths_to_clipbrd(paths)
        winnt.set_dropeffect_to_clipbrd(move=cut)
        return
    data = wx.FileDataObject()
    for path in paths:
        data.AddFile(path)
    set_data(data)
    _cut_paths[:] = list(paths) if cut else []


def is_cut(paths):
    """Return True if the given clipboard paths were cut"""
    if ospath.IS_WIN32:
        return winnt.get_dropeffect_from_clipbrd() == 2
    return bool(_cut_paths) and list(paths) == _cut_paths


def reset_cut():
    """Reset the cut state after moving (posix only)"""
    _cut_paths[:] = []
