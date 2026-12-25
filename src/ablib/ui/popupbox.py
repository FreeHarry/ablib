"""Popup choice box like in a combo box, optionally with a search control."""

import fnmatch
from collections.abc import Sequence

import wx

from ablib.ospath import get_optimize_filterstr


def get_screen_rect_to_windows(*windows: wx.Window) -> wx.Rect:
    """Return the screen rectangle that encloses all windows."""
    rect = wx.Rect()
    for win in windows:
        rect.Union(win.GetScreenRect())
    return rect


class ListBox(wx.Dialog):
    """Popup box to choose an item of a list."""

    def __init__(
        self,
        parent: wx.Window,
        choices: Sequence[str],
        rect: wx.Rect | None = None,
        show_searchctrl: bool = False,
    ) -> None:
        """Show the box.

        :param parent: Parent window.
        :param choices: List of choices.
        :param rect: Screen rectangle of the popup window; `None` places it
            below the parent window, in the same width.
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
        self.Bind(wx.EVT_CLOSE, self.close_window)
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
        """Clear the search control."""
        if self.sctrl.GetValue():
            self.sctrl.SetValue("")
        evt.Skip()

    def __update_listbox(self, evt: wx.CommandEvent | None) -> None:
        """Show the choices that match the search text."""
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

    def __close_dialog(self, retcode: int = 0) -> None:
        """Release the mouse capture and close the dialog."""
        self.Unbind(wx.EVT_IDLE)
        if self.capturemouse and self.lb.HasCapture():
            self.lb.ReleaseMouse()
        self.capturemouse = False
        if self.IsModal():
            wx.CallAfter(self.EndModal, retcode)
        else:
            wx.CallAfter(self.Destroy)

    # ========== #

    def close_window(self, evt: wx.CloseEvent) -> None:
        """Close the popup box without a choice."""
        self.__close_dialog()

    def idle(self, evt: wx.IdleEvent) -> None:
        """Capture the mouse to notice clicks outside the popup box."""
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
        """Scroll the list, also from the search control."""
        rotation = evt.GetWheelRotation()
        lines = evt.GetLinesPerAction()
        self.lb.ScrollLines((rotation > 0 and -lines) or lines)
        evt.Skip()

    def mouse_capture_lost(self, evt: wx.MouseCaptureLostEvent) -> None:
        """Close the popup box if the mouse capture is lost."""
        self.__close_dialog()
        evt.Skip()

    def keystroke_all(self, evt: wx.KeyEvent) -> None:
        """Close the popup box with the escape key."""
        if evt.GetKeyCode() == wx.WXK_ESCAPE:
            self.__close_dialog()
        evt.Skip()

    def list_box(self, evt: wx.MouseEvent) -> None:
        """Take the clicked choice and close the popup box."""
        self.choice = self.lb.GetSelection()
        self.__close_dialog(int(self.choice > -1))
        evt.Skip()

    # ========== #

    def get_selection(self) -> int | None:
        """Return the index of the chosen item.

        It is `None` or :data:`wx.NOT_FOUND` if nothing was chosen.
        """
        return self.index.get(self.choice, self.choice)

    def get_string_selection(self) -> str:
        """Return the text of the chosen item, or an empty string."""
        selection = self.get_selection()
        if selection is None or selection == wx.NOT_FOUND:
            return ""
        return self.choices[selection]
