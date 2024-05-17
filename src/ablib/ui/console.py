# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
A console implemented with a wx.TextCtrl; e.g. allows stdout and stderr
output to text control and can also be made thread save.
"""

import logging
import threading

import wx

logger = logging.getLogger(__name__)


def get_default_font(size=0, face_name="Consolas"):
    """Returns the default font to text control"""
    if size:
        return wx.Font(wx.FontInfo(size).FaceName(face_name))
    return wx.Font(wx.FontInfo().FaceName(face_name))


class Console(wx.TextCtrl):
    def __init__(self, parent, text, font=None, size=(-1, -1)):
        """
        parent = parent class
        text = default text of text control
        font = default font of text control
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

    def mouse_op(self, evt):
        """Receive all mouse inputs"""
        if self.__accept_mouse_input:
            evt.Skip()

    def accept_mouse_input(self, state=True):
        """Set acceptance of mouse input to the control"""
        self.__accept_mouse_input = state

    def get_correct_width(self, charsnum=79):
        """Returns the correct with of window from max charwidht"""
        x, y = self.GetTextExtent(charsnum * "=")
        return x

    def get_cur_line(self):
        """Returns the current line"""
        caretpos = self.GetInsertionPoint()
        isok, col, row = self.PositionToXY(caretpos)
        linetext = self.GetLineText(row)
        return linetext, col

    def get_cur_line_end_pos(self):
        """Returns the zero based index of the last position of current line"""
        cur = self.GetInsertionPoint()
        isok, col, row = self.PositionToXY(cur)
        return cur - col + self.GetLineLength(row)

    def get_cur_line_start_pos(self):
        """Returns the zero based index of the first position of current line"""
        cur = self.GetInsertionPoint()
        isok, col, row = self.PositionToXY(cur)
        return cur - col

    def show_last_line(self):
        """Shows the last line in control"""
        self.ShowPosition(self.GetLastPosition())
        self.ScrollLines(1)
        self.SetInsertionPointEnd()


class RedirectTextOut:
    def __init__(self, textctrl, thread_save=False):
        """
        This class can redirect text to the given textctrl.
        textctrl = the wx.TextCtrl
        thread_save = if True, starts the redirect write-method wrapped in the
                      wx.CallAfter() function.
        """
        self.textctrl = textctrl
        self.linebuffer = ""
        self.thread_save = thread_save

    def __write(self, s, evt=None):
        """Execute writing the string to the text control"""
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
            except Exception as err:
                logger.debug(err)

        if evt is not None:
            evt.set()

    def write(self, s):
        """Write the string to the ext control"""
        if self.thread_save:
            # Call the function in the wx gui thread; using an event helps to
            # wait until the function is finish.
            evt = threading.Event()
            wx.CallAfter(self.__write, s, evt)
            evt.wait()
        else:
            self.__write(s)

    def writelines(self, lines):
        """Write a list of strings to the text control"""
        for s in lines:
            self.write(s)

    def flush(self):
        """Flush the linebuffer of this text out"""
        self.linebuffer = "\r"


# ============================================================================ #


class TestDialog(wx.Dialog):
    def __init__(self, parent, title):
        super().__init__(
            parent,
            -1,
            title,
            (-1, -1),
            (500, 300),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.SetIcon(wx.GetApp().GetTopWindow().GetIcon())

        self.Bind(wx.EVT_CLOSE, self.close_window)

        self.console = Console(self, "")
        self.textout = RedirectTextOut(self.console)

        self.test_btn1 = wx.Button(self, -1, "Test")
        self.Bind(wx.EVT_BUTTON, self.test_output, self.test_btn1)

        self.test_btn2 = wx.Button(self, -1, "Test in thread")
        self.Bind(wx.EVT_BUTTON, self.test_output_in_thread, self.test_btn2)

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.test_btn1, 0, wx.EXPAND | wx.ALL, 2)
        sizer.Add(self.test_btn2, 0, wx.EXPAND | wx.ALL, 2)

        sizer2 = wx.BoxSizer(wx.HORIZONTAL)
        sizer2.Add(self.console, 1, wx.EXPAND | wx.ALL, 5)
        sizer2.Add(sizer, 0, wx.ALL, 5)

        self.SetAutoLayout(True)
        self.SetSizer(sizer2)
        self.Layout()

    def test_output(self, evt):
        self.console.Clear()
        self.textout.thread_save = False
        self.write()

    def test_output_in_thread(self, evt):
        self.console.Clear()
        self.textout.thread_save = True
        new_thread = threading.Thread(target=self.write)
        new_thread.daemon = True
        new_thread.start()

    def write(self):
        self.log("Hello world!")
        for i in range(20):
            self.log(str(i))

        self.log()
        for i in range(1001):
            self.log(str(i), end="\r")

        self.log()
        for i in range(10001):
            self.log(str(i), end="\r")

        self.log()
        self.log("It works!")
        self.log("...")
        self.log("Still works ...")
        self.log("Special chars: \xf6\xe4\xfc\xdf\xb2\xb3\x80@^^ ...")
        self.log("Unicode chars: ♥♫☻♥♫☻ ...")
        self.log("Perfect!")

    def log(self, messages="", end="\n"):
        if isinstance(messages, str):
            messages = [messages]
        for msg in messages:
            print(msg, end=end, file=self.textout)

    def close_window(self, evt):
        self.Destroy()
