"""Check list with native checkboxes scaled with the system.

It offers the methods of wx.CheckListBox and sends wx.EVT_CHECKLISTBOX events.
"""

from collections.abc import Container, Iterable

import wx


class CheckList(wx.ListCtrl):
    def __init__(
        self,
        parent: wx.Window,
        id: int = -1,
        choices: Iterable[object] = (),
        style: int = 0,
    ) -> None:
        super().__init__(
            parent,
            id,
            style=wx.LC_REPORT | wx.LC_NO_HEADER | wx.LC_SINGLE_SEL | style,
        )
        self.EnableCheckBoxes(True)
        self.AppendColumn("")
        for text in choices:
            self.InsertItem(self.GetItemCount(), str(text))

        # Events
        self.Bind(wx.EVT_SIZE, self.size_change)
        self.Bind(wx.EVT_LIST_ITEM_CHECKED, self.item_checked)
        self.Bind(wx.EVT_LIST_ITEM_UNCHECKED, self.item_checked)
        self.Bind(wx.EVT_LIST_KEY_DOWN, self.key_down)

    # ========== #

    def get_count(self) -> int:
        """Like wx.CheckListBox."""
        return self.GetItemCount()

    def get_string(self, index: int) -> str:
        """Like wx.CheckListBox."""
        return self.GetItemText(index)

    def check(self, index: int, check: bool = True) -> None:
        """Like wx.CheckListBox; doesn't send an event."""
        self.SetEvtHandlerEnabled(False)
        self.CheckItem(index, bool(check))
        self.SetEvtHandlerEnabled(True)

    def is_checked(self, index: int) -> bool:
        """Like wx.CheckListBox."""
        return self.IsItemChecked(index)

    def get_checked_items(self) -> list[int]:
        """Like wx.CheckListBox."""
        return [i for i in range(self.get_count()) if self.is_checked(i)]

    def get_checked_strings(self) -> list[str]:
        """Like wx.CheckListBox."""
        return [self.get_string(i) for i in self.get_checked_items()]

    def set_checked_items(self, indexes: Container[int]) -> None:
        """Like wx.CheckListBox."""
        for i in range(self.get_count()):
            self.check(i, i in indexes)

    # ========== #

    def size_change(self, evt: wx.SizeEvent) -> None:
        evt.Skip()
        self.SetColumnWidth(0, self.GetClientSize().width)

    def item_checked(self, evt: wx.ListEvent) -> None:
        newevt = wx.CommandEvent(wx.wxEVT_CHECKLISTBOX, self.GetId())
        newevt.SetEventObject(self)
        newevt.SetInt(evt.GetIndex())
        wx.PostEvent(self.GetEventHandler(), newevt)

    def key_down(self, evt: wx.ListEvent) -> None:
        index = evt.GetIndex()
        if evt.GetKeyCode() == wx.WXK_SPACE and index >= 0:
            self.CheckItem(index, not self.is_checked(index))
        else:
            evt.Skip()

    # ========== #

    def get_item_window(self) -> wx.Window:
        """Return the window, which receives the mouse events of the items."""
        return self.GetMainWindow() or self
