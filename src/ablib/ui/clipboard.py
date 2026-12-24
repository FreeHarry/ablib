"""Robust access to the system clipboard.

Other programs (e.g. the clipboard history of Windows, clipboard managers or
remote desktop sessions) open the clipboard shortly after its content changed.
Meanwhile it can't be opened or flushed ("OpenClipboard Failed"). So every
access is tried several times without showing wx error messages.
"""

import time
from collections.abc import Callable, Iterable
from pathlib import Path

import wx

from ablib import ospath
from ablib.etc import StrPath

# Number of tries and the delay between them in seconds
RETRIES = 10
DELAY = 0.025

# Cut paths of the file clipboard (posix only)
_cut_paths: list[Path] = []


def _retry(func: Callable[[], bool]) -> bool:
    """Call ``func`` until it returns `True`; return `False` if it never did."""
    _nolog = wx.LogNull()  # suppress wx error messages meanwhile
    for _i in range(RETRIES):
        if func():
            return True
        time.sleep(DELAY)
    return False


def set_data(data: wx.DataObject, flush: bool = True) -> bool:
    """Set the data object to the clipboard; return `True` on success.

    ``flush`` keeps the data in the clipboard after the application exits.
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


def get_data(data: wx.DataObject) -> bool:
    """Fill the data object from the clipboard; return `True` on success."""
    clipboard = wx.TheClipboard
    if not _retry(clipboard.Open):
        return False
    try:
        return clipboard.GetData(data)
    finally:
        clipboard.Close()


def set_text(text: str, flush: bool = True) -> bool:
    """Set the text to the clipboard; return `True` on success.

    ``flush`` keeps the text in the clipboard after the application exits.
    """
    return set_data(wx.TextDataObject(text), flush)


def get_text() -> str:
    """Return the text in the clipboard, or an empty string."""
    data = wx.TextDataObject()
    if get_data(data):
        return data.GetText()
    return ""


def flush_data() -> bool:
    """Keep the current clipboard data after the application exits.

    The clipboard must not be open. On wxGTK it does nothing, as the clipboard
    manager keeps the data there.
    """
    # On wxGTK, Flush blocks for 10 seconds (until gtk_clipboard_store times
    # out) if another application owns the clipboard
    if wx.Platform == "__WXGTK__":
        return True
    clipboard = wx.TheClipboard
    if clipboard.IsOpened():
        clipboard.Close()
    return _retry(clipboard.Flush)


# ============================================================================ #
# File paths; on windows the windows shell clipboard formats are used


def get_paths() -> list[Path]:
    """Return the paths in the clipboard."""
    if ospath.IS_WIN32:
        # Lazy: only the file clipboard needs pywin32
        from ablib import winnt  # noqa: PLC0415

        return winnt.get_paths_from_clipbrd()
    data = wx.FileDataObject()
    if get_data(data):
        return [Path(p) for p in data.GetFilenames()]
    return []


def set_paths(paths: Iterable[StrPath], cut: bool = False) -> None:
    """Set the paths to the clipboard.

    ``cut`` moves the paths when they are inserted.
    """
    if ospath.IS_WIN32:
        # Lazy: only the file clipboard needs pywin32
        from ablib import winnt  # noqa: PLC0415

        winnt.set_paths_to_clipbrd(paths)
        winnt.set_dropeffect_to_clipbrd(move=cut)
        return
    pathlist = [Path(p) for p in paths]
    data = wx.FileDataObject()
    for path in pathlist:
        data.AddFile(str(path))
    set_data(data)
    _cut_paths[:] = pathlist if cut else []


def is_cut(paths: Iterable[StrPath]) -> bool:
    """Return `True` if the clipboard paths were cut."""
    if ospath.IS_WIN32:
        # Lazy: only the file clipboard needs pywin32
        from ablib import winnt  # noqa: PLC0415

        return winnt.get_dropeffect_from_clipbrd() == 2
    return bool(_cut_paths) and [Path(p) for p in paths] == _cut_paths


def reset_cut() -> None:
    """Reset the cut state after moving (POSIX only)."""
    _cut_paths[:] = []
