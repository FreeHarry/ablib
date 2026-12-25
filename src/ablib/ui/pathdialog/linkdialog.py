"""Dialog to create or edit the name and origin of an own path dialog link.

The origin is an absolute path or a path relative to the current dir of the
path dialog (wildcards are allowed); the kind is evaluated from the origin
when the link is resolved.
"""

import os
from pathlib import Path

import wx

from ablib import ospath
from ablib.etc import StrPath, _  # init gettext translation
from ablib.ui import scaling

# ============================================================================ #


def is_absolute(origin: StrPath) -> bool:
    """Return `True` if the link origin is an absolute path when expanded."""
    return ospath.expand(origin).is_absolute()


def describe(origin: str) -> str:
    """Return a short description of the link origin (kind and state)."""
    origin = origin.strip()
    if not origin:
        return ""
    if is_absolute(origin):
        if ospath.expand(origin).exists():
            return _("Absolute link")
        return _("Absolute link (the object doesn't exist)")
    return _(
        "Relative link: resolved from the current folder; wildcards are allowed"
    )


# ============================================================================ #


class LinkDialog(wx.Dialog):
    """Dialog to set the name and the origin of an own link."""

    def __init__(
        self,
        parent: wx.Window | None,
        title: str,
        name: str = "",
        origin: str = "",
        curdir: StrPath | None = None,
    ) -> None:
        """Create the dialog.

        ``curdir`` is the current dir of the path dialog; it can be taken over
        as origin and is the start dir for browsing.
        """
        super().__init__(
            parent, -1, title, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
        )
        self.curdir = Path(curdir) if curdir else None

        label1 = wx.StaticText(self, -1, _("Name:"))
        self.name_ctrl = wx.TextCtrl(self, -1, name)

        label2 = wx.StaticText(self, -1, _("Origin:"))
        self.origin_ctrl = wx.TextCtrl(self, -1, origin)
        self.origin_ctrl.SetHint(_("Absolute path or relative path"))
        self.origin_ctrl.SetToolTip(
            _(
                "An absolute path or a path relative to the current folder "
                "(e.g. 'docs' or '../*/docs'); the kind of the link is "
                "evaluated automatically"
            )
        )
        self.Bind(wx.EVT_TEXT, self.__origin_changed, self.origin_ctrl)

        self.curdir_btn = wx.Button(self, -1, _("Current folder"))
        self.curdir_btn.SetToolTip(_("Take over the current folder"))
        self.curdir_btn.Enable(bool(curdir))
        self.Bind(wx.EVT_BUTTON, self.__take_curdir, self.curdir_btn)

        self.browse_btn = wx.Button(self, -1, _("Browse..."))
        self.browse_btn.SetToolTip(_("Choose a folder"))
        self.Bind(wx.EVT_BUTTON, self.__browse, self.browse_btn)

        self.info = wx.StaticText(self, -1, "")
        self.info.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )

        # Sizer
        grid = wx.FlexGridSizer(
            2, 2, scaling.dlu(self, 4), scaling.dlu(self, 4)
        )
        grid.AddGrowableCol(1)
        grid.Add(label1, 0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(self.name_ctrl, 1, wx.EXPAND)
        grid.Add(label2, 0, wx.ALIGN_CENTER_VERTICAL)
        grid.Add(self.origin_ctrl, 1, wx.EXPAND)

        btn_box = wx.BoxSizer(wx.HORIZONTAL)
        btn_box.AddStretchSpacer()
        btn_box.Add(self.curdir_btn, 0, wx.RIGHT, scaling.dlu(self, 4))
        btn_box.Add(self.browse_btn, 0)

        border = scaling.dlu(self, 7)
        box = wx.BoxSizer(wx.VERTICAL)
        box.Add(grid, 0, wx.EXPAND | wx.ALL, border)
        box.Add(btn_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, border)
        box.Add(self.info, 0, wx.EXPAND | wx.ALL, border)
        box.Add(
            self.CreateSeparatedButtonSizer(wx.OK | wx.CANCEL),
            0,
            wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM,
            border,
        )
        self.SetSizer(box)
        self.Bind(wx.EVT_BUTTON, self.__ok, id=wx.ID_OK)

        self.__origin_changed()
        self.SetMinSize(scaling.dlu(self, (260, -1)))
        self.Fit()
        self.CentreOnParent()
        (self.origin_ctrl if name else self.name_ctrl).SetFocus()

    # ========== #

    def __origin_changed(self, evt: wx.CommandEvent | None = None) -> None:
        """Show the description of the origin."""
        self.info.SetLabel(describe(self.origin_ctrl.GetValue()))
        self.Layout()

    def __take_curdir(self, evt: wx.CommandEvent) -> None:
        """Take the current dir over as origin."""
        self.set_origin(str(self.curdir))

    def __browse(self, evt: wx.CommandEvent) -> None:
        """Choose the origin in a folder dialog."""
        start: StrPath = ospath.expand(self.origin_ctrl.GetValue().strip())
        if not start.is_absolute() and self.curdir:
            start = self.curdir / start
        if not start.is_dir():
            start = self.curdir or ""
        dlg = wx.DirDialog(self, _("Choose a folder"), str(start))
        if dlg.ShowModal() == wx.ID_OK:
            self.set_origin(dlg.GetPath())
        dlg.Destroy()

    def __ok(self, evt: wx.CommandEvent) -> None:
        """Close the dialog if there is an origin; complete an empty name."""
        name, origin = self.get_link()
        if not origin:
            wx.MessageBox(
                _("Please enter the origin of the link!"),
                _("Information"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            self.origin_ctrl.SetFocus()
            return
        if not name:
            self.name_ctrl.SetValue(self.default_name(origin))
        evt.Skip()  # close the dialog

    # ========== #

    def set_origin(self, origin: str) -> None:
        """Set the origin; an empty name is set to the default name."""
        self.origin_ctrl.SetValue(origin)
        if not self.name_ctrl.GetValue().strip():
            self.name_ctrl.SetValue(self.default_name(origin))

    def get_link(self) -> list[str]:
        """Return the link as [name, origin]."""
        return [
            self.name_ctrl.GetValue().strip(),
            self.origin_ctrl.GetValue().strip(),
        ]

    @staticmethod
    def default_name(origin: StrPath) -> str:
        """Return the default name of the origin (its base name)."""
        path = Path(os.path.normpath(ospath.expand(origin)))
        return path.name or str(path)
