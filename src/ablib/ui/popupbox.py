# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Show a popup box like in wxComboBox with optionally search control.
"""

import fnmatch

import wx


def get_optimize_filterstr(filterstr):
    """Returns an filterstr, optimized with added wildcards on demand"""
    if filterstr and "?" not in filterstr and "*" not in filterstr:
        return "*{}*".format(filterstr)
    return filterstr


def get_screen_rect_to_windows(*windows):
    """Returns the union screen size of given windows"""
    rect = wx.Rect()
    for win in windows:
        rect.Union(win.GetScreenRect())
    return rect


class ListBox(wx.Dialog):
    def __init__(self, parent, choices, rect=None, show_searchctrl=False):
        """
        Shows a popup choice box.
        parent = parent window
        choices = a list of choices
        rect = the rect of the popup window; -1 for width means, that the
               window width is exactly like the width of parent window
        show_searchctrl = if True, shows a search control at the bottom
                          of the list
        """
        super().__init__(parent, -1, style=wx.SIMPLE_BORDER)

        self.parent = parent
        self.choices = choices

        self.index = {}
        self.choice = None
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

    def __delete_filter(self, evt):
        """Delete the search control filter"""
        if self.sctrl.GetValue():
            self.sctrl.SetValue("")
        evt.Skip()

    def __update_listbox(self, evt):
        """Update the listbox to filter"""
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

    def __close_dialog(self, retcode=0):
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

    def idle(self, evt):
        """
        Observe mouse clicks outside the popuplist and takes care to capture
        these within the popuplist.
        """
        ms = wx.GetMouseState()
        if (ms.LeftIsDown()) and self.IsShown():
            x1, y1 = ms.GetX(), ms.GetY()
            x2, y2, w2, h2 = self.GetScreenRect()
            if x1 < x2 or y1 < y2 or x1 > x2 + w2 or y1 > y2 + h2:
                if not self.capturemouse:
                    if not self.lb.HasCapture():
                        self.lb.CaptureMouse()
                    self.capturemouse = True
        evt.Skip()

    def mouse_wheel_event(self, evt):
        """Check mouse wheel, to allow scrolling also from search control"""
        rotation = evt.GetWheelRotation()
        lines = evt.GetLinesPerAction()
        self.lb.ScrollLines(rotation > 0 and -lines or lines)
        evt.Skip()

    def mouse_capture_lost(self, evt):
        """Check capture lost and close the popuplist"""
        self.__close_dialog()
        evt.Skip()

    def keystroke_all(self, evt):
        """Check ESC key to close the popuplist"""
        if evt.GetKeyCode() == wx.WXK_ESCAPE:
            self.__close_dialog()
        evt.Skip()

    def list_box(self, evt):
        """Get the choosen pathstring and close the popuplist"""
        self.choice = self.lb.GetSelection()
        self.__close_dialog(int(self.choice > -1))
        evt.Skip()

    # ========== #

    def get_selection(self):
        """
        Returns the index of the selected item or wxNOT_FOUND if no item is
        selected.
        """
        return self.index.get(self.choice, self.choice)

    def get_string_selection(self):
        """
        Returns the label of the selected item or an empty string if no item
        is selected.
        """
        if self.choice == wx.NOT_FOUND:
            return ""
        return self.choices[self.get_selection()]
