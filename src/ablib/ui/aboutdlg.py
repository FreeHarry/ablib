# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Shows a simple, native message dialog as about information for applications.
"""

import textwrap
import time

import wx


class _SafeDict(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def conv_sec_to_time(sec, fmt="%a-%d-%b-%Y-%H:%M:%S", default="Unknown"):
    """Convert a time given in seconds since the epoch as a time string."""
    if not sec:
        return default
    try:
        return time.strftime(fmt, time.localtime(int(sec)))
    except (OSError, ValueError):
        return default


def get_dlg(parent, caption, pkg_info):
    """
    Returns a message about dialog.
    parent = the parent window.
    caption = the caption of the dialog.
    pkg_info = the package info dictionary as it is used in my own programs.
    """
    safe_pkg_info = _SafeDict(pkg_info)
    safe_pkg_info["buildtimestr"] = conv_sec_to_time(safe_pkg_info["build"])
    description = textwrap.fill(safe_pkg_info["description"])
    msg = [
        "{title}",
        "",
        description,
        "",
        "Version: {version}",
        "Build: {buildtimestr}",
        "Author: {author}",
    ]
    if pkg_info.get("author_email"):
        msg.append("Support: {author_email}")
    msg += ["", "{copyright}"]
    msg = "\n".join(msg).format_map(safe_pkg_info)
    dlg = wx.MessageDialog(
        parent, msg, caption, style=wx.OK | wx.ICON_INFORMATION
    )
    return dlg


def show(*args):
    """
    Show the message about dialog. The arguments are the same as for `get_dlg`.
    """
    dlg = get_dlg(*args)
    dlg.ShowModal()
