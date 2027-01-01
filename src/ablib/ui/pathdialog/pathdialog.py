"""File dialog to select dirs and/or files, like :class:`wx.FileDialog`.

Additionally it shows the drives and special folders, own links (also relative
ones) and the last visited paths and files. Files can be copied, moved,
renamed and deleted inside the dialog.

The settings are kept in a mapping given by the caller, see :class:`PathDialog`.
"""

import contextlib
import fnmatch
import os
import re
import stat
from collections.abc import Callable, Iterable, MutableMapping, Sequence
from pathlib import Path
from typing import Any, cast, override

import wx

import ablib.etc
from ablib import ospath
from ablib.etc import StrPath, _  # init gettext translation
from ablib.ui import clipboard, copydialog, scaling
from ablib.ui.imglib import _self as imglib
from ablib.ui.pathdialog import linkdialog, pathctrl, pathdata, pathlist

if ospath.IS_WIN32:
    from ablib import winnt

#: Default settings; the ``config`` of a :class:`PathDialog` has the same keys.
DEFAULT_OPTIONS: dict[str, Any] = {
    "pos_size": None,  # ((x, y), (w, h))
    "side_width": 154,  # width of the left side in DIP
    "expand_options": False,
    "show_system_files": False,
    "show_hidden_files": False,
    "show_only_dirs": False,
    "own_copy_dialog": False,
    "view_style": wx.LC_REPORT,
    "path_mru": [],  # last visited paths
    "link_mru": [],  # own links: [name, origin]
    "file_mru": [],  # last chosen files
}

# Dialog styles
#: Style: choose existing objects to open; default without :data:`SAVE`.
OPEN = wx.FD_OPEN
#: Style: choose the name of a file to save.
SAVE = wx.FD_SAVE
#: Style: allow choosing several objects; only together with :data:`OPEN`.
MULTIPLE = wx.FD_MULTIPLE
#: Style: ask before overwriting an existing file; only with :data:`SAVE`.
OVERWRITE_PROMPT = wx.FD_OVERWRITE_PROMPT
#: Style: make the chosen dir the working directory of the process.
CHANGE_DIR = wx.FD_CHANGE_DIR
#: Style: files can be chosen; default without :data:`RETURN_DIRS`.
RETURN_FILES = 2**20
#: Style: dirs can be chosen; add :data:`RETURN_FILES` to allow both.
RETURN_DIRS = 2**21
#: Style: list no files; the user can't change this option.
SHOW_ONLY_DIRS = 2**22

# A wildcard string or (name, pattern) tuples, see PathDialog
type Wildcard = str | list[tuple[str, str]] | tuple[tuple[str, str], ...] | None

# Fallback storage of the settings, if no config is given
_session_config: dict[str, Any] = {}

# Wildcard characters of a relative link
_MAGIC_CHECK = re.compile("[*?[]")

# ============================================================================ #


def parse_link(link: str | Sequence[Any]) -> list[str] | None:
    """Return the own link as [name, origin], or `None` if it is invalid.

    The origin is an absolute path or a path relative to the current dir. The
    old formats ``type|name|path`` and ``[type, name, path]`` are converted.
    """
    if isinstance(link, str):
        link = link.split("|", 2)
    try:
        if len(link) == 3:  # older version
            obj_type, name, path = link
            # The relative links kept the origin as name, if not set
            if int(obj_type) == pathdata.OBJ_RELATIVE:
                path = path or name
            link = (name, path)
        name, origin = (str(x).strip() for x in link)
    except (TypeError, ValueError):
        return None
    if not origin:
        return None
    return [name or linkdialog.LinkDialog.default_name(origin), origin]


# ============================================================================ #
# Drag and drop


class FileDropTarget(wx.FileDropTarget):
    """Drop target of the file list."""

    def __init__(self, parent: "PathDialog") -> None:
        super().__init__()
        self.parent = parent
        self.drageffect: wx.DragResult | int | None = None

    # ========== #

    @override
    def OnDropFiles(self, x: int, y: int, filenames: list[str]) -> bool:
        """Insert the files into the current dir; overrides the wx method."""
        if filenames:
            self.parent.insert_paths(
                None, filenames, move=self.drageffect == wx.DragMove
            )
        self.drageffect = None
        return False

    @override
    def OnDragOver(
        self, x: int, y: int, defResult: wx.DragResult | int
    ) -> wx.DragResult:
        """Return whether to copy or move the files; overrides the wx method."""
        self.drageffect = defResult
        if self.parent.drop_source_list1_active:
            return wx.DragNone
        # wx passes a DragResult
        return cast("wx.DragResult", defResult)


class TextDropTarget(wx.TextDropTarget):
    """Drop target of the link list, to reorder the links."""

    def __init__(self, parent: "PathDialog", window: wx.ListCtrl) -> None:
        super().__init__()
        self.parent = parent
        self.window = window
        self.lastindex = -1  # the marked row
        # (background, text) colour of the marked row
        self.lastcolors: tuple[wx.Colour, wx.Colour] | None = None

    # ========== #

    @override
    def OnDropText(self, x: int, y: int, data: str) -> bool:
        """Override the wx method to move only links of the own list.

        The dropped link takes the place of the target link.
        """
        source = self.parent.drag_link_index
        # The link list is filled again, so the marked row is gone
        self.lastindex = -1
        self.lastcolors = None
        if source is None:
            return False  # text from outside
        index, _flags = self.window.HitTest((x, y))
        if index < 0:
            index = self.window.GetItemCount() - 1
        links = self.parent.links
        links.insert(index, links.pop(source))
        self.parent.update_link_list(select=index)
        return False

    @override
    def OnDragOver(
        self, x: int, y: int, defResult: wx.DragResult | int
    ) -> wx.DragResult:
        """Mark the target link while dragging; overrides the wx method."""
        if (
            self.parent.drop_source_list1_active
            or self.parent.drag_link_index is None
        ):
            return wx.DragNone
        index, _flags = self.window.HitTest((x, y))
        if index != self.lastindex:
            # Mark passing rows
            self.__restore_row()
            if index >= 0:
                self.__mark_row(index)
        return wx.DragMove

    @override
    def OnLeave(self) -> None:
        """Unmark the target link; overrides the wx method."""
        self.__restore_row()

    # ========== #

    def __mark_row(self, index: int) -> None:
        """Show the row in the highlight colours."""
        bg = self.window.GetItemBackgroundColour(index)
        if not bg.IsOk():
            bg = self.window.GetBackgroundColour()
        fg = self.window.GetItemTextColour(index)
        if not fg.IsOk():
            fg = self.window.GetForegroundColour()
        self.lastindex = index
        self.lastcolors = (bg, fg)
        self.window.SetItemBackgroundColour(
            index, wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHT)
        )
        self.window.SetItemTextColour(
            index, wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHTTEXT)
        )
        self.window.EnsureVisible(index)

    def __restore_row(self) -> None:
        """Restore the colours of the marked row."""
        if self.lastcolors and 0 <= self.lastindex < self.window.GetItemCount():
            bg, fg = self.lastcolors
            self.window.SetItemBackgroundColour(self.lastindex, bg)
            self.window.SetItemTextColour(self.lastindex, fg)
        self.lastindex = -1
        self.lastcolors = None


# ============================================================================ #

# Translated at import time, like the former inline default
_DEFAULT_MESSAGE = _("Choose a file")


class PathDialog(wx.Dialog):
    """Dialog to choose files or dirs, similar to :class:`wx.FileDialog`."""

    def __init__(
        self,
        parent: wx.Window | None,
        message: str = _DEFAULT_MESSAGE,
        default_dir: StrPath | None = None,
        default_file: StrPath = "",
        wildcard: Wildcard = None,
        style: int = OPEN,
        config: MutableMapping[str, Any] | None = None,
    ) -> None:
        """Create the dialog.

        :param parent: Parent window.
        :param message: Dialog title.
        :param default_dir: Start dir; `None` shows the drives.
        :param default_file: Default file name (only for the save style).
        :param wildcard: List of (name, pattern) tuples or a wildcard string
            like ``All files|*|Text|*.txt``.
        :param style: Dialog style flags, e.g. :data:`OPEN` or :data:`SAVE`.
        :param config: Dict-like object keeping the settings (options, own
            links, last visited paths and files), changed in place when the
            dialog closes. With `None`, the settings last for the session only.
        """
        super().__init__(
            parent,
            -1,
            message,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.MINIMIZE_BOX,
        )

        # Options
        self.config: MutableMapping[str, Any] = (
            _session_config if config is None else config
        )
        self.opt = dict(DEFAULT_OPTIONS)
        self.opt.update(
            (key, self.config[key])
            for key in DEFAULT_OPTIONS
            if key in self.config
        )

        # Variables
        self.parent = parent
        self.cur_dir = self.normalize_dir(default_dir, check_if_dir=True)
        self.dstyle = style
        # (name, pattern) tuples, see __set_filters
        self.filter: list[tuple[str, str]] = []
        self.filter_str: list[str] = []  # the patterns of the current filter
        self.sys_folders: list[Path] = []
        self.links = [
            link
            for link in map(parse_link, self.opt["link_mru"])
            if link is not None
        ]
        self.last_visit_files: list[str] = list(self.opt["file_mru"])
        self.labels2select: list[str] = []
        self.ignore_mouse_pos_by_rename = False
        self.drop_source_list1_active = False
        self.drag_link_index: int | None = None
        self.tooltip_link_index = -1
        self.last_valid_dir: Path | None = None
        self.last_cache_selection: list[int] | None = None

        # Test style flags, and evt. set default
        if not self.has_any_style(RETURN_FILES | RETURN_DIRS):
            self.dstyle |= RETURN_FILES
        if not self.has_any_style(OPEN | SAVE):
            self.dstyle |= OPEN
        self.show_only_dirs = self.has_style(SHOW_ONLY_DIRS) or bool(
            self.opt["show_only_dirs"]
        )

        # Icon and file type buffer for quick buffered loading
        # The side lists always show small icons; the file list changes the
        # current icon size of the buffer with its view
        self.small_icon_size = self.FromDIP(scaling.icon_size()).Get()
        self.buf = pathdata.DataBuffer(self.small_icon_size)

        # Program icon
        if isinstance(self.parent, wx.TopLevelWindow):
            with contextlib.suppress(Exception):
                self.SetIcon(self.parent.GetIcon())

        # Controls; the creation order is the tab order
        self.__create_path_row()
        self.__create_splitter()
        self.__create_lists()
        self.__create_file_rows(Path(default_file).name, wildcard)
        self.__create_options_box()

        # Set special events
        self.Bind(wx.EVT_ACTIVATE, self.__activate)
        self.Bind(wx.EVT_CHAR_HOOK, self.__key_all)
        self.Bind(wx.EVT_CLOSE, self.__cancel)

        self.__do_layout()
        self.__restore_geometry()

        # Set filter (it fills the file list), system folders, own links
        self.set_filter(self.filter[0][1])
        self.set_system_folders()
        self.update_link_list()

    # ========== #
    # Creation of the controls

    def __bitmap_button(
        self,
        art_id: str,
        handler: Callable[[wx.CommandEvent], object],
        tooltip: str,
    ) -> wx.BitmapButton:
        """Return a new bitmap button of the art provider."""
        bmp = wx.ArtProvider.GetBitmapBundle(art_id, wx.ART_BUTTON)
        button = wx.BitmapButton(self, -1, bmp, size=(self.FromDIP(26), -1))
        self.Bind(wx.EVT_BUTTON, handler, button)
        button.SetToolTip(tooltip)
        return button

    def __create_side_list(
        self, label: str, imglist: wx.ImageList, style: int = 0
    ) -> wx.ListCtrl:
        """Return a new list of the left side (system folders, own links)."""
        listctrl = wx.ListCtrl(
            self.side_panel,
            -1,
            style=wx.LC_REPORT | wx.BORDER_SUNKEN | wx.CLIP_CHILDREN | style,
        )
        listctrl.SetImageList(imglist, wx.IMAGE_LIST_SMALL)
        listctrl.InsertColumn(0, label, wx.LIST_FORMAT_LEFT)
        return listctrl

    def __create_path_row(self) -> None:
        """Create the path control and its buttons."""
        # The first path event is sent before it is bound; the file list is
        # filled by set_filter at the end of the constructor
        self.panel = pathctrl.PathCtrl(
            self, -1, self.cur_dir, pathlist=self.opt["path_mru"]
        )
        self.Bind(pathctrl.EVT_BUTTON_PATH, self.__path_button, self.panel)

        self.bmp_button0 = self.__bitmap_button(
            wx.ART_GO_BACK, self.panel.set_last_path, _("Back")
        )
        self.bmp_button1 = self.__bitmap_button(
            wx.ART_NEW_DIR, self.create_new_folder, _("Create new folder")
        )
        self.bmp_button2 = self.__bitmap_button(
            wx.ART_REPORT_VIEW, self.__popup_view_button, _("Change view")
        )

    def __create_splitter(self) -> None:
        """Create the splitter window and its panels."""
        self.splitter = wx.SplitterWindow(
            self, -1, style=wx.SP_LIVE_UPDATE | wx.SP_NOBORDER
        )
        self.list_panel = wx.Panel(self.splitter)
        self.side_panel = wx.Panel(self.splitter)

    def __create_lists(self) -> None:
        """Create the file list, the system folder list and the link list."""
        imglist = self.buf.get_imglist(self.small_icon_size)

        # File list
        self.main_list = pathlist.PathListCtrl(
            self.list_panel,
            self.buf,
            style=self.opt["view_style"]
            | wx.BORDER_SUNKEN
            | wx.CLIP_CHILDREN
            | wx.LC_VIRTUAL
            | wx.LC_ALIGN_LEFT
            | wx.LC_EDIT_LABELS,
        )
        self.main_list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.__list1_activate)
        self.main_list.Bind(wx.EVT_LIST_BEGIN_DRAG, self.__list1_drag)
        self.main_list.Bind(wx.EVT_LIST_CACHE_HINT, self.__list1_cache_hint)
        self.main_list.Bind(wx.EVT_LIST_ITEM_SELECTED, self.__list1_cache_hint)
        self.main_list.Bind(
            wx.EVT_LIST_ITEM_RIGHT_CLICK, self.__list1_popup_item
        )
        self.main_list.Bind(wx.EVT_RIGHT_DOWN, self.__list1_popup)
        self.main_list.Bind(
            wx.EVT_LIST_END_LABEL_EDIT, self.__list1_edit_label_end
        )
        self.main_list.Bind(
            wx.EVT_LIST_BEGIN_LABEL_EDIT, self.__list1_edit_label_begin
        )
        self.main_list.Bind(wx.EVT_KEY_DOWN, self.__list1_key)
        if not self.has_style(MULTIPLE | OPEN):
            self.main_list.SetSingleStyle(wx.LC_SINGLE_SEL, True)

        # Special folder list
        self.list2 = self.__create_side_list(
            _("System folders"), imglist, wx.LC_SINGLE_SEL
        )
        self.list2.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.__list2_activate)

        # Link list
        self.list3 = self.__create_side_list(_("Own links"), imglist)
        self.list3.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self.__list3_activate)
        self.list3.Bind(wx.EVT_LIST_ITEM_RIGHT_CLICK, self.__list3_popup_item)
        self.list3.Bind(wx.EVT_RIGHT_DOWN, self.__list3_popup)
        self.list3.Bind(wx.EVT_MOTION, self.__list3_motion)
        self.list3.Bind(wx.EVT_LEAVE_WINDOW, self.__list3_motion)
        self.list3.Bind(wx.EVT_LIST_BEGIN_DRAG, self.__list3_drag)
        self.list3.Bind(wx.EVT_KEY_DOWN, self.__list3_key)

        # Drag and drop
        self.main_list.SetDropTarget(FileDropTarget(self))
        self.list3.SetDropTarget(TextDropTarget(self, self.list3))

    def __create_file_rows(self, filename: str, wildcard: Wildcard) -> None:
        """Create the file name row, the filter row and the options button."""
        # File row
        self.static1 = wx.StaticText(self.list_panel, -1, _("File name:"))

        self.cb1 = wx.ComboBox(
            self.list_panel,
            -1,
            filename,
            choices=[],
            style=wx.TE_PROCESS_ENTER,
        )
        self.Bind(wx.EVT_TEXT_ENTER, self.__combo_text_enter, self.cb1)
        self.Bind(wx.EVT_COMBOBOX, self.__combo_selection_change, self.cb1)

        if self.has_style(OPEN):
            self.button1 = wx.Button(self.list_panel, wx.ID_OPEN, _("Open"))
        else:
            self.button1 = wx.Button(self.list_panel, wx.ID_SAVE, _("Save"))
        self.Bind(wx.EVT_BUTTON, self.__ok, self.button1)

        # Filter row
        self.static2 = wx.StaticText(self.list_panel, -1, _("File type:"))

        self.cb2 = wx.ComboBox(self.list_panel, -1, style=wx.CB_READONLY)
        self.__set_filters(wildcard)
        self.Bind(wx.EVT_COMBOBOX, self.__filter_change, self.cb2)

        self.button2 = wx.Button(self.list_panel, wx.ID_CANCEL, _("Cancel"))
        self.Bind(wx.EVT_BUTTON, self.__cancel, self.button2)

        # Advanced options; the toggle button stays pressed while shown
        self.button3 = wx.ToggleButton(self.side_panel, -1, _("Options"))
        self.button3.SetBitmap(imglib.bundle("options"))
        self.Bind(wx.EVT_TOGGLEBUTTON, self.expand_options, self.button3)

    def __create_options_box(self) -> None:
        """Create the box of the advanced options."""
        # Create the box before its children (wx.StaticBoxSizer requirement)
        self.static3 = wx.StaticBox(self, -1, _("Advanced options"))
        sbox = self.static3

        self.checkb1 = wx.CheckBox(sbox, -1, _("System files"))
        self.checkb1.SetValue(bool(self.opt["show_system_files"]))
        self.Bind(wx.EVT_CHECKBOX, self.__show_system_files, self.checkb1)
        if not ospath.IS_WIN32:
            self.checkb1.Hide()  # there are no system files

        self.checkb2 = wx.CheckBox(sbox, -1, _("Hidden files"))
        self.checkb2.SetValue(bool(self.opt["show_hidden_files"]))
        self.Bind(wx.EVT_CHECKBOX, self.__show_hidden_files, self.checkb2)

        # Fixed by the dialog style SHOW_ONLY_DIRS
        self.checkb3 = wx.CheckBox(sbox, -1, _("Only folders"))
        self.checkb3.SetValue(self.show_only_dirs)
        self.checkb3.Enable(not self.has_style(SHOW_ONLY_DIRS))
        self.Bind(wx.EVT_CHECKBOX, self.__show_only_dirs, self.checkb3)

        self.checkb4 = wx.CheckBox(sbox, -1, _("Own copy dialog"))
        self.checkb4.SetValue(bool(self.opt["own_copy_dialog"]))
        self.Bind(wx.EVT_CHECKBOX, self.__own_copy_dialog, self.checkb4)
        if not ospath.IS_WIN32:
            self.checkb4.Hide()  # always the own copy dialog

    def __do_layout(self) -> None:
        """Create the sizers."""
        path_row = wx.BoxSizer(wx.HORIZONTAL)
        path_row.Add(self.panel, 1, wx.EXPAND | wx.ALL, 0)
        path_row.Add(self.bmp_button0, 0, wx.EXPAND | wx.LEFT, 2)
        path_row.Add(self.bmp_button1, 0, wx.EXPAND | wx.LEFT, 2)
        path_row.Add(self.bmp_button2, 0, wx.EXPAND | wx.LEFT, 2)

        side_box = wx.BoxSizer(wx.VERTICAL)
        side_box.Add(self.list2, 1, wx.EXPAND | wx.ALL, 2)
        side_box.Add(self.list3, 1, wx.EXPAND | wx.ALL, 2)
        side_box.Add(self.button3, 0, wx.EXPAND | wx.ALL, 2)
        self.side_panel.SetSizer(side_box)

        file_row = wx.BoxSizer(wx.HORIZONTAL)
        file_row.Add(self.static1, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 2)
        file_row.Add(self.cb1, 1, wx.ALL, 2)
        file_row.Add(self.button1, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 2)

        filter_row = wx.BoxSizer(wx.HORIZONTAL)
        filter_row.Add(self.static2, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 2)
        filter_row.Add(self.cb2, 1, wx.ALL, 2)
        filter_row.Add(self.button2, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 2)

        # Same width of both labels
        width = max(
            self.static1.GetBestSize().width, self.static2.GetBestSize().width
        )
        self.static1.SetMinSize((width, -1))
        self.static2.SetMinSize((width, -1))

        list_box = wx.BoxSizer(wx.VERTICAL)
        list_box.Add(self.main_list, 1, wx.EXPAND | wx.ALL, 2)
        list_box.Add(file_row, 0, wx.EXPAND | wx.ALL, 0)
        list_box.Add(filter_row, 0, wx.EXPAND | wx.ALL, 0)
        self.list_panel.SetSizer(list_box)

        # Neither side can be closed; the options button stays readable
        self.splitter.SetMinimumPaneSize(self.button3.GetBestSize().width + 4)
        self.splitter.SplitVertically(self.side_panel, self.list_panel)

        self.options_box = wx.StaticBoxSizer(self.static3, wx.HORIZONTAL)
        for checkbox in (
            self.checkb1,
            self.checkb2,
            self.checkb3,
            self.checkb4,
        ):
            if checkbox.IsShown():  # hidden ones aren't used on this platform
                self.options_box.Add(checkbox, 0, wx.ALL, 3)

        self.main_box = wx.BoxSizer(wx.VERTICAL)
        self.main_box.Add(path_row, 0, wx.EXPAND | wx.ALL, 2)
        self.main_box.Add(self.splitter, 1, wx.EXPAND | wx.ALL, 0)
        self.main_box.Add(self.options_box, 0, wx.EXPAND | wx.ALL, 2)
        self.expand_options(state=self.opt["expand_options"])

        self.SetSizer(self.main_box)
        self.Layout()

    def __restore_geometry(self) -> None:
        """Set the minimum size and the saved position, size and side width."""
        minsize = scaling.dlu(self, (300, 215))
        self.SetMinSize(minsize)
        pos_size = self.opt["pos_size"]
        # The monitor may be removed meanwhile
        if (
            pos_size
            and wx.Display.GetFromRect((*pos_size[0], *pos_size[1])) >= 0
        ):
            self.SetPosition(wx.Point(*pos_size[0]))
            self.SetSize(wx.Size(*pos_size[1]))
        else:
            self.SetSize(minsize)
            self.CentreOnParent()
        # The splitter limits the position to its size, so lay it out first
        self.Layout()
        self.splitter.SetSashPosition(self.FromDIP(self.opt["side_width"]))

    def __set_filters(self, wildcard: Wildcard) -> None:
        """Set the filter list and its choices; see :meth:`set_wildcard`."""
        self.filter = self.get_wildcard_filter_list(wildcard) or [
            (_("All files"), "*")
        ]
        self.cb2.Freeze()
        self.cb2.SetItems([name for name, pattern in self.filter])
        self.cb2.Select(0)
        self.cb2.Thaw()

    # ========== #
    # Methods similar to those of wx.FileDialog

    def get_directory(self) -> Path | None:
        """Return the current directory; `None` if the drives are shown."""
        return self.cur_dir

    def get_filename(self) -> str:
        """Return the current file name."""
        return self.cb1.GetValue().strip()

    def get_filenames(self) -> list[str]:
        """Return the current file names."""
        text = self.get_filename().strip('"')
        return text.split('" "')

    def get_filter_index(self) -> int:
        """Return the index of the current filter."""
        return self.cb2.GetSelection()

    def get_message(self) -> str:
        """Return the dialog title."""
        return self.GetTitle()

    def get_path(self) -> Path | None:
        """Return the chosen path."""
        paths = self.get_paths()
        return paths[0] if paths else None

    def get_paths(self) -> list[Path] | None:
        """Return the chosen paths."""
        dname = self.get_directory()
        if dname is None:
            return None
        return [dname / name for name in self.get_filenames()]

    def get_wildcard(self) -> str:
        """Return the wildcard string."""
        return "|".join(["|".join(s) for s in self.filter])

    def set_directory(self, dname: StrPath | None) -> None:
        """Set the current directory; `None` shows the drives."""
        self.set_current_dir(dname)

    def set_filename(self, name: str) -> None:
        """Set the current file name."""
        self.cb1.SetValue(name)

    def set_filter_index(self, index: int) -> None:
        """Set the current filter by index."""
        self.cb2.SetSelection(index)
        self.set_filter(self.filter[index][1])

    def set_message(self, title: str) -> None:
        """Set the dialog title."""
        self.SetTitle(title)

    def set_path(self, path: StrPath) -> None:
        """Set the current directory and file name."""
        newpath = Path(path)
        self.set_current_dir(newpath.parent)
        self.set_filename(newpath.name)

    def set_wildcard(self, wildcard: Wildcard) -> None:
        """Set the wildcard string, or a list of (name, pattern) tuples."""
        self.__set_filters(wildcard)
        self.set_filter(self.filter[0][1])

    # ========== #
    # Event handlers

    def __show_system_files(self, evt: wx.CommandEvent) -> None:
        """Show or hide system files."""
        self.opt["show_system_files"] = bool(evt.GetInt())
        self.reload_current_dir()

    def __show_hidden_files(self, evt: wx.CommandEvent) -> None:
        """Show or hide hidden files."""
        self.opt["show_hidden_files"] = bool(evt.GetInt())
        self.reload_current_dir()

    def __show_only_dirs(self, evt: wx.CommandEvent) -> None:
        """Show only dirs, or files too."""
        self.opt["show_only_dirs"] = self.show_only_dirs = bool(evt.GetInt())
        self.reload_current_dir()

    def __own_copy_dialog(self, evt: wx.CommandEvent) -> None:
        """Use the own copy dialog or that of the system."""
        self.opt["own_copy_dialog"] = bool(evt.GetInt())

    def __activate(self, evt: wx.ActivateEvent) -> None:
        """Restore the minimised dialog when it is activated."""
        if self.parent and evt.GetActive() and self.IsIconized():
            self.Iconize(False)
        evt.Skip()

    def __popup_view_button(self, evt: wx.CommandEvent) -> None:
        """Show the menu to choose the view style of the file list."""

        def setstyle(evt: wx.CommandEvent, typ: int) -> None:
            self.main_list.set_view_style(typ)

        popupmenu = wx.Menu()
        for label, typ in (
            (_("Icons"), wx.LC_ICON),
            (_("List"), wx.LC_LIST),
            (_("Details"), wx.LC_REPORT),
        ):
            item = popupmenu.AppendRadioItem(-1, label)
            self.Bind(wx.EVT_MENU, ablib.etc.rfunc(setstyle, typ), item)
            item.Check(self.main_list.HasFlag(typ))

        h = self.bmp_button2.GetSize()[1]
        self.bmp_button2.PopupMenu(popupmenu, (0, h))
        popupmenu.Destroy()

    def __list1_popup_item(self, evt: wx.ListEvent) -> None:
        """Show the popup menu of an item of the file list."""
        index = evt.GetIndex()

        popupmenu = wx.Menu()
        item = popupmenu.Append(-1, _("Open here"))
        self.Bind(wx.EVT_MENU, ablib.etc.rfunc(self.open_path, index), item)

        popupmenu.AppendSeparator()
        item = popupmenu.Append(-1, _("Open in file manager"))
        self.Bind(
            wx.EVT_MENU, ablib.etc.rfunc(self.open_in_file_manager, index), item
        )

        if self.cur_dir is not None:
            popupmenu.AppendSeparator()
            item = popupmenu.Append(-1, _("Cut"))
            self.Bind(wx.EVT_MENU, self.cut_paths, item)

            item = popupmenu.Append(-1, _("Copy"))
            self.Bind(wx.EVT_MENU, self.copy_paths, item)

            popupmenu.AppendSeparator()
            item = popupmenu.Append(-1, _("Delete"))
            self.Bind(wx.EVT_MENU, self.delete_paths, item)

            item = popupmenu.Append(-1, _("Rename"))
            self.Bind(
                wx.EVT_MENU, ablib.etc.rfunc(self.rename_path, index), item
            )

        popupmenu.AppendSeparator()
        item = popupmenu.Append(-1, _("Add to 'Own links'..."))
        self.Bind(
            wx.EVT_MENU, ablib.etc.rfunc(self.add_path_to_links, index), item
        )

        self.main_list.PopupMenu(popupmenu, evt.GetPoint())
        popupmenu.Destroy()
        evt.Skip()

    def __list1_popup(self, evt: wx.MouseEvent) -> None:
        """Show the popup menu of the file list background."""
        pos = evt.GetPosition()
        index = self.__item_at(self.main_list, pos)
        if index >= 0 and (
            self.main_list.IsSelected(index)
            or self.get_text_width(self.main_list, index) > pos.x
        ):
            evt.Skip()  # shows the item popup menu

        elif self.cur_dir is not None:
            popupmenu = wx.Menu()
            # Deselect marked items
            self.main_list.set_select_all(False)

            item = popupmenu.Append(-1, _("New folder"))
            self.Bind(wx.EVT_MENU, self.create_new_folder, item)

            popupmenu.AppendSeparator()
            item = popupmenu.Append(-1, _("Open in file manager"))
            self.Bind(
                wx.EVT_MENU,
                ablib.etc.rfunc(self.open_in_file_manager, None),
                item,
            )

            clipbrd_paths = clipboard.get_paths()
            popupmenu.AppendSeparator()
            item = popupmenu.Append(-1, _("Paste"))
            self.Bind(
                wx.EVT_MENU,
                ablib.etc.rfunc(self.insert_paths, clipbrd_paths),
                item,
            )
            item.Enable(bool(clipbrd_paths))

            popupmenu.AppendSeparator()
            item = popupmenu.Append(-1, _("Add to 'Own links'..."))
            self.Bind(
                wx.EVT_MENU, ablib.etc.rfunc(self.add_path_to_links, None), item
            )

            self.main_list.PopupMenu(popupmenu, pos)
            popupmenu.Destroy()

    def __list1_edit_label_begin(self, evt: wx.ListEvent) -> None:
        """Allow renaming only for paths, by mouse only over the text."""
        if self.cur_dir is None:
            evt.Veto()
        # Test, if the mouse is over the text
        elif not self.ignore_mouse_pos_by_rename:
            ms = wx.GetMouseState()
            mpx = ms.GetX() - self.main_list.GetScreenPosition()[0]
            if mpx > self.get_text_width(self.main_list, evt.GetIndex()):
                evt.Veto()
        self.ignore_mouse_pos_by_rename = False

    def __list1_edit_label_end(self, evt: wx.ListEvent) -> None:
        """Rename the path; show an error if it fails."""
        newname = evt.GetLabel()
        if not newname or evt.IsEditCancelled():
            evt.Veto()
            return
        # Editing is vetoed while the drives are shown
        info = cast(
            "pathdata.PathInfo",
            self.main_list.get_data_from_index(evt.GetIndex()),
        )
        error = info.rename(newname)
        if error:
            evt.Veto()
            wx.CallAfter(self.show_error, error)
        wx.CallAfter(self.main_list.Refresh)

    def __list1_key(self, evt: wx.KeyEvent) -> None:
        """Handle the shortcuts of the file list."""
        key = evt.GetKeyCode()
        if evt.ControlDown():
            if key == ord("A") and self.has_style(MULTIPLE):
                self.main_list.set_select_all(True)
            elif key == ord("X"):
                self.cut_paths()
            elif key == ord("C"):
                self.copy_paths()
            elif key == ord("V"):
                self.insert_paths(None, clipboard.get_paths())
        elif key == wx.WXK_DELETE:
            self.delete_paths()
        elif key == wx.WXK_F2:
            sel = self.get_selection_ids(self.main_list)
            if sel:
                self.rename_path(None, sel[0])
        evt.Skip()

    def __list1_drag(self, evt: wx.ListEvent) -> None:
        """Drag the selected paths, e.g. to another program."""
        if self.cur_dir is not None:
            self.drop_source_list1_active = True
            data = wx.FileDataObject()
            for info in self.get_selection_objects():
                data.AddFile(str(info.path))
            drop_source = wx.DropSource(self)
            drop_source.SetData(data)
            drop_source.DoDragDrop(wx.Drag_AllowMove)
            self.drop_source_list1_active = False

    def __list1_cache_hint(self, evt: wx.ListEvent) -> None:
        """Set the selected names as file name."""
        evt.Skip()
        if self.cur_dir is None:
            return
        sel = self.get_selection_ids(self.main_list)
        if sel and sel != self.last_cache_selection:
            names = []
            try:
                focus = sel.index(self.main_list.GetFocusedItem())
                sorted_sel = sel[focus:] + sel[:focus]
            except ValueError:
                sorted_sel = sel

            for index in sorted_sel:
                info = self.main_list.get_data_from_index(index)
                if self.has_style(
                    RETURN_DIRS if info.isdir() else RETURN_FILES
                ):
                    names.append(info.base)
            if len(names) == 1:
                self.set_filename(names[0])
            elif names:
                self.set_filename(" ".join(f'"{n}"' for n in names))
        self.last_cache_selection = sel

    def __list1_activate(self, evt: wx.ListEvent) -> None:
        """Open the dir, also of a link, or choose the file."""
        info = self.main_list.get_data_from_index(evt.GetIndex())
        path = info.path
        if path.is_dir():
            self.set_current_dir(path)
            return
        elif not path.exists():
            self.__show_missing()
            return
        # Follow the windows link, if folder
        if info.objType == pathdata.OBJ_LINK:
            lpath = cast("Path | None", info.get("lpath"))
            if not lpath:
                self.set_current_dir(None)  # shows the drives
                return
            elif not lpath.exists():
                self.__show_missing()
                return
            elif lpath.is_dir():
                self.set_current_dir(lpath)
                return
        self.__ok()

    def __list2_activate(self, evt: wx.ListEvent) -> None:
        """Open the system folder."""
        self.set_current_dir(self.sys_folders[evt.GetIndex()])

    def __list3_popup_item(self, evt: wx.ListEvent) -> None:
        """Show the popup menu of an item of the link list."""
        self.__list3_menu(evt.GetPoint(), evt.GetIndex())
        evt.Skip()

    def __list3_popup(self, evt: wx.MouseEvent) -> None:
        """Show the popup menu of the link list background."""
        pos = evt.GetPosition()
        index = self.__item_at(self.list3, pos)
        if index >= 0 and self.get_text_width(self.list3, index) > pos.x:
            evt.Skip()  # shows the item popup menu
            return
        pathlist.select_all(self.list3, False)
        self.__list3_menu(pos, None)

    def __list3_menu(self, pos: wx.Point, index: int | None) -> None:
        """Show the menu for the link at ``index``, or for none."""
        popupmenu = wx.Menu()
        item = popupmenu.Append(-1, _("Create link..."))
        self.Bind(wx.EVT_MENU, self.create_link, item)

        item = popupmenu.Append(-1, _("Edit link..."))
        self.Bind(wx.EVT_MENU, ablib.etc.rfunc(self.edit_link, index), item)
        item.Enable(index is not None)

        item = popupmenu.Append(-1, _("Delete link"))
        self.Bind(wx.EVT_MENU, self.delete_links, item)
        item.Enable(index is not None)

        self.list3.PopupMenu(popupmenu, pos)
        popupmenu.Destroy()

    def __list3_motion(self, evt: wx.MouseEvent) -> None:
        """Show the origin of the link under the mouse as tool tip."""
        index = -1
        if evt.GetEventType() != wx.wxEVT_LEAVE_WINDOW:
            index = self.list3.HitTest(evt.GetPosition())[0]
        if index != self.tooltip_link_index:
            self.tooltip_link_index = index
            self.list3.UnsetToolTip()
            if 0 <= index < len(self.links):
                self.list3.SetToolTip(self.get_link_tooltip(index))
        evt.Skip()

    def __list3_key(self, evt: wx.KeyEvent) -> None:
        """Handle the shortcuts of the link list."""
        if evt.GetKeyCode() == wx.WXK_DELETE:
            self.delete_links()
        elif evt.GetKeyCode() == wx.WXK_F2:
            sel = self.get_selection_ids(self.list3)
            if sel:
                self.edit_link(None, sel[0])
        evt.Skip()

    def __list3_drag(self, evt: wx.ListEvent) -> None:
        """Drag the link to reorder the links."""
        self.drag_link_index = evt.GetIndex()
        data = wx.TextDataObject(str(evt.GetIndex()))
        drop_source = wx.DropSource(self)
        drop_source.SetData(data)
        drop_source.DoDragDrop(wx.Drag_DefaultMove)
        self.drag_link_index = None

    def __list3_activate(self, evt: wx.ListEvent) -> None:
        """Open the link."""
        self.open_link(evt.GetIndex())

    def __path_button(self, evt: pathctrl.PathEvent) -> None:
        """Show the path chosen in the path control."""
        self.update_file_list(evt.get_path())

    def __combo_text_enter(self, evt: wx.CommandEvent) -> None:
        """Use the entered text as filter, path or file name."""
        text = evt.GetString().strip()
        if not text:
            return
        # A pattern like '*.txt' filters the files
        if "*" in text or "?" in text:
            self.set_filter(text)
            return
        # A path (absolute or relative to the current dir)
        path = Path(text)
        if (
            path.is_absolute()
            or os.sep in text
            or (os.altsep and os.altsep in text)
        ):
            if not path.is_absolute() and self.cur_dir is not None:
                path = self.cur_dir / path
            if path.is_dir():
                self.set_current_dir(path)
                self.set_filename("")
                return
            elif path.is_file():
                self.__goto_path(path)
                return
            elif not path.parent.is_dir():
                self.__show_missing()
                return
            # A new file in an existing dir
            self.set_current_dir(path.parent)
            self.set_filename(path.name)
        # Accept the file name(s)
        self.__ok()

    def __combo_selection_change(self, evt: wx.CommandEvent) -> None:
        """Show the chosen last visited file in its dir."""
        path = Path(evt.GetString())
        if path.parent.is_dir():
            selnames = [ospath.strip_link_ext(path.name)]
            self.set_current_dir(path.parent, selnames=selnames)

    def __filter_change(self, evt: wx.CommandEvent) -> None:
        """Set the chosen filter."""
        self.set_filter(self.filter[evt.GetSelection()][1])
        cur_name = self.get_filename()
        if "*" in cur_name or "?" in cur_name:
            self.set_filename("")

    def __key_all(self, evt: wx.KeyEvent) -> None:
        """Reload the current dir with F5."""
        if evt.GetKeyCode() == wx.WXK_F5:
            self.reload_current_dir()
        evt.Skip()

    def __ok(self, evt: wx.CommandEvent | None = None) -> None:
        """Close the dialog with Ok, if the file name is valid.

        Depending on the style, ask before overwriting a file.
        """
        name = self.get_filename()
        if self.cur_dir is None or not name:
            return
        # Bad char in file name
        bad_chars = "|?*:" if ospath.IS_WIN32 else "|?*"
        if any(c in name for c in bad_chars):
            return
        # Ask user to overwrite the file, if the overwrite flag is set
        if not self.has_style(OPEN) and self.has_style(OVERWRITE_PROMPT):
            # A path, as there are a dir and a name
            savepath = cast("Path", self.get_path())
            if savepath.is_file():
                msg = _("Shall the file '{}' be overwritten?").format(savepath)
                answer = wx.MessageBox(
                    msg, _("Information"), wx.YES_NO | wx.ICON_QUESTION, self
                )
                if answer != wx.YES:
                    return

        # If change dir flag
        if self.has_style(CHANGE_DIR):
            os.chdir(cast("Path", self.get_directory()))

        # Add selected file to last visited file list; strings for the config
        paths = self.get_paths()
        if paths:
            first = str(paths[0])
            newfilelist = [p for p in self.last_visit_files if p != first]
            self.last_visit_files = [first, *newfilelist[:99]]

        self.close_dialog(wx.ID_OK)

    def __cancel(self, evt: wx.Event | None = None) -> None:
        """Close the dialog without a choice."""
        self.close_dialog(wx.ID_CANCEL)

    def __set_clipbrd_paths(self, cut: bool) -> None:
        """Set the selected items to the file clipboard."""
        if self.cur_dir is None:
            return
        paths = []
        sel = set(self.get_selection_ids(self.main_list))
        # A dir shows path infos only
        infos = cast("list[pathdata.PathInfo]", self.main_list.get_all_data())
        for index, info in enumerate(infos):
            selected = index in sel
            info.cut = pathdata.CUT_STATE if cut and selected else 0
            if selected:
                paths.append(info.path)
        self.main_list.Refresh()
        clipboard.set_paths(paths, cut=cut)

    def __item_at(self, listctrl: wx.ListCtrl, pos: wx.Point) -> int:
        """Return the item at the position (also beside its text) or -1."""
        index, flags = listctrl.HitTest(pos)
        return -1 if flags & wx.LIST_HITTEST_NOWHERE else index

    def __goto_path(self, path: StrPath) -> None:
        """Show the dir or select the file in its dir."""
        target = Path(path)
        if target.is_dir():
            self.set_current_dir(target)
        else:
            selnames = [ospath.strip_link_ext(target.name)]
            self.set_current_dir(target.parent, selnames=selnames)

    def __show_missing(self) -> None:
        """Show the message that an object doesn't exist."""
        self.show_info(_("The object doesn't exist or the access is denied!"))

    # ========== #
    # Own methods

    def get_wildcard_filter_list(
        self, list_or_str: Wildcard
    ) -> list[tuple[str, str]]:
        """Return the filter list of a wildcard string."""
        if not list_or_str:
            return []
        if isinstance(list_or_str, (list, tuple)):
            return list(list_or_str)
        parts = list_or_str.split("|")
        return list(zip(parts[::2], parts[1::2], strict=False))

    def expand_options(
        self, evt: wx.CommandEvent | None = None, state: bool | None = None
    ) -> None:
        """Show or hide the advanced options."""
        if state is None:
            state = not self.main_box.IsShown(self.options_box)
        self.main_box.Show(self.options_box, show=state, recursive=True)
        self.opt["expand_options"] = state
        self.button3.SetValue(state)
        self.button3.SetToolTip(
            _("Hide the advanced options")
            if state
            else _("Show the advanced options")
        )
        if evt:
            self.main_list.SetFocus()
            self.Layout()

    def show_info(self, msg: str) -> None:
        """Show an information message."""
        wx.MessageBox(msg, _("Information"), wx.OK | wx.ICON_INFORMATION, self)

    def show_error(self, msg: str) -> None:
        """Show an error message."""
        wx.MessageBox(msg, _("Error"), wx.OK | wx.ICON_ERROR, self)

    def open_path(self, evt: wx.CommandEvent, index: int) -> None:
        """Open the dir in the dialog or the file with its application."""
        path = self.main_list.get_data_from_index(index).path
        if path.is_dir():
            self.set_current_dir(path)
        elif path.is_file():
            try:
                ospath.startfile(path, open_with_fallback=True)
            except OSError as err:
                self.show_error(str(err))

    def open_in_file_manager(
        self, evt: wx.CommandEvent, index: int | None
    ) -> None:
        """Open the current dir or the item in the file manager."""
        if index is None:
            # Offered for a shown dir only
            path = cast("Path", self.cur_dir)
        else:
            path = self.main_list.get_data_from_index(index).path
        ospath.open_in_file_manager(path)

    def rename_path(self, evt: wx.CommandEvent | None, index: int) -> None:
        """Start renaming the item."""
        self.ignore_mouse_pos_by_rename = True
        self.main_list.EditLabel(index)

    def __remove_paths(self, paths: list[Path], allowundo: bool) -> None:
        """Delete the paths.

        On Windows the shell dialog is used; otherwise the user is asked and the
        paths are moved to the trash (if possible and ``allowundo`` is `True`)
        or deleted permanently.
        """
        if ospath.IS_WIN32:
            winnt.del2recycler(*paths, allowundo=allowundo, window=self)
            return

        use_trash = allowundo and ospath.can_trash()
        if use_trash:
            msg = _("Do you really want to move {} object(s) to the trash?")
        else:
            msg = _("Do you really want to delete {} object(s) permanently?")
        style = wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION
        dlg = wx.MessageDialog(self, msg.format(len(paths)), _("Delete"), style)
        answer = dlg.ShowModal()
        dlg.Destroy()
        if answer == wx.ID_YES:
            errors = ospath.trash(paths, allowundo=use_trash)
            if errors:
                self.show_error("\n".join(errors))

    def delete_paths(self, evt: wx.CommandEvent | None = None) -> None:
        """Delete the selected items, permanently if Shift is pressed."""
        if self.cur_dir is None:
            return

        curdir = self.cur_dir
        selection = [
            (index, self.main_list.get_data_from_index(index).path)
            for index in self.get_selection_ids(self.main_list)
        ]
        if not selection:
            return

        allowundo = not wx.GetMouseState().ShiftDown()
        self.__remove_paths([path for i, path in selection], allowundo)
        self.Update()

        # If root was changed, return
        if curdir != self.cur_dir:
            return

        # Remove the items of the deleted paths
        curitempaths = set(self.get_all_items_as_path())
        self.main_list.delete_items(
            index
            for index, path in selection
            if not path.exists(follow_symlinks=False) and path in curitempaths
        )
        self.main_list.set_select_all(False)
        self.main_list.Refresh()

    def cut_paths(self, evt: wx.CommandEvent | None = None) -> None:
        """Cut the selected items to the file clipboard."""
        self.__set_clipbrd_paths(cut=True)

    def copy_paths(self, evt: wx.CommandEvent | None = None) -> None:
        """Copy the selected items to the file clipboard."""
        self.__set_clipbrd_paths(cut=False)

    def insert_paths(
        self,
        evt: wx.CommandEvent | None,
        objects: Sequence[StrPath] | None = None,
        move: bool | None = None,
    ) -> None:
        """Copy or move the paths into the current dir.

        ``objects`` are the paths. ``move`` moves them; `None` uses the cut
        state of the clipboard.
        """
        if self.cur_dir is None or not objects:
            return

        curdir = self.cur_dir
        try:
            oldbasenames = {path.name for path in curdir.iterdir()}
        except OSError as err:
            self.show_error(str(err))
            return
        if move is None:
            move = clipboard.is_cut(objects)

        if self.opt["own_copy_dialog"] or not ospath.IS_WIN32:
            if move:
                dlg = copydialog.CopyDialog(self, _("Files will be moved"))
                dlg.move(objects, curdir)
                clipboard.reset_cut()
            else:
                dlg = copydialog.CopyDialog(self, _("Files will be copied"))
                dlg.copy(objects, curdir)
            dlg.close_dialog()
        else:
            winnt.insert2dir(*objects, dir=curdir, do_move=move, window=self)
        self.Update()

        # If root was changed, return
        if curdir != self.cur_dir:
            return

        # Create new items for new elements
        curitempaths = set(self.get_all_items_as_path())
        newlabels = []
        for newpath in curdir.iterdir():
            base = newpath.name
            if base in oldbasenames:
                continue
            # The label of a windows link has no extension
            if newpath.is_dir():
                newlabels.append(base)
            else:
                newlabels.append(ospath.strip_link_ext(base))
            if newpath not in curitempaths:
                info = pathdata.PathInfo.from_path(newpath, self.buf)
                if self.match_object(info):
                    self.add_list_item(info)

        # Select new items
        if newlabels:
            if not self.has_style(MULTIPLE):
                newlabels = newlabels[:1]
            self.set_selection_by_name(self.main_list, newlabels)
        self.main_list.SetFocus()

    def __link_dialog(
        self, title: str, name: str = "", origin: str = ""
    ) -> list[str] | None:
        """Show the link dialog; return [name, origin] or `None`."""
        dlg = linkdialog.LinkDialog(self, title, name, origin, self.cur_dir)
        link = dlg.get_link() if dlg.ShowModal() == wx.ID_OK else None
        dlg.Destroy()
        return link

    def create_link(
        self,
        evt: wx.CommandEvent | None = None,
        name: str = "",
        origin: str = "",
    ) -> None:
        """Create a new link with the link dialog."""
        link = self.__link_dialog(_("Create link"), name, origin)
        if link:
            self.links.append(link)
            self.update_link_list(select=len(self.links) - 1)

    def edit_link(self, evt: wx.CommandEvent | None, index: int | None) -> None:
        """Edit the name and the origin of the link with the link dialog."""
        if index is None or not 0 <= index < len(self.links):
            return
        link = self.__link_dialog(_("Edit link"), *self.links[index])
        if link:
            self.links[index] = link
            self.update_link_list(select=index)

    def delete_links(self, evt: wx.CommandEvent | None = None) -> None:
        """Delete the selected links."""
        for i in reversed(self.get_selection_ids(self.list3)):
            self.list3.DeleteItem(i)
            del self.links[i]

    def add_path_to_links(
        self, evt: wx.CommandEvent | None, index: int | None
    ) -> None:
        """Create a link to the current dir (index `None`) or item by dialog."""
        if index is None:
            # Offered for a shown dir only
            path = cast("Path", self.cur_dir)
            base = path.name or str(path)
        else:
            info = self.main_list.get_data_from_index(index)
            path, base = info.path, info.base
            # Follow the windows link and set the target as origin
            if info.objType == pathdata.OBJ_LINK:
                path = cast("Path | None", info.get("lpath")) or path
                base = ospath.strip_link_ext(base)
        self.create_link(name=base, origin=str(path))

    def get_link_tooltip(self, index: int) -> str:
        """Return the tool tip of the link: its origin and its kind."""
        origin = self.links[index][1]
        return f"{origin}\n{linkdialog.describe(origin)}"

    def open_link(self, index: int) -> None:
        """Open the link.

        An absolute origin is opened directly; a relative one is searched from
        the current dir.
        """
        origin = self.links[index][1]
        if not linkdialog.is_absolute(origin):
            self.open_relative_link(origin)
            return
        path = ospath.expand(origin)
        if path.exists():
            self.__goto_path(path)
        else:
            self.__show_missing()

    def open_relative_link(self, link: str) -> None:
        """Search and open the relative link (wildcards are allowed)."""
        if self.cur_dir is None:
            return
        curdir = self.cur_dir.absolute()
        rel_parts = list(Path(os.path.normpath(link)).parts)
        paths: list[Path] = []
        while rel_parts:
            paths += curdir.glob(str(Path(*rel_parts)))
            part = rel_parts.pop(0)
            if paths and _MAGIC_CHECK.search(part) is None:
                break

        if not paths:
            self.show_info(_("The relative link doesn't refer to any object!"))
            return
        elif len(paths) == 1:
            path = paths[0]
        else:
            relpaths = [str(p.relative_to(curdir)) for p in paths]
            dlg = wx.SingleChoiceDialog(
                self,
                _("More than one object was found in '{}':").format(curdir),
                _("Choose object"),
                relpaths,
            )
            answer = dlg.ShowModal()
            path = curdir / dlg.GetStringSelection()
            dlg.Destroy()
            if answer != wx.ID_OK:
                return
        self.__goto_path(path)

    def set_system_folders(self) -> None:
        """Fill the system folder list."""
        self.list2.DeleteAllItems()
        self.sys_folders = []
        for row, (name, path) in enumerate(ospath.get_special_folders()):
            self.list2.InsertItem(row, name, pathdata.IMG_SYSTEM_FOLDER)
            self.sys_folders.append(path)
        self.list2.SetColumnWidth(0, wx.LIST_AUTOSIZE_USEHEADER)

    def update_link_list(self, select: int | None = None) -> None:
        """Fill the link list; ``select`` is the index of a link to show."""
        self.list3.DeleteAllItems()
        for row, (name, origin) in enumerate(self.links):
            self.list3.InsertItem(row, name, self.get_link_icon(origin))
        self.list3.SetColumnWidth(0, wx.LIST_AUTOSIZE_USEHEADER)
        if select is not None and 0 <= select < self.list3.GetItemCount():
            self.list3.SetItemState(
                select, wx.LIST_STATE_SELECTED, wx.LIST_STATE_SELECTED
            )
            self.list3.EnsureVisible(select)

    def get_link_icon(self, origin: str) -> int:
        """Return the image id of the link origin."""
        if not linkdialog.is_absolute(origin):
            return pathdata.IMG_RELATIVE
        path = ospath.expand(origin)
        if path.parent == path:  # root dir
            return pathdata.IMG_HARDDISK
        elif path.is_dir():
            return pathdata.IMG_FOLDER
        elif path.exists():
            # An image of the small icons of the link list
            return self.buf.get_icon_and_ftype(path, self.small_icon_size)[1]
        return pathdata.IMG_MISSING

    def update_file_list(self, path: StrPath | None = None) -> None:
        """Update only the file list, not the path control.

        To change the path control, use :meth:`set_current_dir` instead.
        """
        last_dir = self.cur_dir
        self.cur_dir = self.normalize_dir(path)
        if self.cur_dir != last_dir:
            # The same indices are other paths now
            self.last_cache_selection = None
        with wx.BusyCursor():
            self.main_list.Hide()
            if path is None:
                objects = self.find_drives()
                self.main_list.update_list(objects, pathlist.LABEL_MODE_DRIVE)
            else:
                # Not None, as path isn't
                objects = self.find_dirs_files(cast("Path", self.cur_dir))
                if objects is not None:
                    self.main_list.update_list(
                        objects, pathlist.LABEL_MODE_PATH
                    )
                    self.set_selection_by_name(
                        self.main_list, self.labels2select
                    )
                    self.labels2select = []
            self.main_list.Show()
        self.main_list.SetFocus()

    def set_current_dir(
        self,
        dname: StrPath | None,
        selnames: Iterable[str] | None = None,
        reset_last_index: bool = True,
    ) -> None:
        """Set the current dir in the path control and update the file list.

        :param dname: The dir; `None` shows the drives.
        :param selnames: Names to select.
        :param reset_last_index: See
            :meth:`ablib.ui.pathdialog.pathctrl.PathCtrl.set_path`.
        """
        self.labels2select = list(selnames or [])
        self.panel.set_path(dname, reset_last_index)

    def reload_current_dir(self) -> None:
        """Reload the current dir and keep the selection."""
        labels = self.get_selection_names(self.main_list)
        self.set_current_dir(self.cur_dir, selnames=labels)

    def set_filter(self, filterstr: str) -> None:
        """Set the file filter, like ``*.txt;*.csv``."""
        self.filter_str = [part.strip() for part in filterstr.split(";")]

        # Reset the combobox choices, depending on the selected filter
        files = []
        for pattern in self.filter_str:
            for p in fnmatch.filter(self.last_visit_files, pattern):
                if p not in files and Path(p).exists():
                    files.append(p)
        # SetItems clears the text; keep the name typed by the user
        name = self.cb1.GetValue()
        self.cb1.Freeze()
        self.cb1.SetItems(files)
        self.cb1.SetValue(name)
        self.cb1.Thaw()

        self.update_file_list(self.cur_dir)

    def normalize_dir(
        self, curdir: StrPath | None, check_if_dir: bool = False
    ) -> Path | None:
        """Return the normalised dir or `None`."""
        if curdir is None:
            return None
        dname = Path(os.path.normpath(curdir))
        # A drive 'C:' is drive-relative on windows; use its root 'C:\'
        if dname.drive and not dname.root:
            dname = Path(dname.drive + os.sep)
        if check_if_dir:
            if dname.is_file():
                return dname.parent
            elif not dname.exists():
                return None
        return dname

    def has_style(self, styles: int) -> bool:
        """Return `True` if the dialog has all the styles."""
        return self.dstyle & styles == styles

    def has_any_style(self, styles: int) -> bool:
        """Return `True` if the dialog has one of the styles."""
        return bool(self.dstyle & styles)

    def find_drives(self) -> list[pathdata.DriveInfo]:
        """Return the drive infos."""
        return [
            pathdata.DriveInfo(path, kind) for path, kind in ospath.get_drives()
        ]

    def find_dirs_files(
        self, curpath: StrPath
    ) -> list[pathdata.PathInfo] | None:
        """Return the path infos of the dir or `None` if it failed."""
        infos = []
        dname = Path(curpath)
        if dname.is_file():
            dname = dname.parent
        try:
            # os.scandir gives the stat for free on Windows network drives
            with os.scandir(dname) as entries:
                for entry in entries:
                    try:
                        st = entry.stat()
                    except OSError:
                        st = entry.stat(follow_symlinks=False)
                    info = pathdata.PathInfo(dname, entry.name, st, self.buf)
                    if self.match_object(info):
                        infos.append(info)
            self.last_valid_dir = dname
            return infos
        except OSError as err:
            self.show_info(err.strerror or str(err))
            # Set last valid path
            lastdir = self.last_valid_dir
            # An existing dir can fail too, e.g. without read permission
            while lastdir is not None and (
                lastdir == dname or not lastdir.exists()
            ):
                parent = lastdir.parent
                lastdir = None if parent == lastdir else parent
            self.last_valid_dir = lastdir
            wx.CallAfter(self.set_current_dir, lastdir, None, False)
            return None

    def match_object(self, info: pathdata.PathInfo) -> bool:
        """Return `True` if the object should be shown."""
        # Proof system objects
        if (
            info.attr_bit & stat.FILE_ATTRIBUTE_SYSTEM
            and not self.opt["show_system_files"]
        ) or (
            info.attr_bit & stat.FILE_ATTRIBUTE_HIDDEN
            and not self.opt["show_hidden_files"]
        ):
            return False
        elif info.isdir():
            return True
        # Show only dirs
        elif self.show_only_dirs:
            return False
        # Use user filter for files
        for pattern in self.filter_str:
            if not pattern or fnmatch.fnmatch(info.base, pattern):
                return True
        return False

    def add_list_item(self, info: pathdata.ObjInfo) -> int:
        """Add the path info to the file list; return the item id."""
        return self.main_list.append_data(info)

    def create_new_folder(self, evt: wx.CommandEvent | None = None) -> None:
        """Create a new folder and start renaming it."""
        if self.cur_dir is None:
            return
        # Find the next free name of the new folder
        name = folder = _("New folder")
        counter = 1
        while (self.cur_dir / folder).exists():
            counter += 1
            folder = f"{name} ({counter})"
        newpath = self.cur_dir / folder
        try:
            newpath.mkdir()
        except OSError as err:
            self.show_error(str(err))
            return
        info = pathdata.PathInfo.from_path(newpath, self.buf)
        index = self.add_list_item(info)
        self.main_list.EnsureVisible(index)
        self.rename_path(None, index)

    def get_selection_ids(
        self, listctrl: wx.ListCtrl, state: int = wx.LIST_STATE_SELECTED
    ) -> list[int]:
        """Return the ids of the selected items."""
        return pathlist.find_item_ids(listctrl, state)

    def get_selection_names(
        self, listctrl: wx.ListCtrl, state: int = wx.LIST_STATE_SELECTED
    ) -> list[str]:
        """Return the texts of the selected items."""
        return [
            listctrl.GetItemText(i)
            for i in self.get_selection_ids(listctrl, state)
        ]

    def get_selection_objects(self) -> list[pathdata.ObjInfo]:
        """Return the path infos of the selected items."""
        return self.main_list.find_data()

    def get_all_items_as_path(self) -> list[Path]:
        """Return the paths of all items."""
        return [info.path for info in self.main_list.get_all_data()]

    def set_selection_by_name(
        self, listctrl: wx.ListCtrl, labels: Sequence[str]
    ) -> list[int] | None:
        """Select the items with the labels."""
        if not labels:
            return None
        wanted = [label.lower() for label in labels]
        sel_ids = []
        for index in range(listctrl.GetItemCount()):
            text = listctrl.GetItemText(index).lower()
            if text in wanted:
                listctrl.SetItemState(
                    index, wx.LIST_STATE_SELECTED, wx.LIST_STATE_SELECTED
                )
                sel_ids.append(index)
                wanted.remove(text)
                if not wanted:
                    break
        if sel_ids:
            listctrl.EnsureVisible(sel_ids[0])
        return sel_ids

    def get_text_width(self, listctrl: wx.ListCtrl, item: int) -> int:
        """Return the width of the item text."""
        if item == -1:
            return 0
        width = listctrl.GetTextExtent(listctrl.GetItemText(item)).width
        return width + self.FromDIP(20)

    def save_options(self) -> None:
        """Save the options to the config mapping."""
        pos, size = self.GetPosition(), self.GetSize()
        self.opt["pos_size"] = (pos.Get(), size.Get())
        self.opt["side_width"] = self.ToDIP(self.splitter.GetSashPosition())

        view_style = self.main_list.get_view_style()
        if view_style:
            self.opt["view_style"] = view_style

        self.main_list.save_column_width()

        self.opt["path_mru"] = list(self.panel.get_pathlist())
        self.opt["link_mru"] = [list(link) for link in self.links]
        self.opt["file_mru"] = list(self.last_visit_files)
        self.config.update(self.opt)

    def close_dialog(self, returnstate: int = wx.ID_CANCEL) -> None:
        """Save the options and close the dialog."""
        self.save_options()
        if self.IsModal():
            self.EndModal(returnstate)
        else:
            self.Destroy()
