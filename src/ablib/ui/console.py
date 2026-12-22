"""Console on a wx.TextCtrl, e.g. for stdout and stderr; can be thread-safe."""

import logging
import threading
from collections.abc import Iterable

import wx

from ablib.ui.scaling import SizeSpec

logger = logging.getLogger(__name__)


def get_default_font(size: int = 0, face_name: str = "Consolas") -> wx.Font:
    """Return the default font to text control."""
    if size:
        return wx.Font(wx.FontInfo(size).FaceName(face_name))
    return wx.Font(wx.FontInfo().FaceName(face_name))


class Console(wx.TextCtrl):
    def __init__(
        self,
        parent: wx.Window,
        text: str,
        font: wx.Font | None = None,
        size: SizeSpec = (-1, -1),
    ) -> None:
        """Create the console.

        :param parent: Parent window.
        :param text: Default text of the text control.
        :param font: Default font of the text control.
        :param size: Initial size.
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
        """Receive all mouse inputs."""
        if self.__accept_mouse_input:
            evt.Skip()

    def accept_mouse_input(self, state: bool = True) -> None:
        """Set acceptance of mouse input to the control."""
        self.__accept_mouse_input = state

    def get_correct_width(self, charsnum: int = 79) -> int:
        """Return the correct with of window from max char width."""
        x, _y = self.GetTextExtent(charsnum * "=")
        return x

    def get_cur_line(self) -> tuple[str, int]:
        """Return the current line."""
        caretpos = self.GetInsertionPoint()
        _isok, col, row = self.PositionToXY(caretpos)
        linetext = self.GetLineText(row)
        return linetext, col

    def get_cur_line_end_pos(self) -> int:
        """Return the zero based index of the last position of current line."""
        cur = self.GetInsertionPoint()
        _isok, col, row = self.PositionToXY(cur)
        return cur - col + self.GetLineLength(row)

    def get_cur_line_start_pos(self) -> int:
        """Return the zero-based index of the current line's first position."""
        cur = self.GetInsertionPoint()
        _isok, col, _row = self.PositionToXY(cur)
        return cur - col

    def show_last_line(self) -> None:
        """Show the last line in control."""
        self.ShowPosition(self.GetLastPosition())
        self.ScrollLines(1)
        self.SetInsertionPointEnd()


class RedirectTextOut:
    def __init__(self, textctrl: Console, thread_save: bool = False) -> None:
        """Redirect text to the given text control.

        :param textctrl: The wx.TextCtrl.
        :param thread_save: Wrap the redirecting write method in
            wx.CallAfter().
        """
        self.textctrl = textctrl
        self.linebuffer = ""
        self.thread_save = thread_save

    def __write(self, s: str, evt: threading.Event | None = None) -> None:
        """Execute writing the string to the text control."""
        if s:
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
            except Exception as err:  # noqa: BLE001 - yield is optional
                logger.debug(err)

        if evt is not None:
            evt.set()

    def write(self, s: str) -> None:
        """Write the string to the ext control."""
        if self.thread_save:
            # Call the function in the wx gui thread; using an event helps to
            # wait until the function is finish.
            evt = threading.Event()
            wx.CallAfter(self.__write, s, evt)
            evt.wait()
        else:
            self.__write(s)

    def writelines(self, lines: Iterable[str]) -> None:
        """Write a list of strings to the text control."""
        for s in lines:
            self.write(s)

    def flush(self) -> None:
        """Flush the line buffer of this text out."""
        self.linebuffer = "\r"
