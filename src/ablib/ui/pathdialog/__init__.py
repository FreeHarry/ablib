# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
A file dialog to select dirs and/or files with the interface of wx.FileDialog
and many additional features. See module pathdialog.

Integrated from the predecessor library hhlib (package hhPathDialog).
"""

from ablib.ui.pathdialog.pathdialog import (  # noqa: F401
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
