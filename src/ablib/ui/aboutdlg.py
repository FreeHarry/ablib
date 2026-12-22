"""Show a simple, native message dialog as about information."""

import textwrap
import time
from collections.abc import Mapping
from typing import Any

import wx


class _SafeDict(dict[str, Any]):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def conv_sec_to_time(
    sec: float | str | None,
    fmt: str = "%a-%d-%b-%Y-%H:%M:%S",
    default: str = "Unknown",
) -> str:
    """Convert a time given in seconds since the epoch as a time string."""
    if not sec:
        return default
    try:
        return time.strftime(fmt, time.localtime(int(sec)))
    except (OSError, ValueError):
        return default


def get_dlg(
    parent: wx.Window | None, caption: str, pkg_info: Mapping[str, Any]
) -> wx.MessageDialog:
    """Return an about dialog.

    :param parent: Parent window.
    :param caption: Caption of the dialog.
    :param pkg_info: Package info dict, as used in the author's programs.
    """
    safe_pkg_info = _SafeDict(pkg_info)
    safe_pkg_info["buildtimestr"] = conv_sec_to_time(safe_pkg_info["build"])
    description = textwrap.fill(safe_pkg_info["description"])
    lines = [
        "{title}",
        "",
        description,
        "",
        "Version: {version}",
        "Build: {buildtimestr}",
        "Author: {author}",
    ]
    if pkg_info.get("author_email"):
        lines.append("Support: {author_email}")
    lines += ["", "{copyright}"]
    msg = "\n".join(lines).format_map(safe_pkg_info)
    dlg = wx.MessageDialog(
        parent, msg, caption, style=wx.OK | wx.ICON_INFORMATION
    )
    return dlg


def show(
    parent: wx.Window | None, caption: str, pkg_info: Mapping[str, Any]
) -> None:
    """Show the about dialog; the arguments are those of :func:`get_dlg`."""
    dlg = get_dlg(parent, caption, pkg_info)
    dlg.ShowModal()
