# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Shows a replace dialog with four buttons.
"""

import wx

from ablib.etc import _  # init gettext translation


class ReplDialog(wx.Dialog):
    def __init__(
        self, parent, title, size=wx.DefaultSize, msg="", buttontext=[]
    ):
        """
        parent = parent window
        title = dialog title
        size = size for the dialog
        msg = meassage to show on the textbox
        buttontext = list with four strings to set the button texts
        """
        super().__init__(
            parent,
            -1,
            title,
            (-1, -1),
            size,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.SetIcon(wx.GetApp().GetTopWindow().GetIcon())

        #
        self.parent = parent

        # Variables
        self.msg = msg
        self.btn_text = buttontext or [
            _("Yes"),
            _("Yes to All"),
            _("No"),
            _("No to All"),
        ]

        # Bitmap and msg
        self.bmp_panel = BitmapPanel(self, wx.ART_QUESTION)
        self.st1 = wx.StaticText(self, -1, self.msg, style=wx.ALIGN_LEFT)
        self.line = wx.StaticLine(self, -1, style=wx.LI_HORIZONTAL)

        # Buttons
        self.btn1 = wx.Button(self, -1, self.btn_text[0])
        self.btn2 = wx.Button(self, -1, self.btn_text[1])
        self.btn3 = wx.Button(self, -1, self.btn_text[2])
        self.btn4 = wx.Button(self, -1, self.btn_text[3])

        # Events
        self.Bind(wx.EVT_CLOSE, self.cancel)
        self.Bind(wx.EVT_BUTTON, self.replace, self.btn1)
        self.Bind(wx.EVT_BUTTON, self.replace_all, self.btn2)
        self.Bind(wx.EVT_BUTTON, self.replace_not, self.btn3)
        self.Bind(wx.EVT_BUTTON, self.replace_nothing, self.btn4)

        # Sizing
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.bmp_panel, 0, wx.EXPAND | wx.RIGHT, 15)
        sizer.Add(self.st1, 1, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 5)

        sizer2 = wx.BoxSizer(wx.HORIZONTAL)
        sizer2.Add(self.btn1, 0, wx.EXPAND | wx.ALL, 5)
        sizer2.Add(self.btn2, 0, wx.EXPAND | wx.ALL, 5)
        sizer2.Add(self.btn3, 0, wx.EXPAND | wx.ALL, 5)
        sizer2.Add(self.btn4, 0, wx.EXPAND | wx.ALL, 5)

        sizer3 = wx.BoxSizer(wx.VERTICAL)
        sizer3.Add(sizer, 1, wx.EXPAND | wx.ALL, 5)
        sizer3.Add(self.line, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
        sizer3.Add(sizer2, 0, wx.ALIGN_CENTER | wx.ALL, 5)

        self.SetAutoLayout(True)
        if size == wx.DefaultSize:
            self.SetSizerAndFit(sizer3)
        else:
            self.SetSizer(sizer3)
        self.Layout()

    # ========== #

    def set_message(self, msg=""):
        """Set a new Message"""
        self.st1.SetLabel(msg)
        self.st1.Refresh()

    def replace(self, evt):
        """The function to the first button. Return wx.ID_YES"""
        self.close_window(wx.ID_YES)

    def replace_all(self, evt):
        """The function to the second button. Return wx.ID_YESTOALL"""
        self.close_window(wx.ID_YESTOALL)

    def replace_not(self, evt):
        """The function to the third button. Return wx.ID_NO"""
        self.close_window(wx.ID_NO)

    def replace_nothing(self, evt):
        """The function to the fourth button. Return wx.ID_NOTOALL"""
        self.close_window(wx.ID_NOTOALL)

    def cancel(self, evt):
        """The function to the close button. Return wx.ID_CANCEL"""
        self.close_window(wx.ID_CANCEL)

    def close_window(self, state):
        """The function to end the dialog"""
        if self.parent and self.IsModal():
            self.EndModal(state)
        else:
            self.SetReturnCode(state)
            self.Destroy()


class BitmapPanel(wx.Panel):
    def __init__(self, parent, style):
        """Bitmap to show on replace dialog"""
        super().__init__(parent, -1)

        bmp = wx.ArtProvider.GetBitmap(
            style, wx.ART_OTHER, self.FromDIP(wx.Size(32, 32))
        )
        self.bmp1 = wx.StaticBitmap(
            self, -1, bmp, (-1, -1), (bmp.GetWidth(), bmp.GetHeight())
        )

        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.bmp1, 0, wx.EXPAND | wx.ALL, 3)
