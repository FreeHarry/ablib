# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Shows an dialog to show and check strings. Takes also int-objects or other
types, that can be present as strings. CheckDialog.get_selection_objects returns
the objects themselves.
"""

import fnmatch

import wx

from ablib.etc import _  # init gettext translation
from ablib.ui import scaling
from ablib.ui.checklist import CheckList


def get_optimize_filterstr(filterstr):
    """Returns an filterstr, optimized with added wildcards on demand"""
    if filterstr and "?" not in filterstr and "*" not in filterstr:
        return "*{}*".format(filterstr)
    return filterstr


class CheckDialog(wx.Dialog):
    def __init__(
        self,
        parent,
        title,
        text,
        choices=[],
        pos=(-1, -1),
        size=(-1, -1),
        style=0,
    ):
        """
        parent = parent window
        title = dialog title
        text = text to show above the checkboxes
        choices = list of strings or string representable objects
        pos = position for the dialog
        size = size for the dialog
        style = dialog style
        """
        super().__init__(
            parent,
            -1,
            title,
            pos,
            size,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | style,
        )
        self.SetIcon(wx.GetApp().GetTopWindow().GetIcon())

        self.parent = parent
        self.choices = choices
        self.choices_len = len(choices)

        # Create widgets
        choices = list(map(str, self.choices))
        self.st1 = wx.StaticText(self, -1, text)
        self.lcb1 = CheckList(self, -1, choices=choices)
        self.lcb1.Bind(wx.EVT_CHECKLISTBOX, self.check_list_box)

        self.cb1 = wx.CheckBox(self, -1, "0|0", style=wx.CHK_3STATE)
        self.cb1.Bind(wx.EVT_CHECKBOX, self.check_box)

        self.line1 = wx.StaticLine(
            self, -1, size=self.FromDIP(wx.Size(1, 20)), style=wx.LI_HORIZONTAL
        )
        self.sc1 = wx.SearchCtrl(self, -1, style=wx.TE_PROCESS_ENTER)
        self.sc1.Bind(wx.EVT_SEARCH, self.select_hits)

        self.btn_add = wx.Button(self, -1, style=wx.BU_EXACTFIT)
        self.btn_add.SetBitmap(
            wx.ArtProvider.GetBitmapBundle(
                wx.ART_PLUS, wx.ART_BUTTON, scaling.icon_size()
            )
        )
        self.btn_add.SetToolTip(_("Select hits"))
        self.Bind(wx.EVT_BUTTON, self.select_hits, self.btn_add)

        self.btn_sub = wx.Button(self, -1, style=wx.BU_EXACTFIT)
        self.btn_sub.SetBitmap(
            wx.ArtProvider.GetBitmapBundle(
                wx.ART_MINUS, wx.ART_BUTTON, scaling.icon_size()
            )
        )
        self.Bind(wx.EVT_BUTTON, self.unselect_hits, self.btn_sub)
        self.btn_sub.SetToolTip(_("Unselect hits"))
        # Exact fit is too narrow for the padding of some GTK themes
        for btn in (self.btn_add, self.btn_sub):
            size = btn.GetBestSize()
            btn.SetMinSize(wx.Size(max(size.width, size.height), -1))

        # Ok and cancel buttons
        self.btn_ok = wx.Button(self, wx.ID_OK, _("Ok"))
        self.btn_close = wx.Button(self, wx.ID_CANCEL, _("Cancel"))

        # Another events
        self.Bind(wx.EVT_CLOSE, self.close_window)
        self.Bind(wx.EVT_BUTTON, self.commit, self.btn_ok)
        self.Bind(wx.EVT_BUTTON, self.close_window, self.btn_close)

        # Sizing
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.cb1, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 5)
        sizer.Add(
            self.line1, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 5
        )
        sizer.Add(self.sc1, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 5)
        sizer.Add(
            self.btn_add, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 1
        )
        sizer.Add(self.btn_sub, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)

        sizer2 = wx.BoxSizer(wx.VERTICAL)
        sizer2.Add(self.st1, 0, wx.EXPAND | wx.LEFT | wx.TOP | wx.RIGHT, 5)
        sizer2.Add(self.lcb1, 1, wx.EXPAND | wx.ALL, 5)
        sizer2.Add(sizer, 0, wx.EXPAND | wx.ALL, 2)
        sizer2.Add(wx.StaticLine(self, -1), 0, wx.EXPAND | wx.ALL, 5)

        sizer3 = wx.BoxSizer(wx.HORIZONTAL)
        sizer3.Add(self.btn_ok, 1, wx.ALL, 5)
        sizer3.Add(self.btn_close, 1, wx.ALL, 5)

        sizer4 = wx.BoxSizer(wx.VERTICAL)
        sizer4.Add(sizer2, 1, wx.EXPAND, 10)
        sizer4.Add(sizer3, 0, wx.ALIGN_RIGHT | wx.ALL, 5)

        self.SetAutoLayout(True)
        self.SetSizer(sizer4)
        self.Layout()

        # Set best width, but at most half of the screen width
        display = wx.Display.GetFromWindow(self)
        area = wx.Display(max(display, 0)).GetClientArea()
        w = min(self.GetBestSize().width, area.width // 2)
        if w > self.GetSize().width:
            self.SetSize((w, -1))

        wx.CallAfter(self.sc1.SetFocus)

    # ========== #

    def check_list_box(self, evt=None):
        sel = self.lcb1.GetCheckedItems()
        if not sel:
            self.cb1.Set3StateValue(wx.CHK_UNCHECKED)
        elif len(sel) == self.choices_len:
            self.cb1.Set3StateValue(wx.CHK_CHECKED)
        else:
            self.cb1.Set3StateValue(wx.CHK_UNDETERMINED)
        evt and evt.Skip()
        wx.CallAfter(self.set_check_box_text)

    def check_box(self, evt):
        evt.Skip()
        for i in range(self.choices_len):
            self.lcb1.Check(i, evt.IsChecked())
        wx.CallAfter(self.set_check_box_text)

    def select_hits(self, evt):
        evt.Skip()
        filterstr = get_optimize_filterstr(self.sc1.GetValue())
        self.select_to_pattern(filterstr, True)

    def unselect_hits(self, evt):
        evt.Skip()
        filterstr = get_optimize_filterstr(self.sc1.GetValue())
        self.select_to_pattern(filterstr, False)

    def set_check_box_text(self):
        all_items = self.choices_len
        sel_items = len(self.lcb1.GetCheckedStrings())
        self.cb1.SetLabel("{}|{}".format(sel_items, all_items))
        self.Layout()

    # ========== #

    def select_to_pattern(self, pattern, state=True):
        """(Un)select all matching items in list to given pattern"""
        if pattern:
            for index, s in enumerate(self.choices):
                if fnmatch.fnmatch(str(s), pattern):
                    self.lcb1.Check(index, state)
            self.check_list_box()

    def set_selection(self, items):
        """Set a list of check ids"""
        self.lcb1.SetCheckedItems(items)
        self.check_list_box()

    def get_selection(self):
        """Returns a list of check ids"""
        return self.lcb1.GetCheckedItems()

    def get_selection_objects(self):
        """Returns a list of checked objects"""
        sels = self.lcb1.GetCheckedItems()
        selstrings = []
        for sel in sels:
            selstrings.append(self.choices[sel])
        return selstrings

    def commit(self, evt):
        """The function to the Ok button"""
        self.close_window(evt, wx.ID_OK)

    def close_window(self, evt, return_id=None):
        """The function to the close button"""
        if self.parent and self.IsModal():
            if return_id is None:
                self.EndModal(evt.GetId())
            else:
                self.EndModal(return_id)
        else:
            self.Destroy()
