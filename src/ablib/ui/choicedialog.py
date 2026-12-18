"""Dialog to select a choice among strings or objects shown as strings.

ChoiceDialog.get_selection_objects returns the objects themselves.
"""

from collections.abc import Iterable, Sequence

import wx

from ablib.etc import _  # init gettext translation
from ablib.ui import scaling, top_window


class ChoiceDialog(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window | None,
        title: str,
        text: str = "",
        choices: Sequence[object] | None = None,
        pos: tuple[int, int] = (-1, -1),
        size: scaling.SizeSpec = (-1, -1),
        style: int = 0,
    ) -> None:
        """Create the choice dialog.

        :param parent: Parent window.
        :param title: Dialog title.
        :param text: Optional text above the choice.
        :param choices: List of strings or objects representable as strings.
        :param pos: Position of the dialog.
        :param size: Size of the dialog in dialog units.
        :param style: Dialog style.
        """
        super().__init__(
            parent,
            -1,
            title,
            pos,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | style,
        )
        self.SetSize(scaling.dlu(self, size))
        self.SetIcon(top_window().GetIcon())

        self.parent = parent
        self.choices: Sequence[object] = [] if choices is None else choices

        # Create widgets
        labels = list(map(str, self.choices))
        if text:
            self.st1 = wx.StaticText(self, -1, text)
        self.lb1 = wx.ListBox(
            self, -1, choices=labels, style=wx.LB_EXTENDED | wx.LB_HSCROLL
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

    def set_selection(self, items: Iterable[int]) -> None:
        """Set a list of selection ids."""
        for i in items:
            self.lb1.Select(i)

    def get_selection(self) -> list[int]:
        """Returns a list of selection ids."""
        return self.lb1.GetSelections()

    def get_selection_objects(self) -> list[object]:
        """Returns a list of selected objects."""
        sels = self.lb1.GetSelections()
        selstrings = []
        for sel in sels:
            selstrings.append(self.choices[sel])
        return selstrings

    def commit(self, evt: wx.CommandEvent) -> None:
        """The function to the Ok button."""
        self.close_window(evt, wx.ID_OK)

    def close_window(self, evt: wx.Event, return_id: int | None = None) -> None:
        """The function to the close button."""
        if self.parent and self.IsModal():
            if return_id is None:
                self.EndModal(evt.GetId())
            else:
                self.EndModal(return_id)
        else:
            self.Destroy()
