"""File dialog for dirs and/or files, similar to :class:`wx.FileDialog`.

For its additional features see :mod:`ablib.ui.pathdialog.pathdialog`.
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
