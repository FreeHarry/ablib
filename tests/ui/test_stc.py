"""Tests for :mod:`ablib.ui.stc`."""

import pytest
import wx
from hypothesis import given
from hypothesis import strategies as st
from wx import stc as wxstc

from ablib.ui import stc
from tests.ui.conftest import click, fake_event, gone, modal, pump


@pytest.fixture
def editor(frame: wx.Frame) -> stc.Stc:
    ctrl = stc.Stc(frame, size=(400, 300))
    frame.SetSize(500, 400)
    frame.Show()
    pump(timeout=0.1)
    return ctrl


def key(
    code: int, ctrl: bool = False, shift: bool = False, alt: bool = False
) -> wx.KeyEvent:
    return fake_event(
        wx.KeyEvent,
        GetKeyCode=code,
        ControlDown=ctrl,
        ShiftDown=shift,
        AltDown=alt,
    )


def test_words(editor: stc.Stc) -> None:
    editor.SetText("alpha beta_1 gamma.delta")
    assert editor.is_word(0, 5)
    assert not editor.is_word(0, 0)
    assert not editor.is_word(1, 5)
    assert not editor.is_word(0, 4)
    assert editor.is_word(19, 24)
    assert not editor.is_word(6, 12, checker=__import__("re").compile("x"))
    editor.SetText("a\nb")
    assert not editor.is_word(0, 3)
    editor.SetText("alpha beta")
    editor.GotoPos(8)
    editor.select_word()
    assert editor.GetSelectedText() == "beta"


def test_words_beside_umlauts(editor: stc.Stc) -> None:
    editor.SetText("äbcä äb")  # an umlaut has two bytes
    assert editor.is_word(0, 6)
    assert not editor.is_word(2, 6)
    assert not editor.is_word(0, 4)


def test_selection_helpers(editor: stc.Stc) -> None:
    editor.SetText("one\ntwo\nthree\n")
    editor.SetSelection(1, 6)
    assert editor.get_selection_length() == 5
    assert editor.get_select_lines() == [0, 1]
    assert editor.get_select_text_lines(True) == ["one\n", "two\n"]
    assert editor.GetSelection() == (0, 7)
    editor.select_whole_line_to_pos(9)
    assert editor.GetSelectedText() == "three"
    assert editor.get_rect_selection_cols() is None
    assert editor.get_visible_area()[0] == 0
    editor.set_visible_area(0, 2)
    editor.ensure_visible_intelligent()


def test_rect_selection_cols(editor: stc.Stc) -> None:
    editor.SetText("abcd\nefgh\n")
    editor.SetRectangularSelectionAnchor(1)
    editor.SetRectangularSelectionCaret(8)
    assert editor.get_rect_selection_cols() == (1, 3)
    editor.SetRectangularSelectionAnchor(8)
    editor.SetRectangularSelectionCaret(1)
    assert editor.get_rect_selection_cols() == (1, 3)
    editor.SetRectangularSelectionAnchor(3)
    editor.SetRectangularSelectionCaret(6)
    assert editor.get_rect_selection_cols() == (1, 3)


def test_smart_highlighting(editor: stc.Stc) -> None:
    editor.SetText("word other word\nwordy word\n")
    editor.SetSelection(0, 4)
    editor.visible_view_is_changed(True)
    indic = editor.indicators[stc.INDIC_SMART_HIGHLIGHT]
    assert indic[1:] == [(11, 4), (22, 4)]
    editor.set_smart_highlighting(True, only_words=False)
    indic = editor.indicators[stc.INDIC_SMART_HIGHLIGHT]
    assert indic[1:] == [(11, 4), (16, 4), (22, 4)]
    editor.AppendText("x")
    editor.set_smart_highlighting(False)
    assert editor.indicators == {}
    editor.set_smart_highlighting(True)
    editor.SetSelection(0, 20)
    editor.visible_view_is_changed(True)
    editor.SetSelection(1, 3)
    editor.visible_view_is_changed(True)
    assert editor.indicators == {}
    editor.visible_view_is_changed()


def test_smart_highlighting_breaks(
    editor: stc.Stc, monkeypatch: pytest.MonkeyPatch
) -> None:
    editor.SetText("word word word\n")
    editor.SetSelection(0, 4)
    original = editor.IndicatorFillRange

    def fill_and_break(start: int, length: int) -> None:
        original(start, length)
        editor.break_smart_highlighting = True

    monkeypatch.setattr(editor, "IndicatorFillRange", fill_and_break)
    editor.set_smart_highlighting(True)
    assert editor.indicators[stc.INDIC_SMART_HIGHLIGHT][1:] == [(5, 4)]


def test_view_changes_later(editor: stc.Stc) -> None:
    editor.SetText("text")
    editor.update_ui(fake_event(wxstc.StyledTextEvent))
    editor.painted(fake_event(wxstc.StyledTextEvent))
    assert editor.view_change_pending
    assert pump(lambda: not editor.view_change_pending)
    editor.set_show_matched_braces()
    editor.update_ui(fake_event(wxstc.StyledTextEvent))


def test_auto_margin_width(editor: stc.Stc) -> None:
    editor.SetText("x\n" * 2000)
    editor.ScrollToLine(1990)
    editor.set_line_num_margin_auto_width()
    width = editor.GetMarginWidth(0)
    editor.set_line_num_margin_auto_width()
    assert editor.GetMarginWidth(0) == width


def number_width(editor: stc.Stc) -> int:
    return editor.TextWidth(wxstc.STC_STYLE_LINENUMBER, "2000")


def test_margin_fits_after_zoom_and_font_change(editor: stc.Stc) -> None:
    editor.SetText("x\n" * 2000)
    editor.ScrollToLine(1990)
    editor.visible_view_is_changed()
    assert editor.GetMarginWidth(0) >= number_width(editor)
    editor.SetZoom(12)
    editor.visible_view_is_changed()
    assert editor.GetMarginWidth(0) >= number_width(editor)
    editor.SetZoom(0)
    font = wx.Font(wx.FontInfo(26).Family(wx.FONTFAMILY_TELETYPE))
    editor.StyleSetFont(wxstc.STC_STYLE_LINENUMBER, font)
    editor.visible_view_is_changed()
    assert editor.GetMarginWidth(0) >= number_width(editor)


def test_margin_without_auto_width(editor: stc.Stc) -> None:
    editor.auto_margin_width = False
    editor.SetMarginWidth(0, 0)
    editor.SetZoom(12)
    editor.visible_view_is_changed()
    assert editor.GetMarginWidth(0) == 0


def test_line_wrapping(editor: stc.Stc) -> None:
    editor.set_line_wrapping()
    assert editor.GetWrapIndentMode() == wxstc.STC_WRAPINDENT_SAME
    editor.set_line_wrapping(indentation=0)
    assert editor.GetWrapIndentMode() == wxstc.STC_WRAPINDENT_FIXED
    editor.set_line_wrapping(indentation=4)
    assert editor.GetWrapStartIndent() == 4
    editor.set_line_wrapping(False)
    assert editor.GetWrapMode() == wxstc.STC_WRAP_NONE


def test_bookmarks(editor: stc.Stc) -> None:
    editor.SetText("a\nb\nc\nd\n")
    editor.jump_to_bookmark()
    assert editor.GetCurrentLine() == 0
    for line in (1, 3):
        editor.margin_click(
            fake_event(wxstc.StyledTextEvent, GetMargin=1, GetPosition=line * 2)
        )
    editor.next_bookmark()
    assert editor.GetCurrentLine() == 1
    editor.keystroke_all(key(wx.WXK_F2))
    assert editor.GetCurrentLine() == 3
    editor.next_bookmark()
    assert editor.GetCurrentLine() == 1
    editor.keystroke_all(key(wx.WXK_F2, shift=True))
    assert editor.GetCurrentLine() == 3
    editor.margin_click(
        fake_event(wxstc.StyledTextEvent, GetMargin=1, GetPosition=2)
    )
    editor.previous_bookmark()
    assert editor.GetCurrentLine() == 3
    editor.delete_all_bookmarks()
    assert editor.MarkerNext(0, 1) == -1


def test_comment_block(editor: stc.Stc) -> None:
    editor.SetText("  a\n\nb\n")
    editor.comment_block()
    assert editor.GetText() == "  a\n\nb\n"
    editor.set_comment_marker("# ")
    editor.SetSelection(3, 6)
    editor.keystroke_all(key(81, ctrl=True))
    assert editor.GetText() == "  # a\n\n# b\n"
    assert editor.GetSelection() == (5, 10)
    editor.comment_block()
    assert editor.GetText() == "  a\n\nb\n"


@pytest.mark.parametrize(
    ("text", "caret", "expected"),
    [
        ("#abc\nx", 0, 0),
        ("  #abc\nx", 0, 0),
        ("x\n#abc", 2, 2),
        ("#abc\nx", 3, 2),
    ],
)
def test_uncomment_keeps_the_caret_in_its_line(
    editor: stc.Stc, text: str, caret: int, expected: int
) -> None:
    editor.set_comment_marker("#")
    editor.SetText(text)
    editor.SetSelection(caret, caret)
    editor.comment_block()
    assert editor.GetText() == text.replace("#", "")
    assert editor.GetSelection() == (expected, expected)


def test_move_lines(editor: stc.Stc) -> None:
    editor.SetText("1\n2\n3\n")
    editor.SetSelection(2, 2)
    editor.keystroke_all(key(wx.WXK_DOWN, ctrl=True, shift=True))
    assert editor.GetText() == "1\n3\n2\n"
    assert editor.GetSelectedText() == "2"
    editor.keystroke_all(key(wx.WXK_UP, ctrl=True, shift=True))
    assert editor.GetText() == "1\n2\n3\n"
    editor.SetSelection(0, 0)
    editor.move_lines_up()
    assert editor.GetText() == "1\n2\n3\n"
    editor.SetSelection(6, 6)
    editor.move_lines_down()
    assert editor.GetText() == "1\n2\n3\n"
    editor.keystroke_all(key(wx.WXK_F2, alt=True))


def test_move_last_line_down_adds_newline(editor: stc.Stc) -> None:
    editor.SetEOLMode(wxstc.STC_EOL_LF)
    editor.SetText("1\n2\n3")
    editor.SetSelection(2, 2)
    editor.move_lines_down()
    assert editor.GetText() == "1\n3\n2\n"


def test_move_last_line_up_keeps_line_ends(editor: stc.Stc) -> None:
    editor.SetText("a\nb")
    editor.SetSelection(2, 2)
    editor.move_lines_up()
    assert editor.GetText() == "b\na"
    assert editor.GetSelectedText() == "b"


def test_mark_next_and_previous(editor: stc.Stc) -> None:
    editor.SetText("foo bar foo bar")
    editor.GotoPos(1)
    assert editor.mark_next()
    assert editor.GetSelection() == (8, 11)
    assert editor.mark_next()
    assert editor.GetSelection() == (0, 3)
    assert editor.mark_prev()
    assert editor.GetSelection() == (8, 11)
    editor.SetSelection(4, 7)
    assert editor.mark_prev()
    assert editor.GetSelection() == (12, 15)
    editor.SetSelection(12, 15)
    assert not editor.mark_next(wrap=False)
    editor.SetSelection(0, 3)
    assert not editor.mark_prev(wrap=False)


def test_matched_braces(editor: stc.Stc) -> None:
    for text, pos in [("(a)", 1), ("(a)", 0), ("(a", 0), ("ab", 1), ("", 0)]:
        editor.SetText(text)
        editor.GotoPos(pos)
        editor.mark_matched_braces()


def test_folding(editor: stc.Stc) -> None:
    editor.SetLexer(wxstc.STC_LEX_PYTHON)
    editor.SetProperty("fold", "1")
    editor.SetText("def a():\n    if x:\n        pass\n\ndef b():\n    pass\n")
    editor.Colourise(0, -1)
    editor.margin_click(
        fake_event(
            wxstc.StyledTextEvent,
            GetMargin=2,
            GetPosition=0,
            GetShift=False,
            GetControl=False,
        )
    )
    assert not editor.GetFoldExpanded(0)
    editor.margin_click(
        fake_event(
            wxstc.StyledTextEvent,
            GetMargin=2,
            GetPosition=0,
            GetShift=True,
            GetControl=False,
        )
    )
    editor.fold_all()
    editor.fold_all()
    assert editor.expand_fold(0, True, force=True, vis_levels=2) > 0
    assert editor.expand_fold(0, False, force=True) > 0
    editor.margin_click(fake_event(wxstc.StyledTextEvent, GetMargin=0))


def test_popup(editor: stc.Stc, monkeypatch: pytest.MonkeyPatch) -> None:
    shown = []

    def popup(menu: wx.Menu, pos: wx.Point) -> bool:
        shown.append([item.GetItemLabelText() for item in menu.GetMenuItems()])
        return True

    monkeypatch.setattr(editor, "PopupMenu", popup)
    editor.SetText("text")
    editor.show_popup(fake_event(wx.MouseEvent, GetPosition=wx.Point(1, 1)))
    editor.smart_highlighting = False
    editor.SetSelection(0, 2)
    editor.show_popup(fake_event(wx.MouseEvent, GetPosition=wx.Point(1, 1)))
    assert "Smart highlighting only words" in shown[0]
    assert "Smart highlighting only words" not in shown[1]
    editor.extend_popup(wx.Menu())


# ============================================================================ #
# Modify digits


@pytest.fixture
def last_input(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the input and position of the dialog per test."""
    monkeypatch.setattr(stc, "_lastpos", [None, None])
    monkeypatch.setattr(stc, "_lastvalues", ["", False])


@pytest.mark.parametrize(
    ("operation", "ignore_minus", "text", "expected"),
    [
        ("+1", False, "a1 b-2.50 c", "a2 b-1.50 c"),
        ("*2", True, "a1 b-2.5", "a2 b-5.0"),
        ("**2", False, "a-3", "a9"),
        ("/2.00", False, "x4", "x2.00"),
        ("=5;2", False, "a1 b1 c1", "a5 b7 c9"),
        ("=5; -2", False, "a1 b1 c1", "a5 b3 c1"),
        ("=5;x", False, "a1 b1", "a5 b1"),
        ("=7", False, "a1 b1", "a7 b7"),
        ("=", False, "a1", "a1"),
        ("+x", False, "a1", "a1"),
        ("+1", False, "none", "none"),
        ("+1", False, "X-10.5 12-3 -4", "X-9.5 13-4 -3"),
        ("+1", False, "1023046367-12", "1023046368-13"),
        ("=5;2", False, "1023046367-01", "5-07"),
        ("+1", False, "01 09 099 -01", "02 10 100 00"),
        ("-2", False, "001 000", "-001 -002"),
        ("+01", False, "007.50 1.05", "008.50 2.05"),
        ("+1", False, "12345678901234567", "12345678901234568"),
    ],
)
def test_calculate(
    editor: stc.Stc,
    operation: str,
    ignore_minus: bool,
    text: str,
    expected: str,
) -> None:
    editor.SetText(text)
    editor.calculate(operation, ignore_minus)
    assert editor.GetText() == expected


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        ("*(3+4)", "49"),
        ("//2", "3"),
        ("%4", "3"),
        ("*1e3", "7000"),
        ("*1E3", "7000"),
        (" * ( 3 + 4 ) ", "49"),
        ("**2/7", "7"),
    ],
)
def test_compound_arithmetic(operation: str, expected: str) -> None:
    assert stc._NumberOperation(operation).calculate(b"7").decode() == expected


@pytest.mark.parametrize(
    "operation",
    [
        "+len('ab')",
        "+self._count",
        "+(1).real",
        "+[1][0]",
        "+0x10",
        "+1 if 1 else 2",
        "+e",
        "+1\N{ARABIC-INDIC DIGIT ONE}",
    ],
)
def test_only_arithmetic_is_evaluated(operation: str) -> None:
    assert stc._NumberOperation(operation).calculate(b"7") == b"7"


def test_operation_runs_no_code(
    editor: stc.Stc, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(stc, "run", lambda: calls.append(1) or 1, raising=False)
    editor.SetText("1 2")
    editor.calculate("+run()")
    walk(editor, ">>", "+run()")
    assert editor.GetText() == "1 2"
    assert calls == []


def test_calculate_in_selection(editor: stc.Stc) -> None:
    editor.SetText("1 1\n2 2\n3 3")
    editor.SetSelection(6, 9)
    editor.calculate("+1")
    assert editor.GetText() == "1 1\n2 3\n4 3"


@pytest.mark.parametrize(
    ("anchor", "caret", "expected"),
    [
        (2, 9, "1 2 1\n2 3 2\n3 3 3"),
        (9, 2, "1 2 1\n2 3 2\n3 3 3"),
        # From the top right to the bottom left
        (3, 8, "1 2 1\n2 3 2\n3 3 3"),
    ],
)
def test_calculate_in_rectangle(
    editor: stc.Stc,
    anchor: int,
    caret: int,
    expected: str,
) -> None:
    editor.SetText("1 1 1\n2 2 2\n3 3 3")
    editor.SetRectangularSelectionAnchor(anchor)
    editor.SetRectangularSelectionCaret(caret)
    editor.calculate("+1")
    assert editor.GetText() == expected


def test_calculate_in_rectangle_after_umlauts(editor: stc.Stc) -> None:
    editor.SetText("ää1 1\naa1 1")
    editor.SetRectangularSelectionAnchor(editor.FindColumn(0, 2))
    editor.SetRectangularSelectionCaret(editor.FindColumn(1, 3))
    editor.calculate("+1")
    assert editor.GetText() == "ää2 1\naa2 1"


@given(st.integers(0, 10**20), st.integers(0, 10**20), st.integers(1, 25))
def test_calculated_number_keeps_its_width(
    number: int, summand: int, width: int
) -> None:
    operation = stc._NumberOperation(f"+{summand}")
    text = str(number).zfill(width)
    result = operation.calculate(text.encode()).decode()
    assert int(result) == number + summand
    if text.startswith("0"):
        assert len(result) == max(len(text), len(str(number + summand)))


def test_calculate_without_numbers_keeps_the_selection(
    editor: stc.Stc,
) -> None:
    editor.SetText("a b c")
    editor.SetSelection(2, 3)
    editor.calculate("+1")
    assert editor.GetSelection() == (2, 3)


def walk(editor: stc.Stc, steps: str, operation: str | None = None) -> str:
    """Walk to the next (>) or previous (<) numbers; return the selected."""
    return " ".join(
        editor.GetSelectedText()
        if editor.walk_numbers(step == ">", operation)
        else "-"
        for step in steps
    )


def test_walk_back_and_forth(editor: stc.Stc) -> None:
    editor.SetText("ä1 b-2 c3")
    assert walk(editor, ">>><<<>") == "1 -2 3 -2 1 - -2"
    assert editor.GetText() == "ä1 b-2 c3"


def test_walk_starts_at_the_caret(editor: stc.Stc) -> None:
    editor.SetText("1 2 3 4")
    editor.SetSelection(3, 3)
    assert walk(editor, ">") == "3"
    editor.SetSelection(3, 3)
    assert walk(editor, "<") == "2"


def test_walk_stays_in_the_selection(editor: stc.Stc) -> None:
    editor.SetText("1 2 3 4")
    editor.SetSelection(2, 5)
    assert walk(editor, ">>><<") == "2 3 - 2 -"
    editor.SetSelection(2, 5)
    assert walk(editor, "<") == "3"


def test_walk_ignores_the_minus(editor: stc.Stc) -> None:
    editor.SetText("-1")
    assert editor.walk_numbers(ignore_minus=True)
    assert editor.GetSelectedText() == "1"


def test_walk_calculates_the_number_before_each_step(editor: stc.Stc) -> None:
    editor.SetText("9 9 9 9")
    editor.SetSelection(0, 5)
    assert walk(editor, ">", "+1") == "9"
    assert editor.GetText() == "9 9 9 9"
    assert walk(editor, ">>", "+1") == "9 9"
    assert editor.GetText() == "10 10 9 9"
    # The last one is calculated only once
    assert walk(editor, ">>", "+1") == "- -"
    assert editor.GetText() == "10 10 10 9"
    assert walk(editor, "<<<", "+1") == "10 10 10"
    assert editor.GetText() == "10 11 11 9"


def test_walk_goes_on_with_a_numbering(editor: stc.Stc) -> None:
    editor.SetText("a0 a0 a0")
    walk(editor, ">>>>", "=5;5")
    assert editor.GetText() == "a5 a10 a15"


def test_walk_in_a_rectangle(editor: stc.Stc) -> None:
    editor.SetText("ä 9 1\nb 9 1\nc 9 1")
    editor.SetRectangularSelectionAnchor(editor.FindColumn(0, 2))
    editor.SetRectangularSelectionCaret(editor.FindColumn(2, 3))
    assert walk(editor, ">>>>", "+1") == "9 9 9 -"
    assert editor.GetText() == "ä 10 1\nb 10 1\nc 10 1"
    assert walk(editor, "<") == "10"


def test_walk_starts_again_after_a_new_selection(editor: stc.Stc) -> None:
    editor.SetText("1 2 3 4")
    editor.SetSelection(0, 3)
    walk(editor, ">>")
    editor.SetSelection(4, 7)
    assert walk(editor, ">>") == "3 4"


def test_walk_keeps_a_read_only_text(editor: stc.Stc) -> None:
    editor.SetText("1 2")
    editor.SetReadOnly(True)
    assert walk(editor, ">>", "+1") == "1 2"
    assert editor.GetText() == "1 2"


def test_dialog_steps_and_calculates_the_original_selection(
    editor: stc.Stc, last_input: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    bells: list[bool] = []
    monkeypatch.setattr(wx, "Bell", lambda: bells.append(True))
    editor.SetText("1 1 1 1")
    editor.SetSelection(2, 5)
    editor.modify_digits()
    dlg = editor._calc_dlg
    assert dlg is not None
    dlg.textctrl1.SetValue("+1")
    click(dlg.btn_next)
    click(dlg.calc_btn_next)
    assert editor.GetText() == "1 2 1 1"
    click(dlg.btn_prev)
    assert editor.GetSelection() == (2, 3)
    assert not bells
    click(dlg.calc_btn_prev)
    assert editor.GetText() == "1 3 1 1"
    assert bells
    click(dlg.FindWindowById(wx.ID_OK, dlg))
    assert editor.GetText() == "1 4 2 1"


@pytest.mark.parametrize(
    ("button", "expected"), [(wx.ID_OK, "2"), (wx.ID_CANCEL, "1")]
)
def test_modify_digits(
    editor: stc.Stc, last_input: None, button: int, expected: str
) -> None:
    editor.SetText("1")
    editor.modify_digits()
    dlg = editor._calc_dlg
    assert dlg is not None
    assert not dlg.IsModal()
    dlg.textctrl1.SetValue("+1")
    click(dlg.FindWindowById(button, dlg))
    assert editor.GetText() == expected
    assert pump(lambda: gone(dlg))


def test_modify_digits_opens_one_dialog_at_a_time(
    editor: stc.Stc, last_input: None
) -> None:
    editor.modify_digits()
    first = editor._calc_dlg
    assert first is not None
    editor.modify_digits()
    assert editor._calc_dlg is first
    first.Close()
    assert pump(lambda: not first)
    editor.modify_digits()
    assert editor._calc_dlg is not first


def test_ok_of_the_help_does_not_calculate(
    editor: stc.Stc, last_input: None
) -> None:
    editor.SetText("1")
    editor.modify_digits()
    dlg = editor._calc_dlg
    assert dlg is not None
    dlg.textctrl1.SetValue("+1")
    info = dlg.get_help_str()
    click(info.okbut)
    assert pump(lambda: gone(info))
    assert editor.GetText() == "1"
    assert not gone(dlg)


def test_help_of_modify_digits_is_closed_with_it(
    editor: stc.Stc, last_input: None
) -> None:
    editor.modify_digits()
    dlg = editor._calc_dlg
    assert dlg is not None
    info = dlg.get_help_str()
    assert not info.IsModal()
    dlg.Close()
    assert pump(lambda: gone(info))


def test_calc_dialog(frame: wx.Frame) -> None:
    dlg = stc.CalcDlg(frame, "Modify digits")
    dlg.textctrl1.SetValue(" 1,5 ")
    dlg.cb1.SetValue(True)
    assert dlg.get_operation() == "1.5"
    assert dlg.is_minus_ignore()
    ok = dlg.FindWindowById(wx.ID_OK, dlg)
    assert modal(dlg, lambda: click(ok)) == wx.ID_OK
    dlg = stc.CalcDlg(frame, "Modify digits")
    assert dlg.get_operation() == "1.5"
    dlg.Close()
    assert pump(lambda: gone(dlg))


def test_operator_info_is_a_table(wx_app: wx.App) -> None:
    info = stc.get_operator_info()
    assert info.count("<th>") == 3
    assert info.count("<td>") == 6 * 3
    assert "$" not in info


def test_calc_dialog_help(frame: wx.Frame) -> None:
    dlg = stc.CalcDlg(frame, "Modify digits")
    info = dlg.get_help_str()
    assert info.IsShown()
    assert info.message == stc.get_operator_info()
    dlg.Destroy()


def test_calc_dialog_position(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch
) -> None:
    for pos, kept in (
        (wx.Point(40, 30), True),
        (wx.Point(90000, 0), False),
        (wx.Point(40, -100), False),
    ):
        monkeypatch.setattr(stc, "_lastpos", [pos, wx.Size(900, 400)])
        dlg = stc.CalcDlg(frame, "Modify digits")
        assert (dlg.GetPosition() == pos) == kept
        assert dlg.GetSize() == wx.Size(900, 400)


@pytest.mark.parametrize("pos", [wx.Point(-8, 100), wx.Point(40, -3)])
def test_calc_dialog_restores_partly_visible_position(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch, pos: wx.Point
) -> None:
    monkeypatch.setattr(stc, "_lastpos", [pos, wx.Size(900, 400)])
    assert stc.CalcDlg(frame, "Modify digits").GetPosition() == pos


def test_expanding_keeps_nested_folds_closed(editor: stc.Stc) -> None:
    base, header = wxstc.STC_FOLDLEVELBASE, wxstc.STC_FOLDLEVELHEADERFLAG
    editor.SetText("a\nb\nc\nd\ne\nf")
    levels = [base | header, base + 1, base + 1 | header, base + 2, base + 1]
    for line, level in enumerate([*levels, base]):
        editor.SetFoldLevel(line, level)
    editor.ToggleFold(2)
    editor.fold_all()
    editor.fold_all()
    visible = [editor.GetLineVisible(n) for n in range(6)]
    assert visible == [True, True, True, False, True, True]
