"""File dialog for dirs and/or files, similar to :class:`wx.FileDialog`.

Import :class:`~ablib.ui.pathdialog.pathdialog.PathDialog` and its style flags
from here.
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
