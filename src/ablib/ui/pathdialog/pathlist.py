"""Virtual list control of the path dialog.

It shows the drives, or the dirs and files of the current dir.

Integrated from the predecessor library hhlib (package hhPathDialog).
"""

import stat
from collections.abc import Callable, Iterable, Sequence
from typing import Any, Self, cast

import wx
import wx.lib.mixins.listctrl as listmix

from ablib import ospath
from ablib.etc import _  # init gettext translation
from ablib.ui import theme
from ablib.ui.pathdialog import pathdata
from ablib.ui.pathdialog.pathdata import ObjInfo

# Label ids
LABEL_MODE_DRIVE = 0
LABEL_MODE_PATH = 1

# The view flags of the list control; the other style flags are kept, if the
# view changes
VIEW_MASK = wx.LC_ICON | wx.LC_SMALL_ICON | wx.LC_LIST | wx.LC_REPORT

# Columns and sort states (column, ascending) of the label modes
_columns: "dict[int, list[_Column]]" = {}
_sortcols = {LABEL_MODE_DRIVE: (0, 1), LABEL_MODE_PATH: (0, 1)}

# Sort key of an object: dirs first, then the column value
type SortKey = tuple[bool, tuple[int, Any]]


def _sort_value(value: object) -> tuple[int, Any]:
    """Return the sort key of a column value.

    None sorts before numbers, numbers before other values; text is compared
    case-insensitively.
    """
    if value is None:
        return (0, 0)
    if isinstance(value, (int, float)):
        return (1, value)
    if isinstance(value, str):
        return (2, value.lower())
    return (3, str(value))


def find_item_ids(
    listctrl: wx.ListCtrl, state: int = wx.LIST_STATE_SELECTED
) -> list[int]:
    """Return the ids of the items of the list control with the given state."""
    res = []
    item_id = listctrl.GetNextItem(-1, wx.LIST_NEXT_ALL, state)
    while item_id != -1:
        res.append(item_id)
        item_id = listctrl.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
    return res


def select_all(listctrl: wx.ListCtrl, mode: bool = True) -> None:
    """Select or deselect all items of the list control."""
    state = wx.LIST_STATE_SELECTED if mode else 0
    for item_id in range(listctrl.GetItemCount()):
        listctrl.SetItemState(item_id, state, wx.LIST_STATE_SELECTED)


# ============================================================================ #


class _Column:
    def __init__(
        self, attr: str, label: str, width: int, align: int, sort_attr: str
    ) -> None:
        """A column of the list control.

        :param attr: Attribute of the shown value (see PathInfo.get).
        :param label: Column label.
        :param width: Column width in DIP; updated by the user.
        :param align: Column alignment (wx.LIST_FORMAT_*).
        :param sort_attr: Attribute of the sort value.
        """
        self.attr = attr
        self.label = label
        self.width = width
        self.align = align
        self.sort_attr = sort_attr


def _path_columns() -> list[_Column]:
    """Return the columns of the path mode."""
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


def _drive_columns() -> list[_Column]:
    """Return the columns of the drive mode."""
    return [
        _Column("base", _("Name"), 150, wx.LIST_FORMAT_LEFT, "path"),
        _Column("typ", _("Type"), 130, wx.LIST_FORMAT_LEFT, "typ"),
        _Column("tsize", _("Total size"), 100, wx.LIST_FORMAT_RIGHT, "tsize_i"),
        _Column("fsize", _("Free space"), 100, wx.LIST_FORMAT_RIGHT, "fsize_i"),
        _Column("asize", _("Used space"), 100, wx.LIST_FORMAT_RIGHT, "asize_i"),
    ]


# ============================================================================ #


class PathListCtrl(wx.ListCtrl, listmix.ColumnSorterMixin):
    def __init__(
        self, parent: wx.Window, buf: pathdata.DataBuffer, style: int = 0
    ) -> None:
        """A virtual list control to show drives, or dirs and files.

        :param parent: Parent window.
        :param buf: The pathdata.DataBuffer.
        :param style: List control style, including the view (see VIEW_MASK).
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
        self.itemDataMap: dict[int, ObjInfo] = {}
        self.itemIndexMap: list[int] = []
        self.cur_label_id: int | None = None
        self.columns: list[_Column] = []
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

    def GetListCtrl(self) -> Self:
        """Overwrites the method of wx.ColumnSorterMixin."""
        return self

    def GetSortImages(self) -> tuple[int, int]:
        """Overwrites the method of wx.ColumnSorterMixin."""
        return (pathdata.IMG_SORT_DOWN, pathdata.IMG_SORT_UP)

    def GetColumnSorter(self) -> Callable[[int], SortKey]:
        """Override wx.ColumnSorterMixin to return a sort key function.

        It returns a key function, not a compare function.
        """
        return self.get_sort_key

    # Sorts by a key function and returns None, unlike wx's compare and bool
    def SortItems(  # ty: ignore[incompatible-method-override]
        self, fnSortCallBack: Callable[[int], SortKey] | None = None
    ) -> None:
        """Override the wx method to sort the virtual items.

        The key function 'fnSortCallBack' (default: get_sort_key) of the
        current sort state is used. The selected and the focused objects are
        kept.
        """
        if self.cur_label_id is not None:
            self.sortcols[self.cur_label_id] = self.GetSortState()

        # Remember the selection by the object keys
        sel_ids = [i for i in find_item_ids(self) if i < len(self.itemIndexMap)]
        selected = {self.itemIndexMap[i] for i in sel_ids}
        focused_id = self.GetFocusedItem()
        focused = (
            self.itemIndexMap[focused_id]
            if 0 <= focused_id < len(self.itemIndexMap)
            else None
        )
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

    def OnGetItemText(self, item: int, column: int) -> str:
        """Overwrites original wx-method."""
        column = max(column, 0)
        obj = self.get_data_from_index(item)
        # The shown attributes hold strings
        text = cast("str", obj.get(self.columns[column].attr))
        if not column and obj.objType == pathdata.OBJ_LINK:
            text = ospath.strip_link_ext(text)
        return text

    def OnGetItemImage(self, item: int) -> int:
        """Overwrites original wx-method."""
        return self.get_data_from_index(item).get_icon()

    def OnGetItemAttr(self, item: int) -> wx.ItemAttr | None:
        """Overwrites original wx-method."""
        obj = self.get_data_from_index(item)
        attr_bit = cast("int", obj.get("attr_bit", 0))
        # The cut state shows hidden files and files cut to the clipboard
        # dimmed; it is set while drawing
        try:
            if attr_bit & stat.FILE_ATTRIBUTE_HIDDEN or (
                cast("int", obj.get("cut", 0)) & pathdata.CUT_STATE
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

    def __apply_column_widths(self) -> None:
        """Set the column widths of the current columns."""
        for col, column in enumerate(self.columns):
            self.SetColumnWidth(col, self.FromDIP(column.width))

    # ========== #

    def get_sort_key(self, key: int) -> SortKey:
        """Return the sort key of the object for the current sort column.

        Dirs come before files (in ascending order).
        """
        info = self.itemDataMap[key]
        sort_attr = self.columns[self._col].sort_attr
        return (bool(info.objType), _sort_value(info.get(sort_attr)))

    def get_data_from_index(self, item_id: int) -> ObjInfo:
        """Return the object of the item."""
        return self.itemDataMap[self.itemIndexMap[item_id]]

    def get_all_data(self) -> list[ObjInfo]:
        """Return all objects in the shown order."""
        return [self.itemDataMap[key] for key in self.itemIndexMap]

    def find_data(self, state: int = wx.LIST_STATE_SELECTED) -> list[ObjInfo]:
        """Return the objects of the items with the given state."""
        return [self.get_data_from_index(i) for i in find_item_ids(self, state)]

    def append_data(self, info: ObjInfo) -> int:
        """Append the object as last item; returns the item id."""
        key = max(self.itemDataMap, default=-1) + 1
        self.itemIndexMap.append(key)
        self.itemDataMap[key] = info
        self.SetItemCount(len(self.itemIndexMap))
        return len(self.itemIndexMap) - 1

    def delete_items(self, item_ids: Iterable[int]) -> None:
        """Remove the items and their objects."""
        for item_id in sorted(item_ids, reverse=True):
            del self.itemDataMap[self.itemIndexMap.pop(item_id)]
        self.SetItemCount(len(self.itemIndexMap))

    def update_list(self, objects: Sequence[ObjInfo], label_id: int) -> None:
        """Update the list with the given objects.

        :param objects: List of PathInfo or DriveInfo objects.
        :param label_id: LABEL_MODE_DRIVE or LABEL_MODE_PATH.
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

    def set_labels(self, label_id: int, force: bool = False) -> None:
        """Set the columns of the label mode; with force, recreate them."""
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

    def set_view_style(self, style: int) -> None:
        """Set the view style (wx.LC_ICON, wx.LC_LIST or wx.LC_REPORT)."""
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
            # Set together with the columns
            self.set_labels(cast("int", self.cur_label_id), force=True)
        self.SetItemCount(len(self.itemIndexMap))

        if style & wx.LC_REPORT:
            self.__apply_column_widths()  # reset the column widths
        elif style & wx.LC_LIST:
            self.set_best_col_size()

        self.Thaw()

    def get_view_style(self) -> int:
        """Return the view style (wx.LC_ICON, wx.LC_LIST or wx.LC_REPORT)."""
        return self.GetWindowStyleFlag() & (
            wx.LC_ICON | wx.LC_LIST | wx.LC_REPORT
        )

    def save_column_width(self) -> None:
        """Save the current column widths."""
        if (
            self.columns
            and self.InReportView()
            and self.GetColumnCount() == len(self.columns)
        ):
            for col, column in enumerate(self.columns):
                column.width = self.ToDIP(self.GetColumnWidth(col))

    def set_best_col_size(self) -> None:
        """Set the best width of the name column."""
        # The generic list control (Linux, macOS) has no columns in the list
        # view; it sizes the columns itself
        native = wx.Platform == "__WXMSW__"
        if self.columns and (native or self.InReportView()):
            column = self.columns[0]
            sizes = [
                self.GetTextExtent(
                    cast("str", info.get(column.attr)) or ""
                ).width
                for info in self.itemDataMap.values()
            ]
            if sizes:
                width = min(max(sizes) + self.FromDIP(20), self.FromDIP(500))
            else:
                width = self.FromDIP(column.width)
            self.SetColumnWidth(0, width)

    def set_select_all(self, mode: bool) -> None:
        """Select or deselect all items."""
        select_all(self, mode)
