"""Show and change paths in a scrolled button panel.

Every part of the path is a button; the visited paths are kept in a path list.
"""

import os
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, cast

import wx

import ablib.etc
from ablib.etc import StrPath, _  # init gettext translation
from ablib.ui import clipboard, theme

# Scrolling modes for children in the path panel (class PathCtrl)
#: Scroll a long path by moving the mouse over it.
SCROLL_MODE_MOTION = 0
#: Scroll a long path by dragging it with the left or right mouse button.
SCROLL_MODE_LEFTRIGHT_DOWN = 1

EVT_TYPE_BUTTON_PATH = wx.NewEventType()
#: Binds :class:`PathEvent`, sent when a path is set or chosen.
EVT_BUTTON_PATH = wx.PyEventBinder(EVT_TYPE_BUTTON_PATH, 1)

# ============================================================================ #


class PathEvent(wx.PyCommandEvent):
    """Event of the buttons in :class:`PathCtrl`."""

    def __init__(self, evt_type: int, id: int) -> None:
        super().__init__(evt_type, id)
        self.path: Path | None = None

    # ========== #

    def set_path(self, path: Path | None) -> None:
        """Set the path of the event."""
        self.path = path

    def get_path(self) -> Path | None:
        """Return the path of the event."""
        return self.path


# ============================================================================ #


class PopupPathlist(wx.Dialog):
    """Popup list to choose one of the paths."""

    def __init__(self, parent: wx.Window, choices: Sequence[str]) -> None:
        super().__init__(parent, -1, style=wx.SIMPLE_BORDER)
        self.path: str | None = None
        self.paths = choices
        self.capturemouse = False

        # Listbox
        items = [f"{i}:  {p}" for i, p in enumerate(self.paths)]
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

    def __release_mouse(self) -> None:
        """Release the captured mouse."""
        if self.capturemouse and self.lb.HasCapture():
            self.lb.ReleaseMouse()

    def __key_down(self, evt: wx.KeyEvent) -> None:
        """Close the popup list with the escape key."""
        if evt.GetKeyCode() == wx.WXK_ESCAPE:
            self.__release_mouse()
            self.EndModal(False)
        evt.Skip()

    def __list_box(self, evt: wx.MouseEvent) -> None:
        """Take the chosen path and close the popup list."""
        index = self.lb.GetSelection()
        if index > -1:
            self.path = self.paths[index]
        self.__release_mouse()
        self.EndModal(index > -1)

    def __idle(self, evt: wx.IdleEvent) -> None:
        """Close the popup list on a mouse click outside of it."""
        ms = wx.GetMouseState()
        if ms.LeftIsDown() and self.IsShown():
            x1, y1 = ms.GetX(), ms.GetY()
            if (
                not self.GetScreenRect().Contains(x1, y1)
                and not self.capturemouse
            ):
                self.lb.CaptureMouse()
                self.capturemouse = True


# ============================================================================ #


class PathPanel(wx.ScrolledWindow):
    """Horizontally scrolled panel for the path buttons.

    Modified from :class:`wx.lib.scrolledpanel.ScrolledPanel`.
    """

    def __init__(
        self,
        parent: wx.Window,
        id: int = -1,
        pos: wx.Point | tuple[int, int] = wx.DefaultPosition,
        size: wx.Size | tuple[int, int] = wx.DefaultSize,
        style: int = wx.TAB_TRAVERSAL,
        name: str = "scrolledpanel",
    ) -> None:
        super().__init__(parent, id, pos=pos, size=size, style=style, name=name)
        self.SetInitialSize(size)

    # ========== #

    def setup_scrolling(
        self, scroll_x: bool = True, scroll_y: bool = False
    ) -> None:
        """Set up the event handling needed for proper scrolling.

        Call it once the controls of the panel are constructed, so the size of
        the scrolling area can be determined.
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

    def make_child_visible(self, child: wx.Window | None = None) -> None:
        """Scroll just enough to show the child."""
        if not child:
            return

        sppu_x, _sppu_y = self.GetScrollPixelsPerUnit()
        vs_x, _vs_y = self.GetViewStart()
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
    """Buttons to choose a path; the chosen paths are kept in a list."""

    def __init__(
        self,
        parent: wx.Window,
        id: int = -1,
        path: StrPath | None = None,
        pathlist: Iterable[str] | None = None,
        pos: wx.Point | tuple[int, int] = wx.DefaultPosition,
        size: wx.Size | tuple[int, int] = wx.DefaultSize,
        highlight_colour: wx.Colour | str | None = None,
        scrollmode: int = SCROLL_MODE_MOTION,
        num_of_paths: int = 50,
    ) -> None:
        """Create the control.

        :param parent: Parent window.
        :param id: Window id.
        :param path: Start path; `None` shows the drives.
        :param pathlist: List of the last visited paths.
        :param pos: Position of the control.
        :param size: Size of the control.
        :param highlight_colour: Colour of the current path button; default is
            the system highlight colour. The text colour contrasts with it.
        :param scrollmode: :data:`SCROLL_MODE_MOTION` or
            :data:`SCROLL_MODE_LEFTRIGHT_DOWN`.
        :param num_of_paths: Maximal number of paths in the path list.
        """
        super().__init__(parent, id, pos, size)

        # Set as Path by set_path below
        self.path: Path | None = None if path is None else Path(path)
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
        self.pressed_button: wx.Button | None = None
        self.scrolled_by_drag = False
        self.scrolled_by_motion = False
        self.last_mouse_x = 0
        self.lastpath: Path | None = None
        self.buttons: dict[int, list[Any]] = {}  # index: [button, path]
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

    def __destroy(self, evt: wx.WindowDestroyEvent) -> None:
        """Stop the timer when the control is destroyed."""
        if evt.GetEventObject() is self:
            self.timer.Stop()
        evt.Skip()

    def __check_button_visible(self, evt: wx.TimerEvent) -> None:
        """Show the active button if the mouse is outside the panel."""
        if self.scrollmode == SCROLL_MODE_MOTION and self.scrolled_by_motion:
            ms = wx.GetMouseState()
            rect = self.button_panel.GetScreenRect()
            if not rect.Contains(ms.GetX(), ms.GetY()):
                self.button_panel.make_child_visible(self.pressed_button)
                self.scrolled_by_motion = False

    def __popup_scroll_mode(self, evt: wx.MouseEvent) -> None:
        """Show the popup menu of the button panel."""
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

        # Bound to the button panel and the path buttons only
        button = cast("wx.Window", evt.GetEventObject())
        button.PopupMenu(popupmenu, evt.GetPosition())
        popupmenu.Destroy()

    def __motion_path_panel(self, evt: wx.MouseEvent) -> None:
        """Scroll the buttons with the mouse."""
        win_width = self.button_panel.GetSize()[0]
        scroll_width = self.button_panel.GetVirtualSize()[0]
        # Scrolling not necessary
        if win_width - 4 >= scroll_width:
            return
        # Auto scrolling, if mouse moves in window
        elif self.scrollmode == SCROLL_MODE_MOTION:
            # Bound to the path buttons only
            button = cast("wx.Window", evt.GetEventObject())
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
        elif self.scrollmode == SCROLL_MODE_LEFTRIGHT_DOWN and (
            evt.LeftIsDown() or evt.RightIsDown()
        ):
            mouse_pos_x = wx.GetMouseState().GetX()
            scroll_pos_x = self.button_panel.GetScrollPos(wx.HORIZONTAL)
            diff = mouse_pos_x - self.last_mouse_x
            if diff > 10 or diff < -10:
                self.last_mouse_x = mouse_pos_x
            elif diff:
                self.button_panel.Scroll(scroll_pos_x - diff, 0)
                self.last_mouse_x = mouse_pos_x
                self.scrolled_by_drag = True

    def __pressed_path_button(
        self, evt: wx.Event, index: int | None = None
    ) -> None:
        """Handle a click on a path button."""
        if self.scrolled_by_drag:
            self.scrolled_by_drag = False
            evt.Skip()
            return
        if index is None:
            button, path = self.button_home, None
        else:
            button, path = self.buttons[index]
        self.update_path(button, path)
        self.lastpath_index = 1
        evt.Skip()

    # ========== #

    def copy_path_to_clipboard(
        self, evt: wx.CommandEvent | None = None
    ) -> None:
        """Copy the current path to the clipboard."""
        path = self.get_path()
        if path is not None:
            clipboard.set_text(str(path))

    def set_path_from_clipboard(
        self, evt: wx.CommandEvent | None = None
    ) -> None:
        """Set the path in the clipboard as current path."""
        path = clipboard.get_text().strip()
        if path and Path(path).exists():
            self.set_path(path)

    def choose_scroll_mode(self, evt: wx.CommandEvent, mode: int) -> None:
        """Change the scroll mode."""
        self.scrollmode = mode

    def create_panel_buttons(self, path: StrPath | None) -> None:
        """Create or update the path buttons."""
        if path is None:
            return
        newpath = Path(path)
        # A drive 'C:' is drive-relative on windows; use its root 'C:\'
        if newpath.drive and not newpath.root:
            newpath = Path(newpath.drive + os.sep)
        newpath = Path(os.path.normpath(newpath.absolute()))
        parts = newpath.parts
        # Keep the buttons after the path, if it is a part of the last path
        keep_forward = bool(
            self.lastpath and self.lastpath.is_relative_to(newpath)
        )
        if not keep_forward:
            # Delete obsolete buttons
            for i in range(len(parts), len(self.buttons)):
                self.buttons[i][0].Destroy()
                del self.buttons[i]
        button = None
        for i, part in enumerate(parts):
            label = wx.Control.EscapeMnemonics(part)  # shows "&" in dir names
            subpath = Path(*parts[: i + 1])
            if i in self.buttons:
                # Update existing button
                button = self.buttons[i][0]
                if self.buttons[i][1] != subpath:
                    self.buttons[i][1] = subpath
                    button.SetLabel(label)
            else:
                # Create new button
                button = wx.Button(
                    self.button_panel, -1, label, style=wx.BU_EXACTFIT
                )
                self.buttons[i] = [button, subpath]
                self.button_box.Add(button, 0, wx.EXPAND | wx.RIGHT, 1)
                button.Bind(wx.EVT_MOTION, self.__motion_path_panel)
                button.Bind(
                    wx.EVT_LEFT_UP,
                    ablib.etc.rfunc(self.__pressed_path_button, i),
                )
                button.Bind(wx.EVT_RIGHT_UP, self.__popup_scroll_mode)

        # Update
        if not keep_forward:
            self.lastpath = newpath
        # An absolute path has at least one part, so a button
        self.update_path(cast("wx.Button", button), newpath)

    def update_path(self, button: wx.Button, path: Path | None) -> None:
        """Set the path of the button and send the path event."""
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
        evt = PathEvent(EVT_TYPE_BUTTON_PATH, self.GetId())
        evt.set_path(path)
        self.GetEventHandler().ProcessEvent(evt)

    def update_pathlist(self, path: StrPath | None) -> None:
        """Add the path to the path list, which holds strings."""
        if path:
            pathstr = str(path)
            others = [p for p in self.pathlist if p != pathstr]
            self.pathlist = [pathstr, *others[: self.num_of_paths - 1]]

    def set_pathlist(self, pathlist: Iterable[str]) -> None:
        """Set a new path list."""
        self.pathlist = list(pathlist)

    def get_pathlist(self) -> list[str]:
        """Return the path list."""
        return self.pathlist

    def set_path_by_popup_list(self, evt: wx.Event | None = None) -> None:
        """Choose the path from the popup list."""
        dlg = PopupPathlist(self, self.pathlist)
        if dlg.ShowModal() and dlg.path:
            self.set_path(dlg.path, True)
        dlg.Destroy()

    def set_last_path(self, evt: wx.Event | None = None) -> None:
        """Go back to the last visited path."""
        if self.lastpath_index < len(self.pathlist):
            path = self.pathlist[self.lastpath_index]
            self.lastpath_index += 1
            self.set_path(path, False)

    def set_path(
        self, path: StrPath | None, reset_last_index: bool = True
    ) -> None:
        """Set a new path; `None` shows the drives.

        For a file, its dir is set.

        ``reset_last_index`` lets :meth:`set_last_path` start again at the
        latest path.
        """
        if path is None:
            self.update_path(self.button_home, path)
            self.lastpath_index = 0
        else:
            newpath = Path(path)
            if newpath.is_file():
                newpath = newpath.parent
            self.create_panel_buttons(newpath)
            if reset_last_index:
                self.lastpath_index = 1

    def get_path(self) -> Path | None:
        """Return the current path; `None` if the drives are shown."""
        return self.path
