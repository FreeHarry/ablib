"""Virtual list control of the path dialog.

It shows the drives, or the dirs and files of the current dir.
"""

import logging
import stat
from collections.abc import Iterable, Sequence
from typing import Any, cast, override

import wx

from ablib import ospath
from ablib.etc import _  # init gettext translation
from ablib.ui import scaling, theme
from ablib.ui.pathdialog import pathdata
from ablib.ui.pathdialog.pathdata import ObjInfo

logger = logging.getLogger(__name__)

# Label ids
#: Show the columns of drives.
LABEL_MODE_DRIVE = 0
#: Show the columns of dirs and files.
LABEL_MODE_PATH = 1

#: The view flags of the list control; the other style flags are kept, if the
#: view changes.
VIEW_MASK = wx.LC_ICON | wx.LC_SMALL_ICON | wx.LC_LIST | wx.LC_REPORT

# Columns and sort states (column, reverse) of the label modes
_columns: "dict[int, list[_Column]]" = {}
_sort_states = {LABEL_MODE_DRIVE: (0, False), LABEL_MODE_PATH: (0, False)}

# Sort key of an object: dirs first, then the column value
type SortKey = tuple[bool, tuple[int, Any]]


def _sort_value(value: object) -> tuple[int, Any]:
    """Return the sort key of a column value.

    `None` sorts before numbers, numbers before other values; text is compared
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
    """Return the ids of the items with the state."""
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
    """Column of the list control."""

    def __init__(
        self, attr: str, label: str, width: int, align: int, sort_attr: str
    ) -> None:
        """Describe the column.

        :param attr: Attribute of the shown value, see
            :meth:`~ablib.ui.pathdialog.pathdata.PathInfo.get`.
        :param label: Column label.
        :param width: Column width in DIP; updated by the user.
        :param align: Column alignment (``wx.LIST_FORMAT_*``).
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


class PathListCtrl(wx.ListCtrl):
    """List of the files and dirs in the path dialog."""

    def __init__(
        self, parent: wx.Window, buf: pathdata.DataBuffer, style: int = 0
    ) -> None:
        """Create the list.

        ``style`` includes the view, see :data:`VIEW_MASK`.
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

        # The objects by key and the keys in the shown order
        self.data_map: dict[int, ObjInfo] = {}
        self.index_map: list[int] = []
        self.cur_label_id: int | None = None
        self.columns: list[_Column] = []
        # Columns and sort states are kept for all instances of the session
        if not _columns:
            _columns[LABEL_MODE_DRIVE] = _drive_columns()
            _columns[LABEL_MODE_PATH] = _path_columns()
        self.sort_states = _sort_states
        self.sort_col = 0
        # Last reverse mode of the columns sorted since the labels were set
        self.sort_flags: dict[int, bool] = {}

        # Image list
        self.set_view_style(style & VIEW_MASK)

        self.Bind(wx.EVT_LIST_COL_CLICK, self.__click_column)

    # ========== #

    @override
    def OnGetItemText(self, item: int, column: int) -> str:
        """Return the item text on demand; overrides the wx method."""
        column = max(column, 0)
        obj = self.get_data_from_index(item)
        # The shown attributes hold strings
        text = cast("str", obj.get(self.columns[column].attr))
        if not column and obj.objType == pathdata.OBJ_LINK:
            text = ospath.strip_link_ext(text)
        return text

    @override
    def OnGetItemImage(self, item: int) -> int:
        """Return the item image on demand; overrides the wx method."""
        return self.get_data_from_index(item).get_icon()

    @override
    def OnGetItemAttr(self, item: int) -> wx.ItemAttr | None:
        """Return the item attribute on demand; overrides the wx method."""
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
        except Exception as err:  # can happen while drag and drop
            logger.debug(err, exc_info=True)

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

    def __click_column(self, evt: wx.ListEvent) -> None:
        """Sort by the clicked column, or toggle its last direction."""
        col = evt.GetColumn()
        # An unsorted column starts ascending
        self.sort_list_items(col, not self.sort_flags.get(col, True))
        evt.Skip()

    # ========== #

    def sort_list_items(self, col: int, reverse: bool = False) -> None:
        """Sort the items by the column; selection and focus are kept."""
        prev_col = self.sort_col
        self.sort_col = col
        self.sort_flags[col] = reverse
        if self.cur_label_id is not None:
            self.sort_states[self.cur_label_id] = (col, reverse)

        # Remember the selection by the object keys
        sel_ids = [i for i in find_item_ids(self) if i < len(self.index_map)]
        selected = {self.index_map[i] for i in sel_ids}
        focused_id = self.GetFocusedItem()
        focused = (
            self.index_map[focused_id]
            if 0 <= focused_id < len(self.index_map)
            else None
        )
        for item_id in sel_ids:
            self.SetItemState(item_id, 0, wx.LIST_STATE_SELECTED)

        self.index_map = sorted(
            self.data_map, key=self.get_sort_key, reverse=reverse
        )

        # Restore the selection
        for item_id, key in enumerate(self.index_map):
            if key in selected:
                self.SetItemState(
                    item_id, wx.LIST_STATE_SELECTED, wx.LIST_STATE_SELECTED
                )
            if key == focused:
                self.SetItemState(
                    item_id, wx.LIST_STATE_FOCUSED, wx.LIST_STATE_FOCUSED
                )
        self.Refresh()

        # The generic list control has no columns outside the report view
        if self.InReportView():
            self.ClearColumnImage(prev_col)
            self.SetColumnImage(
                col, pathdata.IMG_SORT_DOWN if reverse else pathdata.IMG_SORT_UP
            )

    def get_sort_key(self, key: int) -> SortKey:
        """Return the sort key of the object for the current sort column.

        Dirs come before files (in ascending order).
        """
        info = self.data_map[key]
        sort_attr = self.columns[self.sort_col].sort_attr
        return (bool(info.objType), _sort_value(info.get(sort_attr)))

    def get_data_from_index(self, item_id: int) -> ObjInfo:
        """Return the object of the item."""
        return self.data_map[self.index_map[item_id]]

    def get_all_data(self) -> list[ObjInfo]:
        """Return all objects in the shown order."""
        return [self.data_map[key] for key in self.index_map]

    def find_data(self, state: int = wx.LIST_STATE_SELECTED) -> list[ObjInfo]:
        """Return the objects of the items with the state."""
        return [self.get_data_from_index(i) for i in find_item_ids(self, state)]

    def append_data(self, info: ObjInfo) -> int:
        """Append the object as last item; return the item id."""
        key = max(self.data_map, default=-1) + 1
        self.index_map.append(key)
        self.data_map[key] = info
        self.SetItemCount(len(self.index_map))
        return len(self.index_map) - 1

    def delete_items(self, item_ids: Iterable[int]) -> None:
        """Remove the items and their objects."""
        for item_id in sorted(item_ids, reverse=True):
            del self.data_map[self.index_map.pop(item_id)]
        self.SetItemCount(len(self.index_map))

    def update_list(self, objects: Sequence[ObjInfo], label_id: int) -> None:
        """Show the objects in the list.

        ``label_id`` is :data:`LABEL_MODE_DRIVE` or :data:`LABEL_MODE_PATH`.
        """
        # Create maps
        self.data_map = dict(enumerate(objects))
        self.index_map = list(range(len(objects)))

        # Create the columns and sort in right order; set_labels removes the
        # items, so that no old selection is kept while sorting
        self.set_labels(label_id)
        self.SetItemCount(len(objects))
        self.sort_list_items(*self.sort_states[label_id])

        # Set best size, if list style is set
        if self.HasFlag(wx.LC_LIST):
            self.set_best_col_size()

    def set_labels(self, label_id: int, force: bool = False) -> None:
        """Set the columns of the label mode; ``force`` recreates them."""
        if self.cur_label_id == label_id and not force:
            self.DeleteAllItems()
            return

        # Save current column width
        self.save_column_width()

        # Clear all and create columns new
        self.columns = _columns[label_id]
        self.ClearAll()
        self.sort_col = 0
        self.sort_flags.clear()

        # The generic list control (Linux, macOS) only allows columns in the
        # report view; the other views show the name only
        if self.InReportView():
            for col, column in enumerate(self.columns):
                self.InsertColumn(col, column.label, column.align)
            self.__apply_column_widths()

        self.cur_label_id = label_id

    def set_view_style(self, style: int) -> None:
        """Set the view style: icon, list or report.

        ``style`` is :data:`wx.LC_ICON`, :data:`wx.LC_LIST` or
        :data:`wx.LC_REPORT`.
        """
        self.Freeze()
        self.save_column_width()

        if style & wx.LC_ICON:
            self.buf.set_size(self.FromDIP(scaling.icon_size(32)))
            self.SetImageList(self.buf.get_imglist(), wx.IMAGE_LIST_NORMAL)
        elif style & (wx.LC_LIST | wx.LC_REPORT):
            self.buf.set_size(self.FromDIP(scaling.icon_size()))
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
        self.SetItemCount(len(self.index_map))

        if style & wx.LC_REPORT:
            self.__apply_column_widths()  # reset the column widths
        elif style & wx.LC_LIST:
            self.set_best_col_size()

        self.Thaw()

    def get_view_style(self) -> int:
        """Return the view style, see :meth:`set_view_style`."""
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
                for info in self.data_map.values()
            ]
            if sizes:
                width = min(max(sizes) + self.FromDIP(20), self.FromDIP(500))
            else:
                width = self.FromDIP(column.width)
            self.SetColumnWidth(0, width)

    def set_select_all(self, mode: bool) -> None:
        """Select or deselect all items."""
        select_all(self, mode)
