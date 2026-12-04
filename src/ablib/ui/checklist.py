# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
A check list with native checkboxes, which are scaled with the system. It
offers the methods of wx.CheckListBox and sends wx.EVT_CHECKLISTBOX events.
"""

import wx


class CheckList(wx.ListCtrl):
    def __init__(self, parent, id=-1, choices=[], style=0):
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

    def GetCount(self):
        """Like wx.CheckListBox"""
        return self.GetItemCount()

    def GetString(self, index):
        """Like wx.CheckListBox"""
        return self.GetItemText(index)

    def Check(self, index, check=True):
        """Like wx.CheckListBox; doesn't send an event"""
        self.SetEvtHandlerEnabled(False)
        self.CheckItem(index, bool(check))
        self.SetEvtHandlerEnabled(True)

    def IsChecked(self, index):
        """Like wx.CheckListBox"""
        return self.IsItemChecked(index)

    def GetCheckedItems(self):
        """Like wx.CheckListBox"""
        return [i for i in range(self.GetCount()) if self.IsChecked(i)]

    def GetCheckedStrings(self):
        """Like wx.CheckListBox"""
        return [self.GetString(i) for i in self.GetCheckedItems()]

    def SetCheckedItems(self, indexes):
        """Like wx.CheckListBox"""
        for i in range(self.GetCount()):
            self.Check(i, i in indexes)

    # ========== #

    def size_change(self, evt):
        evt.Skip()
        self.SetColumnWidth(0, self.GetClientSize().width)

    def item_checked(self, evt):
        newevt = wx.CommandEvent(wx.wxEVT_CHECKLISTBOX, self.GetId())
        newevt.SetEventObject(self)
        newevt.SetInt(evt.GetIndex())
        wx.PostEvent(self.GetEventHandler(), newevt)

    def key_down(self, evt):
        index = evt.GetIndex()
        if evt.GetKeyCode() == wx.WXK_SPACE and index >= 0:
            self.CheckItem(index, not self.IsChecked(index))
        else:
            evt.Skip()

    # ========== #

    def get_item_window(self):
        """Return the window, which receives the mouse events of the items"""
        return self.GetMainWindow() or self
