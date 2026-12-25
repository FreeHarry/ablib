"""Console based on :class:`wx.TextCtrl`, e.g. for stdout and stderr."""

import logging
import threading
from collections.abc import Iterable

import wx

from ablib.ui.scaling import SizeSpec

logger = logging.getLogger(__name__)


def get_default_font(size: int = 0, face_name: str = "Consolas") -> wx.Font:
    """Return the default font of the console."""
    if size:
        return wx.Font(wx.FontInfo(size).FaceName(face_name))
    return wx.Font(wx.FontInfo().FaceName(face_name))


class Console(wx.TextCtrl):
    """Console on a text control."""

    def __init__(
        self,
        parent: wx.Window,
        text: str,
        font: wx.Font | None = None,
        size: SizeSpec = (-1, -1),
    ) -> None:
        """Create the console with an initial text.

        ``font`` is by default that of :func:`get_default_font`.
        """
        super().__init__(
            parent,
            -1,
            text,
            size=size,
            style=wx.TE_MULTILINE
            | wx.TE_READONLY
            | wx.CLIP_CHILDREN
            | wx.TE_DONTWRAP
            | wx.TE_RICH
            | wx.ALWAYS_SHOW_SB,
        )

        self.SetFont(font or get_default_font())  # set text font
        self.SetCursor(wx.STANDARD_CURSOR)

        # Allow controlling of mouse events
        self.__accept_mouse_input = True
        self.Bind(wx.EVT_MOUSE_EVENTS, self.mouse_op)

    def mouse_op(self, evt: wx.MouseEvent) -> None:
        """Pass on the mouse events only if mouse input is accepted."""
        if self.__accept_mouse_input:
            evt.Skip()

    def accept_mouse_input(self, state: bool = True) -> None:
        """Accept or ignore mouse input."""
        self.__accept_mouse_input = state

    def get_correct_width(self, charsnum: int = 79) -> int:
        """Return the window width for a number of characters per line."""
        x, _y = self.GetTextExtent(charsnum * "=")
        return x

    def get_cur_line(self) -> tuple[str, int]:
        """Return the text of the current line and the caret column."""
        caretpos = self.GetInsertionPoint()
        _isok, col, row = self.PositionToXY(caretpos)
        linetext = self.GetLineText(row)
        return linetext, col

    def get_cur_line_end_pos(self) -> int:
        """Return the zero-based position of the end of the current line."""
        cur = self.GetInsertionPoint()
        _isok, col, row = self.PositionToXY(cur)
        return cur - col + self.GetLineLength(row)

    def get_cur_line_start_pos(self) -> int:
        """Return the zero-based position of the start of the current line."""
        cur = self.GetInsertionPoint()
        _isok, col, _row = self.PositionToXY(cur)
        return cur - col

    def show_last_line(self) -> None:
        """Scroll to the last line."""
        self.ShowPosition(self.GetLastPosition())
        self.ScrollLines(1)
        self.SetInsertionPointEnd()


class RedirectTextOut:
    """File-like object that redirects text to a console."""

    def __init__(self, textctrl: Console, thread_save: bool = False) -> None:
        """Set the console.

        ``thread_save`` allows writing from other threads than that of the GUI;
        they wait until the text is shown. Don't use it in the GUI thread.
        """
        self.textctrl = textctrl
        self.linebuffer = ""
        self.thread_save = thread_save

    def __write(self, s: str, evt: threading.Event | None = None) -> None:
        """Write the string to the console; set the event when done."""
        try:
            if s:
                self.__show(s)
        finally:
            # Also on errors, else the writing thread waits forever
            if evt is not None:
                evt.set()

    def __show(self, s: str) -> None:
        """Show the string in the console."""
        text = s.rstrip("\r")
        self.textctrl.SetInsertionPointEnd()
        if not s.startswith("\n") and self.linebuffer.endswith("\r"):
            start = self.textctrl.get_cur_line_start_pos()
            end = start + len(text)
            self.textctrl.Replace(start, end, text)
        else:
            self.textctrl.WriteText(text)

        self.linebuffer = s
        self.textctrl.LineDown()
        try:
            wx.GetApp().Yield(onlyIfNeeded=False)
        except Exception as err:
            logger.debug(err, exc_info=True)  # yield is optional

    def write(self, s: str) -> None:
        r"""Write the string to the console.

        A string following one that ends with ``\r`` overwrites the line.
        """
        if self.thread_save:
            # Call the function in the wx gui thread; using an event helps to
            # wait until the function is finish.
            evt = threading.Event()
            wx.CallAfter(self.__write, s, evt)
            evt.wait()
        else:
            self.__write(s)

    def writelines(self, lines: Iterable[str]) -> None:
        """Write the strings to the console."""
        for s in lines:
            self.write(s)

    def flush(self) -> None:
        """Let the next string overwrite the current line."""
        self.linebuffer = "\r"
