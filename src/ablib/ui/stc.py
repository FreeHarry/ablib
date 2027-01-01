"""Text editor that extends :class:`wx.stc.StyledTextCtrl`."""

import re
from typing import Any

import wx
from wx import stc as stc

from ablib.etc import _, ffunc  # init gettext translation
from ablib.ui import (
    htmlinfo,
    is_reachable,
    return_code,
    scaling,
    theme,
    top_window,
)
from ablib.ui.imglib import _self as imglib
from ablib.ui.theme import INDIC_SMART_HIGHLIGHT

# Some default settings
MARKER_NUMBER = 0
NONE_WORD_CHARS = re.escape(
    """\t\n\x0b\x0c\r !"#$%&'()*+,-./:;<=>?@[\\]^`{|}~"""
)

# Errors of an invalid operation, which keeps the number
EVAL_ERRORS = (
    ArithmeticError,
    AttributeError,
    LookupError,
    NameError,
    SyntaxError,
    TypeError,
    ValueError,
)

# ============================================================================ #


class _NumberOperation:
    """Operation of :meth:`Stc.calculate`; a numbering counts its calls."""

    def __init__(self, text: str) -> None:
        self.text = text
        self._operation = text.encode("utf-8")
        self._count: int | None = None

    def __number(self) -> bytes | None:
        """Return the next number of the numbering, `None` without a start."""
        initial, inc = self._operation[1:], b""
        if b";" in initial:
            initial, inc = initial.split(b";")
        if not initial:
            return None
        if self._count is None:
            self._count = int(initial)
        else:
            self._count += int(inc or b"0")
        return b"%i" % self._count

    def __evaluate(self, number: bytes) -> bytes:
        """Return the result with the decimals of the operation or number.

        :exc:`ValueError` is raised if the operation isn't just arithmetic.
        """
        operation = self._operation
        # Names, strings and the like could run any code
        if not re.fullmatch(rb"[\d\s.()+\-*/%eE]*", operation):
            raise ValueError("only arithmetic is allowed")
        decimals = (operation if b"." in operation else number).partition(b".")
        # The brackets keep the minus with the number for "**"
        expr = b"(%s)%s" % (number, operation)
        # Python rejects integers with leading zeros
        expr = re.sub(rb"(?<![\d.])0+(?=\d)", b"", expr)
        result = eval(expr)  # noqa: S307 - only arithmetic, see above
        if decimals[1]:
            return b"%.*f" % (len(decimals[2]), result)
        return b"%i" % result

    def calculate(self, number: bytes) -> bytes:
        """Return the result in the format of the number.

        It is the number itself if the operation isn't possible.
        """
        try:
            if self._operation.startswith(b"="):
                result = self.__number()
            else:
                result = self.__evaluate(number)
        except EVAL_ERRORS:
            return number
        if result is None:
            return number
        digits = number.lstrip(b"-").partition(b".")[0]
        if digits.startswith(b"0"):  # keep the width
            whole, point, decimals = result.partition(b".")
            width = len(digits) + whole.startswith(b"-")
            result = whole.zfill(width) + point + decimals
        return result


class _NumberWalk:
    """State of :meth:`Stc.walk_numbers` between two steps."""

    def __init__(
        self, areas: list[tuple[int, int]], current: tuple[int, int]
    ) -> None:
        """Set the ranges to search and the position of the current number."""
        self.areas = areas
        self.current = current
        self.length = 0  # of the whole text, to notice changes
        self._operation: _NumberOperation | None = None

    def get_operation(self, text: str) -> _NumberOperation:
        """Return the operation; the same text goes on with its numbering."""
        if not self._operation or self._operation.text != text:
            self._operation = _NumberOperation(text)
        return self._operation

    def resize(self, pos: int, diff: int) -> None:
        """Adapt the areas to a text that grew by ``diff`` before ``pos``."""
        self.areas = [
            (
                start + diff if start >= pos else start,
                end + diff if end >= pos else end,
            )
            for start, end in self.areas
        ]


# ============================================================================ #


class Stc(stc.StyledTextCtrl):
    """Text editor with bookmarks, folding and smart highlighting."""

    def __init__(
        self,
        parent: wx.Window,
        id: int = wx.ID_ANY,
        pos: wx.Point | tuple[int, int] = wx.DefaultPosition,
        size: wx.Size | tuple[int, int] = wx.DefaultSize,
        style: int = 0,
        name: str = stc.STCNameStr.decode(),
    ) -> None:
        """Take the arguments of :class:`wx.stc.StyledTextCtrl`."""
        super().__init__(parent, id, pos, size, style, name)

        # Special state variables
        self.act_margin_text_length = 0
        self.act_margin_width = 0
        self.act_view_state: tuple[tuple[int, int], tuple[int, int]] | None = (
            None
        )
        self.view_change_pending = False
        self.break_smart_highlighting = False

        # Smart highlighting indicators
        # Per indicator: the text length, then (position, length) tuples
        self.indicators: dict[int, list[Any]] = {}

        # Own options
        self.comment_marker = ""
        self.show_matched_braces = False
        self.smart_highlighting = True
        self.smart_highlighting_word = True
        self.auto_margin_width = True

        self._calc_dlg: CalcDlg | None = None
        self._number_walk: _NumberWalk | None = None

        # Set default options for all languages; the colors according to the
        # system theme
        self.caret_color = "RED"
        theme.set_stc_colors(self)
        self.SetCaretWidth(2)
        self.SetCaretLineVisible(True)
        self.SetTabWidth(4)
        self.SetUseTabs(False)
        self.SetEndAtLastLine(False)
        self.EmptyUndoBuffer()
        self.SetVirtualSpaceOptions(1)
        self.UsePopUp(stc.STC_POPUP_NEVER)  # own popup menu, see 'show_popup'

        # Extra options
        # self.SetBufferedDraw(True)
        # self.SetProperty("tab.timmy.whinge.level", "1")
        # self.SetViewWhiteSpace(True)
        # self.SetViewEOL(True)
        # self.SetEOLMode(stc.STC_EOL_LF)
        # self.SetEOLMode(stc.STC_EOL_CRLF)
        # self.SetEdgeMode(stc.STC_EDGE_LINE)
        # self.SetEdgeColumn(79)
        # self.SetAdditionalSelectionTyping(True)

        # Wrap options
        self.SetWrapMode(stc.STC_WRAP_NONE)

        # Set default margin for all languages
        self.SetMarginType(0, stc.STC_MARGIN_NUMBER)

        # Set default marker margin for all languages
        self.SetMarginType(1, stc.STC_MARGIN_SYMBOL)
        self.SetMarginSensitive(1, True)
        self.SetMarginWidth(1, self.FromDIP(16))
        self.MarkerDefine(
            MARKER_NUMBER, stc.STC_MARK_SHORTARROW, "#CCFF00", "RED"
        )

        # Set visible policy
        self.SetVisiblePolicy(stc.STC_VISIBLE_SLOP, 30)
        self.SetYCaretPolicy(stc.STC_CARET_JUMPS | stc.STC_CARET_EVEN, 30)
        self.SetXCaretPolicy(stc.STC_CARET_JUMPS | stc.STC_CARET_EVEN, 30)

        # Events
        self.Bind(stc.EVT_STC_UPDATEUI, self.update_ui)
        self.Bind(stc.EVT_STC_MARGINCLICK, self.margin_click)
        self.Bind(stc.EVT_STC_PAINTED, self.painted)
        self.Bind(wx.EVT_RIGHT_DOWN, self.show_popup)
        self.Bind(wx.EVT_KEY_DOWN, self.keystroke_all)

    # ========== #

    def __smart_highlighting(self, firstline: int, endline: int) -> None:
        """Highlight the other occurrences of the selected text in the lines."""
        # Clear last temporary smart highlighting
        self.clear_indicators(INDIC_SMART_HIGHLIGHT)

        # Is selection?
        selstart, selend = self.GetSelection()
        if selstart == selend:
            return

        # Is multiple line selection?
        if len(self.get_select_lines()) > 1:
            return

        # Is selection a word?
        if self.smart_highlighting_word and not self.is_word(selstart, selend):
            return

        # Set regular expression; wx.stc use utf-8 internally, so we have to
        # work with the raw data to get a correct selection
        textlengh = self.GetTextLength()
        seltext = self.GetSelectedText()
        findword = re.compile(re.escape(seltext).encode("utf-8"), re.I)

        # Iterate over displayed lines
        self.break_smart_highlighting = False
        for ln in range(firstline, endline + 1):
            line = self.GetLineRaw(ln)
            linepos = self.PositionFromLine(ln)

            match = findword.search(line)
            while line and match:
                if self.break_smart_highlighting:
                    self.break_smart_highlighting = False
                    return
                i, j = match.span()
                match = findword.search(line, j)
                if linepos + i == selstart and linepos + j == selend:
                    continue  # exclude current selection

                if self.smart_highlighting_word and not self.is_word(
                    linepos + i, linepos + j
                ):
                    continue

                # Set styling
                self.SetIndicatorCurrent(INDIC_SMART_HIGHLIGHT)
                self.IndicatorFillRange(linepos + i, j - i)
                indic = self.indicators.setdefault(
                    INDIC_SMART_HIGHLIGHT, [textlengh]
                )
                indic.append((linepos + i, j - i))

    def __visible_view_is_changed_now(self) -> None:
        """Do the delayed update, unless the editor is destroyed."""
        if self:  # not destroyed in between
            self.view_change_pending = False
            self.visible_view_is_changed()

    # ========== #

    def show_popup(self, evt: wx.MouseEvent) -> None:
        """Show the popup menu."""
        # Set caret to popup menu position, if no selection
        if not self.get_selection_length():
            pos = self.PositionFromPoint(evt.GetPosition())
            self.SetSelection(pos, pos)

        popupmenu = wx.Menu()

        item = wx.MenuItem(popupmenu, -1, _("Undo"))
        popupmenu.Append(item)
        self.Bind(wx.EVT_MENU, ffunc(self.Undo), item)
        item.Enable(self.CanUndo())

        item = wx.MenuItem(popupmenu, -1, _("Redo"))
        popupmenu.Append(item)
        self.Bind(wx.EVT_MENU, ffunc(self.Redo), item)
        item.Enable(self.CanRedo())

        popupmenu.AppendSeparator()
        item = wx.MenuItem(popupmenu, -1, _("Cut"))
        popupmenu.Append(item)
        self.Bind(wx.EVT_MENU, ffunc(self.Cut), item)
        item.Enable(bool(self.get_selection_length()))

        item = wx.MenuItem(popupmenu, -1, _("Copy"))
        popupmenu.Append(item)
        self.Bind(wx.EVT_MENU, ffunc(self.Copy), item)
        item.Enable(bool(self.get_selection_length()))

        item = wx.MenuItem(popupmenu, -1, _("Paste"))
        popupmenu.Append(item)
        self.Bind(wx.EVT_MENU, ffunc(self.Paste), item)
        item.Enable(self.CanPaste())

        item = wx.MenuItem(popupmenu, -1, _("Delete"))
        popupmenu.Append(item)
        self.Bind(wx.EVT_MENU, ffunc(self.Clear), item)
        item.Enable(bool(self.get_selection_length()))

        popupmenu.AppendSeparator()
        item = wx.MenuItem(popupmenu, -1, _("Select all"))
        popupmenu.Append(item)
        self.Bind(wx.EVT_MENU, ffunc(self.SelectAll), item)

        if self.smart_highlighting:
            item = wx.MenuItem(
                popupmenu,
                -1,
                _("Smart highlighting only words"),
                kind=wx.ITEM_CHECK,
            )
            popupmenu.Append(item)
            self.Bind(
                wx.EVT_MENU,
                ffunc(
                    self.set_smart_highlighting,
                    True,
                    self.smart_highlighting_word ^ 1,
                ),
                item,
            )
            item.Check(self.smart_highlighting_word)

        popupmenu.AppendSeparator()
        item = wx.MenuItem(popupmenu, -1, _("Modify digits"))
        popupmenu.Append(item)
        self.Bind(wx.EVT_MENU, ffunc(self.modify_digits), item)

        # Allow extending popup menu from outside
        self.extend_popup(popupmenu)

        x, y = evt.GetPosition()
        self.PopupMenu(popupmenu, (x, y))
        popupmenu.Destroy()
        self.Update()
        evt.Skip()

    def extend_popup(self, popupmenu: wx.Menu) -> None:
        """Override it to extend the standard popup menu."""
        pass

    # ========== #

    def update_ui(self, evt: stc.StyledTextEvent) -> None:
        """Mark matching braces and update the view."""
        if self.show_matched_braces:
            self.mark_matched_braces()
        self.visible_view_is_changed_later()
        evt.Skip()

    def painted(self, evt: stc.StyledTextEvent) -> None:
        """Update the view after painting."""
        self.visible_view_is_changed_later()
        evt.Skip()

    def keystroke_all(self, evt: wx.KeyEvent) -> None:
        """Handle the shortcuts for moving, commenting and bookmarks."""
        key = evt.GetKeyCode()
        if not evt.AltDown():
            if evt.ControlDown() and evt.ShiftDown():
                if key == wx.WXK_DOWN:
                    self.move_lines_down()
                elif key == wx.WXK_UP:
                    self.move_lines_up()
            elif evt.ControlDown():
                if key == 81:
                    self.comment_block()
            elif evt.ShiftDown():
                if key == wx.WXK_F2:
                    self.previous_bookmark()
            elif key == wx.WXK_F2:
                self.next_bookmark()
        evt.Skip()

    def margin_click(self, evt: stc.StyledTextEvent) -> None:
        """Toggle a bookmark or a fold by a click on the margin.

        With Shift or Ctrl, all folds are toggled.
        """
        margin = evt.GetMargin()
        if margin == 1:
            curline = self.LineFromPosition(evt.GetPosition())

            if self.MarkerGet(curline) & (1 << MARKER_NUMBER):
                self.MarkerDelete(curline, MARKER_NUMBER)
            else:
                self.MarkerAdd(curline, MARKER_NUMBER)

        elif margin == 2:
            # Fold and unfold as needed
            if evt.GetShift() or evt.GetControl():
                self.fold_all()
            else:
                curline = self.LineFromPosition(evt.GetPosition())
                if self.GetFoldLevel(curline) & stc.STC_FOLDLEVELHEADERFLAG:
                    self.ToggleFold(curline)

            self.visible_view_is_changed(True)
        evt.Skip()

    # ========== #

    def visible_view_is_changed_later(self) -> None:
        """Update the view after the current events, once for several calls."""
        # Scintilla sends its update and painted events while painting. On GTK
        # indicators set at this time are not drawn until the next repaint
        # (e.g. by scrolling), so the smart highlighting is done afterwards.
        if not self.view_change_pending:
            self.view_change_pending = True
            wx.CallAfter(self.__visible_view_is_changed_now)

    def visible_view_is_changed(self, reset: bool = False) -> None:
        """Update the line number margin and the smart highlighting.

        Without a change of the visible lines or the selection, the highlighting
        is kept unless ``reset`` is `True`.
        """
        self.break_smart_highlighting = True
        # A zoom or font change may keep the visible lines
        if self.auto_margin_width:
            self.set_line_num_margin_auto_width()
        area = self.get_visible_area()
        curstate = (area, self.GetSelection())

        if self.act_view_state == curstate and not reset:
            return
        self.act_view_state = curstate

        if self.smart_highlighting:
            self.__smart_highlighting(*area)

    # ========== #

    def set_line_wrapping(
        self, state: bool = True, indentation: int = -1
    ) -> None:
        """Wrap long lines or not.

        ``indentation`` is that of the wrapped lines in characters; a negative
        value keeps the one of the line.
        """
        if state:
            self.SetWrapMode(stc.STC_WRAP_WORD)
        else:
            self.SetWrapMode(stc.STC_WRAP_NONE)
            return

        if indentation < 0:
            self.SetWrapIndentMode(stc.STC_WRAPINDENT_SAME)
        elif not indentation:
            self.SetWrapIndentMode(stc.STC_WRAPINDENT_FIXED)
        else:
            self.SetWrapIndentMode(stc.STC_WRAPINDENT_INDENT)
            self.SetWrapStartIndent(indentation)

    # ========== #

    def set_show_matched_braces(self, state: bool = True) -> None:
        """Mark the matching braces at the caret or not."""
        self.show_matched_braces = state

    def set_comment_marker(self, marker: str) -> None:
        """Set the marker that starts a comment line, e.g. ``#``."""
        self.comment_marker = marker

    def set_smart_highlighting(
        self, state: bool = True, only_words: bool = True
    ) -> None:
        """Highlight all occurrences of the selected text or not.

        ``only_words`` restricts it to whole words.
        """
        self.smart_highlighting = state
        self.smart_highlighting_word = only_words
        if state:
            self.__smart_highlighting(*self.get_visible_area())
        else:
            # Clear last temporary smart highlighting
            self.clear_indicators(INDIC_SMART_HIGHLIGHT)

    # ========== #

    def is_word(
        self, start: int, end: int, checker: re.Pattern[str] | None = None
    ) -> re.Match[str] | None:
        """Return the match if the range is a whole word, else `None`.

        ``checker`` is a regex for the characters of a word.
        """
        # Is sel?
        if start == end:
            return None

        # Is multiline?
        curline = self.LineFromPosition(start)
        if curline != self.LineFromPosition(end):
            return None

        # Check char before selection
        if (
            self.PositionFromLine(curline) < start
            and self.GetTextRange(self.PositionBefore(start), start)
            not in NONE_WORD_CHARS
        ):
            return None

        # Check char after selection
        if (
            self.GetLineEndPosition(curline) > end
            and self.GetTextRange(end, self.PositionAfter(end))
            not in NONE_WORD_CHARS
        ):
            return None

        # Check selected text
        if not checker:
            checker = re.compile(rf"^[^{NONE_WORD_CHARS}]+$")
        return checker.match(self.GetTextRange(start, end))

    def select_word(self) -> None:
        """Select the word at the caret."""
        self.WordLeft()
        self.WordRightEndExtend()

    def select_whole_line(
        self, startline: int, endline: int | None = None
    ) -> None:
        """Select whole lines; without ``endline``, only the first one."""
        if endline is None:
            endline = startline
        self.SetSelection(
            self.PositionFromLine(startline), self.GetLineEndPosition(endline)
        )

    def select_whole_line_to_pos(
        self, start: int, end: int | None = None
    ) -> None:
        """Select the whole lines between two positions.

        Without ``end``, only the line at ``start`` is selected.
        """
        if end is None:
            end = start
        self.select_whole_line(
            self.LineFromPosition(start), self.LineFromPosition(end)
        )

    def get_selection_length(self) -> int:
        """Return the length of the selection in bytes."""
        p1, p2 = self.GetSelection()
        return p2 - p1

    def get_rect_selection_cols(self) -> tuple[int, int] | None:
        """Return the first and last column of a rectangular selection.

        It is `None` if the selection isn't rectangular.
        """
        if self.SelectionIsRectangle():
            anchor = self.GetColumn(self.GetRectangularSelectionAnchor())
            anchor += self.GetRectangularSelectionAnchorVirtualSpace()
            caret = self.GetColumn(self.GetRectangularSelectionCaret())
            caret += self.GetRectangularSelectionCaretVirtualSpace()
            return min(anchor, caret), max(anchor, caret)
        return None

    def get_select_lines(self, extend_selection: bool = False) -> list[int]:
        """Return the numbers of the selected lines.

        ``extend_selection`` extends the selection to whole lines.
        """
        start, end = self.GetSelection()
        startline = self.LineFromPosition(start)
        endline = self.LineFromPosition(end)
        if extend_selection:
            self.select_whole_line(startline, endline)
        return list(range(startline, endline + 1))

    def get_select_text_lines(
        self, extend_selection: bool = False
    ) -> list[str]:
        """Return the texts of the selected lines.

        For ``extend_selection`` see :meth:`get_select_lines`.
        """
        return [
            self.GetLine(ln) for ln in self.get_select_lines(extend_selection)
        ]

    def get_visible_area(self) -> tuple[int, int]:
        """Return the numbers of the first and last visible line."""
        pos = self.PositionFromPoint(wx.Point(0, 0))
        firstline = self.LineFromPosition(pos)
        pos = self.PositionFromPoint(wx.Point(0, self.GetSize().GetHeight()))
        endline = self.LineFromPosition(pos)
        return firstline, endline

    def set_visible_area(self, firstline: int, endline: int) -> None:
        """Scroll to the lines, preferring the first one."""
        self.ScrollToLine(firstline)
        self.ScrollToLine(endline)
        self.ScrollToLine(firstline)

    def clear_indicators(self, indic: int) -> None:
        """Remove the smart highlighting stored for the indicator."""
        # Clear last temporary smart indicators
        if indic in self.indicators:
            cur_text_lenght = self.GetTextLength()
            if self.indicators[indic][0] != cur_text_lenght:
                # If text length changed, reset indicators in full text
                self.SetIndicatorCurrent(INDIC_SMART_HIGHLIGHT)
                self.IndicatorClearRange(0, cur_text_lenght)
            else:
                # Reset indicators only in affected text
                for pos, length in self.indicators[indic][1:]:
                    self.SetIndicatorCurrent(INDIC_SMART_HIGHLIGHT)
                    self.IndicatorClearRange(pos, length)

            del self.indicators[indic]

    def ensure_visible_intelligent(self, pos: int | None = None) -> None:
        """Scroll to the line of the position, by default the caret."""
        if pos is None:
            pos = self.GetCurrentPos()

        line = self.LineFromPosition(pos)
        self.EnsureCaretVisible()
        self.EnsureVisibleEnforcePolicy(line)

    # ========== #

    def set_line_num_margin_auto_width(self) -> None:
        """Fit the margin to the highest visible line number."""
        line = self.get_visible_area()[1]

        textlength = len(str(line + 1)) + 1
        if textlength < 4:
            textlength = 4
        width = self.TextWidth(stc.STC_STYLE_LINENUMBER, "9" * textlength)
        if (textlength, width) == (
            self.act_margin_text_length,
            self.act_margin_width,
        ):
            return
        self.act_margin_text_length = textlength
        self.act_margin_width = width
        self.SetMarginWidth(0, width)

    # ========== #

    def next_bookmark(self) -> None:
        """Jump to the next bookmark."""
        self.jump_to_bookmark(1)

    def previous_bookmark(self) -> None:
        """Jump to the previous bookmark."""
        self.jump_to_bookmark(-1)

    def jump_to_bookmark(self, direction: int = 1) -> None:
        """Jump to the next bookmark, or with -1 to the previous one.

        At the end of the text, it continues at the other end.
        """
        # Set search attr
        if direction == -1:
            searcher = self.MarkerPrevious
            end = self.GetLineCount()
        else:
            searcher = self.MarkerNext
            end = 0

        # Jump to startline
        curline = self.GetCurrentLine()
        if self.MarkerGet(curline) & (1 << MARKER_NUMBER):
            curline += direction

        # Find bookmark
        nextline = searcher(curline, (1 << MARKER_NUMBER))
        if nextline == -1:
            nextline = searcher(end, (1 << MARKER_NUMBER))
            if nextline == -1:
                return

        # Jump to bookmark
        nextpos = self.PositionFromLine(nextline)
        self.ensure_visible_intelligent(nextpos)
        self.SetSelection(nextpos, nextpos)

    def delete_all_bookmarks(self) -> None:
        """Delete all bookmarks."""
        self.MarkerDeleteAll(MARKER_NUMBER)

    # ========== #

    def mark_next(self, wrap: bool = True) -> bool:
        """Select the next match of the selected text or word at the caret.

        ``wrap`` continues at the start of the text; without it, return `False`
        if there is no further match.
        """
        if not self.get_selection_length():
            self.select_word()

        p1, p2 = self.GetSelection()
        text = self.GetSelectedText()
        self.SetSelection(p2, p2)
        self.SearchAnchor()

        pos = self.SearchNext(stc.STC_FIND_MATCHCASE, text)
        if pos == -1:
            if not wrap:
                return False
            self.DocumentStart()
            self.SearchAnchor()
            pos = self.SearchNext(stc.STC_FIND_MATCHCASE, text)

        # Reset selection, to correct ensure visible
        p1, p2 = self.GetSelection()
        self.SetSelection(p1, p2)
        self.ensure_visible_intelligent()
        return True

    def mark_prev(self, wrap: bool = True) -> bool:
        """Select the previous match of the selected text or word.

        ``wrap`` continues at the end of the text; without it, return `False` if
        there is no further match.
        """
        if not self.get_selection_length():
            self.select_word()

        p1, p2 = self.GetSelection()
        text = self.GetSelectedText()
        self.SetSelection(p1, p1)
        self.SearchAnchor()

        pos = self.SearchPrev(stc.STC_FIND_MATCHCASE, text)
        if pos == -1:
            if not wrap:
                return False
            self.DocumentEnd()
            self.SearchAnchor()
            pos = self.SearchPrev(stc.STC_FIND_MATCHCASE, text)

        # Reset selection, to correct ensure visible
        p1, p2 = self.GetSelection()
        self.SetSelection(p1, p2)
        self.ensure_visible_intelligent()
        return True

    # ========== #

    def comment_block(self) -> None:
        """Comment or uncomment each of the selected lines."""
        if not self.comment_marker:
            return
        self.BeginUndoAction()
        start, end = self.GetSelection()
        comlen = len(self.comment_marker)
        for n in self.get_select_lines():
            pos = self.GetLineIndentPosition(n)
            if self.GetLine(n).rstrip():
                char = self.GetTextRange(pos, pos + comlen)
                if char == self.comment_marker:
                    # A position before or inside the marker stays in the line
                    if start > pos:
                        start = max(pos, start - comlen)
                    if end > pos:
                        end = max(pos, end - comlen)
                    self.SetSelection(pos, pos + comlen)
                    self.ReplaceSelection("")
                else:
                    if start >= pos:
                        start += comlen
                    if end >= pos:
                        end += comlen
                    self.InsertText(pos, self.comment_marker)

        self.SetSelection(start, end)
        self.EndUndoAction()

    def move_lines_up(self) -> None:
        """Move the selected lines up by one line."""
        # Extend selection to whole lines
        lines = self.get_select_lines(True)

        # Check document start
        prev_lineno = lines[0] - 1
        if prev_lineno < 0:
            return

        self.BeginUndoAction()

        # Cut previous line
        prev_line = self.GetLine(prev_lineno)
        self.GotoPos(self.PositionFromLine(prev_lineno))
        self.LineDelete()

        # Transpose lines up
        if lines[-1] < self.GetLineCount():
            self.InsertText(self.PositionFromLine(lines[-1]), prev_line)
        else:
            # The last line has no line end; it takes over the one of prev_line
            text = prev_line.rstrip("\r\n")
            self.AppendText(prev_line[len(text) :] + text)

        # Refresh selection
        self.SetSelection(
            self.PositionFromLine(lines[0] - 1),
            self.GetLineEndPosition(lines[-1] - 1),
        )

        self.EndUndoAction()

    def move_lines_down(self) -> None:
        """Move the selected lines down by one line."""
        # Extend selection to whole lines
        lines = self.get_select_lines(True)

        # Check document end
        next_lineno = lines[-1] + 1
        if next_lineno == self.GetLineCount():
            return

        self.BeginUndoAction()

        # Cut next line
        next_line = self.GetLine(next_lineno)
        self.GotoPos(self.PositionFromLine(next_lineno))
        self.LineDelete()

        # Transpose lines down; allow vertical space extending
        if not next_line or next_line[-1] not in "\r\n":
            self.GotoPos(self.PositionFromLine(lines[0]))
            self.NewLine()
        self.InsertText(self.PositionFromLine(lines[0]), next_line)

        # Refresh selection
        self.SetSelection(
            self.PositionFromLine(lines[0] + 1),
            self.GetLineEndPosition(lines[-1] + 1),
        )

        self.EndUndoAction()

    def fold_all(self) -> None:
        """Expand all folds if the first one is closed, else close them."""
        line_count = self.GetLineCount()
        expanding = True

        # Find out if we are folding or unfolding
        for lineno in range(line_count):
            if self.GetFoldLevel(lineno) & stc.STC_FOLDLEVELHEADERFLAG:
                expanding = not self.GetFoldExpanded(lineno)
                break

        lineno = 0
        while lineno < line_count:
            level = self.GetFoldLevel(lineno)
            if (
                level & stc.STC_FOLDLEVELHEADERFLAG
                and (level & stc.STC_FOLDLEVELNUMBERMASK)
                == stc.STC_FOLDLEVELBASE
            ):
                if expanding:
                    self.SetFoldExpanded(lineno, True)
                    lineno = self.expand_fold(lineno, True)
                    lineno = lineno - 1
                else:
                    last_child = self.GetLastChild(lineno, -1)
                    self.SetFoldExpanded(lineno, False)

                    if last_child > lineno:
                        self.HideLines(lineno + 1, last_child)

            lineno = lineno + 1

    def expand_fold(
        self,
        line: int,
        do_expand: bool,
        force: bool = False,
        vis_levels: int = 0,
        level: int = -1,
    ) -> int:
        """Expand or close the fold; return the line after it.

        :param line: Header line of the fold.
        :param do_expand: Show the lines of the fold.
        :param force: Show or hide the lines according to ``vis_levels``.
        :param vis_levels: Number of nested levels to show.
        :param level: Fold level of the header line; -1 detects it.
        """
        last_child = self.GetLastChild(line, level)
        line = line + 1

        while line <= last_child:
            if force:
                if vis_levels > 0:
                    self.ShowLines(line, line)
                else:
                    self.HideLines(line, line)
            else:
                if do_expand:
                    self.ShowLines(line, line)

            if self.GetFoldLevel(line) & stc.STC_FOLDLEVELHEADERFLAG:
                if force:
                    if vis_levels > 1:
                        self.SetFoldExpanded(line, True)
                    else:
                        self.SetFoldExpanded(line, False)
                    line = self.expand_fold(
                        line, do_expand, force, vis_levels - 1
                    )

                else:
                    if do_expand and self.GetFoldExpanded(line):
                        line = self.expand_fold(
                            line, True, force, vis_levels - 1
                        )
                    else:
                        line = self.expand_fold(
                            line, False, force, vis_levels - 1
                        )
            else:
                line = line + 1

        return line

    def mark_matched_braces(self) -> None:
        """Mark the brace at the caret and its counterpart."""
        # Check for matching braces
        brace_at_caret = -1
        brace_opposite = -1
        char_before = None
        caret_pos = self.GetCurrentPos()

        if caret_pos > 0:
            char_before = self.GetCharAt(caret_pos - 1)

        # Check before
        if char_before and chr(char_before) in "[]{}()":
            brace_at_caret = caret_pos - 1

        # Check after
        if brace_at_caret < 0:
            char_after = self.GetCharAt(caret_pos)
            if char_after and chr(char_after) in "[]{}()":
                brace_at_caret = caret_pos

        if brace_at_caret >= 0:
            brace_opposite = self.BraceMatch(brace_at_caret)

        if brace_at_caret != -1 and brace_opposite == -1:
            self.BraceBadLight(brace_at_caret)
        else:
            self.BraceHighlight(brace_at_caret, brace_opposite)

    def __get_number_areas(self) -> list[tuple[int, int]]:
        """Return the selected ranges, one per line of a rectangle.

        Without a selection, it is the whole text.
        """
        columns = self.get_rect_selection_cols()
        start, end = self.GetSelection()
        if columns:
            start = self.GetRectangularSelectionAnchor()
            end = self.GetRectangularSelectionCaret()
        if start == end:
            return [(0, self.GetTextLength())]
        if not columns:
            return [(start, end)]
        line1, line2 = sorted(map(self.LineFromPosition, (start, end)))
        # Columns aren't bytes, e.g. with tabs or umlauts
        return [
            (self.FindColumn(n, columns[0]), self.FindColumn(n, columns[1]))
            for n in range(line1, line2 + 1)
        ]

    def __find_numbers(
        self, areas: list[tuple[int, int]], ignore_minus: bool
    ) -> list[tuple[int, int]]:
        """Return the positions of all numbers in the areas."""
        # After a digit, it is a hyphen or the operator of a subtraction
        sign = b"" if ignore_minus else rb"(?:(?<!\d)-)?"
        regex = re.compile(sign + rb"\d+(?:\.\d+)?")
        text = self.GetTextRaw()  # its positions are those of the control
        return [
            match.span()
            for area in areas
            for match in regex.finditer(text, *area)
        ]

    def __calculate_areas(
        self, areas: list[tuple[int, int]], operation: str, ignore_minus: bool
    ) -> None:
        """Calculate with all numbers in the areas as one undo step."""
        numbers = self.__find_numbers(areas, ignore_minus)
        if not numbers:
            return
        text = self.GetTextRaw()
        number_operation = _NumberOperation(operation)
        parts = []
        first = pos = numbers[0][0]
        for start, end in numbers:
            parts += [
                text[pos:start],
                number_operation.calculate(text[start:end]),
            ]
            pos = end

        firstline, endline = self.get_visible_area()
        self.Freeze()
        self.SetTargetRange(first, pos)
        self.ReplaceTarget(b"".join(parts).decode("utf-8"))
        self.SetSelection(areas[0][0], areas[0][0])
        self.EnsureCaretVisible()
        self.set_visible_area(firstline, endline)
        self.Thaw()

    def __get_number_walk(self) -> "_NumberWalk | None":
        """Return the current walk, unless the selection or text changed."""
        walk = self._number_walk
        if (
            walk
            and walk.current == self.GetSelection()
            and walk.length == self.GetTextLength()
        ):
            return walk
        return None

    def modify_digits(self) -> None:
        """Open the dialog to calculate with the numbers; it isn't modal.

        It walks through the numbers as in :meth:`walk_numbers` or calculates
        with all of them as in :meth:`calculate`.
        """
        if self._calc_dlg:  # false once it is destroyed
            self._calc_dlg.Raise()
            return

        def calculate_all(evt: wx.CommandEvent) -> None:
            walk = self.__get_number_walk()
            self.__calculate_areas(
                walk.areas if walk else self.__get_number_areas(),
                dlg.get_operation(),
                dlg.is_minus_ignore(),
            )
            evt.Skip()  # the dialog closes itself

        def step(evt: wx.CommandEvent) -> None:
            btn = evt.GetEventObject()
            calculate = btn in (dlg.calc_btn_prev, dlg.calc_btn_next)
            found = self.walk_numbers(
                btn in (dlg.btn_next, dlg.calc_btn_next),
                dlg.get_operation() if calculate else None,
                dlg.is_minus_ignore(),
            )
            if not found:
                wx.Bell()

        self._calc_dlg = dlg = CalcDlg(self, _("Modify digits..."))
        dlg.Bind(wx.EVT_BUTTON, calculate_all, id=wx.ID_OK)
        for btn in (
            dlg.btn_prev,
            dlg.btn_next,
            dlg.calc_btn_prev,
            dlg.calc_btn_next,
        ):
            dlg.Bind(wx.EVT_BUTTON, step, btn)
        dlg.Show()

    def calculate(self, operation: str, ignore_minus: bool = False) -> None:
        """Calculate with the numbers in the selected or the whole text.

        ``operation`` is an operator with a number, e.g. ``+5`` or ``**2``, or
        the start and increment of a numbering, e.g. ``=10;5``. A minus belongs
        to the number, except after a digit as in ``12-3`` or with
        ``ignore_minus``. Numbers with leading zeros keep their width.
        """
        areas = self.__get_number_areas()
        self.__calculate_areas(areas, operation, ignore_minus)

    def walk_numbers(
        self,
        forward: bool = True,
        operation: str | None = None,
        ignore_minus: bool = False,
    ) -> bool:
        """Select the next or previous number; return `False` if there is none.

        The walk stays within the text selected at its start; without a
        selection, it starts at the caret. With ``operation``, calculate the
        number selected by the last step first, as in :meth:`calculate`; a
        numbering goes on with each step.
        """
        walk = self.__get_number_walk()
        if not walk:
            areas = self.__get_number_areas()
            start, end = self.GetSelection()
            if start != end:
                start, end = areas[-1][1], areas[0][0]
            walk = _NumberWalk(areas, (start, end))
            selected = calculated = False
        else:
            start, end = walk.current
            selected, calculated = start < end, False

        if operation is not None and selected and not self.GetReadOnly():
            number = self.GetTextRangeRaw(start, end)
            result = walk.get_operation(operation).calculate(number)
            self.SetTargetRange(start, end)
            self.ReplaceTarget(result.decode("utf-8"))
            walk.resize(end, len(result) - len(number))
            end = start + len(result)
            calculated = True

        numbers = self.__find_numbers(walk.areas, ignore_minus)
        if forward:
            found = next((n for n in numbers if n[0] >= end), None)
        else:
            found = next((n for n in reversed(numbers) if n[1] <= start), None)
        if found:
            walk.current = found
        elif calculated:
            # Not selected any more, else it would be calculated again
            walk.current = (end, end) if forward else (start, start)
        else:
            return False

        walk.length = self.GetTextLength()
        self._number_walk = walk
        self.EnsureVisible(self.LineFromPosition(walk.current[0]))
        self.SetSelection(*walk.current)
        self.EnsureCaretVisible()
        return found is not None


# ============================================================================ #


_lastpos: list[Any] = [None, None]
_lastvalues: list[Any] = ["", False]


def get_operator_info() -> str:
    """Return the html page with the operators of :meth:`Stc.modify_digits`."""
    texts = {
        "operator": _("Operator"),
        "meaning": _("Meaning"),
        "example": _("Example"),
        "addition": _("Addition"),
        "subtraction": _("Subtraction"),
        "multiplication": _("Multiplication"),
        "division": _("Division"),
        "power": _("Power"),
        "numbering": _("Numbering (start; increment)"),
    }
    content = htmlinfo.read_html("operators")
    return htmlinfo.get_page(_("Operators"), content, texts)


class OperatorInfoDialog(htmlinfo.HtmlInfoDialog):
    """Dialog that explains the operators of :meth:`Stc.modify_digits`."""

    def __init__(self, parent: wx.Window) -> None:
        """Create the dialog with its fixed page."""
        super().__init__(
            parent,
            _("Operators"),
            get_operator_info(),
            scaling.dlu(parent, (190, 118)),
        )


class CalcDlg(wx.Dialog):
    """Dialog for the operation of :meth:`Stc.modify_digits`."""

    def __init__(
        self,
        parent: wx.Window | None,
        title: str,
        style: int = wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
    ) -> None:
        super().__init__(parent, -1, title, size=(-1, -1), style=style)
        self.SetIcon(top_window().GetIcon())

        self.parent = parent

        msglabel1 = wx.StaticText(self, -1, _("Operation: "))
        self.textctrl1 = wx.TextCtrl(
            self, -1, size=scaling.dlu(self, (100, -1))
        )
        self.help_btn = htmlinfo.HtmlInfoButton(self, OperatorInfoDialog)

        self.cb1 = wx.CheckBox(self, -1, _("Ignore minus"))

        stline = wx.StaticLine(self, -1, style=wx.LI_HORIZONTAL)

        # Buttons for single numbers; their events are up to the parent
        self.btn_prev = self.__create_button("find-prev", _("Previous number"))
        self.btn_next = self.__create_button("find-next", _("Next number"))
        self.calc_btn_prev = self.__create_button(
            "replace-prev", _("Calculate and go to the previous number")
        )
        self.calc_btn_next = self.__create_button(
            "replace-next", _("Calculate and go to the next number")
        )

        btn1 = wx.Button(self, wx.ID_CANCEL, _("Close"))
        self.Bind(wx.EVT_BUTTON, self.close_window, btn1)

        btn2 = wx.Button(self, wx.ID_OK, _("All"))
        btn2.SetToolTip(
            _("Calculate all numbers in the selection or the whole text")
        )
        self.Bind(wx.EVT_BUTTON, self.close_window, btn2)
        btn2.SetDefault()

        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(msglabel1, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 3)
        sizer.Add(self.textctrl1, 1, wx.EXPAND | wx.ALL, 3)
        sizer.Add(self.help_btn, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 3)

        sizer4 = wx.BoxSizer(wx.HORIZONTAL)
        sizer4.Add(self.cb1, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)
        for btn in (
            self.btn_prev,
            self.btn_next,
            self.calc_btn_prev,
            self.calc_btn_next,
        ):
            sizer4.Add(btn, 0, wx.EXPAND | wx.LEFT, 3)

        sizer2 = wx.BoxSizer(wx.HORIZONTAL)
        sizer2.Add(btn1, 0, wx.EXPAND | wx.ALL, 3)
        sizer2.Add(btn2, 0, wx.EXPAND | wx.ALL, 3)

        sizer3 = wx.BoxSizer(wx.VERTICAL)
        sizer3.Add(sizer, 0, wx.EXPAND | wx.ALL, 5)
        sizer3.Add(sizer4, 0, wx.EXPAND | wx.ALL, 8)
        sizer3.AddStretchSpacer()
        sizer3.Add(stline, 0, wx.EXPAND | wx.ALL, 5)
        sizer3.Add(sizer2, 0, wx.ALIGN_RIGHT | wx.ALL, 5)

        self.Bind(wx.EVT_CLOSE, self.close_window)

        self.SetSizerAndFit(sizer3)
        self.SetAutoLayout(True)
        self.Layout()
        self.__restore_state()

    def __create_button(self, image: str, tooltip: str) -> wx.Button:
        """Return a square button with the image."""
        btn = wx.Button(self, -1, style=wx.BU_EXACTFIT)
        btn.SetBitmap(imglib.bundle(image))
        btn.SetToolTip(tooltip)
        # Exact fit is too narrow for the bitmap buttons on some GTK themes
        size = btn.GetBestSize()
        btn.SetMinSize(wx.Size(max(size.width, size.height), -1))
        return btn

    def __restore_state(self) -> None:
        """Set the input, size and position of the last dialog."""
        operation, ignore_minus = _lastvalues
        self.textctrl1.SetValue(operation)
        self.cb1.SetValue(ignore_minus)
        pos, size = _lastpos
        if size:
            self.SetSize(size)
        if pos is not None and is_reachable(self, pos, self.GetSize()):
            self.SetPosition(pos)
        else:
            self.CenterOnParent()

    # ========== #

    def get_help_str(
        self, evt: wx.MouseEvent | None = None
    ) -> htmlinfo.HtmlInfoDialog:
        """Show the possible operations."""
        return self.help_btn.show_dialog()

    def get_operation(self) -> str:
        """Return the operation, with points instead of commas."""
        return self.textctrl1.GetValue().strip().replace(",", ".")

    def is_minus_ignore(self) -> bool:
        """Return `True` if minus signs of the numbers are ignored."""
        return self.cb1.GetValue()

    def close_window(self, evt: wx.Event) -> None:
        """Remember the input and the position and close the dialog."""
        _lastvalues[0] = self.get_operation()
        _lastvalues[1] = self.is_minus_ignore()
        _lastpos[0] = self.GetPosition()
        _lastpos[1] = self.GetSize()
        if self.IsModal():
            self.EndModal(return_code(evt))
        else:
            self.Destroy()
