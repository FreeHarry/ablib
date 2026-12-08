# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
A file dialog to select dirs and/or files with the interface of wx.FileDialog.
Additionally it shows the drives and special folders, own links (also relative
ones) and the last visited paths and files. Files can be copied, moved,
renamed and deleted inside the dialog.

The settings are kept in a mapping, given by the caller (see PathDialog).

Integrated from the predecessor library hhlib (package hhPathDialog).
"""

import fnmatch
import glob
import os
import re
import stat
from typing import Any

import wx

import ablib.etc
from ablib import ospath
from ablib.etc import _  # init gettext translation
from ablib.ui import clipboard, copydialog, imglib, scaling
from ablib.ui.pathdialog import linkdialog, pathctrl, pathdata, pathlist

if ospath.IS_WIN32:
    from ablib import winnt

# Default options
DEFAULT_OPTIONS: dict[str, Any] = {
    "pos_size": None,  # ((x, y), (w, h))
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
OPEN = wx.FD_OPEN  # default
SAVE = wx.FD_SAVE
MULTIPLE = wx.FD_MULTIPLE
OVERWRITE_PROMPT = wx.FD_OVERWRITE_PROMPT
CHANGE_DIR = wx.FD_CHANGE_DIR
RETURN_FILES = 2**20  # default
RETURN_DIRS = 2**21
SHOW_ONLY_DIRS = 2**22

# Fallback storage of the settings, if no config is given
_session_config = {}

# Wildcard characters of a relative link
_MAGIC_CHECK = re.compile("[*?[]")

# ============================================================================ #


def parse_link(link):
    """
    Return the own link as [name, origin] or None, if it is invalid. The
    origin is an absolute path or a path relative to the current dir. The
    formats 'type|name|path' and [type, name, path] of older versions are
    converted.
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
    def __init__(self, parent):
        """Drop target of the file list"""
        super().__init__()
        self.parent = parent
        self.drageffect = None

    # ========== #

    def OnDropFiles(self, x, y, filenames):
        """Overwrites original wx-method"""
        if filenames:
            self.parent.insert_paths(
                None, filenames, move=self.drageffect == wx.DragMove
            )
        self.drageffect = None
        return False

    def OnDragOver(self, x, y, defResult):
        """Overwrites original wx-method"""
        self.drageffect = defResult
        if self.parent.drop_source_list1_active:
            return wx.DragNone
        return defResult


class TextDropTarget(wx.TextDropTarget):
    def __init__(self, parent, window):
        """Drop target of the link list, to reorder the links"""
        super().__init__()
        self.parent = parent
        self.window = window
        self.lastindex = -1  # the marked row
        self.lastcolors = None  # (background, text) colour of the marked row

    # ========== #

    def OnDropText(self, x, y, data):
        """
        Overwrites original wx-method. Only links of the own list are moved;
        the dropped link takes the place of the target link.
        """
        source = self.parent.drag_link_index
        # The link list is filled again, so the marked row is gone
        self.lastindex = -1
        self.lastcolors = None
        if source is None:
            return False  # text from outside
        index, flags = self.window.HitTest((x, y))
        if index < 0:
            index = self.window.GetItemCount() - 1
        links = self.parent.links
        links.insert(index, links.pop(source))
        self.parent.update_link_list(select=index)
        return False

    def OnDragOver(self, x, y, defResult):
        """Overwrites original wx-method"""
        if (
            self.parent.drop_source_list1_active
            or self.parent.drag_link_index is None
        ):
            return wx.DragNone
        index, flags = self.window.HitTest((x, y))
        if index != self.lastindex:
            # Mark passing rows
            self.__restore_row()
            if index >= 0:
                self.__mark_row(index)
        return wx.DragMove

    def OnLeave(self):
        """Overwrites original wx-method"""
        self.__restore_row()

    # ========== #

    def __mark_row(self, index):
        """Show the row in the highlight colours"""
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

    def __restore_row(self):
        """Restore the colours of the marked row"""
        if self.lastcolors and 0 <= self.lastindex < self.window.GetItemCount():
            bg, fg = self.lastcolors
            self.window.SetItemBackgroundColour(self.lastindex, bg)
            self.window.SetItemTextColour(self.lastindex, fg)
        self.lastindex = -1
        self.lastcolors = None


# ============================================================================ #


class PathDialog(wx.Dialog):
    def __init__(
        self,
        parent,
        message=_("Choose a file"),
        defaultDir=None,
        defaultFile="",
        wildcard=None,
        style=OPEN,
        config=None,
    ):
        """
        The constructor has the same arguments as wx.FileDialog plus config.
        parent = parent window
        message = the dialog title
        defaultDir = the start dir; if None the drives are shown
        defaultFile = the default file name (only for the save style)
        wildcard = a list of (name, pattern) tuples or a wildcard string like
                   "All files|*|Text|*.txt"
        style = the dialog style flags (see the constants of this module)
        config = a dict like object to keep the settings (options, own links,
                 last visited paths and files). It is changed in place,
                 when the dialog is closed. If None, the settings are only
                 kept for the current session.
        """
        super().__init__(
            parent,
            -1,
            message,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.MINIMIZE_BOX,
        )

        # Options
        self.config = _session_config if config is None else config
        self.opt = dict(DEFAULT_OPTIONS)
        self.opt.update(
            (key, self.config[key])
            for key in DEFAULT_OPTIONS
            if key in self.config
        )

        # Variables
        self.parent = parent
        self.cur_dir = self.normalize_dir(defaultDir, check_if_dir=True)
        self.dstyle = style
        self.filter = []  # (name, pattern) tuples, see __set_filters
        self.filter_str = []  # the patterns of the current filter
        self.sys_folders = []
        self.links = [
            link
            for link in map(parse_link, self.opt["link_mru"])
            if link is not None
        ]
        self.last_visit_files = list(self.opt["file_mru"])
        self.labels2select = []
        self.ignore_mouse_pos_by_rename = False
        self.drop_source_list1_active = False
        self.drag_link_index = None
        self.tooltip_link_index = -1
        self.last_valid_dir = None
        self.last_cache_selection = None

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
        self.small_icon_size = self.FromDIP(wx.Size(16, 16)).Get()
        self.buf = pathdata.DataBuffer(self.small_icon_size)

        # Program icon
        if self.parent:
            try:
                self.SetIcon(self.parent.GetIcon())
            except Exception:
                pass

        # Controls; the creation order is the tab order
        self.__create_path_row()
        self.__create_lists()
        self.__create_file_rows(os.path.basename(defaultFile), wildcard)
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

    def __bitmap_button(self, art_id, handler, tooltip):
        """Return a new bitmap button of the art provider"""
        bmp = wx.ArtProvider.GetBitmapBundle(art_id, wx.ART_BUTTON)
        button = wx.BitmapButton(self, -1, bmp, size=(self.FromDIP(26), -1))
        self.Bind(wx.EVT_BUTTON, handler, button)
        button.SetToolTip(tooltip)
        return button

    def __create_side_list(self, label, imglist, style=0):
        """Return a new list of the left side (system folders, own links)"""
        listctrl = wx.ListCtrl(
            self,
            -1,
            style=wx.LC_REPORT | wx.BORDER_SUNKEN | wx.CLIP_CHILDREN | style,
            size=(self.FromDIP(150), -1),
        )
        listctrl.SetImageList(imglist, wx.IMAGE_LIST_SMALL)
        listctrl.InsertColumn(0, label, wx.LIST_FORMAT_LEFT)
        return listctrl

    def __create_path_row(self):
        """Create the path control and its buttons"""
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

    def __create_lists(self):
        """Create the file list, the system folder list and the link list"""
        imglist = self.buf.get_imglist(self.small_icon_size)

        # File list
        self.main_list = pathlist.PathListCtrl(
            self,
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

    def __create_file_rows(self, filename, wildcard):
        """Create the file name row, the filter row and the options button"""
        # File row
        self.static1 = wx.StaticText(self, -1, _("File name:"))

        self.cb1 = wx.ComboBox(
            self, -1, filename, choices=[], style=wx.TE_PROCESS_ENTER
        )
        self.Bind(wx.EVT_TEXT_ENTER, self.__combo_text_enter, self.cb1)
        self.Bind(wx.EVT_COMBOBOX, self.__combo_selection_change, self.cb1)

        if self.has_style(OPEN):
            self.button1 = wx.Button(self, wx.ID_OPEN, _("Open"))
        else:
            self.button1 = wx.Button(self, wx.ID_SAVE, _("Save"))
        self.Bind(wx.EVT_BUTTON, self.__ok, self.button1)

        # Filter row
        self.static2 = wx.StaticText(self, -1, _("File type:"))

        self.cb2 = wx.ComboBox(self, -1, style=wx.CB_READONLY)
        self.__set_filters(wildcard)
        self.Bind(wx.EVT_COMBOBOX, self.__filter_change, self.cb2)

        self.button2 = wx.Button(self, wx.ID_CANCEL, _("Cancel"))
        self.Bind(wx.EVT_BUTTON, self.__cancel, self.button2)

        # Advanced options; the toggle button stays pressed while shown
        self.button3 = wx.ToggleButton(self, -1, _("Options"))
        self.button3.SetBitmap(imglib.bundle("options"))
        self.Bind(wx.EVT_TOGGLEBUTTON, self.expand_options, self.button3)

    def __create_options_box(self):
        """Create the box of the advanced options"""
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

    def __do_layout(self):
        """Create the sizers"""
        path_row = wx.BoxSizer(wx.HORIZONTAL)
        path_row.Add(self.panel, 1, wx.EXPAND | wx.ALL, 0)
        path_row.Add(self.bmp_button0, 0, wx.EXPAND | wx.LEFT, 2)
        path_row.Add(self.bmp_button1, 0, wx.EXPAND | wx.LEFT, 2)
        path_row.Add(self.bmp_button2, 0, wx.EXPAND | wx.LEFT, 2)

        side_box = wx.BoxSizer(wx.VERTICAL)
        side_box.Add(self.list2, 1, wx.EXPAND | wx.ALL, 2)
        side_box.Add(self.list3, 1, wx.EXPAND | wx.ALL, 2)
        side_box.Add(self.button3, 0, wx.EXPAND | wx.ALL, 2)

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

        center_box = wx.BoxSizer(wx.HORIZONTAL)
        center_box.Add(side_box, 0, wx.EXPAND | wx.ALL, 0)
        center_box.Add(list_box, 1, wx.EXPAND | wx.ALL, 0)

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
        self.main_box.Add(center_box, 1, wx.EXPAND | wx.ALL, 0)
        self.main_box.Add(self.options_box, 0, wx.EXPAND | wx.ALL, 2)
        self.expand_options(state=self.opt["expand_options"])

        self.SetSizer(self.main_box)
        self.Layout()

    def __restore_geometry(self):
        """Set the minimum size and the saved position and size"""
        minsize = scaling.dlu(self, (300, 215))
        self.SetMinSize(minsize)
        pos_size = self.opt["pos_size"]
        if pos_size and wx.Display.GetFromPoint(wx.Point(*pos_size[0])) >= 0:
            self.SetPosition(wx.Point(*pos_size[0]))
            self.SetSize(wx.Size(*pos_size[1]))
        else:
            self.SetSize(minsize)
            self.CentreOnParent()

    def __set_filters(self, wildcard):
        """Set the filter list and the filter choices; see SetWildcard"""
        self.filter = self.get_wildcard_filter_list(wildcard) or [
            (_("All files"), "*")
        ]
        self.cb2.Freeze()
        self.cb2.SetItems([name for name, pattern in self.filter])
        self.cb2.Select(0)
        self.cb2.Thaw()

    # ========== #
    # Methods with the same interface as wx.FileDialog

    def GetDirectory(self):
        """Return the current directory"""
        return self.cur_dir

    def GetFilename(self):
        """Return the current file name"""
        return self.cb1.GetValue().strip()

    def GetFilenames(self):
        """Return the current file names"""
        text = self.GetFilename().strip('"')
        return text.split('" "')

    def GetFilterIndex(self):
        """Return the index of the current filter"""
        return self.cb2.GetSelection()

    def GetMessage(self):
        """Return the dialog title"""
        return self.GetTitle()

    def GetPath(self):
        """Return the chosen path"""
        paths = self.GetPaths()
        return paths[0] if paths else None

    def GetPaths(self):
        """Return the chosen paths"""
        dname = self.GetDirectory()
        if dname is None:
            return None
        return [os.path.join(dname, name) for name in self.GetFilenames()]

    def GetWildcard(self):
        """Return the wildcard string"""
        return "|".join(["|".join(s) for s in self.filter])

    def SetDirectory(self, dname):
        """Set the current directory"""
        self.set_current_dir(dname)

    def SetFilename(self, name):
        """Set the current file name"""
        self.cb1.SetValue(name)

    def SetFilterIndex(self, index):
        """Set the current filter by index"""
        self.cb2.SetSelection(index)
        self.set_filter(self.filter[index][1])

    def SetMessage(self, title):
        """Set the dialog title"""
        self.SetTitle(title)

    def SetPath(self, path):
        """Set the current directory and file name"""
        dname, base = os.path.split(path)
        self.set_current_dir(dname)
        self.SetFilename(base)

    def SetWildcard(self, wildcard):
        """Set the wildcard string (or a list of (name, pattern) tuples)"""
        self.__set_filters(wildcard)
        self.set_filter(self.filter[0][1])

    # ========== #
    # Event handlers

    def __show_system_files(self, evt):
        self.opt["show_system_files"] = bool(evt.GetInt())
        self.reload_current_dir()

    def __show_hidden_files(self, evt):
        self.opt["show_hidden_files"] = bool(evt.GetInt())
        self.reload_current_dir()

    def __show_only_dirs(self, evt):
        self.opt["show_only_dirs"] = self.show_only_dirs = bool(evt.GetInt())
        self.reload_current_dir()

    def __own_copy_dialog(self, evt):
        self.opt["own_copy_dialog"] = bool(evt.GetInt())

    def __activate(self, evt):
        if self.parent and evt.GetActive() and self.IsIconized():
            self.Iconize(False)
        evt.Skip()

    def __popup_view_button(self, evt):
        """Popup menu to choose the view style of the file list"""

        def setstyle(evt, typ):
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

    def __list1_popup_item(self, evt):
        """Popup menu of an item of the file list"""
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

    def __list1_popup(self, evt):
        """Popup menu of the file list background"""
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

    def __list1_edit_label_begin(self, evt):
        if self.cur_dir is None:
            evt.Veto()
        # Test, if the mouse is over the text
        elif not self.ignore_mouse_pos_by_rename:
            ms = wx.GetMouseState()
            mpx = ms.GetX() - self.main_list.GetScreenPosition()[0]
            if mpx > self.get_text_width(self.main_list, evt.GetIndex()):
                evt.Veto()
        self.ignore_mouse_pos_by_rename = False

    def __list1_edit_label_end(self, evt):
        newname = evt.GetLabel()
        if not newname or evt.IsEditCancelled():
            evt.Veto()
            return
        info = self.main_list.get_data_from_index(evt.GetIndex())
        error = info.rename(newname)
        if error:
            evt.Veto()
            wx.CallAfter(self.show_error, error)
        wx.CallAfter(self.main_list.Refresh)

    def __list1_key(self, evt):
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

    def __list1_drag(self, evt):
        if self.cur_dir is not None:
            self.drop_source_list1_active = True
            data = wx.FileDataObject()
            for info in self.get_selection_objects():
                data.AddFile(info.path)
            drop_source = wx.DropSource(self)
            drop_source.SetData(data)
            drop_source.DoDragDrop(wx.Drag_AllowMove)
            self.drop_source_list1_active = False

    def __list1_cache_hint(self, evt):
        """Set the selected names as file name"""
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
                self.SetFilename(names[0])
            elif names:
                self.SetFilename(" ".join('"{}"'.format(n) for n in names))
        self.last_cache_selection = sel

    def __list1_activate(self, evt):
        info = self.main_list.get_data_from_index(evt.GetIndex())
        path = info.path
        if os.path.isdir(path):
            self.set_current_dir(path)
            return
        elif not os.path.exists(path):
            self.__show_missing()
            return
        # Follow the windows link, if folder
        if info.objType == pathdata.OBJ_LINK:
            lpath = info.get("lpath")
            if not lpath:
                self.set_current_dir(None)  # shows the drives
                return
            elif not os.path.exists(lpath):
                self.__show_missing()
                return
            elif os.path.isdir(lpath):
                self.set_current_dir(lpath)
                return
        self.__ok()

    def __list2_activate(self, evt):
        self.set_current_dir(self.sys_folders[evt.GetIndex()])

    def __list3_popup_item(self, evt):
        """Popup menu of an item of the link list"""
        self.__list3_menu(evt.GetPoint(), evt.GetIndex())
        evt.Skip()

    def __list3_popup(self, evt):
        """Popup menu of the link list background"""
        pos = evt.GetPosition()
        index = self.__item_at(self.list3, pos)
        if index >= 0 and self.get_text_width(self.list3, index) > pos.x:
            evt.Skip()  # shows the item popup menu
            return
        pathlist.select_all(self.list3, False)
        self.__list3_menu(pos, None)

    def __list3_menu(self, pos, index):
        """Show the link menu; index is the link under the mouse or None"""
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

    def __list3_motion(self, evt):
        """Show the origin of the link under the mouse as tool tip"""
        index = -1
        if evt.GetEventType() != wx.wxEVT_LEAVE_WINDOW:
            index = self.list3.HitTest(evt.GetPosition())[0]
        if index != self.tooltip_link_index:
            self.tooltip_link_index = index
            self.list3.UnsetToolTip()
            if 0 <= index < len(self.links):
                self.list3.SetToolTip(self.get_link_tooltip(index))
        evt.Skip()

    def __list3_key(self, evt):
        if evt.GetKeyCode() == wx.WXK_DELETE:
            self.delete_links()
        elif evt.GetKeyCode() == wx.WXK_F2:
            sel = self.get_selection_ids(self.list3)
            if sel:
                self.edit_link(None, sel[0])
        evt.Skip()

    def __list3_drag(self, evt):
        self.drag_link_index = evt.GetIndex()
        data = wx.TextDataObject(str(evt.GetIndex()))
        drop_source = wx.DropSource(self)
        drop_source.SetData(data)
        drop_source.DoDragDrop(wx.Drag_DefaultMove)
        self.drag_link_index = None

    def __list3_activate(self, evt):
        self.open_link(evt.GetIndex())

    def __path_button(self, evt):
        self.update_file_list(evt.GetPath())

    def __combo_text_enter(self, evt):
        text = evt.GetString().strip()
        if not text:
            return
        # A pattern like '*.txt' filters the files
        if "*" in text or "?" in text:
            self.set_filter(text)
            return
        # A path (absolute or relative to the current dir)
        if (
            os.path.isabs(text)
            or os.sep in text
            or (os.altsep and os.altsep in text)
        ):
            path = text
            if not os.path.isabs(path) and self.cur_dir is not None:
                path = os.path.join(self.cur_dir, path)
            dname, base = os.path.split(path)
            if os.path.isdir(path):
                self.set_current_dir(path)
                self.SetFilename("")
                return
            elif os.path.isfile(path):
                self.__goto_path(path)
                return
            elif not os.path.isdir(dname):
                self.__show_missing()
                return
            # A new file in an existing dir
            self.set_current_dir(dname)
            self.SetFilename(base)
        # Accept the file name(s)
        self.__ok()

    def __combo_selection_change(self, evt):
        dname, base = os.path.split(evt.GetString())
        if os.path.isdir(dname):
            self.set_current_dir(dname, selnames=[ospath.strip_link_ext(base)])

    def __filter_change(self, evt):
        self.set_filter(self.filter[evt.GetSelection()][1])
        cur_name = self.GetFilename()
        if "*" in cur_name or "?" in cur_name:
            self.SetFilename("")

    def __key_all(self, evt):
        if evt.GetKeyCode() == wx.WXK_F5:
            self.reload_current_dir()
        evt.Skip()

    def __ok(self, evt=None):
        name = self.GetFilename()
        if self.cur_dir is None or not name:
            return
        # Bad char in file name
        bad_chars = "|?*:" if ospath.IS_WIN32 else "|?*"
        if any(c in name for c in bad_chars):
            return
        # Ask user to overwrite the file, if the overwrite flag is set
        if not self.has_style(OPEN) and self.has_style(OVERWRITE_PROMPT):
            savepath = self.GetPath()
            if os.path.isfile(savepath):
                msg = _("Shall the file '{}' be overwritten?").format(savepath)
                answer = wx.MessageBox(
                    msg, _("Information"), wx.YES_NO | wx.ICON_QUESTION, self
                )
                if answer != wx.YES:
                    return

        # If change dir flag
        if self.has_style(CHANGE_DIR):
            os.chdir(self.GetDirectory())

        # Add selected file to last visited file list
        paths = self.GetPaths()
        if paths:
            newfilelist = [p for p in self.last_visit_files if p != paths[0]]
            self.last_visit_files = [paths[0]] + newfilelist[:99]

        self.close_dialog(wx.ID_OK)

    def __cancel(self, evt=None):
        self.close_dialog(wx.ID_CANCEL)

    def __set_clipbrd_paths(self, cut):
        """Set the selected items to the file clipboard"""
        if self.cur_dir is None:
            return
        paths = []
        sel = set(self.get_selection_ids(self.main_list))
        for index, info in enumerate(self.main_list.get_all_data()):
            selected = index in sel
            info.cut = pathdata.CUT_STATE if cut and selected else 0
            if selected:
                paths.append(info.path)
        self.main_list.Refresh()
        clipboard.set_paths(paths, cut=cut)

    def __item_at(self, listctrl, pos):
        """Return the item at the position (also beside its text) or -1"""
        index, flags = listctrl.HitTest(pos)
        return -1 if flags & wx.LIST_HITTEST_NOWHERE else index

    def __goto_path(self, path):
        """Show the dir or select the file in its dir"""
        if os.path.isdir(path):
            self.set_current_dir(path)
        else:
            dname, base = os.path.split(path)
            self.set_current_dir(dname, selnames=[ospath.strip_link_ext(base)])

    def __show_missing(self):
        """Show the message, that an object doesn't exist"""
        self.show_info(_("The object doesn't exist or the access is denied!"))

    # ========== #
    # Own methods

    def get_wildcard_filter_list(self, list_or_str):
        """Return the filter list of a wildcard string"""
        if not list_or_str:
            return []
        if isinstance(list_or_str, (list, tuple)):
            return list(list_or_str)
        parts = list_or_str.split("|")
        return list(zip(parts[::2], parts[1::2]))

    def expand_options(self, evt=None, state=None):
        """Show or hide the advanced options"""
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

    def show_info(self, msg):
        """Show an information message"""
        wx.MessageBox(msg, _("Information"), wx.OK | wx.ICON_INFORMATION, self)

    def show_error(self, msg):
        """Show an error message"""
        wx.MessageBox(msg, _("Error"), wx.OK | wx.ICON_ERROR, self)

    def open_path(self, evt, index):
        """Open the dir in the dialog or the file with its application"""
        path = self.main_list.get_data_from_index(index).path
        if os.path.isdir(path):
            self.set_current_dir(path)
        elif os.path.isfile(path):
            try:
                ospath.startfile(path, open_with_fallback=True)
            except OSError as err:
                self.show_error(str(err))

    def open_in_file_manager(self, evt, index):
        """Open the current dir or the item in the file manager"""
        if index is None:
            path = self.cur_dir
        else:
            path = self.main_list.get_data_from_index(index).path
        ospath.open_in_file_manager(path)

    def rename_path(self, evt, index):
        """Start to rename the item"""
        self.ignore_mouse_pos_by_rename = True
        self.main_list.EditLabel(index)

    def __remove_paths(self, paths, allowundo):
        """
        Delete the paths. On windows the windows shell dialog is used,
        otherwise the user is asked and the paths are moved to the trash (if
        possible and allowundo is True) or deleted permanently.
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

    def delete_paths(self, evt=None):
        """Delete the selected items; with shift they are deleted directly"""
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
            if not os.path.lexists(path) and path in curitempaths
        )
        self.main_list.set_select_all(False)
        self.main_list.Refresh()

    def cut_paths(self, evt=None):
        """Cut the selected items to the file clipboard"""
        self.__set_clipbrd_paths(cut=True)

    def copy_paths(self, evt=None):
        """Copy the selected items to the file clipboard"""
        self.__set_clipbrd_paths(cut=False)

    def insert_paths(self, evt, objects=None, move=None):
        """
        Copy or move the paths into the current dir.
        objects = list of paths
        move = if None, the cut state of the clipboard is used
        """
        if self.cur_dir is None or not objects:
            return

        curdir = self.cur_dir
        oldbasenames = set(os.listdir(curdir))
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
        for base in os.listdir(curdir):
            if base in oldbasenames:
                continue
            newpath = os.path.join(curdir, base)
            # The label of a windows link has no extension
            if os.path.isdir(newpath):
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

    def __link_dialog(self, title, name="", origin=""):
        """Show the link dialog; return [name, origin] or None"""
        dlg = linkdialog.LinkDialog(self, title, name, origin, self.cur_dir)
        link = dlg.get_link() if dlg.ShowModal() == wx.ID_OK else None
        dlg.Destroy()
        return link

    def create_link(self, evt=None, name="", origin=""):
        """Create a new link with the link dialog"""
        link = self.__link_dialog(_("Create link"), name, origin)
        if link:
            self.links.append(link)
            self.update_link_list(select=len(self.links) - 1)

    def edit_link(self, evt, index):
        """Edit the name and the origin of the link with the link dialog"""
        if index is None or not 0 <= index < len(self.links):
            return
        link = self.__link_dialog(_("Edit link"), *self.links[index])
        if link:
            self.links[index] = link
            self.update_link_list(select=index)

    def delete_links(self, evt=None):
        """Delete the selected links"""
        for i in reversed(self.get_selection_ids(self.list3)):
            self.list3.DeleteItem(i)
            del self.links[i]

    def add_path_to_links(self, evt, index):
        """
        Create a link to the current dir (index is None) or to the item with
        the link dialog
        """
        if index is None:
            path = self.cur_dir
            base = os.path.basename(path) or path
        else:
            info = self.main_list.get_data_from_index(index)
            path, base = info.path, info.base
            # Follow the windows link and set the target as origin
            if info.objType == pathdata.OBJ_LINK:
                path = info.get("lpath") or path
                base = ospath.strip_link_ext(base)
        self.create_link(name=base, origin=path)

    def get_link_tooltip(self, index):
        """Return the tool tip of the link: its origin and its kind"""
        origin = self.links[index][1]
        return "{}\n{}".format(origin, linkdialog.describe(origin))

    def open_link(self, index):
        """
        Open the link. The origin is evaluated: an absolute path is opened
        directly, a relative path is searched from the current dir.
        """
        origin = self.links[index][1]
        if not linkdialog.is_absolute(origin):
            self.open_relative_link(origin)
            return
        path = os.path.expanduser(origin)
        if os.path.exists(path):
            self.__goto_path(path)
        else:
            self.__show_missing()

    def open_relative_link(self, link):
        """Search and open the relative link (wildcards are allowed)"""
        if self.cur_dir is None:
            return
        curdir = os.path.abspath(self.cur_dir)
        rel_parts = os.path.normpath(link).split(os.sep)
        paths = []
        while rel_parts:
            paths += glob.glob(os.path.join(curdir, os.sep.join(rel_parts)))
            part = rel_parts.pop(0)
            if paths and _MAGIC_CHECK.search(part) is None:
                break

        if not paths:
            self.show_info(_("The relative link doesn't refer to any object!"))
            return
        elif len(paths) == 1:
            path = paths[0]
        else:
            relpaths = [p[len(curdir) :] for p in paths]
            dlg = wx.SingleChoiceDialog(
                self,
                _("More than one object was found in '{}':").format(curdir),
                _("Choose object"),
                relpaths,
            )
            answer = dlg.ShowModal()
            path = curdir + dlg.GetStringSelection()
            dlg.Destroy()
            if answer != wx.ID_OK:
                return
        self.__goto_path(path)

    def set_system_folders(self):
        """Fill the system folder list"""
        self.list2.DeleteAllItems()
        self.sys_folders = []
        for row, (name, path) in enumerate(ospath.get_special_folders()):
            self.list2.InsertItem(row, name, pathdata.IMG_SYSTEM_FOLDER)
            self.sys_folders.append(path)
        self.list2.SetColumnWidth(0, wx.LIST_AUTOSIZE_USEHEADER)

    def update_link_list(self, select=None):
        """
        Fill the link list.
        select = index of the link to select and scroll to
        """
        self.list3.DeleteAllItems()
        for row, (name, origin) in enumerate(self.links):
            self.list3.InsertItem(row, name, self.get_link_icon(origin))
        self.list3.SetColumnWidth(0, wx.LIST_AUTOSIZE_USEHEADER)
        if select is not None and 0 <= select < self.list3.GetItemCount():
            self.list3.SetItemState(
                select, wx.LIST_STATE_SELECTED, wx.LIST_STATE_SELECTED
            )
            self.list3.EnsureVisible(select)

    def get_link_icon(self, origin):
        """Return the image id of the link origin"""
        if not linkdialog.is_absolute(origin):
            return pathdata.IMG_RELATIVE
        path = os.path.expanduser(origin)
        if os.path.dirname(path) == path:  # root dir
            return pathdata.IMG_HARDDISK
        elif os.path.isdir(path):
            return pathdata.IMG_FOLDER
        elif os.path.exists(path):
            # An image of the small icons of the link list
            return self.buf.get_icon_and_ftype(path, self.small_icon_size)[1]
        return pathdata.IMG_MISSING

    def update_file_list(self, path=None):
        """
        Update only the file list, but not the path control. To change the
        path control use self.set_current_dir instead.
        """
        self.cur_dir = self.normalize_dir(path)
        with wx.BusyCursor():
            self.main_list.Hide()
            if path is None:
                objects = self.find_drives()
                self.main_list.update_list(objects, pathlist.LABEL_MODE_DRIVE)
            else:
                objects = self.find_dirs_files(self.cur_dir)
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

    def set_current_dir(self, dname, selnames=None, reset_last_index=True):
        """
        Set the current dir in the path control and update the file list.
        dname = the dir; None shows the drives
        selnames = the names, that should be selected
        reset_last_index = see pathctrl.PathCtrl.set_path
        """
        self.labels2select = list(selnames or [])
        self.panel.set_path(dname, reset_last_index)

    def reload_current_dir(self):
        """Reload the current dir and keep the selection"""
        labels = self.get_selection_names(self.main_list)
        self.set_current_dir(self.cur_dir, selnames=labels)

    def set_filter(self, filterstr):
        """Set the file filter like '*.txt;*.csv'"""
        self.filter_str = filterstr.split(";")

        # Reset the combobox choices, depending on the selected filter
        files = []
        for pattern in self.filter_str:
            for p in fnmatch.filter(self.last_visit_files, pattern):
                if p not in files and os.path.exists(p):
                    files.append(p)
        # SetItems clears the text; keep the name typed by the user
        name = self.cb1.GetValue()
        self.cb1.Freeze()
        self.cb1.SetItems(files)
        self.cb1.SetValue(name)
        self.cb1.Thaw()

        self.update_file_list(self.cur_dir)

    def normalize_dir(self, curdir, check_if_dir=False):
        """Return the normalized dir or None"""
        if curdir is not None:
            curdir = os.path.normpath(curdir)
            if ospath.IS_WIN32 and curdir.endswith(":"):
                curdir += os.sep
            if check_if_dir:
                if os.path.isfile(curdir):
                    curdir = os.path.dirname(curdir)
                elif not os.path.exists(curdir):
                    curdir = None
        return curdir

    def has_style(self, styles):
        """Return True if the dialog has all the styles"""
        return self.dstyle & styles == styles

    def has_any_style(self, styles):
        """Return True if the dialog has one of the styles"""
        return bool(self.dstyle & styles)

    def find_drives(self):
        """Return the drive infos"""
        return [
            pathdata.DriveInfo(path, kind) for path, kind in ospath.get_drives()
        ]

    def find_dirs_files(self, curpath):
        """Return the path infos of the dir or None if it failed"""
        infos = []
        if os.path.isfile(curpath):
            curpath = os.path.dirname(curpath)
        try:
            with os.scandir(curpath) as entries:
                for entry in entries:
                    try:
                        st = entry.stat()
                    except OSError:
                        st = entry.stat(follow_symlinks=False)
                    info = pathdata.PathInfo(curpath, entry.name, st, self.buf)
                    if self.match_object(info):
                        infos.append(info)
            self.last_valid_dir = curpath
            return infos
        except OSError as err:
            self.show_info(err.strerror or str(err))
            # Set last valid path
            lastdir = self.last_valid_dir
            while lastdir is not None and not os.path.exists(lastdir):
                parent = os.path.dirname(lastdir)
                lastdir = None if parent == lastdir else parent
            wx.CallAfter(self.set_current_dir, lastdir, None, False)
            return None

    def match_object(self, info):
        """Return True if the object should be shown"""
        # Proof system objects
        if (
            info.attr_bit & stat.FILE_ATTRIBUTE_SYSTEM
            and not self.opt["show_system_files"]
        ):
            return False
        # Proof hidden objects
        elif (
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

    def add_list_item(self, info):
        """Add the path info to the file list; returns the item id"""
        return self.main_list.append_data(info)

    def create_new_folder(self, evt=None):
        """Create a new folder and start to rename it"""
        if self.cur_dir is None:
            return
        # Find the next free name of the new folder
        name = folder = _("New folder")
        counter = 1
        while os.path.exists(os.path.join(self.cur_dir, folder)):
            counter += 1
            folder = "{} ({})".format(name, counter)
        newpath = os.path.join(self.cur_dir, folder)
        try:
            os.mkdir(newpath)
        except OSError as err:
            self.show_error(str(err))
            return
        info = pathdata.PathInfo.from_path(newpath, self.buf)
        index = self.add_list_item(info)
        self.main_list.EnsureVisible(index)
        self.rename_path(None, index)

    def get_selection_ids(self, listctrl, state=wx.LIST_STATE_SELECTED):
        """Return the ids of the selected items"""
        return pathlist.find_item_ids(listctrl, state)

    def get_selection_names(self, listctrl, state=wx.LIST_STATE_SELECTED):
        """Return the texts of the selected items"""
        return [
            listctrl.GetItemText(i)
            for i in self.get_selection_ids(listctrl, state)
        ]

    def get_selection_objects(self):
        """Return the path infos of the selected items"""
        return self.main_list.find_data()

    def get_all_items_as_path(self):
        """Return the paths of all items"""
        return [info.path for info in self.main_list.get_all_data()]

    def set_selection_by_name(self, listctrl, labels):
        """Select the items with the given labels"""
        if not labels:
            return
        labels = [label.lower() for label in labels]
        sel_ids = []
        for index in range(listctrl.GetItemCount()):
            text = listctrl.GetItemText(index).lower()
            if text in labels:
                listctrl.SetItemState(
                    index, wx.LIST_STATE_SELECTED, wx.LIST_STATE_SELECTED
                )
                sel_ids.append(index)
                labels.remove(text)
                if not labels:
                    break
        if sel_ids:
            listctrl.EnsureVisible(sel_ids[0])
        return sel_ids

    def get_text_width(self, listctrl, item):
        """Return the width of the item text"""
        if item == -1:
            return 0
        width = listctrl.GetTextExtent(listctrl.GetItemText(item)).width
        return width + self.FromDIP(20)

    def save_options(self):
        """Save the options to the config mapping"""
        pos, size = self.GetPosition(), self.GetSize()
        self.opt["pos_size"] = (pos.Get(), size.Get())

        view_style = self.main_list.get_view_style()
        if view_style:
            self.opt["view_style"] = view_style

        self.main_list.save_column_width()

        self.opt["path_mru"] = list(self.panel.get_pathlist())
        self.opt["link_mru"] = [list(link) for link in self.links]
        self.opt["file_mru"] = list(self.last_visit_files)
        self.config.update(self.opt)

    def close_dialog(self, returnstate=wx.ID_CANCEL):
        """Save the options and close the dialog"""
        self.save_options()
        if self.IsModal():
            self.EndModal(returnstate)
        else:
            self.Destroy()
