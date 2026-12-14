# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains a specified wxPython listctrl implementation which is trimmed in
principle to a virtual report list. It retrieves the data from a underlying
data buffer, that is given when creating/updating the listctrl.
"""

import wx
import wx.lib.newevent

from ablib.ui import scaling

LIST_STATE_SELFOC = wx.LIST_STATE_SELECTED | wx.LIST_STATE_FOCUSED
EVT_LIST_ITEM_STATE_IMG_CHANGED = wx.PyEventBinder(wx.NewEventType(), 1)


class StateImageChangedEvent(wx.PyCommandEvent):
    def __init__(self, win, item_id, state):
        """
        This event class is used to process state image changes when the user
        is clicking on it.
        """
        super().__init__(EVT_LIST_ITEM_STATE_IMG_CHANGED.typeId, win.GetId())
        self.win = win
        self.item_id = item_id
        self.state = state

    def do_post_event(self):
        """Do post this event directly"""
        self.SetEventObject(self.win)
        wx.PostEvent(self.win.GetEventHandler(), self)


# ============================================================================ #


class DataAgent:
    def __init__(self, data, data_id):
        """
        Agent between the user data and the listctrl item. This is mainly
        used module-internally.
        """
        self.data = data

        # The id represents the natural position inside its superordinate
        # object structure. It may have gaps, e.g. after removing virtual items.
        self.id = data_id

        # The check state represented by the position of the current image
        # within the initialized state images of the associated listctrl.
        self.img_state = 0


class Column:
    def __init__(self, label, width, align, getter, sorter=None, image=None):
        """
        Contains columns specific data and provides the item getter and sorter
        functions for the column.
        width = the initial width in dialog units (see 'scaling.dlu'), so it
            follows the system font; negative values are wx flags (e.g.
            wx.LIST_AUTOSIZE_USEHEADER)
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
        self.sorter = sorter
        if self.sorter and not isinstance(self.sorter, (list, tuple)):
            self.sorter = [self.sorter]

        # Represents the image id according the corresponding imagelist of
        # the listctrl. If is None only text is shown.
        self.image = image


# ============================================================================ #


class VListCtrl(wx.ListCtrl):
    def __init__(
        self,
        parent,
        columns,
        pos=wx.DefaultPosition,
        size=wx.DefaultSize,
        style=0,
    ):
        super().__init__(
            parent, -1, pos, size, style=style | wx.LC_REPORT | wx.LC_VIRTUAL
        )
        """
        Extended listctrl implementation. LC_VIRTUAL and LC_REPORT styles are
        set automatically.
        """
        # List of columns [Column, ..] defining the listctrl columns.
        self.columns = columns

        # List of data agents [DataAgent, ..]. It carries the item data in
        # association to the listctrl item. The position within this list
        # represent the item_id (zero-based item position) in the wx.ListCtrl.
        self.data_agents = []

        # List of image-ids to an associated imagelist representing the
        # available data agent image states. This can be used to work with
        # different check states representing by the image.
        self.data_agent_state_images = []

        # Holds extra text attributes dynamical (e.g item colors, ..)
        self.attr = {}

        # True if images were set as bitmap bundles instead of an imagelist
        self.has_bundle_images = False

        # Generate columns
        for i, dataobj in enumerate(self.columns):
            self.InsertColumn(i, dataobj.label, dataobj.align)
            self.SetColumnWidth(i, self.get_default_column_width(i))
            if dataobj.image is not None:
                self.SetColumnImage(i, dataobj.image)

        # Implement alternating row colors (zebra striping)
        self.alternate_row_colors = None

        # Implement sorting
        self.sort_col = None  # if None, sorting is disabled
        self.sort_flags = {}  # saves the last sort flags to its columns
        self.sort_images = []  # image-ids to an associated imagelist

        # Implement column-width automatic
        self.auto_resize_cols = []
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

    def SetSmallImages(self, images):
        """
        Overwrites original wx-method.
        Sets a list of bitmap bundles, which is not visible in GetImageList.
        """
        super().SetSmallImages(images)
        self.has_bundle_images = bool(images)
        self.__bundle_images = list(images)

    def OnGetItemText(self, item_id, col):
        """
        Overwrites original wx-method.
        Returns the item text on demand.
        """
        data = self.get_data_from_index(item_id)
        return self.get_item_text_from_data(data, col)

    def OnGetItemAttr(self, item_id):
        """
        Overwrites original wx-method.
        Returns the item attribute on demand.
        """
        return self.get_item_attr(item_id)

    def OnGetItemImage(self, item_id):
        """
        Overwrites original wx-method.
        Returns the item image on demand.
        """
        if self.data_agent_state_images:
            itemdata = self.data_agents[item_id]
            return self.data_agent_state_images[itemdata.img_state]

    # ========== #

    def __key_down(self, evt):
        """Handles the default keyboard shortcuts"""
        key = evt.GetKeyCode()
        if evt.ControlDown():
            if key == ord("A"):
                if not self.HasFlag(wx.LC_SINGLE_SEL):
                    if evt.ShiftDown():
                        self.select_all(False)
                    else:
                        self.select_all()
        evt.Skip()

    def __mouse_wheel(self, evt):
        """Handles the horizontal scrolling of the list"""
        if evt.ControlDown():
            step = evt.GetWheelRotation()
            self.ScrollList(-step, -1)
        evt.Skip()

    def __left_down(self, evt):
        """Handles the check state switching (via state images)"""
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

    def __size_change(self, evt):
        """Handles the column-width automatic"""
        if self.auto_resize_cols and not self.column_is_dragging:
            wx.CallAfter(self.do_auto_resize)
        evt.Skip()

    def __column_begin_drag(self, evt):
        """Handles the column-width automatic"""
        if self.auto_resize_cols:
            self.column_is_dragging = True
        evt.Skip()

    def __column_end_drag(self, evt):
        """Handles the column-width automatic"""
        if self.auto_resize_cols:
            self.column_is_dragging = False
            wx.CallAfter(self.do_auto_resize)
        evt.Skip()

    def __column_click(self, evt):
        """Handles the item sorting per column"""
        if self.sort_col is not None:
            col = evt.GetColumn()
            reverse = self.sort_flags.setdefault(col, self.sort_col == col)
            if self.sort_col == col:
                reverse = not reverse  # invert the switch
            self.sort_list_items(col, reverse)
        evt.Skip()

    # ========== #
    # Column-width automatic

    def get_default_column_width(self, col):
        """Return the initial column width; Column.width is in dialog units"""
        width = self.columns[col].width
        # Negative values are special wx flags (e.g. wx.LIST_AUTOSIZE)
        return width if width < 0 else scaling.dlu(self, width)

    def do_auto_resize(self):
        """Do auto resize the width of the specified columns"""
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

    def set_auto_resize_columns(self, *cols):
        """
        Set the columns for auto resizing. Negative values are allowed. If no
        column is given auto resizing is disabled.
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

    def column_sort_wrapper(self, dataagent, column_sorter):
        """
        Represents a wrapper for the given column sorter. By default it calls
        the column sorter with the data object of the data agent and if of type
        string or bytes it does return the value in lowercase. Otherwise it
        returns the pure value. This method allows additional sort key
        manipulations on top of the given column sorter.
        """
        data = dataagent.data
        value = column_sorter(data)
        if isinstance(value, (str, bytes)):
            return value.lower()
        else:
            return value

    def set_sort_images(self, img_normal, img_reverse):
        """
        Set the normal and reverse sort image. The images are numbers
        representing the id in the associated imagelist.
        """
        self.sort_images = [img_normal, img_reverse]

    def set_sort_state(self, col, reverse=False):
        """
        Set the sort state to the given column and reverse mode. If column
        is None sorting will be disabled. The reverse mode can be True, False
        or None. If it is None the column is sorted in natural order of the
        referenced data objects.
        """
        if col is None:
            # Reset to default data order
            self.sort_list_items(self.sort_col, reverse=None)
        else:
            self.sort_flags[col] = reverse
        self.sort_col = col

    def sort_list_items(self, col, reverse=False):
        """Sort list items to the given column and reverse mode"""
        prev_col = self.sort_col
        if self.GetItemCount() and col is not None:
            sel_data_agents = set(self.find_data_agents())  # save current sel

            # Used to embed the columnsortwrapper inside a key function as it
            # is expected for python's sorted()
            def _build_keyfunc(column_sorter):
                def keyfunc(key):
                    return self.column_sort_wrapper(key, column_sorter)

                return keyfunc

            # Build sort key functions
            key_functions = []
            if self.columns[col].sorter is None or reverse is None:
                # Prepare for natural sorting based on original object order
                def keyfunc(x):
                    return x.id

                key_functions.append(keyfunc)
            else:
                # Prepare for specific sorting based on the column sorter
                for sorter in reversed(self.columns[col].sorter):
                    key_functions.append(_build_keyfunc(sorter))

            # Do sorting
            agents = self.data_agents
            for keyfunc in key_functions:
                agents = sorted(agents, key=keyfunc, reverse=reverse)
            self.data_agents = agents

            # Update selection
            for i, data_agent in enumerate(self.data_agents):
                mode = data_agent in sel_data_agents and LIST_STATE_SELFOC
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

    def set_item_state_images(self, images):
        """
        Set the item state images. This can be used to work with different
        check states represented by these images.
        """
        self.data_agent_state_images = images

    def get_item_image_state(self, item_id):
        """
        Return the image state to the given item_id. This is the position of
        the current image within the initialized state images.
        """
        return self.data_agents[item_id].img_state

    def set_item_image_state(self, item_id, img_state=0):
        """Set the image state to the given item_id"""
        self.data_agents[item_id].img_state = img_state

    # ========== #

    def iter_data(self):
        """Iterate the list and return tuples of (item_id, data object)"""
        for item_id in range(self.GetItemCount()):
            yield item_id, self.get_data_from_index(item_id)

    def iter_data_agents(self):
        """Iterate the list and return tuples of (item_id, data agent)"""
        for item_id in range(self.GetItemCount()):
            yield item_id, self.get_data_agent_from_index(item_id)

    # ========== #

    def find_items(self, state=wx.LIST_STATE_SELECTED):
        """Return the listctrl items to the given item state"""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append(self.GetItem(item_id))
        return res

    def find_item_ids(self, state=wx.LIST_STATE_SELECTED):
        """Return the item_ids to the given item state"""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append(item_id)
        return res

    def find_item_names(self, state=wx.LIST_STATE_SELECTED):
        """Return the item names to the given item state"""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append(self.GetItemText(item_id))
        return res

    def find_data(self, state=wx.LIST_STATE_SELECTED):
        """Return the data objects to the given item state"""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append(self.get_data_from_index(item_id))
        return res

    def find_data_tuples(self, state=wx.LIST_STATE_SELECTED):
        """Return tuples of (item_id, data object) to the given item state"""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append((item_id, self.get_data_from_index(item_id)))
        return res

    def find_data_agents(self, state=wx.LIST_STATE_SELECTED):
        """Return the data agents to the given item state"""
        res = []
        item_id = -1
        while True:
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL, state)
            if item_id == -1:
                break
            res.append(self.data_agents[item_id])
        return res

    # ========== #

    def get_selection(self):
        """Return the first selected item_id"""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL, wx.LIST_STATE_SELECTED)
        if item_id != -1:
            return item_id

    def get_selections(self):
        """Return all selected item_ids"""
        return self.find_item_ids()

    def get_selection_name(self):
        """Return the first selected item name"""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL, wx.LIST_STATE_SELECTED)
        if item_id != -1:
            return self.GetItemText(item_id)

    def get_selections_names(self):
        """Return all selected item names"""
        return self.find_item_names()

    def get_selection_data(self):
        """Return the first selected item data object"""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL, wx.LIST_STATE_SELECTED)
        if item_id != -1:
            return self.get_data_from_index(item_id)

    def get_selections_data(self):
        """Return all selected item data objects"""
        return self.find_data()

    def get_selection_data_tuple(self):
        """Return the first selected tuple of (item_id, data object)"""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL, wx.LIST_STATE_SELECTED)
        if item_id != -1:
            return (item_id, self.get_data_from_index(item_id))

    def get_selections_data_tuple(self):
        """Return all selected tuples of (item_id, data object)"""
        return self.find_data_tuples()

    def get_selection_data_agent(self):
        """Return the first selected tuple of (item_id, data agent)"""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL, wx.LIST_STATE_SELECTED)
        if item_id != -1:
            return self.get_data_agent_from_index(item_id)

    def get_selections_data_agents(self):
        """Return all selected tuples of (item_id, data agent)"""
        return self.find_data_agents()

    # ========== #

    def select_all(self, mode=True):
        """Dependent on the given mode select or deselect all"""
        mode = mode and LIST_STATE_SELFOC
        for item_id in range(self.GetItemCount()):
            self.SetItemState(item_id, mode, LIST_STATE_SELFOC)

    def select_by_function(self, test_func, mode=True):
        """
        Select items by the given function. The function takes the data object
        as first argument and selects the corrosponding item if the function
        returns True.
        """
        mode = mode and LIST_STATE_SELFOC
        for item_id, data in self.iter_data():
            if test_func(data):
                self.SetItemState(item_id, mode, LIST_STATE_SELFOC)

    def select_names(self, *names, col=0):
        """Select the items having the given names"""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL)
        while item_id != -1:
            mode = (
                self.GetItemText(item_id, col=col) in names
                and LIST_STATE_SELFOC
            )
            self.SetItemState(item_id, mode, LIST_STATE_SELFOC)
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL)

    def select_data(self, *data):
        """Select the items having the given data"""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL)
        while item_id != -1:
            mode = (
                self.get_data_from_index(item_id) in data and LIST_STATE_SELFOC
            )
            self.SetItemState(item_id, mode, LIST_STATE_SELFOC)
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL)

    def select_data_agents(self, *dataagents):
        """Select the items having the given data agents"""
        item_id = self.GetNextItem(-1, wx.LIST_NEXT_ALL)
        while item_id != -1:
            mode = (
                self.get_data_agent_from_index(item_id) in dataagents
                and LIST_STATE_SELFOC
            )
            self.SetItemState(item_id, mode, LIST_STATE_SELFOC)
            item_id = self.GetNextItem(item_id, wx.LIST_NEXT_ALL)

    def select_item_from_point(self, point, on_item_label=False):
        """
        Select the item on the given window point. If on_item_label is True the
        item is only selected if the point is over the label. It returns all
        currently selected item_ids after performing this operation or None
        if there is no item on this point.
        """
        item_id, flags = self.HitTest(point)
        if flags & wx.LIST_HITTEST_NOWHERE:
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

    def rotate_select_unselect_all(self):
        """Rotate select all and unselect all"""
        if self.GetItemCount() == self.GetSelectedItemCount():
            self.select_all(False)
        else:
            self.select_all(True)

    def invert_selection(self):
        """Invert the current selection"""
        for item_id in range(self.GetItemCount()):
            if self.IsSelected(item_id):
                self.SetItemState(item_id, 0, LIST_STATE_SELFOC)
            else:
                self.SetItemState(item_id, LIST_STATE_SELFOC, LIST_STATE_SELFOC)

    def ensure_selection_visible(self, ontop=True):
        """
        Ensure the current selection is visible. If ontop is True the
        selection is justified on top of the control.
        """
        item_id = self.GetFirstSelected()
        if item_id != -1:
            if ontop:
                self.EnsureVisible(self.GetItemCount() - 1)
            self.EnsureVisible(item_id)

    def post_item_selected_event(self, item_id=wx.NOT_FOUND):
        """
        Generates a wx.EVT_LIST_ITEM_SELECTED event and post it directly.
        If the given item_id == wx.NOT_FOUND it tries to find an already
        selected item and post the first founded.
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

    def get_all_data(self):
        """Return all data objects"""
        return [data for item_id, data in self.iter_data()]

    def get_all_data_tuples(self):
        """Return all tuples of (item_id, data object)"""
        return list(self.iter_data())

    def get_all_data_agents(self):
        """Return all tuples of (item_id, data agent)"""
        return [dataagent for item_id, dataagent in self.iter_data_agents()]

    def get_data_from_index(self, item_id):
        """Return the linked data object to the given item_id"""
        return self.data_agents[item_id].data

    def get_data_agent_from_index(self, item_id):
        """Return the linked data agent to the given item_id"""
        return self.data_agents[item_id]

    def get_item_text_from_data(self, data, col):
        """Return the item text from the data object to the given column"""
        func = self.columns[col].getter
        text = func(data)
        return text

    def get_item_text_from_data_agent(self, dataagent, col):
        """Return the item text from the data agent to the given column"""
        func = self.columns[col].getter
        text = func(dataagent.data)
        return text

    # ========== #

    def set_data_to_index(self, item_id, data):
        """Set/update the data object to the given item_id"""
        self.data_agents[item_id].data = data

    def set_data_agent_to_index(self, item_id, data_agent):
        """Set/update the data agent to the given item_id"""
        self.data_agents[item_id] = data_agent

    def get_item_attr(self, item_id, fgcolor=None, bgcolor=None, font=None):
        """
        Return the item attribute to the given arguments. It stores the
        attributes dynamically and avoids to create the same attribute always
        again.
        """
        if bgcolor is None and self.alternate_row_colors:
            # Show alternating row colors
            if item_id % 2:
                bgcolor = self.alternate_row_colors[0]
                if bgcolor is None:
                    bgcolor = self.get_default_zebra_color()
            else:
                bgcolor = self.alternate_row_colors[1]

        if fgcolor is None and bgcolor is None and font is None:
            return
        key = repr((fgcolor, bgcolor, font))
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

    def has_image_list(self):
        """Returns True if there is an imagelist associated"""
        return (
            self.has_bundle_images
            or self.GetImageList(wx.IMAGE_LIST_NORMAL)
            or self.GetImageList(wx.IMAGE_LIST_SMALL)
        )

    def get_image_width(self):
        """Returns the width of the item images or 16 if there are none"""
        if self.has_bundle_images:
            return (
                self.__bundle_images[0].GetPreferredLogicalSizeFor(self).width
            )
        imagelist = self.GetImageList(wx.IMAGE_LIST_SMALL)
        if imagelist and imagelist.GetImageCount():
            return imagelist.GetSize(0)[0]
        return self.FromDIP(scaling.icon_size()).width

    def enable_grid_style(self, state=True):
        """Show a grid styled list if state is True"""
        style = self.GetWindowStyleFlag()
        gridstyle = wx.LC_HRULES | wx.LC_VRULES
        if state:
            if not self.HasFlag(gridstyle):
                style = style | gridstyle
                self.SetWindowStyleFlag(style)
        elif self.HasFlag(gridstyle):
            self.ToggleWindowStyle(gridstyle)

    def get_default_zebra_color(self):
        """
        Return the default alternating color according the current system
        theme. It is (247, 247, 247) for black text on a white background, like
        in wx.dataview.DataViewCtrl.
        """
        bg = wx.SystemSettings.GetColour(wx.SYS_COLOUR_LISTBOX)
        fg = wx.SystemSettings.GetColour(wx.SYS_COLOUR_LISTBOXTEXT)
        return tuple(
            int(b + (f - b) * 0.03)
            for b, f in zip(bg.Get(False), fg.Get(False))
        )

    def enable_zebra_style(self, state=True, color1=None, color2=None):
        """
        Show a zebra styled list if state is True. If no specific colors are
        given default alternating colors are set.
        """
        if not state:
            self.alternate_row_colors = None
        else:
            self.alternate_row_colors = (color1, color2)

    # ========== #

    def update_list(self, data=None, filter_func=None):
        """
        Update the whole list and set the underlying data objects. The filter
        function can be used to filter the given data before setting it.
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

    def append_virtual_item(self, dataobj, select=True):
        """
        Append a new item referenced to the given data object and select it
        if this flag is True.
        """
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

    def insert_virtual_item(self, item_id, dataobj, select=True):
        """
        Insert a new item at the given item index and referenced to the given
        data object. Select it if this flag is True.
        """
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

    def delete_virtual_item(self, item_id):
        """
        Delete the given item_id from the list and dereference the
        data object.
        """
        self.DeleteItem(item_id)
        return self.data_agents.pop(item_id)
