# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Show and change paths in a scrolled button panel. Every part of the path is a
button; the visited paths are kept in a path list.

Integrated from the predecessor library hhlib (module hhPathCtrl).
"""

import os

import wx

import ablib.etc
from ablib.etc import _  # init gettext translation
from ablib.ui import clipboard, theme

# Scrolling modes for children in the path panel (class PathCtrl)
SCROLL_MODE_MOTION = 0
SCROLL_MODE_LEFTRIGHT_DOWN = 1

myEVT_BUTTON_PATH = wx.NewEventType()
EVT_BUTTON_PATH = wx.PyEventBinder(myEVT_BUTTON_PATH, 1)

# ============================================================================ #


def split_path(path):
    """Return the parts of the path; the first part is the root"""
    path = os.path.normpath(path)
    if os.name == "nt":
        parts = path.strip("\\/").split(os.sep)
        if ":" not in path:  # server path
            parts[0] = "\\\\" + parts[0]
        return parts
    return [os.sep] + [p for p in path.split(os.sep) if p]


def is_part_of(parts, path):
    """
    Return True if the path parts (see split_path) are the start of the path
    or the same path. Unlike a string prefix '/home/a' isn't part of
    '/home/ab'.
    """
    if not path:
        return False
    other = split_path(path)[: len(parts)]
    norm = os.path.normcase
    return [norm(p) for p in other] == [norm(p) for p in parts]


def join_path(parts):
    """Join the parts of the path, see split_path"""
    if os.name == "nt":
        path = os.sep.join(parts)
        return path + os.sep if path.endswith(":") else path
    return os.path.join(*parts)


# ============================================================================ #


class PathEvent(wx.PyCommandEvent):
    def __init__(self, evt_type, id):
        """Event for the buttons in the class 'PathCtrl'"""
        super().__init__(evt_type, id)
        self.path = None

    # ========== #

    def SetPath(self, path):
        """Set the path of the event"""
        self.path = path

    def GetPath(self):
        """Get the path of the event"""
        return self.path


# ============================================================================ #


class PopupPathlist(wx.Dialog):
    def __init__(self, parent, choices):
        """
        Popup path list to choose a path.
        parent = parent window
        choices = list of paths
        """
        super().__init__(parent, -1, style=wx.SIMPLE_BORDER)
        self.path = None
        self.paths = choices
        self.capturemouse = False

        # Listbox
        items = ["{}:  {}".format(i, p) for i, p in enumerate(self.paths)]
        self.lb = wx.ListBox(self, -1, choices=items, style=wx.LB_HSCROLL)
        x, y = parent.GetScreenPosition()
        w, h = parent.GetSize()
        self.SetPosition((x, y + h))
        self.SetSize((w, self.FromDIP(200)))
        self.lb.SetSize(self.GetClientSize())

        self.lb.Bind(wx.EVT_LEFT_UP, self.__list_box)
        self.lb.Bind(wx.EVT_KEY_DOWN, self.__key_down)
        self.Bind(wx.EVT_IDLE, self.__idle)

    # ========== #

    def __release_mouse(self):
        """Release the captured mouse"""
        if self.capturemouse and self.lb.HasCapture():
            self.lb.ReleaseMouse()

    def __key_down(self, evt):
        """Check ESC key to close the popup list"""
        if evt.GetKeyCode() == wx.WXK_ESCAPE:
            self.__release_mouse()
            self.EndModal(False)
        evt.Skip()

    def __list_box(self, evt):
        """Get the chosen path and close the popup list"""
        index = self.lb.GetSelection()
        if index > -1:
            self.path = self.paths[index]
        self.__release_mouse()
        self.EndModal(index > -1)

    def __idle(self, evt):
        """
        Observe a mouse click outside the popup list. If it is true, close the
        popup list.
        """
        ms = wx.GetMouseState()
        if ms.LeftIsDown() and self.IsShown():
            x1, y1 = ms.GetX(), ms.GetY()
            if not self.GetScreenRect().Contains(x1, y1):
                if not self.capturemouse:
                    self.lb.CaptureMouse()
                    self.capturemouse = True


# ============================================================================ #


class PathPanel(wx.ScrolledWindow):
    def __init__(
        self,
        parent,
        id=-1,
        pos=wx.DefaultPosition,
        size=wx.DefaultSize,
        style=wx.TAB_TRAVERSAL,
        name="scrolledpanel",
    ):
        """
        A horizontal scrolled panel for the path buttons. Inspired from
        'wx.lib.scrolledpanel.ScrolledPanel' and modified.
        """
        super().__init__(parent, id, pos=pos, size=size, style=style, name=name)
        self.SetInitialSize(size)

    # ========== #

    def setup_scrolling(self, scroll_x=True, scroll_y=False):
        """
        Set up the event handling necessary to handle scrolling properly. It
        should be called, when the controls of the panel have been constructed
        and thus the size of the scrolling area can be determined.
        """
        rate_x = 1 if scroll_x else 0
        rate_y = 1 if scroll_y else 0

        # Round up the virtual size to be a multiple of the scroll rate
        sizer = self.GetSizer()
        if sizer:
            w, h = sizer.GetMinSize()
            if rate_x:
                w += rate_x - (w % rate_x)
            if rate_y:
                h += rate_y - (h % rate_y)
            self.SetVirtualSize((w, h))
        self.SetScrollRate(rate_x, rate_y)

    def make_child_visible(self, child=None):
        """If the child is not visible, scroll enough to see it"""
        if not child:
            return

        sppu_x, sppu_y = self.GetScrollPixelsPerUnit()
        vs_x, vs_y = self.GetViewStart()
        cr = child.GetRect()
        clntsz = self.GetClientSize()
        new_vs_x = -1

        # Is it past the right edge?
        if (cr.right > clntsz.width or cr.x < 0) and sppu_x > 0:
            diff = (cr.right - clntsz.width) // sppu_x
            if cr.x - diff * sppu_x > 0:
                new_vs_x = vs_x + diff + 1
            elif diff > 0:
                new_vs_x = vs_x + (cr.x // sppu_x)

        if new_vs_x != -1:
            self.Scroll(new_vs_x, -1)


# ============================================================================ #


class PathCtrl(wx.Panel):
    def __init__(
        self,
        parent,
        id=-1,
        path=None,
        pathlist=None,
        pos=wx.DefaultPosition,
        size=wx.DefaultSize,
        highlight_colour=None,
        scrollmode=SCROLL_MODE_MOTION,
        num_of_paths=50,
    ):
        """
        A control to allow the user to choose a path with the buttons of the
        path panel. It saves the chosen paths in a path list.
        parent = parent window
        id = window id
        path = the start path; None shows the drives
        pathlist = list of last visited paths
        highlight_colour = colour of the current path button; default is the
                           system highlight colour. The text colour contrasts
                           to it.
        scrollmode = SCROLL_MODE_MOTION or SCROLL_MODE_LEFTRIGHT_DOWN
        num_of_paths = max. number of paths in the path list
        """
        super().__init__(parent, id, pos, size)

        self.path = path
        self.pathlist = list(pathlist or [])
        if highlight_colour:
            self.highlight_colour = wx.Colour(highlight_colour)
            self.highlight_text_colour = theme.get_contrast_color(
                self.highlight_colour
            )
        else:
            self.highlight_colour = wx.SystemSettings.GetColour(
                wx.SYS_COLOUR_HIGHLIGHT
            )
            self.highlight_text_colour = wx.SystemSettings.GetColour(
                wx.SYS_COLOUR_HIGHLIGHTTEXT
            )
        self.scrollmode = scrollmode
        self.num_of_paths = num_of_paths
        self.pressed_button = None
        self.scrolled_by_drag = False
        self.scrolled_by_motion = False
        self.last_mouse_x = 0
        self.lastpath = ""
        self.buttons = {}
        self.lastpath_index = 0

        height = self.FromDIP(24)

        # Home button
        bmp = wx.ArtProvider.GetBitmapBundle(wx.ART_HARDDISK, wx.ART_BUTTON)
        self.button_home = wx.BitmapButton(self, -1, bmp, size=(height, height))
        self.button_home.SetToolTip(_("Show drives"))
        self.Bind(wx.EVT_BUTTON, self.__pressed_path_button, self.button_home)

        # Path buttons and button panel
        self.button_box = wx.BoxSizer(wx.HORIZONTAL)
        self.button_panel = PathPanel(
            self, -1, style=wx.BORDER_SUNKEN | wx.TAB_TRAVERSAL
        )
        self.set_path(self.path)
        self.button_panel.Bind(wx.EVT_RIGHT_UP, self.__popup_scroll_mode)
        self.button_panel.Bind(wx.EVT_LEFT_UP, self.set_path_by_popup_list)

        self.button_panel.SetSizer(self.button_box)
        self.button_panel.setup_scrolling()

        # Button path list
        bmp = wx.ArtProvider.GetBitmapBundle(wx.ART_GO_DOWN, wx.ART_BUTTON)
        self.button_down = wx.BitmapButton(self, -1, bmp, size=(height, height))
        self.button_down.SetToolTip(_("List of last visited paths"))
        self.Bind(wx.EVT_BUTTON, self.set_path_by_popup_list, self.button_down)
        self.button_down.Bind(wx.EVT_RIGHT_UP, self.set_last_path)

        # Sizer
        box_all = wx.BoxSizer(wx.HORIZONTAL)
        box_all.Add(self.button_home, 0, wx.EXPAND | wx.RIGHT, 2)
        box_all.Add(self.button_panel, 1, wx.EXPAND, 0)
        box_all.Add(self.button_down, 0, wx.EXPAND | wx.LEFT, 2)
        self.SetSizer(box_all)
        self.Layout()

        # Timer to make the active button visible again
        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.__check_button_visible, self.timer)
        self.timer.Start(200)
        self.Bind(wx.EVT_WINDOW_DESTROY, self.__destroy)

    # ========== #

    def __destroy(self, evt):
        """Stop the timer, if the control is destroyed"""
        if evt.GetEventObject() is self:
            self.timer.Stop()
        evt.Skip()

    def __check_button_visible(self, evt):
        """
        Make the active button visible, if the mouse is outside the panel
        """
        if self.scrollmode == SCROLL_MODE_MOTION and self.scrolled_by_motion:
            ms = wx.GetMouseState()
            rect = self.button_panel.GetScreenRect()
            if not rect.Contains(ms.GetX(), ms.GetY()):
                self.button_panel.make_child_visible(self.pressed_button)
                self.scrolled_by_motion = False

    def __popup_scroll_mode(self, evt):
        """Popup menu of the button panel"""
        if self.scrolled_by_drag:
            self.scrolled_by_drag = False
            return
        popupmenu = wx.Menu()

        item = popupmenu.Append(-1, _("List of last visited paths"))
        self.Bind(wx.EVT_MENU, self.set_path_by_popup_list, item)

        popupmenu.AppendSeparator()
        item = popupmenu.Append(-1, _("Copy address"))
        self.Bind(wx.EVT_MENU, self.copy_path_to_clipboard, item)

        item = popupmenu.Append(-1, _("Paste address"))
        self.Bind(wx.EVT_MENU, self.set_path_from_clipboard, item)

        popupmenu.AppendSeparator()
        item = popupmenu.AppendCheckItem(-1, _("Automatic scrolling"))
        self.Bind(
            wx.EVT_MENU,
            ablib.etc.rfunc(self.choose_scroll_mode, SCROLL_MODE_MOTION),
            item,
        )
        item.Check(self.scrollmode == SCROLL_MODE_MOTION)

        item = popupmenu.AppendCheckItem(
            -1, _("Manual scrolling with pressed mouse button")
        )
        self.Bind(
            wx.EVT_MENU,
            ablib.etc.rfunc(
                self.choose_scroll_mode, SCROLL_MODE_LEFTRIGHT_DOWN
            ),
            item,
        )
        item.Check(self.scrollmode == SCROLL_MODE_LEFTRIGHT_DOWN)

        button = evt.GetEventObject()
        button.PopupMenu(popupmenu, evt.GetPosition())
        popupmenu.Destroy()

    def __motion_path_panel(self, evt):
        """Scroll to the right button position"""
        win_width = self.button_panel.GetSize()[0]
        scroll_width = self.button_panel.GetVirtualSize()[0]
        # Scrolling not necessary
        if win_width - 4 >= scroll_width:
            return
        # Auto scrolling, if mouse moves in window
        elif self.scrollmode == SCROLL_MODE_MOTION:
            button = evt.GetEventObject()
            mouse_pos_x = button.GetPosition()[0] + evt.GetX()
            mouse_pos_x_fac = float(scroll_width) / win_width
            x_width_fac = float(mouse_pos_x) / (win_width - 4)
            thumb_width = (win_width - 4 - 20 * mouse_pos_x_fac) * x_width_fac
            scroll_pos = (
                scroll_width
                - 10 * mouse_pos_x_fac
                - thumb_width
                - (scroll_width - mouse_pos_x * mouse_pos_x_fac)
            )
            self.button_panel.Scroll(int(scroll_pos), 0)
            self.scrolled_by_motion = True
        # Scrolling with pressed right or left mouse button
        elif self.scrollmode == SCROLL_MODE_LEFTRIGHT_DOWN:
            if evt.LeftIsDown() or evt.RightIsDown():
                mouse_pos_x = wx.GetMouseState().GetX()
                scroll_pos_x = self.button_panel.GetScrollPos(wx.HORIZONTAL)
                diff = mouse_pos_x - self.last_mouse_x
                if diff > 10 or diff < -10:
                    self.last_mouse_x = mouse_pos_x
                elif diff:
                    self.button_panel.Scroll(scroll_pos_x - diff, 0)
                    self.last_mouse_x = mouse_pos_x
                    self.scrolled_by_drag = True

    def __pressed_path_button(self, evt, index=None):
        """Called if a path button was clicked"""
        if self.scrolled_by_drag:
            self.scrolled_by_drag = False
            evt.Skip()
            return
        if index is None:
            button, path = self.button_home, None
        else:
            button, parts = self.buttons[index]
            path = join_path(parts)
        self.update_path(button, path)
        self.lastpath_index = 1
        evt.Skip()

    # ========== #

    def copy_path_to_clipboard(self, evt=None):
        """Copy the current path to the clipboard"""
        path = self.get_path()
        clipboard.set_text(path if path is not None else "None")

    def set_path_from_clipboard(self, evt=None):
        """Set the path from the clipboard"""
        path = clipboard.get_text().strip()
        if path and os.path.exists(path):
            self.set_path(path)

    def choose_scroll_mode(self, evt, mode):
        """Change the scroll mode"""
        self.scrollmode = mode

    def create_panel_buttons(self, path):
        """Create or update the path buttons"""
        if path is None:
            return
        path = os.path.normpath(path or os.getcwd())
        parts = split_path(path)
        # A drive 'C:' is drive-relative on windows; use its root 'C:\'
        path = join_path(parts)
        # Keep the buttons after the path, if it is a part of the last path
        keep_forward = is_part_of(parts, self.lastpath)
        if not keep_forward:
            # Delete obsolete buttons
            for i in range(len(parts), len(self.buttons)):
                self.buttons[i][0].Destroy()
                del self.buttons[i]
        button = None
        for i in range(len(parts)):
            subparts = parts[: i + 1]
            if i in self.buttons:
                # Update existing button
                button = self.buttons[i][0]
                if self.buttons[i][1] != subparts:
                    self.buttons[i][1] = subparts
                    button.SetLabel(subparts[i])
            else:
                # Create new button
                button = wx.Button(
                    self.button_panel,
                    -1,
                    subparts[i],
                    style=wx.BU_EXACTFIT,
                )
                self.buttons[i] = [button, subparts]
                self.button_box.Add(button, 0, wx.EXPAND | wx.RIGHT, 1)
                button.Bind(wx.EVT_MOTION, self.__motion_path_panel)
                button.Bind(
                    wx.EVT_LEFT_UP,
                    ablib.etc.rfunc(self.__pressed_path_button, i),
                )
                button.Bind(wx.EVT_RIGHT_UP, self.__popup_scroll_mode)

        # Update
        if not keep_forward:
            self.lastpath = path
        self.update_path(button, path)

    def update_path(self, button, path):
        """Update the path and raise the path event"""
        self.path = path
        # Update scroll panel
        self.button_panel.Layout()
        self.button_panel.setup_scrolling()
        # Activate current button
        if self.pressed_button:
            self.pressed_button.SetBackgroundColour(wx.NullColour)
            self.pressed_button.SetForegroundColour(wx.NullColour)
        button.SetBackgroundColour(self.highlight_colour)
        button.SetForegroundColour(self.highlight_text_colour)
        self.pressed_button = button
        self.Layout()
        # Set focus
        self.button_panel.make_child_visible(self.pressed_button)
        self.Update()
        self.update_pathlist(path)
        # Construct event
        evt = PathEvent(myEVT_BUTTON_PATH, self.GetId())
        evt.SetPath(path)
        self.GetEventHandler().ProcessEvent(evt)

    def update_pathlist(self, path):
        """Update the current path list"""
        if path:
            others = [p for p in self.pathlist if p != path]
            self.pathlist = [path] + others[: self.num_of_paths - 1]

    def set_pathlist(self, pathlist):
        """Set a new path list"""
        self.pathlist = list(pathlist)

    def get_pathlist(self):
        """Get the current path list"""
        return self.pathlist

    def set_path_by_popup_list(self, evt=None):
        """Set the new path by the popup path list"""
        dlg = PopupPathlist(self, self.pathlist)
        if dlg.ShowModal() and dlg.path:
            self.set_path(dlg.path, True)
        dlg.Destroy()

    def set_last_path(self, evt=None):
        """Set the last visited path"""
        if self.lastpath_index < len(self.pathlist):
            path = self.pathlist[self.lastpath_index]
            self.lastpath_index += 1
            self.set_path(path, False)

    def set_path(self, path, reset_last_index=True):
        """
        Set a new path.
        path = the new path; None shows the drives
        reset_last_index = reset the index of the last path. Important to go
                           back in the path list.
        """
        if path is None:
            self.update_path(self.button_home, path)
            self.lastpath_index = 0
        else:
            if os.path.isfile(path):
                path = os.path.dirname(path)
            self.create_panel_buttons(path)
            if reset_last_index:
                self.lastpath_index = 1

    def get_path(self):
        """Get the current path"""
        return self.path
