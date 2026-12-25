"""Dialog to show and check strings or objects shown as strings.

:meth:`CheckDialog.get_selection_objects` returns the objects themselves.
"""

import fnmatch
from collections.abc import Container, Sequence

import wx

from ablib.etc import _  # init gettext translation
from ablib.ospath import get_optimize_filterstr
from ablib.ui import return_code, scaling, top_window
from ablib.ui.checklist import CheckList


class CheckDialog(wx.Dialog):
    """Dialog to check items of a list."""

    def __init__(
        self,
        parent: wx.Window | None,
        title: str,
        text: str,
        choices: Sequence[object] | None = None,
        pos: tuple[int, int] = (-1, -1),
        size: scaling.SizeSpec = (-1, -1),
        style: int = 0,
    ) -> None:
        """Show ``text`` above the choices.

        ``choices`` are strings, or objects shown as strings. ``size`` is in
        dialog units.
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
        self.choices_len = len(self.choices)

        # Create widgets
        labels = list(map(str, self.choices))
        self.st1 = wx.StaticText(self, -1, text)
        self.lcb1 = CheckList(self, -1, choices=labels)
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
            btn_size = btn.GetBestSize()
            btn.SetMinSize(wx.Size(max(btn_size.width, btn_size.height), -1))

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

    def check_list_box(self, evt: wx.CommandEvent | None = None) -> None:
        """Show the state of all items in the common checkbox."""
        sel = self.lcb1.get_checked_items()
        if not sel:
            self.cb1.Set3StateValue(wx.CHK_UNCHECKED)
        elif len(sel) == self.choices_len:
            self.cb1.Set3StateValue(wx.CHK_CHECKED)
        else:
            self.cb1.Set3StateValue(wx.CHK_UNDETERMINED)
        evt and evt.Skip()
        wx.CallAfter(self.set_check_box_text)

    def check_box(self, evt: wx.CommandEvent) -> None:
        """Check or uncheck all items, like the common checkbox."""
        evt.Skip()
        for i in range(self.choices_len):
            self.lcb1.check(i, evt.IsChecked())
        wx.CallAfter(self.set_check_box_text)

    def select_hits(self, evt: wx.CommandEvent) -> None:
        """Check the items that match the search text."""
        evt.Skip()
        filterstr = get_optimize_filterstr(self.sc1.GetValue())
        self.select_to_pattern(filterstr, True)

    def unselect_hits(self, evt: wx.CommandEvent) -> None:
        """Uncheck the items that match the search text."""
        evt.Skip()
        filterstr = get_optimize_filterstr(self.sc1.GetValue())
        self.select_to_pattern(filterstr, False)

    def set_check_box_text(self) -> None:
        """Show the number of checked and of all items."""
        all_items = self.choices_len
        sel_items = len(self.lcb1.get_checked_strings())
        self.cb1.SetLabel(f"{sel_items}|{all_items}")
        self.Layout()

    # ========== #

    def select_to_pattern(self, pattern: str, state: bool = True) -> None:
        """Check or uncheck all items that match the pattern."""
        if pattern:
            for index, s in enumerate(self.choices):
                if fnmatch.fnmatch(str(s), pattern):
                    self.lcb1.check(index, state)
            self.check_list_box()

    def set_selection(self, items: Container[int]) -> None:
        """Check only the items with the given ids."""
        self.lcb1.set_checked_items(items)
        self.check_list_box()

    def get_selection(self) -> list[int]:
        """Return the ids of the checked items."""
        return self.lcb1.get_checked_items()

    def get_selection_objects(self) -> list[object]:
        """Return the checked objects."""
        sels = self.lcb1.get_checked_items()
        selstrings = []
        for sel in sels:
            selstrings.append(self.choices[sel])
        return selstrings

    def commit(self, evt: wx.CommandEvent) -> None:
        """Close the dialog with the Ok button."""
        self.close_window(evt, wx.ID_OK)

    def close_window(self, evt: wx.Event, return_id: int | None = None) -> None:
        """Close the dialog."""
        if return_id is None:
            return_id = return_code(evt)
        if self.IsModal():
            self.EndModal(return_id)
        else:
            self.SetReturnCode(return_id)
            self.Destroy()
