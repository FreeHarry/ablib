"""Console based on :class:`wx.TextCtrl`, e.g. for stdout and stderr."""

import logging
import threading
from collections.abc import Iterable

import wx

from ablib.ui.scaling import SizeSpec

logger = logging.getLogger(__name__)

# Interval in seconds in which a waiting thread checks if the GUI still runs
_CHECK_INTERVAL = 0.2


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
    """File-like object that shows text in a console like a terminal."""

    def __init__(self, textctrl: Console, thread_save: bool = False) -> None:
        """Set the console.

        ``thread_save`` allows writing from other threads than that of the GUI;
        they wait until the text is shown, but not after the end of the main
        loop or the console.
        """
        self.textctrl = textctrl
        self.linebuffer = ""
        self.thread_save = thread_save
        # Without it, a loop that has ended looks like one not yet started
        self.__loop_seen = False
        if thread_save:
            if wx.GetApp().IsMainLoopRunning():
                self.__loop_seen = True
            else:
                # Only the GUI thread may use the control
                wx.CallAfter(self.__watch_loop)

    def __watch_loop(self) -> None:
        """Wait for the start of the main loop."""
        if self.textctrl:  # not destroyed in between
            self.textctrl.Bind(wx.EVT_IDLE, self.__check_loop)

    def __check_loop(self, evt: wx.IdleEvent) -> None:
        """Notice the start of the main loop."""
        if wx.GetApp().IsMainLoopRunning():
            self.__loop_seen = True
            self.textctrl.Unbind(wx.EVT_IDLE, handler=self.__check_loop)
        evt.Skip()

    def __has_ended(self) -> bool:
        """Return `True` if the GUI won't show any more text."""
        # At the exit of Python, the main thread is finished for other threads
        if not self.textctrl or not threading.main_thread().is_alive():
            return True
        app = wx.GetApp()
        return self.__loop_seen and not (app and app.IsMainLoopRunning())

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
        text = ""
        replace = False  # the current line of the console
        returned = self.linebuffer.endswith("\r")
        for part in s.split("\r"):
            if part:
                if returned and not part.startswith("\n"):
                    lines, newline, _replaced = text.rpartition("\n")
                    text = lines + newline
                    replace = replace or not newline
                text += part
            returned = True

        self.textctrl.SetInsertionPointEnd()
        if replace:
            start = self.textctrl.get_cur_line_start_pos()
            self.textctrl.Replace(start, self.textctrl.GetLastPosition(), text)
        elif text:
            self.textctrl.WriteText(text)

        self.linebuffer = s
        self.textctrl.LineDown()
        if self.thread_save:
            return  # the GUI isn't blocked while other threads write
        try:
            wx.GetApp().Yield(onlyIfNeeded=True)
        except Exception as err:
            logger.debug(err, exc_info=True)  # yield is optional

    def write(self, s: str) -> None:
        r"""Write the string to the console.

        As in a terminal, text after ``\r`` overwrites the line, e.g. for a
        counter, but here nothing remains of a longer line.
        """
        if self.thread_save and not wx.IsMainThread():
            evt = threading.Event()
            wx.CallAfter(self.__write, s, evt)
            # A busy GUI shows the text later, e.g. one with a modal dialog
            while not self.__has_ended() and not evt.wait(_CHECK_INTERVAL):
                pass
        else:
            self.__write(s)

    def writelines(self, lines: Iterable[str]) -> None:
        """Write the strings to the console."""
        for s in lines:
            self.write(s)

    def flush(self) -> None:
        """Do nothing, as the text is already shown."""

    def isatty(self) -> bool:
        """Return `False`, as it isn't a real terminal."""
        return False
