"""Save and reload the dimensions of windows, dialogs and perspectives.

Perspectives come from aui.AuiManager and wx.SplitterWindow.

Notes:
- aui widgets needs the methods LoadPerspective and SavePerspective!
- wx.SplitterWindow have to be initialized before loading dimension!
"""

import hashlib
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

import wx
import wx.aui as aui

# Supported windows: wx.Frame, wx.Dialog, aui.AuiManager, wx.SplitterWindow
type DimWindow = wx.Window | aui.AuiManager

# Saves the md5 hash values to the windows for faster reloading within the
# Same instance
_id_cache: dict[str, str] = {}

# Supported window types
TYP_DEFAULT = 0  # wx.Frame, wx.Dialog
TYP_AUI_MANAGER = 1  # aui.AuiManager
TYP_SPLITTER_WINDOW = 2  # wx.SplitterWindow


class Dimension(dict[str, Any]):
    def __init__(
        self,
        data: Mapping[str, Any] | None = None,
        cleaning_perspective_attr: Sequence[str] | None = None,
    ) -> None:
        """Load and save the dimensions of windows and dialogs.

        It especially supports the perspectives of aui.AuiManager and
        wx.SplitterWindow.

        :param data: Dict like {id: dimension_info} or another Dimension.
        :param cleaning_perspective_attr: aui.AuiManager perspective string
            attributes to clean when saving.
        """
        super().__init__()
        if data is not None:
            self.update(data)

        self.cleaning_perspective_attr: Sequence[str] = (
            []
            if cleaning_perspective_attr is None
            else cleaning_perspective_attr
        )
        # The window type follows from the type id, so Any per entry
        self.__id2win: dict[str, tuple[Any, int]] = {}

    def __load_dimension_directly(
        self, idn: str, upd_aui_perspective: bool = False
    ) -> None:
        """Load and set the window dimensions directly from the id.

        :param idn: See :meth:`get_id2win`.
        :param upd_aui_perspective: Realise the saved perspective on screen.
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

    def __save_dimension_directly(self, idn: str) -> None:
        """Save the window dimensions directly to the id.

        :param idn: See :meth:`get_id2win`.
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

    def __bind_close_event(self, idn: str) -> None:
        """Save the dimensions automatically when the window closes.

        :param idn: See :meth:`get_id2win`.
        """
        win, _typ = self.__id2win[idn]

        def bypass(
            func: Callable[..., None], *args: object
        ) -> Callable[[wx.CloseEvent], None]:
            def execute(evt: wx.CloseEvent) -> None:
                return func(evt, *args)

            return execute

        win.Bind(wx.EVT_CLOSE, bypass(self.__win_close_event, idn))

    def __win_close_event(self, evt: wx.CloseEvent, idn: str) -> None:
        """Save the dimensions to the id on a close event.

        :param idn: See :meth:`get_id2win`.
        """
        self.__save_dimension_directly(idn)
        evt.Skip()

    def __get_monitor_area(self, monitor: int) -> wx.Rect:
        """Return the area rect of the given monitor.

        If the monitor doesn't exist, return the area of the primary monitor.

        :param monitor: Monitor number, starting from zero.
        """
        for i in range(wx.Display.GetCount()):
            if i == monitor:
                return wx.Display(i).GetClientArea()
        return wx.Display(0).GetClientArea()

    def __is_rect_visible_on_display(
        self, rect: wx.Rect, area: wx.Rect, ratio: float = 1
    ) -> bool:
        """Return True if rect is visible on the physical screen.

        :param rect: Outer rectangle of the window to check.
        :param area: Outer rectangle of the monitor.
        :param ratio: Outside ratio of the rectangle in percent, 0 to 100.
        """
        if 0 > ratio > 99:
            raise ValueError("invalid ratio. Allowed is only 0-99")

        rw = rect.width * ratio * 0.01
        rh = rect.height * ratio * 0.01
        return not (
            rect.x + rw < area.x
            or rect.y < area.y
            or rect.x + rect.width - rw > area.x + area.width
            or rect.y + rect.height - rh > area.y + area.height
        )

    def __clean_perspective(self, data: str, *attr: str) -> str:
        """Clean the attributes from a wxAuiManager perspective string.

        :param attr: Attributes to clean from the perspective string.
        """
        if attr:
            data = data.replace("\\;", "\b")
            data = re.sub(r"[;|](({})=[^;]*)".format("|".join(attr)), "", data)
            data = data.replace("\b", "\\;")
        return data

    def __register_win(
        self,
        win: DimWindow,
        idn: str,
        auto_save_with_close_event: bool = False,
    ) -> None:
        """Register a window to its id.

        :param win: Window to register.
        :param idn: See :meth:`get_id2win`.
        :param auto_save_with_close_event: Save the dimensions automatically
            on a close event.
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

    def get_id2win(self, win: DimWindow | None) -> str:
        """Return a unique id for the window.

        The id is a hash of the window and all parent class names, like a
        pseudo object path.

        :param win: Window to register.
        """
        # Build a pseudo object path
        obj_path: list[type | tuple[type, str]] = []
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

        m = hashlib.md5(usedforsecurity=False)
        m.update(win_id.encode())
        return _id_cache.setdefault(win_id, m.hexdigest())

    def has_dim(self, win: DimWindow) -> bool:
        """Returns True if a dimension exist for the given window."""
        idn = self.get_id2win(win)
        return idn in self

    def get_dim(self, win: DimWindow) -> str | list[Any] | None:
        """Get the currently saved dimensions to the given window."""
        idn = self.get_id2win(win)
        return self.get(idn, None)

    def load_dim(
        self,
        win: DimWindow,
        upd_aui_perspective: bool = False,
        auto_save_with_close_event: bool = False,
        fit_if_not_exist: bool = False,
    ) -> None:
        """Load and set the window dimensions.

        :param win: Window to register.
        :param upd_aui_perspective: Realise the saved perspective on screen.
        :param auto_save_with_close_event: See :meth:`__register_win`.
        :param fit_if_not_exist: Call win.Fit() if no dimension exists.
        """
        idn = self.get_id2win(win)
        self.__register_win(win, idn, auto_save_with_close_event)
        self.__load_dimension_directly(idn, upd_aui_perspective)
        if fit_if_not_exist and not self.has_dim(win):
            # Bug: an AuiManager has no GetSizer or Fit; fit_if_not_exist fails
            sizer = win.GetSizer()  # ty: ignore[missing-union-attribute]
            if sizer:
                sizer.SetSizeHints(win)  # ty: ignore[invalid-argument-type]
            else:
                win.Fit()  # ty: ignore[missing-union-attribute]

    def save_dim(self, win: DimWindow) -> None:
        """Save the window dimensions.

        :param win: Window to register.
        """
        idn = self.get_id2win(win)
        self.__register_win(win, idn)
        self.__save_dimension_directly(idn)

    def remove_dim(
        self, *windows: DimWindow, exclude: Iterable[DimWindow] = ()
    ) -> None:
        """Remove and unregister the windows not in exclude.

        Without windows, all are removed except those in exclude.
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
