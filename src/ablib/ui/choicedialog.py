# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Shows an dialog to show and select string choices. Takes also int-objects or
other types, that can be present as strings. ChoiceDialog.get_selection_objects
returns the objects themselves.
"""

import wx

from ablib.etc import _  # init gettext translation
from ablib.ui import scaling


class ChoiceDialog(wx.Dialog):
    def __init__(
        self,
        parent,
        title,
        text="",
        choices=[],
        pos=(-1, -1),
        size=(-1, -1),
        style=0,
    ):
        """
        parent = parent window
        title = dialog title
        text = text to show above the choice if it was given
        choices = list of strings or string representable objects
        pos = position for the dialog
        size = size for the dialog in dialog units
        style = dialog style
        """
        super().__init__(
            parent,
            -1,
            title,
            pos,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | style,
        )
        self.SetSize(scaling.dlu(self, size))
        self.SetIcon(wx.GetApp().GetTopWindow().GetIcon())

        self.parent = parent
        self.choices = choices

        # Create widgets
        choices = list(map(str, self.choices))
        if text:
            self.st1 = wx.StaticText(self, -1, text)
        self.lb1 = wx.ListBox(
            self, -1, choices=choices, style=wx.LB_EXTENDED | wx.LB_HSCROLL
        )
        self.Bind(wx.EVT_LISTBOX_DCLICK, self.commit, self.lb1)

        # Ok and cancel buttons
        self.btn_ok = wx.Button(self, wx.ID_OK, _("Ok"))
        self.btn_close = wx.Button(self, wx.ID_CANCEL, _("Cancel"))

        # Another events
        self.Bind(wx.EVT_CLOSE, self.close_window)
        self.Bind(wx.EVT_BUTTON, self.commit, self.btn_ok)
        self.Bind(wx.EVT_BUTTON, self.close_window, self.btn_close)

        # Sizing
        sizer = wx.BoxSizer(wx.VERTICAL)
        if text:
            sizer.Add(self.st1, 0, wx.EXPAND | wx.ALL, 5)
        sizer.Add(self.lb1, 1, wx.EXPAND | wx.ALL, 5)

        sizer2 = wx.BoxSizer(wx.HORIZONTAL)
        sizer2.Add(self.btn_ok, 1, wx.ALL, 5)
        sizer2.Add(self.btn_close, 1, wx.ALL, 5)

        sizer3 = wx.BoxSizer(wx.VERTICAL)
        sizer3.Add(sizer, 1, wx.EXPAND, 10)
        sizer3.Add(sizer2, 0, wx.ALIGN_RIGHT | wx.ALL, 5)

        self.SetAutoLayout(True)
        self.SetSizer(sizer3)
        self.Layout()

        # Set best width
        w = self.GetBestSize().width
        if w > self.GetSize().width:
            self.SetSize((w, -1))

    # ========== #

    def set_selection(self, items):
        """Set a list of selection ids"""
        for i in items:
            self.lb1.Select(i)

    def get_selection(self):
        """Returns a list of selection ids"""
        return self.lb1.GetSelections()

    def get_selection_objects(self):
        """Returns a list of selected objects"""
        sels = self.lb1.GetSelections()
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


if __name__ == "__main__":
    # Test
    choices = ["Neu.txt", "asds.txt", "Alt.txt", "ffff.txt", "rtrtrt.txt"]

    class MyApp(wx.App):
        def OnInit(self):
            """Overwrites original wx-method"""
            dialog = ChoiceDialog(None, "Show data...", "Choices:", choices)
            dialog.Show(True)
            self.SetTopWindow(dialog)
            dialog.set_selection([1, 3])
            return True

    app = MyApp(redirect=False)
    app.MainLoop()
