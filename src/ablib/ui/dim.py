"""Save and reload the dimensions of windows, dialogs and perspectives.

Perspectives come from :class:`wx.aui.AuiManager` and
:class:`wx.SplitterWindow`. A splitter window has to be initialised before
loading its dimension.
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
    """Dimensions of windows and dialogs, to save and restore them."""

    def __init__(
        self,
        data: Mapping[str, Any] | None = None,
        cleaning_perspective_attr: Sequence[str] | None = None,
    ) -> None:
        """Set the dimensions saved before as ``data``.

        ``cleaning_perspective_attr`` are attributes to remove from AUI
        perspective strings when saving.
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
        # Ids of the windows with a bound close event
        self.__auto_save_ids: set[str] = set()

    def __load_dimension_directly(
        self, idn: str, upd_aui_perspective: bool = False
    ) -> None:
        """Set the saved dimensions of the id to its window.

        ``upd_aui_perspective`` shows a saved perspective on the screen.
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
        """Save the dimensions of the window registered to the id."""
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
        """Save the dimensions automatically when the window closes."""
        win, _typ = self.__id2win[idn]

        def bypass(
            func: Callable[..., None], *args: object
        ) -> Callable[[wx.CloseEvent], None]:
            def execute(evt: wx.CloseEvent) -> None:
                return func(evt, *args)

            return execute

        win.Bind(wx.EVT_CLOSE, bypass(self.__win_close_event, idn))

    def __win_close_event(self, evt: wx.CloseEvent, idn: str) -> None:
        """Save the dimensions to the id on a close event."""
        if idn in self.__id2win:  # not removed in between
            self.__save_dimension_directly(idn)
        evt.Skip()

    def __get_monitor_area(self, monitor: int) -> wx.Rect:
        """Return the area of the monitor, counted from zero.

        If it doesn't exist, return the area of the primary monitor.
        """
        for i in range(wx.Display.GetCount()):
            if i == monitor:
                return wx.Display(i).GetClientArea()
        return wx.Display(0).GetClientArea()

    def __is_rect_visible_on_display(
        self, rect: wx.Rect, area: wx.Rect, ratio: float = 1
    ) -> bool:
        """Return `True` if the rectangle is visible within the monitor area.

        :param rect: Outer rectangle of the window to check.
        :param area: Outer rectangle of the monitor.
        :param ratio: Percentage of the rectangle that may be outside, 0 to 99.
        :raises ValueError: If ``ratio`` is invalid.
        """
        if not 0 <= ratio <= 99:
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
        """Clean the attributes ``*attr`` from an AUI perspective string."""
        if attr:
            # Values contain the separators ';' and '|' only escaped
            names = "|".join(attr)
            data = re.sub(rf"(?<!\\)[;|]({names})=(\\[;|]|[^;|])*", "", data)
        return data

    def __register_win(
        self,
        win: DimWindow,
        idn: str,
        auto_save_with_close_event: bool = False,
    ) -> None:
        """Register the window to its id.

        ``auto_save_with_close_event`` saves the dimensions when the window
        closes. Raise :exc:`TypeError` if the window type isn't supported.
        """
        if idn not in self.__id2win or self.__id2win[idn][0] is not win:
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
            self.__auto_save_ids.discard(idn)

        if auto_save_with_close_event and idn not in self.__auto_save_ids:
            self.__bind_close_event(idn)
            self.__auto_save_ids.add(idn)

    # ========== #

    def get_id2win(self, win: DimWindow | None) -> str:
        """Return the id of the window.

        It depends on the classes of the window and all its parents, so windows
        with the same classes share it.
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
        """Return `True` if a dimension exists for the window."""
        idn = self.get_id2win(win)
        return idn in self

    def get_dim(self, win: DimWindow) -> str | list[Any] | None:
        """Return the saved dimension of the window, or `None`."""
        idn = self.get_id2win(win)
        return self.get(idn, None)

    def load_dim(
        self,
        win: DimWindow,
        upd_aui_perspective: bool = False,
        auto_save_with_close_event: bool = False,
        fit_if_not_exist: bool = False,
    ) -> None:
        """Register the window and set its saved dimension.

        :param win: Window, dialog or perspective.
        :param upd_aui_perspective: Show a saved perspective on the screen.
        :param auto_save_with_close_event: Save the dimension automatically when
            the window closes.
        :param fit_if_not_exist: Fit the window to its content if no dimension
            exists.
        """
        idn = self.get_id2win(win)
        self.__register_win(win, idn, auto_save_with_close_event)
        self.__load_dimension_directly(idn, upd_aui_perspective)
        if fit_if_not_exist and not self.has_dim(win):
            if isinstance(win, aui.AuiManager):
                win = win.GetManagedWindow()
            sizer = win.GetSizer()
            if sizer:
                sizer.SetSizeHints(win)
            else:
                win.Fit()

    def save_dim(self, win: DimWindow) -> None:
        """Register the window and save its dimension."""
        idn = self.get_id2win(win)
        self.__register_win(win, idn)
        self.__save_dimension_directly(idn)

    def remove_dim(
        self, *windows: DimWindow, exclude: Iterable[DimWindow] = ()
    ) -> None:
        """Unregister the windows and remove their dimensions.

        Without ``windows``, all are removed. Those in ``exclude`` are kept.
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
