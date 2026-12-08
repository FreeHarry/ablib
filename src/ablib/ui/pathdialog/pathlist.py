# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
The virtual list control of the path dialog, which shows the drives or the
dirs and files of the current dir.

Integrated from the predecessor library hhlib (package hhPathDialog).
"""

import stat

import wx
import wx.lib.mixins.listctrl as listmix

from ablib import ospath
from ablib.etc import _  # init gettext translation
from ablib.ui import theme
from ablib.ui.pathdialog import pathdata

# Label ids
LABEL_MODE_DRIVE = 0
LABEL_MODE_PATH = 1

# The view flags of the list control; the other style flags are kept, if the
# view changes
VIEW_MASK = wx.LC_ICON | wx.LC_SMALL_ICON | wx.LC_LIST | wx.LC_REPORT

# Columns and sort states (column, ascending) of the label modes
_columns = {}
_sortcols = {LABEL_MODE_DRIVE: (0, 1), LABEL_MODE_PATH: (0, 1)}


def _sort_value(value):
    """
    Return the sort key of a column value: None before numbers before other
    values; text is compared case-insensitive
    """
    if value is None:
        return (0, 0)
    if isinstance(value, (int, float)):
        return (1, value)
    if isinstance(value, str):
        return (2, value.lower())
    return (3, str(value))


def find_item_ids(listctrl, state=wx.LIST_STATE_SELECTED):
    """Return the ids of the items of the list control with the given state"""
    res = []
    item_id = listctrl.GetNextItem(-1, wx.LIST_NEXT_ALL, state)
    while item_id != -1:
        res.append(item_id)
        item_id = listctrl.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
    return res


def select_all(listctrl, mode=True):
    """Select or deselect all items of the list control"""
    state = wx.LIST_STATE_SELECTED if mode else 0
    for item_id in range(listctrl.GetItemCount()):
        listctrl.SetItemState(item_id, state, wx.LIST_STATE_SELECTED)


# ============================================================================ #


class _Column:
    def __init__(self, attr, label, width, align, sort_attr):
        """
        A column of the list control.
        attr = the attribute of the shown value (see PathInfo.get)
        label = the column label
        width = the column width in DIP; it is updated by the user
        align = the column alignment (wx.LIST_FORMAT_*)
        sort_attr = the attribute of the sort value
        """
        self.attr = attr
        self.label = label
        self.width = width
        self.align = align
        self.sort_attr = sort_attr


def _path_columns():
    """Return the columns of the path mode"""
    return [
        _Column("base", _("Name"), 150, wx.LIST_FORMAT_LEFT, "base"),
        _Column("typ", _("Type"), 130, wx.LIST_FORMAT_LEFT, "typ"),
        _Column("size", _("Size"), 80, wx.LIST_FORMAT_RIGHT, "size_i"),
        _Column("mtime", _("Modified"), 100, wx.LIST_FORMAT_LEFT, "mtime_sec"),
        _Column("ctime", _("Created"), 100, wx.LIST_FORMAT_LEFT, "ctime_sec"),
        _Column(
            "atime", _("Last access"), 100, wx.LIST_FORMAT_LEFT, "atime_sec"
        ),
        _Column("attr", _("Attributes"), 55, wx.LIST_FORMAT_LEFT, "attr"),
    ]


def _drive_columns():
    """Return the columns of the drive mode"""
    return [
        _Column("base", _("Name"), 150, wx.LIST_FORMAT_LEFT, "path"),
        _Column("typ", _("Type"), 130, wx.LIST_FORMAT_LEFT, "typ"),
        _Column("tsize", _("Total size"), 100, wx.LIST_FORMAT_RIGHT, "tsize_i"),
        _Column("fsize", _("Free space"), 100, wx.LIST_FORMAT_RIGHT, "fsize_i"),
        _Column("asize", _("Used space"), 100, wx.LIST_FORMAT_RIGHT, "asize_i"),
    ]


# ============================================================================ #


class PathListCtrl(wx.ListCtrl, listmix.ColumnSorterMixin):
    def __init__(self, parent, buf, style=0):
        """
        A virtual list control to show drives or dirs and files.
        parent = parent window
        buf = the pathdata.DataBuffer
        style = list control style; it contains the view (see VIEW_MASK)
        """
        wx.ListCtrl.__init__(
            self, parent, -1, wx.DefaultPosition, wx.DefaultSize, style
        )
        self.buf = buf

        # Text colours of read only and compressed files
        self.attr_readonly = wx.ItemAttr()
        self.attr_readonly.SetTextColour(theme.get_stc_color(wx.RED))
        self.attr_compressed = wx.ItemAttr()
        self.attr_compressed.SetTextColour(theme.get_stc_color(wx.BLUE))

        # The objects by key and the keys in the shown order; the names are
        # given by the ColumnSorterMixin
        self.itemDataMap = {}
        self.itemIndexMap = []
        self.cur_label_id = None
        self.columns = []
        # Columns and sort states are kept for all instances of the session
        if not _columns:
            _columns[LABEL_MODE_DRIVE] = _drive_columns()
            _columns[LABEL_MODE_PATH] = _path_columns()
        self.sortcols = _sortcols

        # Image list
        self.set_view_style(style & VIEW_MASK)

        # Connect sort function
        listmix.ColumnSorterMixin.__init__(self, 1)

    # ========== #

    def GetListCtrl(self):
        """Overwrites the method of wx.ColumnSorterMixin"""
        return self

    def GetSortImages(self):
        """Overwrites the method of wx.ColumnSorterMixin"""
        return (pathdata.IMG_SORT_DOWN, pathdata.IMG_SORT_UP)

    def GetColumnSorter(self):
        """
        Overwrites the method of wx.ColumnSorterMixin.
        Returns the key function (not a compare function) to sort the items.
        """
        return self.get_sort_key

    def SortItems(self, fnSortCallBack=None):
        """
        Overwrites original wx-method. Sort the virtual items by the key
        function 'fnSortCallBack' (default: get_sort_key) of the current sort
        state. The selected and the focused objects are kept.
        """
        if self.cur_label_id is not None:
            self.sortcols[self.cur_label_id] = self.GetSortState()

        # Remember the selection by the object keys
        sel_ids = [i for i in find_item_ids(self) if i < len(self.itemIndexMap)]
        selected = {self.itemIndexMap[i] for i in sel_ids}
        focused = self.GetFocusedItem()
        if 0 <= focused < len(self.itemIndexMap):
            focused = self.itemIndexMap[focused]
        else:
            focused = None
        for item_id in sel_ids:
            self.SetItemState(item_id, 0, wx.LIST_STATE_SELECTED)

        keys = list(self.itemDataMap.keys())
        ascending = self._colSortFlag[self._col]
        keys.sort(
            key=fnSortCallBack or self.get_sort_key, reverse=not ascending
        )
        self.itemIndexMap = keys

        # Restore the selection
        for item_id, key in enumerate(keys):
            if key in selected:
                self.SetItemState(
                    item_id, wx.LIST_STATE_SELECTED, wx.LIST_STATE_SELECTED
                )
            if key == focused:
                self.SetItemState(
                    item_id, wx.LIST_STATE_FOCUSED, wx.LIST_STATE_FOCUSED
                )
        self.Refresh()

    def OnGetItemText(self, item, column):
        """Overwrites original wx-method"""
        column = max(column, 0)
        obj = self.get_data_from_index(item)
        text = obj.get(self.columns[column].attr)
        if not column and obj.objType == pathdata.OBJ_LINK:
            text = ospath.strip_link_ext(text)
        return text

    def OnGetItemImage(self, item):
        """Overwrites original wx-method"""
        return self.get_data_from_index(item).get_icon()

    def OnGetItemAttr(self, item):
        """Overwrites original wx-method"""
        obj = self.get_data_from_index(item)
        attr_bit = obj.get("attr_bit", 0)
        # The cut state shows hidden files and files cut to the clipboard
        # dimmed; it is set while drawing
        try:
            if attr_bit & stat.FILE_ATTRIBUTE_HIDDEN or (
                obj.get("cut", 0) & pathdata.CUT_STATE
            ):
                self.SetItemState(item, wx.LIST_STATE_CUT, wx.LIST_STATE_CUT)
            else:
                self.SetItemState(item, 0, wx.LIST_STATE_CUT)
        except Exception as err:
            print(err)  # can happen while drag and drop

        if attr_bit & stat.FILE_ATTRIBUTE_READONLY:
            return self.attr_readonly
        elif attr_bit & stat.FILE_ATTRIBUTE_COMPRESSED:
            return self.attr_compressed
        return None

    # ========== #

    def __apply_column_widths(self):
        """Set the column widths of the current columns"""
        for col, column in enumerate(self.columns):
            self.SetColumnWidth(col, self.FromDIP(column.width))

    # ========== #

    def get_sort_key(self, key):
        """
        Return the sort key of the object with the given key for the current
        sort column; dirs are before files (in ascending order)
        """
        info = self.itemDataMap[key]
        sort_attr = self.columns[self._col].sort_attr
        return (bool(info.objType), _sort_value(info.get(sort_attr)))

    def get_data_from_index(self, item_id):
        """Return the object of the item"""
        return self.itemDataMap[self.itemIndexMap[item_id]]

    def get_all_data(self):
        """Return all objects in the shown order"""
        return [self.itemDataMap[key] for key in self.itemIndexMap]

    def find_data(self, state=wx.LIST_STATE_SELECTED):
        """Return the objects of the items with the given state"""
        return [self.get_data_from_index(i) for i in find_item_ids(self, state)]

    def append_data(self, info):
        """Append the object as last item; returns the item id"""
        key = max(self.itemDataMap, default=-1) + 1
        self.itemIndexMap.append(key)
        self.itemDataMap[key] = info
        self.SetItemCount(len(self.itemIndexMap))
        return len(self.itemIndexMap) - 1

    def delete_items(self, item_ids):
        """Remove the items and their objects"""
        for item_id in sorted(item_ids, reverse=True):
            del self.itemDataMap[self.itemIndexMap.pop(item_id)]
        self.SetItemCount(len(self.itemIndexMap))

    def update_list(self, objects, label_id):
        """
        Update the list with the given objects.
        objects = list of PathInfo or DriveInfo objects
        label_id = LABEL_MODE_DRIVE or LABEL_MODE_PATH
        """
        # Create maps
        self.itemDataMap = dict(enumerate(objects))
        self.itemIndexMap = list(range(len(objects)))

        # Create the columns and sort in right order; set_labels removes the
        # items, so that no old selection is kept while sorting
        self.set_labels(label_id)
        self.SetItemCount(len(objects))
        col, ascending = self.sortcols[label_id]
        if self.InReportView():
            self.SortListItems(col, ascending)
        else:
            # No column headers outside the report view (generic list
            # control): the mixin would fail to update the column images
            self._col = col
            self._colSortFlag[col] = ascending
            self.SortItems()

        # Set best size, if list style is set
        if self.HasFlag(wx.LC_LIST):
            self.set_best_col_size()

    def set_labels(self, label_id, force=False):
        """
        Set the columns of the label mode; with force they are created again
        """
        if self.cur_label_id == label_id and not force:
            self.DeleteAllItems()
            return

        # Save current column width
        self.save_column_width()

        # Clear all and create columns new
        self.columns = _columns[label_id]
        self.ClearAll()
        self.SetColumnCount(len(self.columns))  # method from listmix

        self._col = 0
        # The generic list control (Linux, macOS) only allows columns in the
        # report view; the other views show the name only
        if self.InReportView():
            for col, column in enumerate(self.columns):
                self.InsertColumn(col, column.label, column.align)
            self.__apply_column_widths()

        self.cur_label_id = label_id

    def set_view_style(self, style):
        """Set the view style (wx.LC_ICON, wx.LC_LIST or wx.LC_REPORT)"""
        self.Freeze()
        self.save_column_width()

        if style & wx.LC_ICON:
            self.buf.set_size(self.FromDIP(wx.Size(32, 32)))
            self.SetImageList(self.buf.get_imglist(), wx.IMAGE_LIST_NORMAL)
        elif style & (wx.LC_LIST | wx.LC_REPORT):
            self.buf.set_size(self.FromDIP(wx.Size(16, 16)))
            self.SetImageList(self.buf.get_imglist(), wx.IMAGE_LIST_SMALL)

        # Change the view, but keep the other flags (SetSingleStyle would
        # remove wx.LC_VIRTUAL)
        self.SetWindowStyleFlag(
            (self.GetWindowStyleFlag() & ~VIEW_MASK) | style
        )
        columns = len(self.columns) if self.InReportView() else 0
        if self.columns and self.GetColumnCount() != columns:
            self.set_labels(self.cur_label_id, force=True)
        self.SetItemCount(len(self.itemIndexMap))

        if style & wx.LC_REPORT:
            self.__apply_column_widths()  # reset the column widths
        elif style & wx.LC_LIST:
            self.set_best_col_size()

        self.Thaw()

    def get_view_style(self):
        """Return the view style (wx.LC_ICON, wx.LC_LIST or wx.LC_REPORT)"""
        return self.GetWindowStyleFlag() & (
            wx.LC_ICON | wx.LC_LIST | wx.LC_REPORT
        )

    def save_column_width(self):
        """Save the current column widths"""
        if (
            self.columns
            and self.InReportView()
            and self.GetColumnCount() == len(self.columns)
        ):
            for col, column in enumerate(self.columns):
                column.width = self.ToDIP(self.GetColumnWidth(col))

    def set_best_col_size(self):
        """Set the best width of the name column"""
        # The generic list control (Linux, macOS) has no columns in the list
        # view; it sizes the columns itself
        native = wx.Platform == "__WXMSW__"
        if self.columns and (native or self.InReportView()):
            column = self.columns[0]
            sizes = [
                self.GetTextExtent(info.get(column.attr) or "").width
                for info in self.itemDataMap.values()
            ]
            if sizes:
                width = min(max(sizes) + self.FromDIP(20), self.FromDIP(500))
            else:
                width = self.FromDIP(column.width)
            self.SetColumnWidth(0, width)

    def set_select_all(self, mode):
        """Select or deselect all items"""
        select_all(self, mode)
