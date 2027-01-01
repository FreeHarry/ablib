"""Find and replace dialog with helpers to execute its operations."""

import copy
import re
from collections.abc import Mapping
from typing import Any, ClassVar, cast

import wx
from wx import stc as stc

from ablib.etc import _  # init gettext translation
from ablib.ui import (
    htmlinfo,
    is_reachable,
    return_code,
    scaling,
    theme,
    top_window,
)
from ablib.ui.imglib import _self as imglib

# Space used for widgets sizing
SPACE = 3

# Cache for reloading regex's faster
_re_cache: dict[tuple[str | bytes, int], re.Pattern[Any]] = {}

#: Options of the dialogs, kept for the session; set them to restore old ones.
OPTIONS: dict[str, Any] = {
    "position": None,
    "transparency": 255,
    "wordWrap": True,
    "viewAllChars": False,
}

# ============================================================================ #
# Specific events

EVT_TYPE_FIND = wx.NewEventType()
#: Binds :class:`FindEvent`: search as the first action on a page.
EVT_FIND = wx.PyEventBinder(EVT_TYPE_FIND, 1)
EVT_TYPE_FIND_NEXT = wx.NewEventType()
#: Binds :class:`FindEvent`: any further search.
EVT_FIND_NEXT = wx.PyEventBinder(EVT_TYPE_FIND_NEXT, 1)
EVT_TYPE_COUNT = wx.NewEventType()
#: Binds :class:`FindEvent`: count all matches.
EVT_COUNT = wx.PyEventBinder(EVT_TYPE_COUNT, 1)
EVT_TYPE_FIND_REPLACE = wx.NewEventType()
#: Binds :class:`FindEvent`: replace the previous or next match.
EVT_FIND_REPLACE = wx.PyEventBinder(EVT_TYPE_FIND_REPLACE, 1)
EVT_TYPE_FIND_REPLACE_ALL = wx.NewEventType()
#: Binds :class:`FindEvent`: replace all matches.
EVT_FIND_REPLACE_ALL = wx.PyEventBinder(EVT_TYPE_FIND_REPLACE_ALL, 1)
EVT_TYPE_FIND_REPLACE_IN_ALL_OPEN_FILES = wx.NewEventType()
#: Binds :class:`FindEvent`: replace all matches in all open files.
EVT_FIND_REPLACE_IN_ALL_OPEN_FILES = wx.PyEventBinder(
    EVT_TYPE_FIND_REPLACE_IN_ALL_OPEN_FILES, 1
)
EVT_TYPE_FIND_CLOSE = wx.NewEventType()
#: Binds :class:`FindEvent`: the dialog is closed.
EVT_FIND_CLOSE = wx.PyEventBinder(EVT_TYPE_FIND_CLOSE, 1)


class FindEvent(wx.PyCommandEvent):
    """Event of the find and replace buttons in :class:`FindReplacePanel`."""

    def __init__(self, evt_type: int, finddata: "FindData") -> None:
        super().__init__(evt_type)
        self.set_find_data(finddata)

    def set_find_data(self, finddata: "FindData") -> None:
        """Set a copy of the find data."""
        self.finddata = copy.copy(finddata)

    def get_find_data(self) -> "FindData":
        """Return the find data."""
        return self.finddata


class PseudoFindEvent:
    """Imitate :class:`FindEvent` to pass on find data without a dialog."""

    def __init__(self, finddata: "FindData") -> None:
        self.set_find_data(finddata)

    def set_find_data(self, finddata: "FindData") -> None:
        """Set a copy of the find data."""
        self.finddata = copy.copy(finddata)

    def get_find_data(self) -> "FindData":
        """Return the find data."""
        return self.finddata


# ============================================================================ #


class FindService:
    """Text search as set in the find data."""

    def __init__(self, backward_buf_len: int = 1000) -> None:
        """Set the size of the first text block for searching backwards.

        The next blocks grow.
        """
        self.backward_buf_len = backward_buf_len

    # ========== #

    def __find_last(
        self, regex: re.Pattern[Any], text: str | bytes, end: int
    ) -> re.Match[Any] | None:
        """Return the last match before ``end`` that isn't empty."""
        size = self.backward_buf_len
        searched = end  # no match starts from here on
        while searched > 0:
            start = max(end - size, 0)
            last = None
            for match in regex.finditer(text, start, end):
                if match.start() >= searched:
                    break
                if match.group():
                    last = match
            # A match at the start of the block may begin before it
            if last and (last.start() > start or start == 0):
                return last
            if not last:
                searched = start
            size *= 2
        return None

    # ========== #

    def get_re_object(
        self, finddata: "FindData", encoding: str | None = None
    ) -> re.Pattern[Any] | None:
        """Return the regex of the find data.

        It is a bytes pattern if ``encoding`` is given. If the regex is invalid,
        show the error and return `None`.
        """
        find_string = finddata.get_find_string()

        # Create new regular expression
        flags = 0
        if finddata.match_regular_expr:
            pattern = find_string
            if finddata.match_whole_word:
                pattern = f"(?:{pattern})"  # keep alternatives together
        else:
            pattern = re.escape(find_string)  # treat as literal string
        if not finddata.match_case:
            flags = re.IGNORECASE
        if finddata.match_whole_word:
            pattern = rf"\b{pattern}\b"

        # Encode the pattern if an encoding was given
        key: str | bytes = pattern.encode(encoding) if encoding else pattern

        # Try to get existing regular expression from buffer
        regex = _re_cache.get((key, flags))
        if regex:
            return regex

        try:
            # Create regular expression
            regex = re.compile(key, flags)

            # Save regular expression to buffer
            _re_cache[(key, flags)] = regex

            return regex

        except (
            re.PatternError,
            ValueError,
            OverflowError,
            RecursionError,
        ) as err:
            finddata.show_reg_ex_err(err)
            return None

    def show_no_ref_message(self, finddata: "FindData") -> None:
        """Show the message that the text of the find data wasn't found."""
        msg = _("Search string not found!")
        if not finddata.match_wrap:
            if finddata.match_down:
                msg = _("Search string not found below the current position!")
            else:
                msg = _("Search string not found above the current position!")
        msg += "\n \n"
        msg += "{}: '{}'".format(_("Pattern"), finddata.get_find_string())

        with wx.MessageDialog(
            None, msg, _("Information"), wx.OK | wx.ICON_EXCLAMATION
        ) as dlg:
            dlg.ShowModal()

    def do_find(
        self,
        text: str | bytes,
        finddata: "FindData",
        start_loc: int,
        show_msg: bool = True,
        encoding: str = "utf-8",
    ) -> "FindObj":
        """Search the text as set in the find data.

        :param text: Text to search.
        :param finddata: Find data.
        :param start_loc: Position in ``text`` to start at.
        :param show_msg: Show a message if nothing is found.
        :param encoding: Encoding of a text given as bytes.
        """
        if isinstance(text, bytes):
            regex = self.get_re_object(finddata, encoding=encoding)
        else:
            regex = self.get_re_object(finddata)
        wrap = finddata.match_wrap
        eof = False

        if not regex:
            return FindObj(regex=regex, finddata=finddata)

        elif finddata.match_down:
            while True:
                match = regex.search(text, start_loc)
                if match:
                    sel = match.span()
                    if start_loc == len(text):
                        match = False
                    elif sel[0] != sel[1]:
                        # Return sel only if span > 0
                        return FindObj(match, sel, regex, finddata, eof)

                    # Increment pos, if span is 0
                    start_loc += 1

                if not match:
                    eof = True
                    if wrap:  # try again from top of file
                        wrap = False
                        match = True
                        start_loc = 0
                    else:
                        break

        else:
            match = self.__find_last(regex, text, start_loc)
            if not match and wrap:  # try again from bottom of file
                eof = True
                match = self.__find_last(regex, text, len(text))
            if match:
                return FindObj(match, match.span(), regex, finddata, eof)

        if show_msg:
            self.show_no_ref_message(finddata)
        return FindObj(regex=regex, finddata=finddata, eof=True)


class FindObj:
    """Result of a search."""

    def __init__(
        self,
        match: re.Match[Any] | None = None,
        sel: tuple[int, int] | None = None,
        regex: re.Pattern[Any] | None = None,
        finddata: "FindData | None" = None,
        eof: bool = False,
    ) -> None:
        """Set the result.

        ``sel`` is the span of the match; ``eof`` is `True` if the search passed
        the start or end of the text.
        """
        self.match = match
        self.sel = sel
        self.regex = regex
        self.finddata = finddata
        self.eof = eof

    def expand(self, template: str, encoding: str = "utf-8") -> str | None:
        """Return the template expanded like :meth:`re.Match.expand`.

        ``encoding`` is used if the pattern is a bytes pattern.
        """
        # Only called for hits, which have all three; else AttributeError
        finddata = cast("FindData", self.finddata)
        regex = cast("re.Pattern[Any]", self.regex)
        match = cast("re.Match[Any]", self.match)
        if not finddata.match_regular_expr or not regex.groups:
            return template
        try:
            if isinstance(regex.pattern, bytes):
                return match.expand(template.encode(encoding)).decode(encoding)
            else:
                return match.expand(template)
        except (re.PatternError, LookupError, ValueError) as err:
            finddata.show_reg_ex_err(err, show_repl_str=True)
            return None


class FindData:
    """Texts and options for finding and replacing."""

    # Set from _default by __init__
    find_strings: list[str]
    repl_strings: list[str]
    match_whole_word: bool
    match_case: bool
    match_regular_expr: bool
    match_wrap: bool
    match_down: bool
    repl_all_in_sel: bool

    _default: ClassVar[dict[str, Any]] = {
        "find_strings": [],
        "repl_strings": [],
        "match_whole_word": False,
        "match_case": False,
        "match_regular_expr": False,
        "match_wrap": True,
        "match_down": True,
        "repl_all_in_sel": False,
    }

    def __init__(self, **kwargs: object) -> None:
        """Set values for existing attributes."""
        # Copied, else all instances would share the history lists
        self.__dict__.update(copy.deepcopy(self._default))
        self.set_data(kwargs)

    def show_reg_ex_err(
        self, err: Exception, show_repl_str: bool = False
    ) -> None:
        """Show the regex error in a message dialog."""
        msg = str(err).capitalize()
        msg += "\n \n"
        msg += "{}: '{}'".format(_("Pattern"), self.get_find_string())
        if show_repl_str:
            msg += "\n{}: '{}'".format(_("Replace"), self.get_replace_string())

        with wx.MessageDialog(
            None, msg, _("Regular expression error"), wx.OK | wx.ICON_ERROR
        ) as dlg:
            dlg.ShowModal()

    def get_data(self) -> dict[str, Any]:
        """Return the find data as dict."""
        return self.__dict__

    def get_find_string(self, default: str = "") -> str:
        """Return the latest find string, or ``default``."""
        return (self.find_strings[0] if self.find_strings else "") or default

    def get_find_strings(self) -> list[str]:
        """Return the history of the find strings."""
        return self.find_strings

    def get_replace_string(self, default: str = "") -> str:
        """Return the latest replace string, or ``default``."""
        return (self.repl_strings[0] if self.repl_strings else "") or default

    def get_replace_strings(self) -> list[str]:
        """Return the history of the replace strings."""
        return self.repl_strings

    #
    def set_data(self, data: Mapping[str, object]) -> None:
        """Update the find data from the dict."""
        self.__dict__.update(data)

    def set_find_string(self, value: str, maxnum: int = 30) -> None:
        """Put the find string first in the history of at most ``maxnum``."""
        if value:
            value in self.find_strings and self.find_strings.remove(value)
            self.find_strings.insert(0, value)
            del self.find_strings[maxnum:]

    def set_find_strings(self, values: list[str], maxnum: int = 30) -> None:
        """Set the history of the find strings, trimmed to ``maxnum``."""
        self.find_strings = values[:maxnum]

    def set_replace_string(self, value: str, maxnum: int = 30) -> None:
        """Put the replace string first in the history of at most ``maxnum``."""
        value in self.repl_strings and self.repl_strings.remove(value)
        self.repl_strings.insert(0, value)
        del self.repl_strings[maxnum:]

    def set_replace_strings(self, values: list[str], maxnum: int = 30) -> None:
        """Set the history of the replace strings, trimmed to ``maxnum``."""
        self.repl_strings = values[:maxnum]


# Shared by all dialogs without own finddata, like the former inline default
_DEFAULT_FINDDATA = FindData()

# ============================================================================ #


class RegexInfoDialog(htmlinfo.HtmlInfoDialog):
    """Dialog that explains regular expressions."""

    def __init__(self, parent: wx.Window) -> None:
        """Create the dialog with its fixed page."""
        content = htmlinfo.read_html("regex")
        super().__init__(
            parent,
            _("Regular expression info - Quick reference"),
            htmlinfo.get_page("Regular expressions", content),
            scaling.dlu(parent, (270, 230)),
        )


class FindReplaceDialog(wx.Dialog):
    """Find and replace dialog; it sends a :class:`FindEvent` to its parent."""

    def __init__(
        self,
        parent: wx.Window | None,
        finddata: FindData = _DEFAULT_FINDDATA,
        replace: bool = False,
        insel: bool = False,
        title: str = "",
    ) -> None:
        """Create the dialog.

        :param parent: Parent window.
        :param finddata: Initial find data.
        :param replace: Show the replace page first.
        :param insel: Offer to count and replace within the selection.
        :param title: Dialog title.
        """
        super().__init__(
            parent, -1, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER
        )

        self.SetIcon(top_window().GetIcon())
        self.SetTitle(title or _("Find & Replace ..."))

        #
        self.parent = parent
        self.finddata = finddata
        self.replace = replace

        self.nb = wx.Notebook(self, -1)

        self.win1 = FindReplacePanel(self.nb, replace=False, insel=insel)
        self.nb.AddPage(self.win1, _("Find"))

        self.win2 = FindReplacePanel(self.nb, replace=True, insel=insel)
        self.nb.AddPage(self.win2, _("Replace"))

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.nb, 1, wx.EXPAND | wx.ALL, 2 * SPACE)

        self.Bind(wx.EVT_CLOSE, self.close_window)
        self.nb.Bind(wx.EVT_NOTEBOOK_PAGE_CHANGED, self.page_changed)

        self.SetAutoLayout(True)
        self.SetSizerAndFit(sizer)
        self.SetMaxSize((-1, self.GetSize().Height))
        self.Layout()

        # Fill data
        if not self.replace:
            self.nb.ChangeSelection(0)
            self.win1.set_find_data(self.finddata)
        else:
            # Without event, as page_changed would reset the find data
            self.nb.ChangeSelection(1)
            self.win2.set_find_data(self.finddata)

        # Set transparency
        self.SetTransparent(OPTIONS["transparency"])

        # Positioning
        position = OPTIONS["position"]
        if position is not None and is_reachable(
            self, position, self.GetSize()
        ):
            self.SetPosition(position)
        else:
            self.CentreOnParent()

    # ========== #

    def page_changed(self, evt: wx.BookCtrlEvent) -> None:
        """Take over the find data to the chosen page."""
        sel = evt.GetSelection()
        if sel == 0:
            self.finddata = self.win2.get_find_data(self.finddata)
            self.win1.set_find_data(self.finddata)
        else:
            self.finddata = self.win1.get_find_data(self.finddata)
            self.win2.set_find_data(self.finddata)
        evt.Skip()

    def get_find_data(self) -> FindData:
        """Return the find data."""
        return self.finddata

    def close_window(self, evt: wx.CloseEvent) -> None:
        """Send the close event of the current page and close the dialog."""
        sel = self.nb.GetSelection()
        if sel:
            self.win2.execute_event(evt)
        else:
            self.win1.execute_event(evt)
        self.close_dialog(evt)

    def close_dialog(self, evt: wx.Event) -> None:
        """Save the position and close the dialog."""
        OPTIONS["position"] = self.GetPosition()
        if self.IsModal():
            self.EndModal(wx.ID_CANCEL)
        else:
            self.Destroy()


class FindReplacePanel(wx.Panel):
    """Find page or replace page of the dialog."""

    def __init__(
        self, parent: wx.Window, replace: bool = False, insel: bool = False
    ) -> None:
        """Create the page.

        :param parent: Parent window, normally a :class:`wx.Notebook`.
        :param replace: Create the replace page.
        :param insel: Offer to work within the selection.
        """
        super().__init__(parent, -1, size=scaling.dlu(parent, (225, -1)))

        self.parent = parent
        # The notebook's parent
        self.grandparent = cast("FindReplaceDialog", self.parent.GetParent())
        self.replace = replace
        self.insel = insel
        self.find_next = False
        self.match_down = True
        self.finddata = FindData()

        stbox1 = wx.StaticBox(self)

        # Find input and buttons
        bmp = imglib.bundle("edit-multiline")
        self.find_stb = wx.StaticText(stbox1, -1, _("Find:"))
        self.find_ctrl = wx.ComboBox(stbox1, -1, "", size=(-1, -1), choices=[])
        self.Bind(wx.EVT_TEXT, self.change_find_ctrl_text, self.find_ctrl)
        self.find_btn_multiline = wx.Button(stbox1, -1, style=wx.BU_EXACTFIT)
        self.find_btn_multiline.SetToolTip(_("Edit multiline text"))
        self.find_btn_multiline.SetBitmap(bmp)
        self.find_btn_prev = wx.Button(stbox1, -1, style=wx.BU_EXACTFIT)
        self.find_btn_prev.SetBitmap(imglib.bundle("find-prev"))
        self.find_btn_prev.SetBitmapDisabled(
            imglib.bundle("find-prev", disabled=True)
        )
        self.find_btn_prev.SetToolTip(_("Find previous"))
        self.find_btn_next = wx.Button(stbox1, -1, style=wx.BU_EXACTFIT)
        self.find_btn_next.SetBitmap(imglib.bundle("find-next"))
        self.find_btn_next.SetBitmapDisabled(
            imglib.bundle("find-next", disabled=True)
        )
        self.find_btn_next.SetToolTip(_("Find next"))
        self.Bind(
            wx.EVT_BUTTON, self.edit_multiline_text, self.find_btn_multiline
        )
        self.Bind(wx.EVT_BUTTON, self.execute_event, self.find_btn_prev)
        self.Bind(wx.EVT_BUTTON, self.execute_event, self.find_btn_next)

        # Replace input and buttons
        if self.replace:
            self.repl_stb = wx.StaticText(stbox1, -1, _("Replace:"))
            self.repl_ctrl = wx.ComboBox(
                stbox1, -1, "", size=(-1, -1), choices=[]
            )
            self.repl_btn_multiline = wx.Button(
                stbox1, -1, style=wx.BU_EXACTFIT
            )
            self.repl_btn_multiline.SetToolTip(_("Edit multiline text"))
            self.repl_btn_multiline.SetBitmap(bmp)
            self.repl_btn_prev = wx.Button(stbox1, -1, style=wx.BU_EXACTFIT)
            self.repl_btn_prev.SetBitmap(imglib.bundle("replace-prev"))
            self.repl_btn_prev.SetBitmapDisabled(
                imglib.bundle("replace-prev", disabled=True)
            )
            self.repl_btn_prev.SetToolTip(_("Replace previous"))
            self.repl_btn_next = wx.Button(stbox1, -1, style=wx.BU_EXACTFIT)
            self.repl_btn_next.SetBitmap(imglib.bundle("replace-next"))
            self.repl_btn_next.SetBitmapDisabled(
                imglib.bundle("replace-next", disabled=True)
            )
            self.repl_btn_next.SetToolTip(_("Replace next"))
            self.Bind(
                wx.EVT_BUTTON, self.edit_multiline_text, self.repl_btn_multiline
            )
            self.Bind(wx.EVT_BUTTON, self.execute_event, self.repl_btn_prev)
            self.Bind(wx.EVT_BUTTON, self.execute_event, self.repl_btn_next)

        # Otherwise the longest text sets the minimum width of the dialog
        for ctrl in (self.find_ctrl, getattr(self, "repl_ctrl", None)):
            if ctrl:
                ctrl.SetMinSize(wx.Size(ctrl.GetBestSize().width, -1))

        # Exact fit is too narrow for the bitmap buttons on some GTK themes
        for btn in (
            self.find_btn_multiline,
            getattr(self, "repl_btn_multiline", None),
        ):
            if btn:
                btn_size = btn.GetBestSize()
                btn.SetMinSize(
                    wx.Size(max(btn_size.width, btn_size.height), -1)
                )

        # Find-in-selection checkbox
        if self.insel:
            self.sel_ctrl = wx.CheckBox(stbox1, -1, _("In selection"))
            sizer = wx.BoxSizer(wx.HORIZONTAL)
            sizer.Add(wx.Size(), 1, wx.EXPAND)
            sizer.Add(self.sel_ctrl, 0, wx.ALIGN_CENTER_VERTICAL)
            sizer.Add(
                wx.StaticLine(stbox1, -1, size=wx.Size(15, -1)),
                0,
                wx.ALIGN_CENTER_VERTICAL,
            )
            sizer.Add(
                wx.StaticLine(stbox1, -1, style=wx.LI_VERTICAL),
                0,
                wx.EXPAND | wx.TOP | wx.BOTTOM,
                SPACE,
            )

        # Further find and replace buttons
        self.count_btn = wx.Button(stbox1, -1, _("Count all"))
        self.Bind(wx.EVT_BUTTON, self.execute_event, self.count_btn)
        if self.replace:
            self.repl_all_btn = wx.Button(stbox1, -1, _("Replace all"))
            self.Bind(wx.EVT_BUTTON, self.execute_event, self.repl_all_btn)
            self.repl_in_all_files_btn = wx.Button(
                stbox1, -1, _("Replace in\nall files")
            )
            self.Bind(
                wx.EVT_BUTTON, self.execute_event, self.repl_in_all_files_btn
            )
        self.cancel_btn = wx.Button(stbox1, wx.ID_CANCEL, _("Cancel"))
        self.Bind(wx.EVT_BUTTON, self.execute_event, self.cancel_btn)

        # Options
        self.whole_word_ctrl = wx.CheckBox(stbox1, -1, _("Match whole word"))
        self.match_case_ctrl = wx.CheckBox(stbox1, -1, _("Match case"))
        self.wrap_ctrl = wx.CheckBox(stbox1, -1, _("Wrap at top or end"))
        self.regex_ctrl = wx.CheckBox(stbox1, -1, _("Regular expression"))
        self.regex_help = htmlinfo.HtmlInfoButton(stbox1, RegexInfoDialog)

        # Slider for transparence
        self.transp_stb = wx.StaticText(stbox1, -1, _("Transparency:"))
        self.slider = wx.Slider(
            stbox1,
            -1,
            OPTIONS["transparency"],
            25,
            255,
            size=scaling.dlu(self, (75, -1)),
            style=wx.SL_HORIZONTAL,
        )
        self.Bind(wx.EVT_SCROLL, self.slider_change)

        # Sizing
        sizer2 = wx.BoxSizer(wx.HORIZONTAL)
        sizer2.Add(self.find_ctrl, 1, wx.ALIGN_CENTER_VERTICAL)
        sizer2.Add(wx.Size(), 0, wx.ALIGN_CENTER_VERTICAL)

        if self.replace:
            sizer3 = wx.BoxSizer(wx.HORIZONTAL)
            sizer3.Add(self.repl_ctrl, 1, wx.ALIGN_CENTER_VERTICAL)
            sizer3.Add(wx.Size(), 0, wx.ALIGN_CENTER_VERTICAL)

        sizer4 = wx.BoxSizer(wx.HORIZONTAL)
        sizer4.Add(self.find_btn_multiline, 0, wx.EXPAND | wx.RIGHT, SPACE)
        sizer4.Add(self.find_btn_prev, 1, wx.EXPAND)
        sizer4.Add(wx.Size(), 0, wx.EXPAND | wx.RIGHT, SPACE)
        sizer4.Add(self.find_btn_next, 1, wx.EXPAND)

        if self.replace:
            sizer5 = wx.BoxSizer(wx.HORIZONTAL)
            sizer5.Add(self.repl_btn_multiline, 0, wx.EXPAND | wx.RIGHT, SPACE)
            sizer5.Add(self.repl_btn_prev, 1, wx.EXPAND)
            sizer5.Add(wx.Size(), 0, wx.EXPAND | wx.RIGHT, SPACE)
            sizer5.Add(self.repl_btn_next, 1, wx.EXPAND)

        sizer6 = wx.BoxSizer(wx.HORIZONTAL)
        sizer6.Add(self.regex_ctrl, 0, wx.ALIGN_CENTER_VERTICAL, SPACE)
        sizer6.Add(self.regex_help, 0, wx.ALIGN_CENTER_VERTICAL, SPACE)

        sizer7 = wx.BoxSizer(wx.HORIZONTAL)
        sizer7.Add(self.transp_stb, 0, wx.ALIGN_CENTER_VERTICAL, SPACE)
        sizer7.Add(self.slider, 0, wx.ALIGN_CENTER_VERTICAL, SPACE)

        sizer8 = wx.BoxSizer(wx.VERTICAL)
        sizer8.Add(self.whole_word_ctrl, 0, wx.BOTTOM, SPACE)
        sizer8.Add(self.match_case_ctrl, 0, wx.BOTTOM, SPACE)
        sizer8.Add(self.wrap_ctrl, 0, wx.BOTTOM, SPACE)
        sizer8.Add(sizer6, 0, wx.BOTTOM, 2 * SPACE)
        sizer8.Add(sizer7, 0, wx.BOTTOM, SPACE)

        row = 0
        sizer9 = wx.GridBagSizer(SPACE, SPACE)
        sizer9.Add(
            self.find_stb,
            pos=(row, 0),
            span=(1, 1),
            flag=wx.ALIGN_CENTER_VERTICAL,
        )
        sizer9.Add(sizer2, pos=(row, 1), span=(1, 2), flag=wx.EXPAND)
        sizer9.Add(sizer4, pos=(row, 3), span=(1, 1), flag=wx.EXPAND)
        row += 1
        if self.replace:
            sizer9.Add(
                self.repl_stb,
                pos=(row, 0),
                span=(1, 1),
                flag=wx.ALIGN_CENTER_VERTICAL,
            )
            sizer9.Add(sizer3, pos=(row, 1), span=(1, 2), flag=wx.EXPAND)
            sizer9.Add(sizer5, pos=(row, 3), span=(1, 1), flag=wx.EXPAND)
            row += 1
        sizer9.Add(
            sizer8, pos=(row, 0), span=(4, 2), flag=wx.EXPAND | wx.TOP, border=5
        )
        if self.insel:
            if self.replace:
                sizer9.Add(sizer, pos=(row, 2), span=(2, 1), flag=wx.EXPAND)
            else:
                sizer9.Add(sizer, pos=(row, 2), span=(1, 1), flag=wx.EXPAND)

        for win in [
            "count_btn",
            "repl_all_btn",
            "repl_in_all_files_btn",
            "cancel_btn",
        ]:
            if self.replace or not win.startswith("repl"):
                sizer9.Add(
                    getattr(self, win),
                    pos=(row, 3),
                    span=(1, 1),
                    flag=wx.EXPAND,
                )
                row += 1
        sizer9.AddGrowableCol(2, 1)

        sizer10 = wx.StaticBoxSizer(stbox1, wx.VERTICAL)
        sizer10.Add(sizer9, 1, wx.EXPAND | wx.ALL, SPACE)

        # Keep a distance to the border of the notebook page
        sizer11 = wx.BoxSizer(wx.VERTICAL)
        sizer11.Add(sizer10, 1, wx.EXPAND | wx.ALL, 2 * SPACE)

        self.SetSizer(sizer11)

    # ========== #

    def change_find_ctrl_text(self, evt: wx.CommandEvent | None = None) -> None:
        """Enable the buttons only if there is a text to find."""
        text = self.find_ctrl.GetValue()
        self.find_btn_prev.Enable(bool(text))
        self.find_btn_next.Enable(bool(text))
        self.count_btn.Enable(bool(text))
        if self.replace:
            self.repl_btn_prev.Enable(bool(text))
            self.repl_btn_next.Enable(bool(text))
            self.repl_all_btn.Enable(bool(text))
            self.repl_in_all_files_btn.Enable(bool(text))

    def edit_multiline_text(self, evt: wx.CommandEvent) -> None:
        """Edit the find or replace text in a dialog for several lines."""
        win = evt.GetEventObject()
        if win == self.find_btn_multiline:
            textctrl = self.find_ctrl
        else:
            textctrl = self.repl_ctrl
        text = textctrl.GetValue()
        with TextEditDialog(self, _("Edit multiline text"), text) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                textctrl.ChangeValue(dlg.get_text())
                self.change_find_ctrl_text()

    def execute_event(self, evt: wx.Event) -> None:
        """Send the :class:`FindEvent` of the pressed button to the parent."""
        idn = evt.GetId()

        # Save last values from controls
        value = self.find_ctrl.GetValue()
        if value not in self.find_ctrl.GetStrings():
            self.find_ctrl.Insert(self.find_ctrl.GetValue(), 0)
            self.finddata.set_find_string(self.find_ctrl.GetValue())

        if self.replace:
            value = self.repl_ctrl.GetValue()
            if value not in self.repl_ctrl.GetStrings():
                self.repl_ctrl.Insert(value, 0)
                self.finddata.set_replace_string(self.repl_ctrl.GetValue())

        # Reset match down flag
        self.match_down = not (
            idn == self.find_btn_prev.GetId()
            or (self.replace and idn == self.repl_btn_prev.GetId())
        )

        # Create events
        if not self.find_next and idn in [
            self.find_btn_prev.GetId(),
            self.find_btn_next.GetId(),
        ]:
            evt = FindEvent(EVT_TYPE_FIND, self.get_find_data())
        elif idn in [self.find_btn_prev.GetId(), self.find_btn_next.GetId()]:
            evt = FindEvent(EVT_TYPE_FIND_NEXT, self.get_find_data())
        elif idn == self.count_btn.GetId():
            evt = FindEvent(EVT_TYPE_COUNT, self.get_find_data())
        elif self.replace and idn in [
            self.repl_btn_prev.GetId(),
            self.repl_btn_next.GetId(),
        ]:
            evt = FindEvent(EVT_TYPE_FIND_REPLACE, self.get_find_data())
        elif self.replace and idn == self.repl_all_btn.GetId():
            evt = FindEvent(EVT_TYPE_FIND_REPLACE_ALL, self.get_find_data())
        elif self.replace and idn == self.repl_in_all_files_btn.GetId():
            evt = FindEvent(
                EVT_TYPE_FIND_REPLACE_IN_ALL_OPEN_FILES, self.get_find_data()
            )
        else:
            evt = FindEvent(EVT_TYPE_FIND_CLOSE, self.get_find_data())

        # Post the event
        self.find_next = True
        wx.PostEvent(self.grandparent.GetParent() or self, evt)
        if idn == self.cancel_btn.GetId():
            self.grandparent.close_dialog(evt)

    def slider_change(self, evt: wx.ScrollEvent) -> None:
        """Set the transparency of the dialog."""
        alpha = self.slider.GetValue()
        if OPTIONS["transparency"] != alpha:
            self.grandparent.SetTransparent(alpha)
            if alpha == 255:
                self.Layout()  # bug? at the moment, it is necessary
        OPTIONS["transparency"] = alpha

    def set_find_data(self, finddata: FindData) -> None:
        """Show the find data in the controls."""
        self.finddata = finddata
        self.find_ctrl.SetItems(finddata.get_find_strings())
        self.find_ctrl.SetValue(finddata.get_find_string())
        if self.replace:
            self.repl_ctrl.SetItems(finddata.get_replace_strings())
            self.repl_ctrl.SetValue(finddata.get_replace_string())
        self.whole_word_ctrl.SetValue(finddata.match_whole_word)
        self.match_case_ctrl.SetValue(finddata.match_case)
        self.regex_ctrl.SetValue(finddata.match_regular_expr)
        self.wrap_ctrl.SetValue(finddata.match_wrap)
        if self.insel:
            self.sel_ctrl.SetValue(finddata.repl_all_in_sel)
        self.match_down = finddata.match_down

        self.change_find_ctrl_text()
        wx.CallAfter(self.find_ctrl.SetFocus)

    def get_find_data(self, finddata: FindData | None = None) -> FindData:
        """Update the find data from the controls and return it.

        Without ``finddata``, the current one is used.
        """
        finddata = finddata or self.finddata
        finddata.set_find_string(self.find_ctrl.GetValue())
        if self.replace:
            finddata.set_replace_string(self.repl_ctrl.GetValue())
        finddata.match_whole_word = self.whole_word_ctrl.GetValue()
        finddata.match_case = self.match_case_ctrl.GetValue()
        finddata.match_regular_expr = self.regex_ctrl.GetValue()
        finddata.match_wrap = self.wrap_ctrl.GetValue()
        finddata.match_down = self.match_down
        if self.insel:
            finddata.repl_all_in_sel = self.sel_ctrl.GetValue()
        return finddata


class TextEditDialog(wx.Dialog):
    """Dialog to edit a text with several lines."""

    def __init__(self, parent: wx.Window | None, title: str, text: str) -> None:
        super().__init__(
            parent,
            -1,
            title,
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.SetSize(scaling.dlu(self, (175, 105)))
        self.SetIcon(top_window().GetIcon())

        self.parent = parent

        # Create widgets
        self.textview = stc.StyledTextCtrl(self, -1, style=0)
        self.textview.SetMarginWidth(1, 0)  # switch off margin typ 1
        self.textview.SetText(text)

        # Colors suitable to the system theme; the caret and the visible
        # white space characters use the text color
        theme.set_stc_colors(self.textview)

        # We will work internally only with \n
        self.textview.SetEOLMode(stc.STC_EOL_LF)

        # Options buttons
        self.btn_wrap = wx.ToggleButton(self, -1, style=wx.BU_EXACTFIT)
        self.btn_wrap.SetBitmap(imglib.bundle("word-wrap"))
        self.btn_wrap.SetValue(OPTIONS["wordWrap"])
        self.btn_wrap.SetToolTip(_("Word wrap lines"))
        self.toggle_line_wrapping(None, OPTIONS["wordWrap"])
        self.Bind(wx.EVT_TOGGLEBUTTON, self.toggle_line_wrapping, self.btn_wrap)

        self.btn_allchars = wx.ToggleButton(self, -1, style=wx.BU_EXACTFIT)
        self.btn_allchars.SetBitmap(imglib.bundle("linends"))
        self.btn_allchars.SetValue(OPTIONS["viewAllChars"])
        self.btn_allchars.SetToolTip(_("Show all characters"))
        self.toggle_view_all_chars(None, OPTIONS["viewAllChars"])
        self.Bind(
            wx.EVT_TOGGLEBUTTON, self.toggle_view_all_chars, self.btn_allchars
        )
        # Exact fit is too narrow for the padding of some GTK themes
        for btn in (self.btn_wrap, self.btn_allchars):
            btn_size = btn.GetBestSize()
            btn.SetMinSize(wx.Size(max(btn_size.width, btn_size.height), -1))

        # Ok and cancel buttons
        self.btn_ok = wx.Button(self, wx.ID_OK, _("Ok"), style=wx.BU_EXACTFIT)
        self.btn_close = wx.Button(
            self, wx.ID_CANCEL, _("Cancel"), style=wx.BU_EXACTFIT
        )

        # Another events
        self.Bind(wx.EVT_CLOSE, self.close_window)
        self.Bind(wx.EVT_BUTTON, self.commit, self.btn_ok)
        self.Bind(wx.EVT_BUTTON, self.close_window, self.btn_close)

        # Sizing
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.textview, 1, wx.EXPAND | wx.ALL, SPACE)

        sizer2 = wx.BoxSizer(wx.HORIZONTAL)
        sizer2.Add(self.btn_wrap, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, SPACE)
        sizer2.Add(
            self.btn_allchars, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, SPACE
        )
        sizer2.Add(wx.Size(), 1, wx.EXPAND | wx.ALL, SPACE)
        sizer2.Add(self.btn_ok, 0, wx.EXPAND | wx.ALL, SPACE)
        sizer2.Add(self.btn_close, 0, wx.EXPAND | wx.ALL, SPACE)

        sizer3 = wx.BoxSizer(wx.VERTICAL)
        sizer3.Add(sizer, 1, wx.EXPAND, SPACE)
        sizer3.Add(sizer2, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, SPACE)

        self.SetAutoLayout(True)
        self.SetSizer(sizer3)
        self.Layout()

        self.SetMinSize(self.GetSize())

    # ========== #

    def toggle_line_wrapping(
        self, evt: wx.CommandEvent | None, state: bool = False
    ) -> None:
        """Wrap long lines or not; ``state`` is used without an event."""
        if evt:
            state = evt.IsChecked()
            evt.Skip()
        OPTIONS["wordWrap"] = state
        self.textview.SetWrapMode(
            stc.STC_WRAP_WORD if state else stc.STC_WRAP_NONE
        )

    def toggle_view_all_chars(
        self, evt: wx.CommandEvent | None, state: bool = False
    ) -> None:
        """Show or hide whitespace and line ends.

        ``state`` is used without an event.
        """
        if evt:
            state = evt.IsChecked()
            evt.Skip()
        OPTIONS["viewAllChars"] = state
        self.textview.SetViewEOL(state)
        self.textview.SetViewWhiteSpace(int(state))

    def get_text(self) -> str:
        """Return the edited text."""
        return self.textview.GetText()

    def commit(self, evt: wx.CommandEvent) -> None:
        """Close the dialog with the Ok button."""
        self.close_window(evt)

    def close_window(self, evt: wx.Event) -> None:
        """Close the dialog."""
        if self.IsModal():
            self.EndModal(return_code(evt))
        else:
            self.Destroy()
