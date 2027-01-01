"""Virtual report list that shows data objects.

The data objects are given when updating the list; the columns define how they
are shown and sorted.
"""

from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import Any, cast, override

import wx
import wx.lib.newevent

from ablib.ui import scaling

#: State flags of an item that is selected and focused.
LIST_STATE_SELFOC = wx.LIST_STATE_SELECTED | wx.LIST_STATE_FOCUSED
#: Binds :class:`StateImageChangedEvent`.
EVT_LIST_ITEM_STATE_IMG_CHANGED = wx.PyEventBinder(wx.NewEventType(), 1)

# Item colours as wx accepts them
type ColourSpec = (
    wx.Colour | tuple[int, int, int] | tuple[int, int, int, int] | str
)

# Sort key function of a column; its keys only need to be comparable
type Sorter[T] = Callable[[T], Any]


class StateImageChangedEvent(wx.PyCommandEvent):
    """Event sent when the user changes a state image by a click."""

    def __init__(self, win: wx.Window, item_id: int, state: int) -> None:
        super().__init__(EVT_LIST_ITEM_STATE_IMG_CHANGED.typeId, win.GetId())
        self.win = win
        self.item_id = item_id
        self.state = state

    def do_post_event(self) -> None:
        """Post the event."""
        self.SetEventObject(self.win)
        wx.PostEvent(self.win.GetEventHandler(), self)


# ============================================================================ #


class DataAgent[T]:
    """Link of a data object to its list item; mainly for internal use."""

    def __init__(self, data: T, data_id: int) -> None:
        self.data = data

        # The id represents the natural position inside its superordinate
        # object structure. It may have gaps, e.g. after removing virtual items.
        self.id = data_id

        # The check state represented by the position of the current image
        # within the initialized state images of the associated listctrl.
        self.img_state = 0


class Column[T]:
    """Column of a list with its getter and sorter functions."""

    def __init__(
        self,
        label: str,
        width: int,
        align: int,
        getter: Callable[[T], str],
        sorter: Sorter[T] | Sequence[Sorter[T]] | None = None,
        image: int | None = None,
    ) -> None:
        """Describe the column.

        ``width`` is the initial width in dialog units (see
        :func:`ablib.ui.scaling.dlu`), so it follows the system font; negative
        values are wx flags (e.g. :data:`wx.LIST_AUTOSIZE_USEHEADER`).
        """
        self.label = label
        self.width = width
        self.align = align

        # A function returning the item text for the items in the column.
        # It is called with the specific data object connected to an listctrl
        # item.
        self.getter = getter

        # One or more key functions used to sort the listctrl items in the
        # column. Key function has the same meaning as in python's sorted().
        # What object is given to it depends on the method ColumnSortWrapper
        # in the listctrl. By default it is the data object linked to its
        # data agent.
        #
        # If no sorter is given but sorting is enabled in the listctrl, it is
        # done naturally according to the order of the given data.
        self.sorter: Sequence[Sorter[T]] | None
        if sorter and not isinstance(sorter, (list, tuple)):
            self.sorter = [cast("Sorter[T]", sorter)]
        else:
            self.sorter = cast("Sequence[Sorter[T]] | None", sorter)

        # Represents the image id according the corresponding imagelist of
        # the listctrl. If is None only text is shown.
        self.image = image


# ============================================================================ #


class VListCtrl[T](wx.ListCtrl):
    """Virtual report list with columns."""

    def __init__(
        self,
        parent: wx.Window,
        columns: Sequence[Column[T]],
        pos: wx.Point | tuple[int, int] = wx.DefaultPosition,
        size: wx.Size | tuple[int, int] = wx.DefaultSize,
        style: int = 0,
    ) -> None:
        """Create the list with its columns.

        The styles :data:`wx.LC_VIRTUAL` and :data:`wx.LC_REPORT` are always
        set.
        """
        super().__init__(
            parent, -1, pos, size, style=style | wx.LC_REPORT | wx.LC_VIRTUAL
        )
        # List of columns [Column, ..] defining the listctrl columns.
        self.columns = columns

        # List of data agents [DataAgent, ..]. It carries the item data in
        # association to the listctrl item. The position within this list
        # represent the item_id (zero-based item position) in the wx.ListCtrl.
        self.data_agents: list[DataAgent[T]] = []

        # List of image-ids to an associated imagelist representing the
        # available data agent image states. This can be used to work with
        # different check states representing by the image.
        self.data_agent_state_images: Sequence[int] = []

        # Holds extra text attributes dynamical (e.g item colors, ..)
        self.attr: dict[str, wx.ItemAttr] = {}

        # True if images were set as bitmap bundles instead of an imagelist
        self.has_bundle_images = False

        # Generate columns
        for i, dataobj in enumerate(self.columns):
            self.InsertColumn(i, dataobj.label, dataobj.align)
            self.SetColumnWidth(i, self.get_default_column_width(i))
            if dataobj.image is not None:
                self.SetColumnImage(i, dataobj.image)

        # Implement alternating row colors (zebra striping)
        self.alternate_row_colors: (
            tuple[ColourSpec | None, ColourSpec | None] | None
        ) = None

        # Implement sorting
        self.sort_col: int | None = None  # if None, sorting is disabled
        # Saves the last sort flags to its columns
        self.sort_flags: dict[int, bool | None] = {}
        self.sort_images: list[int] = []  # image-ids to an associated imagelist

        # Implement column-width automatic
        self.auto_resize_cols: list[int] = []
        self.column_is_dragging = False

        # Events
        self.Bind(wx.EVT_KEY_DOWN, self.__key_down)
        self.Bind(wx.EVT_MOUSEWHEEL, self.__mouse_wheel)
        self.Bind(wx.EVT_LEFT_DOWN, self.__left_down)
        self.Bind(wx.EVT_LEFT_DCLICK, self.__left_down)
        self.Bind(wx.EVT_SIZE, self.__size_change)
        self.Bind(wx.EVT_LIST_COL_BEGIN_DRAG, self.__column_begin_drag, self)
        self.Bind(wx.EVT_LIST_COL_END_DRAG, self.__column_end_drag, self)
        self.Bind(wx.EVT_LIST_COL_CLICK, self.__column_click, self)

    # ========== #

    @override
    def SetSmallImages(
        self, images: list[wx.BitmapBundle | wx.Bitmap | wx.Icon | wx.Image]
    ) -> None:
        """Set a list of bitmap bundles; overrides the wx method.

        They aren't available by :meth:`wx.ListCtrl.GetImageList`.
        """
        super().SetSmallImages(images)
        self.has_bundle_images = bool(images)
        # Documented as bundles; get_image_width needs them
        self.__bundle_images = cast("list[wx.BitmapBundle]", list(images))

    @override
    def OnGetItemText(self, item: int, column: int) -> str:
        """Return the item text on demand; overrides the wx method."""
        data = self.get_data_from_index(item)
        return self.get_item_text_from_data(data, column)

    @override
    def OnGetItemAttr(self, item: int) -> wx.ItemAttr | None:
        """Return the item attribute on demand; overrides the wx method."""
        return self.get_item_attr(item)

    @override
    def OnGetItemImage(self, item: int) -> int:
        """Return the item image on demand; overrides the wx method."""
        if self.data_agent_state_images:
            itemdata = self.data_agents[item]
            return self.data_agent_state_images[itemdata.img_state]
        return -1  # wx's "no image"

    # ========== #

    def __key_down(self, evt: wx.KeyEvent) -> None:
        """Handle the default keyboard shortcuts."""
        key = evt.GetKeyCode()
        if (
            evt.ControlDown()
            and key == ord("A")
            and not self.HasFlag(wx.LC_SINGLE_SEL)
        ):
            if evt.ShiftDown():
                self.select_all(False)
            else:
                self.select_all()
        evt.Skip()

    def __mouse_wheel(self, evt: wx.MouseEvent) -> None:
        """Scroll the list horizontally."""
        if evt.ControlDown():
            step = evt.GetWheelRotation()
            self.ScrollList(-step, -1)
        evt.Skip()

    def __left_down(self, evt: wx.MouseEvent) -> None:
        """Switch the check state (via state images)."""
        item_id, flags = self.HitTest(evt.GetPosition())
        if flags == wx.LIST_HITTEST_ONITEMICON and self.data_agent_state_images:
            dataagent = self.data_agents[item_id]
            if evt.ControlDown():
                state = 0
            else:
                state = dataagent.img_state + 1
                if state == len(self.data_agent_state_images):
                    state = 0
            dataagent.img_state = state
            self.RefreshItem(item_id)

            # Post a specific event when image state was changed.
            StateImageChangedEvent(self, item_id, state).do_post_event()
        else:
            evt.Skip()

    def __size_change(self, evt: wx.SizeEvent) -> None:
        """Adapt the auto-resized columns to the new size."""
        if self.auto_resize_cols and not self.column_is_dragging:
            wx.CallAfter(self.do_auto_resize)
        evt.Skip()

    def __column_begin_drag(self, evt: wx.ListEvent) -> None:
        """Note that the user drags a column."""
        if self.auto_resize_cols:
            self.column_is_dragging = True
        evt.Skip()

    def __column_end_drag(self, evt: wx.ListEvent) -> None:
        """Adapt the auto-resized columns after dragging."""
        if self.auto_resize_cols:
            self.column_is_dragging = False
            wx.CallAfter(self.do_auto_resize)
        evt.Skip()

    def __column_click(self, evt: wx.ListEvent) -> None:
        """Sort the items by the clicked column."""
        if self.sort_col is not None:
            col = evt.GetColumn()
            reverse = self.sort_flags.setdefault(col, self.sort_col == col)
            if self.sort_col == col:
                reverse = not reverse  # invert the switch
            self.sort_list_items(col, reverse)
        evt.Skip()

    # ========== #
    # Column-width automatic

    def get_default_column_width(self, col: int) -> int:
        """Return the initial column width in pixels, or its wx flag."""
        width = self.columns[col].width
        # Negative values are special wx flags (e.g. wx.LIST_AUTOSIZE)
        return width if width < 0 else scaling.dlu(self, width)

    def do_auto_resize(self) -> None:
        """Share the free width among the auto-resized columns.

        They keep their widths if there is less space than their initial widths
        need.
        """
        if not self or self.GetSize().height < 32:
            return

        col_num = self.GetColumnCount()
        if col_num == 0:
            return

        min_col_width = sum(
            max(2, self.get_default_column_width(c))
            for c in self.auto_resize_cols
        )
        fix_col_width = sum(
            self.GetColumnWidth(c)
            for c in range(col_num)
            if c not in self.auto_resize_cols
        )
        client_width = self.GetClientSize().width
        free_space = client_width - fix_col_width

        self.Freeze()
        if free_space >= min_col_width:
            inc = free_space // len(self.auto_resize_cols)
            round_gap = free_space - inc * len(self.auto_resize_cols)
            for c in self.auto_resize_cols:
                self.SetColumnWidth(c, inc + ((round_gap > 0 and 1) or 0))
                round_gap -= 1
        self.Thaw()

    def set_auto_resize_columns(self, *cols: int) -> None:
        """Set the auto-resized columns; negative values count from the end.

        Without columns, auto resizing is disabled.
        """
        self.auto_resize_cols = []
        if cols:
            col_num = self.GetColumnCount()
            for col in cols:
                if col < 0:
                    col = col_num + col
                if col not in self.auto_resize_cols:
                    self.auto_resize_cols.append(col)

    # ========== #
    # Sorting methods

    def column_sort_wrapper(
        self, dataagent: DataAgent[T], column_sorter: Sorter[T]
    ) -> object:
        """Return the sort key of the column sorter for a data agent.

        By default it calls the column sorter with the data object of the
        data agent and lowercases a str or bytes value. Override it for
        additional sort key manipulations on top of the column sorter.
        """
        data = dataagent.data
        value = column_sorter(data)
        if isinstance(value, (str, bytes)):
            return value.lower()
        else:
            return value

    def set_sort_images(self, img_normal: int, img_reverse: int) -> None:
        """Set the header images of the normal and the reverse sorting.

        They are ids in the associated image list.
        """
        self.sort_images = [img_normal, img_reverse]

    def set_sort_state(
        self, col: int | None, reverse: bool | None = False
    ) -> None:
        """Set the sort state of the column and the reverse mode.

        A column of `None` disables sorting. A reverse mode of `None` sorts the
        column in the natural order of the referenced data objects.
        """
        if col is None:
            # Reset to default data order
            self.sort_list_items(self.sort_col, reverse=None)
        else:
            self.sort_flags[col] = reverse
        self.sort_col = col

    def sort_list_items(
        self, col: int | None, reverse: bool | None = False
    ) -> None:
        """Sort the items; for the arguments see :meth:`set_sort_state`."""
        prev_col = self.sort_col
        if self.GetItemCount() and col is not None:
            sel_data_agents = set(self.find_data_agents())  # save current sel

            # Used to embed the columnsortwrapper inside a key function as it
            # is expected for python's sorted()
            def _build_keyfunc(
                column_sorter: Sorter[T],
            ) -> Callable[[DataAgent[T]], Any]:
                def keyfunc(key: DataAgent[T]) -> object:
                    return self.column_sort_wrapper(key, column_sorter)

                return keyfunc

            # Build sort key functions
            key_functions: list[Callable[[DataAgent[T]], Any]] = []
            sorters = self.columns[col].sorter
            if sorters is None or reverse is None:
                # Prepare for natural sorting based on original object order
                def keyfunc(x: DataAgent[T]) -> int:
                    return x.id

                key_functions.append(keyfunc)
            else:
                # Prepare for specific sorting based on the column sorter
                for sorter in reversed(sorters):
                    key_functions.append(_build_keyfunc(sorter))

            # Do sorting
            agents = self.data_agents
            for key_function in key_functions:
                agents = sorted(agents, key=key_function, reverse=bool(reverse))
            self.data_agents = agents

            # Update selection
            for i, data_agent in enumerate(self.data_agents):
                mode = int(data_agent in sel_data_agents and LIST_STATE_SELFOC)
                self.SetItemState(i, mode, LIST_STATE_SELFOC)

            # Update sort images
            if self.sort_images and self.has_image_list():
                if prev_col is not None:
                    prev_col_img = self.columns[prev_col].image
                    if prev_col_img is None or reverse is None:
                        # Remove the image mask from the column item and
                        # reset it, otherwise it won't be updated correctly.
                        self.ClearColumnImage(prev_col)
                        col_item = self.GetColumn(prev_col)
                        mask = col_item.GetMask()
                        if mask & wx.LIST_MASK_IMAGE:
                            mask -= wx.LIST_MASK_IMAGE
                        col_item.SetMask(mask)
                        self.SetColumn(prev_col, col_item)
                    elif prev_col != col:
                        self.SetColumnImage(prev_col, prev_col_img)

                if reverse is not None:
                    col_img = self.sort_images[int(reverse)]
                    self.SetColumnImage(col, col_img)

            self.sort_col = col
            self.sort_flags[col] = reverse
            self.Refresh()

    # ========== #
    # Image state methods used to set/get item specific check states

    def set_item_state_images(self, images: Sequence[int]) -> None:
        """Set the state images by their ids in the image list.

        They can represent different check states.
        """
        self.data_agent_state_images = images

    def get_item_image_state(self, item_id: int) -> int:
        """Return the index of the item's image within the state images."""
        return self.data_agents[item_id].img_state

    def set_item_image_state(self, item_id: int, img_state: int = 0) -> None:
        """Set the state image of the item by its index."""
        self.data_agents[item_id].img_state = img_state

    # ========== #

    def iter_data(self) -> Iterator[tuple[int, T]]:
        """Iterate over the (item id, data object) tuples."""
        for item_id in range(self.GetItemCount()):
            yield item_id, self.get_data_from_index(item_id)

    def iter_data_agents(self) -> Iterator[tuple[int, DataAgent[T]]]:
        """Iterate over the (item id, data agent) tuples."""
        for item_id in range(self.GetItemCount()):
            yield item_id, self.get_data_agent_from_index(item_id)

    # ========== #

    def find_items(
        self, state: int = wx.LIST_STATE_SELECTED
    ) -> list[wx.ListItem]:
        """Return the items with the state."""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append(self.GetItem(item_id))
        return res

    def find_item_ids(self, state: int = wx.LIST_STATE_SELECTED) -> list[int]:
        """Return the ids of the items with the state."""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append(item_id)
        return res

    def find_item_names(self, state: int = wx.LIST_STATE_SELECTED) -> list[str]:
        """Return the names of the items with the state."""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append(self.GetItemText(item_id))
        return res

    def find_data(self, state: int = wx.LIST_STATE_SELECTED) -> list[T]:
        """Return the data objects of the items with the state."""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append(self.get_data_from_index(item_id))
        return res

    def find_data_tuples(
        self, state: int = wx.LIST_STATE_SELECTED
    ) -> list[tuple[int, T]]:
        """Return the (item id, data object) tuples with the state."""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append((item_id, self.get_data_from_index(item_id)))
        return res

    def find_data_agents(
        self, state: int = wx.LIST_STATE_SELECTED
    ) -> list[DataAgent[T]]:
        """Return the data agents of the items with the state."""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append(self.data_agents[item_id])
        return res

    # ========== #

    def get_selection(self) -> int | None:
        """Return the id of the first selected item."""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL, wx.LIST_STATE_SELECTED)
        if item_id != -1:
            return item_id
        return None

    def get_selections(self) -> list[int]:
        """Return the ids of all selected items."""
        return self.find_item_ids()

    def get_selection_name(self) -> str | None:
        """Return the name of the first selected item."""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL, wx.LIST_STATE_SELECTED)
        if item_id != -1:
            return self.GetItemText(item_id)
        return None

    def get_selections_names(self) -> list[str]:
        """Return the names of all selected items."""
        return self.find_item_names()

    def get_selection_data(self) -> T | None:
        """Return the data object of the first selected item."""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL, wx.LIST_STATE_SELECTED)
        if item_id != -1:
            return self.get_data_from_index(item_id)
        return None

    def get_selections_data(self) -> list[T]:
        """Return the data objects of all selected items."""
        return self.find_data()

    def get_selection_data_tuple(self) -> tuple[int, T] | None:
        """Return the first selected (item id, data object) tuple."""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL, wx.LIST_STATE_SELECTED)
        if item_id != -1:
            return (item_id, self.get_data_from_index(item_id))
        return None

    def get_selections_data_tuple(self) -> list[tuple[int, T]]:
        """Return all selected (item id, data object) tuples."""
        return self.find_data_tuples()

    def get_selection_data_agent(self) -> DataAgent[T] | None:
        """Return the data agent of the first selected item."""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL, wx.LIST_STATE_SELECTED)
        if item_id != -1:
            return self.get_data_agent_from_index(item_id)
        return None

    def get_selections_data_agents(self) -> list[DataAgent[T]]:
        """Return the data agents of all selected items."""
        return self.find_data_agents()

    # ========== #

    def select_all(self, mode: bool = True) -> None:
        """Select or deselect all items."""
        state = int(mode and LIST_STATE_SELFOC)
        for item_id in range(self.GetItemCount()):
            self.SetItemState(item_id, state, LIST_STATE_SELFOC)

    def select_by_function(
        self, test_func: Callable[[T], object], mode: bool = True
    ) -> None:
        """Select or deselect the items for which the function returns `True`.

        It is called with the data object of each item.
        """
        state = int(mode and LIST_STATE_SELFOC)
        for item_id, data in self.iter_data():
            if test_func(data):
                self.SetItemState(item_id, state, LIST_STATE_SELFOC)

    def select_names(self, *names: str, col: int = 0) -> None:
        """Select the items with these texts in the column."""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL)
        while item_id != -1:
            mode = int(
                self.GetItemText(item_id, col=col) in names
                and LIST_STATE_SELFOC
            )
            self.SetItemState(item_id, mode, LIST_STATE_SELFOC)
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL)

    def select_data(self, *data: T) -> None:
        """Select the items of the data objects."""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL)
        while item_id != -1:
            mode = int(
                self.get_data_from_index(item_id) in data and LIST_STATE_SELFOC
            )
            self.SetItemState(item_id, mode, LIST_STATE_SELFOC)
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL)

    def select_data_agents(self, *dataagents: DataAgent[T]) -> None:
        """Select the items of the data agents."""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL)
        while item_id != -1:
            mode = int(
                self.get_data_agent_from_index(item_id) in dataagents
                and LIST_STATE_SELFOC
            )
            self.SetItemState(item_id, mode, LIST_STATE_SELFOC)
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL)

    def select_item_from_point(
        self, point: wx.Point, on_item_label: bool = False
    ) -> list[int] | None:
        """Select the item at the point; return the ids of all selected items.

        An item already selected keeps the whole selection. If no item is hit,
        everything is deselected and `None` returned. With ``on_item_label``, an
        unselected item is only hit over its label.
        """
        item_id, _flags = self.HitTest(point)
        # GTK leaves the flags unset below the items
        if item_id == wx.NOT_FOUND:
            self.select_all(False)
            return None

        if not self.IsSelected(item_id):
            if on_item_label:
                text = self.GetItemText(item_id)
                labelwidth = self.GetTextExtent(text).width
                labelwidth += self.get_image_width() + self.FromDIP(4)
                if point[0] > labelwidth:
                    self.select_all(False)
                    return None
            self.select_all(False)
            self.SetItemState(item_id, LIST_STATE_SELFOC, LIST_STATE_SELFOC)
        return self.get_selections()

    def rotate_select_unselect_all(self) -> None:
        """Select all items, or deselect them if all are selected."""
        if self.GetItemCount() == self.GetSelectedItemCount():
            self.select_all(False)
        else:
            self.select_all(True)

    def invert_selection(self) -> None:
        """Invert the selection."""
        for item_id in range(self.GetItemCount()):
            if self.IsSelected(item_id):
                self.SetItemState(item_id, 0, LIST_STATE_SELFOC)
            else:
                self.SetItemState(item_id, LIST_STATE_SELFOC, LIST_STATE_SELFOC)

    def ensure_selection_visible(self, at_top: bool = True) -> None:
        """Scroll to the selection.

        ``at_top`` puts it at the top of the control.
        """
        item_id = self.GetFirstSelected()
        if item_id != -1:
            if at_top:
                self.EnsureVisible(self.GetItemCount() - 1)
            self.EnsureVisible(item_id)

    def post_item_selected_event(self, item_id: int = wx.NOT_FOUND) -> None:
        """Post a :data:`wx.EVT_LIST_ITEM_SELECTED` event for the item.

        :data:`wx.NOT_FOUND` uses the first selected item.
        """
        evt = wx.ListEvent(wx.EVT_LIST_ITEM_SELECTED.typeId, self.GetId())
        evt.SetEventObject(self)
        if item_id is wx.NOT_FOUND:
            item_id = self.GetNextItem(
                -1, wx.LIST_NEXT_ALL, wx.LIST_STATE_SELECTED
            )
        evt.SetIndex(item_id)
        wx.PostEvent(self.GetEventHandler(), evt)

    # ========== #

    def get_all_data(self) -> list[T]:
        """Return all data objects."""
        return [data for item_id, data in self.iter_data()]

    def get_all_data_tuples(self) -> list[tuple[int, T]]:
        """Return all (item id, data object) tuples."""
        return list(self.iter_data())

    def get_all_data_agents(self) -> list[DataAgent[T]]:
        """Return all data agents."""
        return [dataagent for item_id, dataagent in self.iter_data_agents()]

    def get_data_from_index(self, item_id: int) -> T:
        """Return the data object of the item."""
        return self.data_agents[item_id].data

    def get_data_agent_from_index(self, item_id: int) -> DataAgent[T]:
        """Return the data agent of the item."""
        return self.data_agents[item_id]

    def get_item_text_from_data(self, data: T, col: int) -> str:
        """Return the text of the data object in the column."""
        func = self.columns[col].getter
        text = func(data)
        return text

    def get_item_text_from_data_agent(
        self, dataagent: DataAgent[T], col: int
    ) -> str:
        """Return the text of the data agent in the column."""
        func = self.columns[col].getter
        text = func(dataagent.data)
        return text

    # ========== #

    def set_data_to_index(self, item_id: int, data: T) -> None:
        """Set the data object of the item."""
        self.data_agents[item_id].data = data

    def set_data_agent_to_index(
        self, item_id: int, data_agent: DataAgent[T]
    ) -> None:
        """Set the data agent of the item."""
        self.data_agents[item_id] = data_agent

    def get_item_attr(
        self,
        item_id: int,
        fgcolor: ColourSpec | None = None,
        bgcolor: ColourSpec | None = None,
        font: wx.Font | None = None,
    ) -> wx.ItemAttr | None:
        """Return the item attribute with the colours and font."""
        if bgcolor is None and self.alternate_row_colors:
            # Show alternating row colors
            if item_id % 2:
                bgcolor = self.alternate_row_colors[0]
                if bgcolor is None:
                    bgcolor = self.get_default_zebra_color()
            else:
                bgcolor = self.alternate_row_colors[1]

        if fgcolor is None and bgcolor is None and font is None:
            return None
        # Only these properties are used; the repr of a font is its address
        style = font and (
            font.GetWeight(),
            font.GetStyle(),
            font.GetUnderlined(),
        )
        key = repr((fgcolor, bgcolor, style))
        if key not in self.attr:
            self.attr[key] = attr = wx.ItemAttr()
            if fgcolor is not None:
                attr.SetTextColour(fgcolor)
            if bgcolor is not None:
                attr.SetBackgroundColour(bgcolor)
            if font is not None:
                afont = attr.GetFont()
                afont.SetWeight(font.GetWeight())
                afont.SetStyle(font.GetStyle())
                afont.SetUnderlined(font.GetUnderlined())
                attr.SetFont(afont)
        return self.attr[key]

    # ========== #

    def has_image_list(self) -> bool | wx.ImageList:
        """Return a true value if an image list is associated."""
        return (
            self.has_bundle_images
            or self.GetImageList(wx.IMAGE_LIST_NORMAL)
            or self.GetImageList(wx.IMAGE_LIST_SMALL)
        )

    def get_image_width(self) -> int:
        """Return the width of the item images, or 16 if there are none."""
        if self.has_bundle_images:
            return (
                self.__bundle_images[0].GetPreferredLogicalSizeFor(self).width
            )
        imagelist = self.GetImageList(wx.IMAGE_LIST_SMALL)
        if imagelist and imagelist.GetImageCount():
            return imagelist.GetSize(0)[0]
        return self.FromDIP(scaling.icon_size()).width

    def enable_grid_style(self, state: bool = True) -> None:
        """Show or hide the grid lines."""
        style = self.GetWindowStyleFlag()
        gridstyle = wx.LC_HRULES | wx.LC_VRULES
        newstyle = style | gridstyle if state else style & ~gridstyle
        if newstyle != style:
            self.SetWindowStyleFlag(newstyle)

    def get_default_zebra_color(self) -> tuple[int, int, int]:
        """Return the default alternating colour for the system theme.

        It is (247, 247, 247) for black text on a white background, like in
        :class:`wx.dataview.DataViewCtrl`.
        """
        bg = wx.SystemSettings.GetColour(wx.SYS_COLOUR_LISTBOX)
        fg = wx.SystemSettings.GetColour(wx.SYS_COLOUR_LISTBOXTEXT)
        red, green, blue = (
            int(b + (f - b) * 0.03)
            for b, f in zip(bg.Get(False), fg.Get(False), strict=False)
        )
        return red, green, blue

    def enable_zebra_style(
        self,
        state: bool = True,
        color1: ColourSpec | None = None,
        color2: ColourSpec | None = None,
    ) -> None:
        """Show the rows in alternating colours, or not.

        Without colours, the default alternating colours are used.
        """
        if not state:
            self.alternate_row_colors = None
        else:
            self.alternate_row_colors = (color1, color2)

    # ========== #

    def update_list(
        self,
        data: Iterable[T] | None = None,
        filter_func: Callable[[T], object] | None = None,
    ) -> None:
        """Update the whole list, optionally with new data objects.

        Only the data objects for which ``filter_func`` returns `True` are
        shown.
        """
        # Collect objects
        if data is not None:
            if filter_func:
                data = [obj for obj in data if filter_func(obj)]

            # Create maps
            self.DeleteAllItems()
            self.data_agents = []
            for data_id, obj in enumerate(data):
                self.data_agents.append(DataAgent(obj, data_id))
            self.SetItemCount(len(self.data_agents))

        if self.GetItemCount() and self.sort_col is not None:
            # Do sorting to the last state if sorting is enabled
            self.sort_list_items(self.sort_col, self.sort_flags[self.sort_col])
        else:
            self.Refresh()

    # ========== #

    def append_virtual_item(self, dataobj: T, select: bool = True) -> int:
        """Append an item for the data object; return its id."""
        data_id = 0
        if self.data_agents:
            data_id = max(d.id for d in self.data_agents) + 1
        item_id = self.GetItemCount()
        self.data_agents.append(DataAgent(dataobj, data_id))
        self.SetItemCount(item_id + 1)
        if select:
            self.select_all(False)
            self.Select(item_id)
            self.EnsureVisible(item_id)
        return item_id

    def insert_virtual_item(
        self, item_id: int, dataobj: T, select: bool = True
    ) -> int:
        """Insert an item for the data object before the given one."""
        data_id = 0
        if self.data_agents:
            try:
                # Insert properly concerning the natural order, too.
                # And adjust the data id.
                data_id = self.data_agents[item_id].id
                for dataagent in self.data_agents:
                    if dataagent.id >= data_id:
                        dataagent.id += 1
            except IndexError:
                data_id = max(d.id for d in self.data_agents) + 1

        # Insert the data agent concerning the current sort order
        self.data_agents.insert(item_id, DataAgent(dataobj, data_id))
        self.SetItemCount(self.GetItemCount() + 1)
        if select:
            self.select_all(False)
            self.Select(item_id)
            self.EnsureVisible(item_id)
        return item_id

    def delete_virtual_item(self, item_id: int) -> DataAgent[T]:
        """Delete the item from the list; return its data agent."""
        self.DeleteItem(item_id)
        return self.data_agents.pop(item_id)
