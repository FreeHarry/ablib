"""Show a popup box like in wxComboBox with optionally search control."""

import fnmatch
from collections.abc import Sequence

import wx

from ablib.ospath import get_optimize_filterstr


def get_screen_rect_to_windows(*windows: wx.Window) -> wx.Rect:
    """Returns the union screen size of given windows."""
    rect = wx.Rect()
    for win in windows:
        rect.Union(win.GetScreenRect())
    return rect


class ListBox(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window,
        choices: Sequence[str],
        rect: wx.Rect | None = None,
        show_searchctrl: bool = False,
    ) -> None:
        """Show a popup choice box.

        :param parent: Parent window.
        :param choices: List of choices.
        :param rect: Rect of the popup window; a width of -1 takes the width
            of the parent window.
        :param show_searchctrl: Show a search control below the list.
        """
        super().__init__(parent, -1, style=wx.SIMPLE_BORDER)

        self.parent = parent
        self.choices = choices

        self.index: dict[int, int] = {}
        self.choice: int | None = None
        self.capturemouse = False

        # Listbox and searchctrl
        self.lb = wx.ListBox(
            self, -1, (-1, -1), (-1, -1), [], style=wx.LB_HSCROLL
        )
        self.sctrl = wx.SearchCtrl(self, -1, "")
        self.sctrl.ShowCancelButton(True)
        self.sctrl.Show(show_searchctrl)

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.lb, 1, wx.EXPAND | wx.ALL, 0)
        sizer.Add(self.sctrl, 0, wx.EXPAND | wx.ALL, 0)

        self.SetAutoLayout(True)
        self.SetSizer(sizer)
        self.Layout()

        # Update listbox items
        self.__update_listbox(None)

        # Set pos and size of popup window
        if rect is None:
            rect = parent.GetScreenRect()
            rect.SetY(rect.y + rect.height)
            rect.SetHeight(-1)
        self.SetRect(rect)

        # Events
        self.Bind(wx.EVT_IDLE, self.idle)
        self.Bind(wx.EVT_CLOSE, self.__close_dialog)
        self.Bind(wx.EVT_CHAR_HOOK, self.keystroke_all)
        self.lb.Bind(wx.EVT_LEFT_UP, self.list_box)
        self.lb.Bind(wx.EVT_MOUSE_CAPTURE_LOST, self.mouse_capture_lost)
        self.sctrl.Bind(wx.EVT_TEXT, self.__update_listbox)
        self.sctrl.Bind(wx.EVT_SEARCHCTRL_CANCEL_BTN, self.__delete_filter)
        self.sctrl.Bind(wx.EVT_MOUSEWHEEL, self.mouse_wheel_event)

        self.SetEscapeId(wx.ID_NONE)

        wx.CallAfter(self.sctrl.SetFocus)

    # ========== #

    def __delete_filter(self, evt: wx.CommandEvent) -> None:
        """Delete the search control filter."""
        if self.sctrl.GetValue():
            self.sctrl.SetValue("")
        evt.Skip()

    def __update_listbox(self, evt: wx.CommandEvent | None) -> None:
        """Update the listbox to filter."""
        filterstr = get_optimize_filterstr(self.sctrl.GetValue())

        index = 0
        self.index = {}
        filtered_choices = []
        for i, c in enumerate(self.choices):
            if not filterstr or fnmatch.fnmatch(c, filterstr):
                filtered_choices.append(c)
                self.index[index] = i
                index += 1

        self.lb.Freeze()
        self.lb.SetItems(filtered_choices)
        self.lb.Thaw()
        evt and evt.Skip()

    def __close_dialog(self, retcode: int | wx.CloseEvent = 0) -> None:
        """Release the mouse capture and close the dialog."""
        self.Unbind(wx.EVT_IDLE)
        if self.capturemouse and self.lb.HasCapture():
            self.lb.ReleaseMouse()
        self.capturemouse = False
        if self.IsModal():
            # Bug: bound to EVT_CLOSE, retcode is the event; EndModal raises
            wx.CallAfter(self.EndModal, retcode)  # ty: ignore[invalid-argument-type]
        else:
            wx.CallAfter(self.Destroy)

    # ========== #

    def idle(self, evt: wx.IdleEvent) -> None:
        """Capture mouse clicks outside the popup list within the popup list."""
        ms = wx.GetMouseState()
        if (ms.LeftIsDown()) and self.IsShown():
            x1, y1 = ms.GetX(), ms.GetY()
            x2, y2, w2, h2 = self.GetScreenRect()
            outside = x1 < x2 or y1 < y2 or x1 > x2 + w2 or y1 > y2 + h2
            if outside and not self.capturemouse:
                if not self.lb.HasCapture():
                    self.lb.CaptureMouse()
                self.capturemouse = True
        evt.Skip()

    def mouse_wheel_event(self, evt: wx.MouseEvent) -> None:
        """Check mouse wheel, to allow scrolling also from search control."""
        rotation = evt.GetWheelRotation()
        lines = evt.GetLinesPerAction()
        self.lb.ScrollLines((rotation > 0 and -lines) or lines)
        evt.Skip()

    def mouse_capture_lost(self, evt: wx.MouseCaptureLostEvent) -> None:
        """Check capture lost and close the popuplist."""
        self.__close_dialog()
        evt.Skip()

    def keystroke_all(self, evt: wx.KeyEvent) -> None:
        """Check ESC key to close the popuplist."""
        if evt.GetKeyCode() == wx.WXK_ESCAPE:
            self.__close_dialog()
        evt.Skip()

    def list_box(self, evt: wx.MouseEvent) -> None:
        """Get the chosen pathstring and close the popuplist."""
        self.choice = self.lb.GetSelection()
        self.__close_dialog(int(self.choice > -1))
        evt.Skip()

    # ========== #

    def get_selection(self) -> int | None:
        """Return the index of the selected item, or wxNOT_FOUND if none."""
        return self.index.get(self.choice, self.choice)

    def get_string_selection(self) -> str:
        """Return the label of the selected item, or an empty string if none."""
        if self.choice == wx.NOT_FOUND:
            return ""
        # Bug: without a selection yet, the index None raises TypeError
        return self.choices[self.get_selection()]  # ty: ignore[invalid-argument-type]
