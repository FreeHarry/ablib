# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Shows a optimized wxPython message dialog.
"""

import wx

from ablib.etc import _  # init gettext translation

# Message id's to art id's
ICON_STYLES = {
    wx.ICON_NONE: None,
    wx.ICON_EXCLAMATION: wx.ART_WARNING,
    wx.ICON_ERROR: wx.ART_ERROR,
    wx.ICON_HAND: wx.ART_ERROR,  # synonym for ICON_ERROR
    wx.ICON_QUESTION: wx.ART_QUESTION,
    wx.ICON_INFORMATION: wx.ART_INFORMATION,
    wx.HELP: wx.ART_HELP,
}


class MsgDlg(wx.Dialog):
    def __init__(
        self,
        parent,
        message,
        caption="Message box",
        checks=[],
        mutually_exclusive=False,
        extra_buttons=[],
        style=wx.OK | wx.CANCEL,
        bmp=None,
    ):
        """
        parent = parent window
        message = message text
        caption = dialog caption title
        checks = a list of tuples with (checkbox text, state) values
        mutually_exclusive = given checkboxes are treated as mutually-exclusive
        extra_buttons = a list of tuples like (wx.ID, button text); None can
                        be used as a separator.
        style =  like default wx.MessageDialog styles
        bmp = a bitmap or a wx.ART_ style; if given it will be prioritized
        """
        dlgstyle = wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
        if style & wx.STAY_ON_TOP:
            dlgstyle = dlgstyle | wx.STAY_ON_TOP
        super().__init__(parent, -1, caption, style=dlgstyle)
        self.SetIcon(wx.GetApp().GetTopWindow().GetIcon())

        #
        self.parent = parent
        self.message = message
        self.mutually_exclusive = mutually_exclusive
        self.style = style

        # Bitmap and text
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        iconstyle = None
        if bmp is None:
            for istyle, bmp in ICON_STYLES.items():
                if style & istyle:
                    iconstyle = ICON_STYLES.get(istyle)
                    break
        elif not isinstance(bmp, wx.Bitmap):
            iconstyle = bmp
        if iconstyle:
            bmp_panel = BitmapPanel(self, iconstyle)
            sizer.Add(
                bmp_panel, 0, wx.ALIGN_TOP | wx.TOP | wx.BOTTOM | wx.LEFT, 10
            )

        sizer2 = wx.BoxSizer(wx.VERTICAL)
        if self.message:
            st = wx.StaticText(self, -1, message, style=wx.ALIGN_LEFT)
            sizer2.Add(st, 1, wx.EXPAND | wx.ALL, 2)

        # Checkboxes
        self.checkboxes = {}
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
            if data is None or data[1] is None:
                stline = wx.StaticLine(self, style=wx.LI_VERTICAL)
                sizer3.Add(stline, 1, wx.EXPAND | wx.ALL, 5)
                continue
            idn, text = data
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

    def keystroke_all(self, evt):
        key = evt.GetKeyCode()
        if key == wx.WXK_ESCAPE:
            evt.SetId(wx.ID_CANCEL)
            self.close_window(evt)  # close with ESCAPE
        else:
            evt.Skip()

    def check_box(self, evt):
        if not self.mutually_exclusive:
            evt.Skip()
            return
        if evt.IsChecked():
            cur_cb = evt.GetEventObject()
            for cb in self.checkboxes.values():
                if cb != cur_cb:
                    cb.SetValue(False)

    def get_check_box(self, idn):
        return self.checkboxes.get(idn, None)

    def get_check_box_state(self, idn):
        return self.checkboxes.get(idn, None).GetValue()

    def get_check_states(self):
        return [cb.GetValue() for n, cb in sorted(self.checkboxes.items())]

    def set_buttons_style(self, style=None, align=None):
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

    def close_window(self, evt):
        idn = evt.GetId()
        if self.parent and self.IsModal():
            self.EndModal(idn)
        else:
            self.SetReturnCode(idn)
            self.Destroy()


class BitmapPanel(wx.Panel):
    def __init__(self, parent, bmp_style):
        """Bitmap to show on message dialog"""
        super().__init__(parent, -1)

        if isinstance(bmp_style, wx.Bitmap):
            bmp = bmp_style
        else:
            bmp = wx.ArtProvider.GetBitmap(
                bmp_style, wx.ART_OTHER, self.FromDIP(wx.Size(32, 32))
            )
        self.bmp1 = wx.StaticBitmap(
            self, -1, bmp, (-1, -1), (bmp.GetWidth(), bmp.GetHeight())
        )

        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.bmp1, 0, wx.EXPAND | wx.ALL, 0)
        self.SetSizer(sizer)
