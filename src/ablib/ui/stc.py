"""Text editor that extends :class:`wx.stc.StyledTextCtrl`."""

import re
from typing import Any

import wx
from wx import stc as stc

from ablib.etc import _, ffunc  # init gettext translation
from ablib.ui import return_code, scaling, theme, top_window
from ablib.ui.theme import INDIC_SMART_HIGHLIGHT

# Some default settings
MARKER_NUMBER = 0
NONE_WORD_CHARS = re.escape(
    """\t\n\x0b\x0c\r !"#$%&'()*+,-./:;<=>?@[\\]^`{|}~"""
)

# Errors of an invalid operation in the dialog of 'modify_digits'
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

    def modify_digits(self) -> None:
        """Calculate with the numbers in the selected or the whole text.

        The operation is asked for in a dialog.
        """
        # Open dialog
        dlg = CalcDlg(self, _("Modify digits..."))
        if dlg.ShowModal() != wx.ID_OK:
            dlg.Destroy()
            return

        # We have to work with the raw data to get a correct selection
        op = dlg.get_operation().encode("utf-8")
        ign_minus = dlg.is_minus_ignore()
        dlg.Destroy()

        ### subfunction ###
        counter: list[int | None] = [None]

        def do_op(bytstr: bytes) -> bytes:
            """Execute the operation; return the result in its old format."""
            try:
                # Find the digit position
                if op.startswith(b"="):
                    initial, inc = op[1:], b""
                    if b";" in op:
                        initial, inc = op[1:].split(b";")
                    if not initial:
                        return bytstr
                    elif counter[0] is None:
                        counter[0] = int(initial)
                    else:
                        counter[0] += int(inc or b"0")
                    return b"%i" % counter[0]
                else:
                    dpos = bytstr.rfind(b".")
                    dpos_op = op.rfind(b".")
                    if dpos_op != -1:
                        dpos = dpos_op

                    if dpos == -1:
                        fmt = b"%i"
                    else:
                        if b"." in op:
                            fmt = b"%%.%if" % (len(op) - dpos - 1)
                        else:
                            fmt = b"%%.%if" % (len(bytstr) - dpos - 1)
                    # Arithmetic of the user's own input; the brackets keep the
                    # minus with the number for "**"
                    expr = b"(%s)%s" % (bytstr, op)
                    return fmt % float(eval(expr))  # noqa: S307
            except EVAL_ERRORS:  # keep the number
                return bytstr

        ###

        # Set regular expression search for digits; wx.stc use utf-8 internally,
        # so we have to work with the raw data to get a correct selection
        if ign_minus:
            regex = re.compile(rb"\d+\.\d+|\d+")
        else:
            regex = re.compile(rb"-?\d+\.\d+|-?\d+")

        # Get selection
        rectcols = self.get_rect_selection_cols()
        startpos, endpos = self.GetSelection()
        if rectcols:
            startpos, endpos = sorted(
                (
                    self.GetRectangularSelectionAnchor(),
                    self.GetRectangularSelectionCaret(),
                )
            )

        sel_origin = startpos
        blockstart = 0
        if startpos == endpos:
            rectcols = None
            startpos, endpos = 0, self.GetTextLength()
            sel_origin = startpos
            text = self.GetTextRaw()
            self.SelectAll()
        else:
            self.ClearSelections()
            # Expand selection to whole lines
            self.select_whole_line_to_pos(startpos, endpos)
            blockstart = self.PositionFromLine(self.LineFromPosition(startpos))
            startpos -= blockstart
            endpos -= blockstart
            text = self.GetSelectedTextRaw()
            if rectcols:
                # Its columns can begin before and end after both positions
                startpos, endpos = 0, len(text)

        # Search first occurrence
        match = regex.search(text, startpos, endpos)
        if not match:
            return

        # Find and execute operation in text
        newtext = b""
        prevpos = 0
        while match:
            fpos1, fpos2 = match.span()
            newtext += text[prevpos:fpos1]

            # If rectangle selection
            if rectcols:
                lineendpos = text.find(b"\n", fpos1)
                if lineendpos < 0:
                    lineendpos = len(text)

                # Columns aren't bytes, e.g. with tabs or umlauts
                line = self.LineFromPosition(blockstart + fpos1)
                rselpos1, rselpos2 = (
                    self.FindColumn(line, col) - blockstart for col in rectcols
                )

                newline = b""
                prevline = fpos1
                submatch = regex.search(text, rselpos1, rselpos2)

                # Find and execute operation in selected text inside line
                while submatch:
                    fsubpos1, fsubpos2 = submatch.span()
                    newline += text[prevline:fsubpos1]
                    newline += do_op(text[fsubpos1:fsubpos2])

                    prevline = fsubpos2
                    submatch = regex.search(text, prevline, rselpos2)

                newtext += newline + text[prevline:lineendpos]
                prevpos = lineendpos

            # If standard selection
            else:
                newtext += do_op(text[fpos1:fpos2])
                prevpos = fpos2

            match = regex.search(text, prevpos, endpos)

        newtext += text[prevpos:]

        # Replace affected lines
        firstline, endline = self.get_visible_area()
        self.BeginUndoAction()
        self.Freeze()
        self.ReplaceSelection(newtext.decode("utf-8"))
        self.SetSelection(sel_origin, sel_origin)  # restore start sel point
        self.EnsureCaretVisible()
        self.set_visible_area(firstline, endline)
        self.Thaw()
        self.EndUndoAction()


# ============================================================================ #


_lastpos: list[Any] = [None, None]
_lastvalues: list[Any] = ["", False]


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
            self, -1, _lastvalues[0], size=scaling.dlu(self, (100, -1))
        )
        msglabel2 = wx.StaticText(self, -1, "[?]")
        msglabel2.Bind(wx.EVT_LEFT_DOWN, self.get_help_str, msglabel2)

        self.cb1 = wx.CheckBox(self, -1, _("Ignore minus"))
        self.cb1.SetValue(_lastvalues[1])

        stline = wx.StaticLine(self, -1, style=wx.LI_HORIZONTAL)

        btn1 = wx.Button(self, wx.ID_CANCEL, _("Cancel"))
        self.Bind(wx.EVT_BUTTON, self.close_window, btn1)
        btn1.SetDefault()

        btn2 = wx.Button(self, wx.ID_OK, _("Ok"))
        self.Bind(wx.EVT_BUTTON, self.close_window, btn2)
        btn2.SetDefault()

        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(msglabel1, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 3)
        sizer.Add(self.textctrl1, 1, wx.EXPAND | wx.ALL, 3)
        sizer.Add(msglabel2, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 3)

        sizer2 = wx.BoxSizer(wx.HORIZONTAL)
        sizer2.Add(btn1, 0, wx.EXPAND | wx.ALL, 3)
        sizer2.Add(btn2, 0, wx.EXPAND | wx.ALL, 3)

        sizer3 = wx.BoxSizer(wx.VERTICAL)
        sizer3.Add(sizer, 0, wx.EXPAND | wx.ALL, 5)
        sizer3.Add(self.cb1, 1, wx.EXPAND | wx.ALL, 8)
        sizer3.Add(stline, 0, wx.EXPAND | wx.ALL, 5)
        sizer3.Add(sizer2, 0, wx.ALIGN_RIGHT | wx.ALL, 5)

        self.Bind(wx.EVT_CLOSE, self.close_window)

        self.SetSizerAndFit(sizer3)
        self.SetAutoLayout(True)
        self.Layout()
        if _lastpos[1]:
            self.SetSize(_lastpos[1])
        # The monitor may be removed meanwhile
        pos = _lastpos[0]
        if (
            pos is not None
            and wx.Display.GetFromRect((*pos, *self.GetSize())) >= 0
        ):
            self.SetPosition(pos)
        else:
            self.CenterOnParent()

    # ========== #

    def get_help_str(self, evt: wx.MouseEvent | None = None) -> wx.TipWindow:
        """Show the possible operations."""
        helpstr = _(
            "Follow operators are possible ...\n"
            "\n"
            "+   addition (+number)\n"
            "-   subtraction (-number)\n"
            "*   multiplication (*number)\n"
            "/   division (/number)\n"
            "**   power (**number)\n"
            "=   increase or decrease (=start number; increment number)"
        )
        tip = wx.TipWindow(self, helpstr, 500)
        return tip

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
