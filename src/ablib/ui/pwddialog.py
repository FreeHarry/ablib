"""Shows an password dialog."""

import wx

from ablib.etc import _  # init gettext translation
from ablib.ui import imglib, scaling, top_window


class PwdField(wx.Panel):
    def __init__(
        self,
        parent: wx.Window,
        password: str = "",
        show_pwd: bool = False,
        size: wx.Size | tuple[int, int] = wx.DefaultSize,
    ) -> None:
        """Initialise a password field panel.

        :param parent: Parent window.
        :param password: Password.
        :param show_pwd: Show the password initially.
        :param size: Size of the panel.
        """
        super().__init__(
            parent,
            -1,
            size=size,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )

        # The first control hide the pwd, the second shows it
        self.pwd_view1 = wx.TextCtrl(
            self, -1, password, style=wx.TE_PASSWORD | wx.TE_PROCESS_ENTER
        )
        self.pwd_view1.Show(not show_pwd)
        self.pwd_view2 = wx.TextCtrl(
            self, -1, password, style=wx.TE_RICH2 | wx.TE_PROCESS_ENTER
        )
        self.pwd_view2.Show(show_pwd)

        self.show_pwd_btn = wx.ToggleButton(self, -1, style=wx.BU_EXACTFIT)
        self.show_pwd_btn.SetBitmap(imglib.bundle("show-password"))
        self.show_pwd_btn.SetValue(not show_pwd)
        self.show_pwd_btn.SetToolTip(_("Show/hide password"))
        # Exact fit is too narrow for the padding of some GTK themes
        btn_size = self.show_pwd_btn.GetBestSize()
        self.show_pwd_btn.SetMinSize(
            wx.Size(max(btn_size.width, btn_size.height), -1)
        )
        self.Bind(wx.EVT_TOGGLEBUTTON, self.show_pwd, self.show_pwd_btn)

        # Sizing
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.pwd_view1, 1, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 0)
        sizer.Add(self.pwd_view2, 1, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 0)
        sizer.Add(self.show_pwd_btn, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 2)

        self.SetAutoLayout(True)
        self.SetSizer(sizer)
        # Unset (-1) parts get the best size instead of the tiny default
        self.SetInitialSize(size)
        self.Layout()
        wx.CallAfter(self.pwd_view1.SetInsertionPointEnd)

    def show_pwd(self, evt: wx.CommandEvent) -> None:
        state = evt.IsChecked()
        if state:
            insertp = self.pwd_view2.GetInsertionPoint()
            self.pwd_view2.Show(False)
            self.pwd_view1.Show(True)
            self.pwd_view1.SetValue(self.pwd_view2.GetValue())
            self.pwd_view1.SetInsertionPoint(insertp)
            wx.CallAfter(self.pwd_view1.SetFocus)
        else:
            insertp = self.pwd_view1.GetInsertionPoint()
            self.pwd_view1.Show(False)
            self.pwd_view2.Show(True)
            self.pwd_view2.SetValue(self.pwd_view1.GetValue())
            self.pwd_view2.SetInsertionPoint(insertp)
            self.pwd_view2.Update()
            wx.CallAfter(self.pwd_view2.SetFocus)
        self.Layout()
        self.Refresh()
        evt.Skip()

    def set_password(self, password: str = "") -> None:
        """Set the password."""
        self.pwd_view1.SetValue(password)
        self.pwd_view2.SetValue(password)

    def get_password(self) -> str:
        """Get the password."""
        if self.pwd_view1.IsShown():
            return self.pwd_view1.GetValue()
        return self.pwd_view2.GetValue()


class PwdDialog(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window | None,
        title: str,
        password: str = "",
        message: str = "",
        pos: wx.Point | tuple[int, int] = wx.DefaultPosition,
        size: wx.Size | tuple[int, int] = wx.DefaultSize,
        style: int = wx.DEFAULT_DIALOG_STYLE,
    ) -> None:
        """Show a password dialog.

        :param parent: Parent window.
        :param title: Dialog title.
        :param password: Password.
        :param message: Message above the input control.
        :param pos: Position of the dialog.
        :param size: Size of the dialog.
        :param style: Window style flags.
        """

        super().__init__(parent, -1, title, pos, size, style)
        self.SetIcon(top_window().GetIcon())

        #
        self.parent = parent
        self.message = message

        x, y = pos
        if x == -1 and y == -1:
            self.CenterOnScreen(wx.BOTH)

        if self.message:
            self.msgbox = wx.StaticText(self, -1, self.message)

        # Password field
        self.pwd_field = PwdField(
            self, password, size=scaling.dlu(self, (175, -1))
        )
        self.Bind(
            wx.EVT_TEXT_ENTER, self.enter_text_view, self.pwd_field.pwd_view1
        )
        self.Bind(
            wx.EVT_TEXT_ENTER, self.enter_text_view, self.pwd_field.pwd_view2
        )

        # Buttons
        self.okbut = wx.Button(self, wx.ID_OK, _("Ok"))
        self.cancelbut = wx.Button(self, wx.ID_CANCEL, _("Cancel"))
        self.cancelbut.Show(False)

        # Events
        self.Bind(wx.EVT_CLOSE, self.close_window)
        self.Bind(wx.EVT_BUTTON, self.commit, self.okbut)
        self.Bind(wx.EVT_BUTTON, self.close_window, self.cancelbut)

        # Sizing
        sizer = wx.BoxSizer(wx.VERTICAL)
        if self.message:
            sizer.Add(self.msgbox, 0, wx.EXPAND | wx.ALL, 4)
        sizer.Add(self.pwd_field, 1, wx.EXPAND | wx.ALL, 2)

        sizer2 = wx.BoxSizer(wx.HORIZONTAL)
        sizer2.Add(self.okbut, 1, wx.EXPAND | wx.ALL, 0)
        sizer2.Add(self.cancelbut, 1, wx.EXPAND | wx.LEFT, 5)

        sizer3 = wx.BoxSizer(wx.VERTICAL)
        sizer3.Add(sizer, 1, wx.EXPAND | wx.ALL, 0)
        sizer3.Add(sizer2, 0, wx.ALIGN_RIGHT | wx.ALL, 5)

        self.SetAutoLayout(True)
        self.SetSizerAndFit(sizer3)
        self.Layout()

    # ========== #

    def enter_text_view(self, evt: wx.CommandEvent) -> None:
        evt.SetId(wx.ID_OK)
        self.close_window(evt)

    def set_ok_button_text(self, text: str) -> None:
        """Set the button text."""
        self.okbut.SetLabel(text)
        self.Update()

    def show_cancel_button(self, state: bool = True) -> None:
        """Show a cancel button."""
        self.cancelbut.Show(state)
        self.Update()

    def show_ok_button(self, state: bool = True) -> None:
        """Show the Ok button."""
        self.okbut.Show(state)
        self.Update()

    def set_password(self, password: str = "") -> None:
        """Set the password."""
        self.pwd_field.set_password(password)

    def get_password(self) -> str:
        """Get the password."""
        return self.pwd_field.get_password()

    def commit(self, evt: wx.CommandEvent) -> None:
        """The function to the Ok button."""
        self.close_window(evt)

    def close_window(self, evt: wx.Event) -> None:
        """The function to the close button."""
        if self.parent and self.IsModal():
            self.EndModal(evt.GetId())
        else:
            self.SetReturnCode(evt.GetId())
            self.Destroy()
