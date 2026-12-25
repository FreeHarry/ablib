"""Message dialog with checkboxes and extra buttons."""

from collections.abc import Sequence

import wx

from ablib.etc import _  # init gettext translation
from ablib.ui import top_window
from ablib.ui.wxbmp import BitmapPanel

# Message id's to art id's
ICON_STYLES: dict[int, str | None] = {
    wx.ICON_NONE: None,
    wx.ICON_EXCLAMATION: wx.ART_WARNING,
    wx.ICON_ERROR: wx.ART_ERROR,
    wx.ICON_HAND: wx.ART_ERROR,  # synonym for ICON_ERROR
    wx.ICON_QUESTION: wx.ART_QUESTION,
    wx.ICON_INFORMATION: wx.ART_INFORMATION,
    wx.HELP: wx.ART_HELP,
}


class MsgDlg(wx.Dialog):
    """Message dialog with optional checkboxes and extra buttons."""

    def __init__(
        self,
        parent: wx.Window | None,
        message: str,
        caption: str = "Message box",
        checks: Sequence[tuple[str, bool]] = (),
        mutually_exclusive: bool = False,
        extra_buttons: Sequence[tuple[int, str | None] | None] = (),
        style: int = wx.OK | wx.CANCEL,
        bmp: wx.Bitmap | str | None = None,
    ) -> None:
        """Create the dialog.

        :param parent: Parent window.
        :param message: Message text.
        :param caption: Dialog caption.
        :param checks: List of (checkbox text, state) tuples.
        :param mutually_exclusive: Allow only one checked checkbox.
        :param extra_buttons: List of (window id, button text) tuples; `None` is
            a separator.
        :param style: Styles of :class:`wx.MessageDialog`.
        :param bmp: Bitmap or wx art id, instead of the icon of the style.
        """
        dlgstyle = wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
        if style & wx.STAY_ON_TOP:
            dlgstyle = dlgstyle | wx.STAY_ON_TOP
        super().__init__(parent, -1, caption, style=dlgstyle)
        self.SetIcon(top_window().GetIcon())

        #
        self.parent = parent
        self.message = message
        self.mutually_exclusive = mutually_exclusive
        self.style = style

        # Bitmap and text
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        if bmp is None:
            for istyle, art_id in ICON_STYLES.items():
                if style & istyle:
                    bmp = art_id
                    break
        if bmp:
            bmp_panel = BitmapPanel(self, bmp)
            sizer.Add(
                bmp_panel, 0, wx.ALIGN_TOP | wx.TOP | wx.BOTTOM | wx.LEFT, 10
            )

        sizer2 = wx.BoxSizer(wx.VERTICAL)
        if self.message:
            st = wx.StaticText(self, -1, message, style=wx.ALIGN_LEFT)
            sizer2.Add(st, 1, wx.EXPAND | wx.ALL, 2)

        # Checkboxes
        self.checkboxes: dict[int, wx.CheckBox] = {}
        if checks:
            for i, data in enumerate(checks):
                text, state = data
                cb = wx.CheckBox(self, -1, text)
                cb.SetValue(state)
                self.checkboxes[i] = cb
                sizer2.Add(cb, 0, wx.EXPAND | wx.ALL, 2)
                cb.Bind(wx.EVT_CHECKBOX, self.check_box)

        sizer.Add(sizer2, 1, wx.EXPAND | wx.ALL, 10)

        # Buttons
        sizer3 = wx.BoxSizer(wx.HORIZONTAL)
        for data in extra_buttons:
            idn, text = (0, None) if data is None else data
            if text is None:
                stline = wx.StaticLine(self, style=wx.LI_VERTICAL)
                sizer3.Add(stline, 1, wx.EXPAND | wx.ALL, 5)
                continue
            but = wx.Button(self, int(idn), text)
            self.Bind(wx.EVT_BUTTON, self.close_window, but)
            sizer3.Add(but, 0, wx.EXPAND | wx.ALL, 3)

        if style & wx.HELP:
            but = wx.Button(self, wx.ID_HELP, _("Help"))
            self.Bind(wx.EVT_BUTTON, self.close_window, but)
            sizer3.Add(but, 0, wx.EXPAND | wx.ALL, 3)

        if style & wx.OK:
            but = wx.Button(self, wx.ID_OK, _("Ok"))
            self.Bind(wx.EVT_BUTTON, self.close_window, but)
            sizer3.Add(but, 0, wx.EXPAND | wx.ALL, 3)
            style & wx.OK_DEFAULT and but.SetDefault()

        if style & wx.YES_NO:
            but = wx.Button(self, wx.ID_YES, _("Yes"))
            self.Bind(wx.EVT_BUTTON, self.close_window, but)
            sizer3.Add(but, 0, wx.EXPAND | wx.ALL, 3)
            style & wx.YES_DEFAULT and but.SetDefault()

            but = wx.Button(self, wx.ID_NO, _("No"))
            self.Bind(wx.EVT_BUTTON, self.close_window, but)
            sizer3.Add(but, 0, wx.EXPAND | wx.ALL, 3)
            style & wx.NO_DEFAULT and but.SetDefault()

        if style & wx.CANCEL:
            but = wx.Button(self, wx.ID_CANCEL, _("Cancel"))
            self.Bind(wx.EVT_BUTTON, self.close_window, but)
            sizer3.Add(but, 0, wx.EXPAND | wx.ALL, 3)
            style & wx.CANCEL_DEFAULT and but.SetDefault()

        # Other events
        self.Bind(wx.EVT_CHAR_HOOK, self.keystroke_all)

        # Set widgets
        sizer4 = wx.BoxSizer(wx.VERTICAL)
        sizer4.Add(sizer, 1, wx.EXPAND | wx.ALL, 3)
        sizer4.Add(wx.StaticLine(self, -1), 0, wx.EXPAND | wx.ALL, 2)
        sizer4.Add(sizer3, 0, wx.ALIGN_RIGHT | wx.ALL, 3)

        self.SetEscapeId(wx.ID_NONE)
        self.SetAutoLayout(True)
        self.SetSizerAndFit(sizer4)
        self.Layout()
        if style & wx.CENTRE:
            wx.CallAfter(self.CenterOnParent)

    # ========== #

    def keystroke_all(self, evt: wx.KeyEvent) -> None:
        """Cancel the dialog with the escape key."""
        key = evt.GetKeyCode()
        if key == wx.WXK_ESCAPE:
            evt.SetId(wx.ID_CANCEL)
            self.close_window(evt)  # close with ESCAPE
        else:
            evt.Skip()

    def check_box(self, evt: wx.CommandEvent) -> None:
        """Uncheck the other checkboxes if they are mutually exclusive."""
        if not self.mutually_exclusive:
            evt.Skip()
            return
        if evt.IsChecked():
            cur_cb = evt.GetEventObject()
            for cb in self.checkboxes.values():
                if cb != cur_cb:
                    cb.SetValue(False)

    def get_check_box(self, idn: int) -> wx.CheckBox | None:
        """Return the checkbox by its index in :code:`checks`, or `None`."""
        return self.checkboxes.get(idn, None)

    def get_check_box_state(self, idn: int) -> bool:
        """Return the state of the checkbox by its index in :code:`checks`.

        An unknown index raises an :exc:`AttributeError`.
        """
        checkbox = self.get_check_box(idn)
        if checkbox is None:
            raise AttributeError(f"no checkbox with index {idn}")
        return checkbox.GetValue()

    def get_check_states(self) -> list[bool]:
        """Return the states of all checkboxes in their order."""
        return [cb.GetValue() for n, cb in sorted(self.checkboxes.items())]

    def set_buttons_style(
        self, style: int | None = None, align: int | None = None
    ) -> None:
        """Set the style of all buttons and the alignment of their row.

        ``align`` are sizer flags; they replace the current ones.
        """
        # last sub sizer
        sizer = self.GetSizer()
        button_sizer_item = list(sizer.GetChildren())[-1]
        if style is not None:
            for child in button_sizer_item.GetSizer().GetChildren():
                btn = child.GetWindow()
                if isinstance(btn, wx.Button):
                    btn.SetWindowStyle(style)
                    btn.SetLabel(btn.GetLabel())  # necessary!
            sizer.SetSizeHints(self)
            if self.style & wx.CENTRE:
                self.CenterOnParent()
        if align is not None:
            button_sizer_item.SetFlag(align)

    def close_window(self, evt: wx.Event) -> None:
        """Close the dialog; the id of the button is the return code."""
        idn = evt.GetId()
        if self.IsModal():
            self.EndModal(idn)
        else:
            self.SetReturnCode(idn)
            self.Destroy()
