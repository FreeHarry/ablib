# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Can be use to save and reload dimensions of windows, dialogs and even
perspective information from aui.AuiManager and wx.SplitterWindow.

Notes:
- aui widgets needs the methods LoadPerspective and SavePerspective!
- wx.SplitterWindow have to be initialized before loading dimension!
"""

import hashlib
import re

import wx
from wx.lib.agw import aui as aui

# Saves the md5 hash values to the windows for faster reloading within the
# Same instance
_id_cache = {}

# Supported window types
TYP_DEFAULT = 0  # wx.Frame, wx.Dialog
TYP_AUI_MANAGER = 1  # aui.AuiManager
TYP_SPLITTER_WINDOW = 2  # wx.SplitterWindow


class Dimension(dict):
    def __init__(self, data=None, cleaning_perspective_attr=[]):
        """
        This class allow to load and save dimensions of windows and dialogs.
        It supports especially loading and saving perspective information
        from aui.AuiManager and wx.SplitterWindow.
        data = dict like {id:dimension_info} or another Dimension object
        cleaning_perspective_attr = aui.AuiManager perspective string attr,
                                    that should be cleaned at saving
        """
        super().__init__()
        if data is not None:
            self.update(data)

        self.cleaning_perspective_attr = cleaning_perspective_attr
        self.__id2win = {}

    def __load_dimension_directly(self, idn, upd_aui_perspective=False):
        """
        Load and set window dimensions directly from id.
        idn = see the doc of self.get_id2win
        upd_aui_perspective = is True, realizing the saved perspective on
                              screen
        """
        if idn in self:
            win, typ = self.__id2win[idn]
            if typ == TYP_AUI_MANAGER:
                win.LoadPerspective(self[idn], upd_aui_perspective)
            elif typ == TYP_SPLITTER_WINDOW:
                rect, splitmode, sashpos, is_split = self[idn]
                win.SetSize(wx.Rect(*rect))

                # Setting sash position also after initializing just a single
                # pane, stores it in background for a later use when splitting!
                pane1, pane2 = win.GetWindow1(), win.GetWindow2()
                if win.IsSplit():
                    if is_split:
                        win.SetSplitMode(splitmode)
                        win.SetSashPosition(sashpos)
                    else:
                        win.Unsplit(pane2)
                        win.SetSashPosition(sashpos, False)  # stores it!
                elif is_split and pane2 is not None:
                    if splitmode == wx.SPLIT_VERTICAL:
                        win.SplitVertically(pane1, pane2, sashpos)
                    else:
                        win.SplitHorizontally(pane1, pane2, sashpos)
                else:
                    win.Initialize(pane1)
                    win.SetSashPosition(sashpos, False)  # stores it!
            else:
                try:
                    monitor, rect, is_maximized = self[idn]
                except ValueError:
                    monitor = 0
                    rect, is_maximized = self[idn]

                rect = wx.Rect(*rect)
                area = self.__get_monitor_area(monitor)

                # Never go below the minimal required size. The saved size can
                # be too small, e.g. if the system scaling has been changed.
                minsize = win.GetMinSize()
                rect.SetWidth(max(rect.width, minsize.width))
                rect.SetHeight(max(rect.height, minsize.height))

                # Just allow maximal display size
                if rect.width > area.width:
                    rect.SetWidth(area.width)
                if rect.height > area.height:
                    rect.SetHeight(area.height)

                # Center window on screen, if window is not correct visible
                if not self.__is_rect_visible_on_display(rect, area):
                    rect.SetX((area.width - rect.width) // 2)
                    rect.SetY((area.height - rect.height) // 2)
                    win.SetSize(
                        area.x + rect.x,
                        area.y + rect.y,
                        rect.width,
                        rect.height,
                    )
                else:
                    win.SetSize(rect)

                # Maximize window if it true
                if is_maximized:
                    win.Maximize(is_maximized)

    def __save_dimension_directly(self, idn):
        """
        Save window dimensions directly to id.
        idn = see the doc of self.get_id2win
        """
        win, typ = self.__id2win[idn]
        if typ == TYP_AUI_MANAGER:
            perspective = win.SavePerspective()
            if self.cleaning_perspective_attr:
                attr = self.cleaning_perspective_attr
                self[idn] = self.__clean_perspective(perspective, *attr)
            else:
                self[idn] = perspective
        elif typ == TYP_SPLITTER_WINDOW:
            old = self.get(idn, None)
            rect = list(win.GetRect())
            splitmode = int(win.GetSplitMode())
            sashpos = win.GetSashPosition()
            is_split = win.IsSplit()
            if not is_split and old:
                sashpos = old[2]  # save last real value!
            self[idn] = [rect, splitmode, sashpos, is_split]
        else:
            # Restore window, if iconized
            if win.IsIconized():
                win.Iconize(False)

            # Restore window, if maximized
            is_maximized = win.IsMaximized()
            if is_maximized:
                win.Maximize(False)

            # Save position and size options now of the restored window
            rect = list(win.GetRect())
            monitor = wx.Display().GetFromWindow(win)
            self[idn] = [monitor, rect, is_maximized]

    def __bind_close_event(self, idn):
        """
        Bind close event to window; that is, to save dimensions automatically
        if window will be closed.
        idn = see the doc of self.get_id2win
        """
        win, typ = self.__id2win[idn]

        def bypass(*args):
            func, args = args[0], args[1:]

            def execute(evt):
                return func(evt, *args)

            return execute

        win.Bind(wx.EVT_CLOSE, bypass(self.__win_close_event, idn))

    def __win_close_event(self, evt, idn):
        """
        Execute dimension saving to id, raised of close event.
        idn = see the doc of self.get_id2win
        """
        self.__save_dimension_directly(idn)
        evt.Skip()

    def __get_monitor_area(self, monitor):
        """
        Returns the area rect to the given monitor. If given monitor not exist
        returns the area from primary monitor.
        monitor = the monitor number; starts from zero
        """
        for i in range(wx.Display.GetCount()):
            if i == monitor:
                return wx.Display(i).GetClientArea()
        return wx.Display(0).GetClientArea()

    def __is_rect_visible_on_display(self, rect, area, ratio=1):
        """
        Returns True if rect is visible on physical screen, else False.
        rect = the outside rectangle from a checking window
        area = the outside rectangle from monitor
        ratio = rectangle outside ratio in percent; range from 0 to 100.
        """
        if 0 > ratio > 99:
            raise ValueError("invalid ratio. Allowed is only 0-99")

        rw = rect.width * ratio * 0.01
        rh = rect.height * ratio * 0.01
        if rect.x + rw < area.x or rect.y < area.y:
            return False
        elif rect.x + rect.width - rw > area.x + area.width:
            return False
        elif rect.y + rect.height - rh > area.y + area.height:
            return False
        return True

    def __clean_perspective(self, data, *attr):
        """
        Clean given attributes from wxAuiManager perspective string
        attr = attributes to clean from perspective string
        """
        if attr:
            data = data.replace("\\;", "\b")
            data = re.sub(r"[;|](({})=[^;]*)".format("|".join(attr)), "", data)
            data = data.replace("\b", "\\;")
        return data

    def __register_win(self, win, idn, auto_save_with_close_event=False):
        """
        Register a window to its id.
        win = the registering window
        idn = see the doc of self.get_id2win
        auto_save_with_close_event = if True save dimensions automatically
                                     by raising a close event
        """
        if idn not in self.__id2win or self.__id2win[idn] != win:
            if isinstance(win, (wx.Frame, wx.Dialog)):
                typ = TYP_DEFAULT
            elif isinstance(win, aui.AuiManager):
                typ = TYP_AUI_MANAGER
            elif isinstance(win, wx.SplitterWindow):
                typ = TYP_SPLITTER_WINDOW
            else:
                errmsg = "Window type '{}' not supported!"
                raise TypeError(errmsg.format(type(win)))

            self.__id2win[idn] = (win, typ)
            if auto_save_with_close_event:
                self.__bind_close_event(idn)

    # ========== #

    def get_id2win(self, win):
        """
        Returns a special id for given window. The id is a hash value from
        the representaion of window and all parent classnames, like a
        pseudo object path.
        win = the registering window
        """
        # Build a pseudo object path
        obj_path = []
        while win:
            if isinstance(win, aui.AuiManager):
                win = win.GetManagedWindow()
                obj_path.insert(0, (win.__class__, "aui"))
            else:
                obj_path.insert(0, win.__class__)
            win = win.GetParent()

        # Return the hash of pseudo object path
        win_id = str(obj_path)
        if win_id in _id_cache:
            return _id_cache[win_id]

        m = hashlib.md5()
        m.update(win_id.encode())
        return _id_cache.setdefault(win_id, m.hexdigest())

    def has_dim(self, win):
        """Returns True if a dimension exist for the given window"""
        idn = self.get_id2win(win)
        return idn in self

    def get_dim(self, win):
        """Get the currently saved dimensions to the given window"""
        idn = self.get_id2win(win)
        return self.get(idn, None)

    def load_dim(
        self,
        win,
        upd_aui_perspective=False,
        auto_save_with_close_event=False,
        fit_if_not_exist=False,
    ):
        """
        Load and set window dimensions.
        win = the registering window
        upd_aui_perspective = is True, realizing the saved perspective on
                              screen
        auto_save_with_close_event = see the doc of self.__register_win
        fit_if_not_exist = if True, call win.Fit() if no dimension exist
        """
        idn = self.get_id2win(win)
        self.__register_win(win, idn, auto_save_with_close_event)
        self.__load_dimension_directly(idn, upd_aui_perspective)
        if fit_if_not_exist and not self.has_dim(win):
            sizer = win.GetSizer()
            if sizer:
                sizer.SetSizeHints(win)
            else:
                win.Fit()

    def save_dim(self, win):
        """
        Save window dimensions.
        win = the registering window
        """
        idn = self.get_id2win(win)
        self.__register_win(win, idn)
        self.__save_dimension_directly(idn)

    def remove_dim(self, *windows, exclude=[]):
        """
        Remove and unregister the given windows that aren't in exclude. If no
        window was given, all will be removed except those are in exclude!
        """
        if not windows:
            ids = list(self.keys())
        else:
            ids = [self.get_id2win(win) for win in windows]

        exclude_ids = [self.get_id2win(win) for win in exclude]
        for idn in ids:
            if idn not in exclude_ids:
                self.__id2win.pop(idn, None)
                self.pop(idn, None)
