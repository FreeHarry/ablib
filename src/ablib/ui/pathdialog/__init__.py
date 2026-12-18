"""File dialog for dirs and/or files with the interface of wx.FileDialog.

It has many additional features; see module pathdialog.

Integrated from the predecessor library hhlib (package hhPathDialog).
"""

from ablib.ui.pathdialog.pathdialog import (
    CHANGE_DIR,
    MULTIPLE,
    OPEN,
    OVERWRITE_PROMPT,
    RETURN_DIRS,
    RETURN_FILES,
    SAVE,
    SHOW_ONLY_DIRS,
    PathDialog,
    parse_link,
)

__all__ = [
    "CHANGE_DIR",
    "MULTIPLE",
    "OPEN",
    "OVERWRITE_PROMPT",
    "RETURN_DIRS",
    "RETURN_FILES",
    "SAVE",
    "SHOW_ONLY_DIRS",
    "PathDialog",
    "parse_link",
]
