"""Shows a replace dialog with four buttons."""

from collections.abc import Sequence

import wx

from ablib.etc import _  # init gettext translation
from ablib.img.wxbmp import BitmapPanel
from ablib.ui import top_window


class ReplDialog(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window | None,
        title: str,
        size: wx.Size | tuple[int, int] = wx.DefaultSize,
        msg: str = "",
        buttontext: Sequence[str] = (),
    ) -> None:
        """Create the replace dialog.

        :param parent: Parent window.
        :param title: Dialog title.
        :param size: Size of the dialog.
        :param msg: Message shown in the text box.
        :param buttontext: List of four button texts.
        """
        super().__init__(
            parent,
            -1,
            title,
            (-1, -1),
            size,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.SetIcon(top_window().GetIcon())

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

    def set_message(self, msg: str = "") -> None:
        """Set a new Message."""
        self.st1.SetLabel(msg)
        self.st1.Refresh()

    def replace(self, evt: wx.CommandEvent) -> None:
        """The function to the first button. Return wx.ID_YES."""
        self.close_window(wx.ID_YES)

    def replace_all(self, evt: wx.CommandEvent) -> None:
        """The function to the second button. Return wx.ID_YESTOALL."""
        self.close_window(wx.ID_YESTOALL)

    def replace_not(self, evt: wx.CommandEvent) -> None:
        """The function to the third button. Return wx.ID_NO."""
        self.close_window(wx.ID_NO)

    def replace_nothing(self, evt: wx.CommandEvent) -> None:
        """The function to the fourth button. Return wx.ID_NOTOALL."""
        self.close_window(wx.ID_NOTOALL)

    def cancel(self, evt: wx.CloseEvent) -> None:
        """The function to the close button. Return wx.ID_CANCEL."""
        self.close_window(wx.ID_CANCEL)

    def close_window(self, state: int) -> None:
        """The function to end the dialog."""
        if self.parent and self.IsModal():
            self.EndModal(state)
        else:
            self.SetReturnCode(state)
            self.Destroy()
