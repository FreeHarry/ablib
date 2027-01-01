"""Tests for :mod:`ablib.ui.stc`."""

import pytest
import wx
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


class FakeCalcDlg:
    operation = "+1"
    ignore_minus = False
    result = wx.ID_OK

    def __init__(self, parent: wx.Window, title: str) -> None:
        pass

    def ShowModal(self) -> int:  # noqa: N802 - mirrors the wx API
        return self.result

    def get_operation(self) -> str:
        return self.operation

    def is_minus_ignore(self) -> bool:
        return self.ignore_minus

    def Destroy(self) -> None:  # noqa: N802 - mirrors the wx API
        pass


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
    ],
)
def test_modify_digits(
    editor: stc.Stc,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    ignore_minus: bool,
    text: str,
    expected: str,
) -> None:
    monkeypatch.setattr(FakeCalcDlg, "operation", operation)
    monkeypatch.setattr(FakeCalcDlg, "ignore_minus", ignore_minus)
    monkeypatch.setattr(stc, "CalcDlg", FakeCalcDlg)
    editor.SetText(text)
    editor.modify_digits()
    assert editor.GetText() == expected


def test_modify_digits_in_selection(
    editor: stc.Stc, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stc, "CalcDlg", FakeCalcDlg)
    editor.SetText("1 1\n2 2\n3 3")
    editor.SetSelection(6, 9)
    editor.modify_digits()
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
def test_modify_digits_in_rectangle(
    editor: stc.Stc,
    monkeypatch: pytest.MonkeyPatch,
    anchor: int,
    caret: int,
    expected: str,
) -> None:
    monkeypatch.setattr(stc, "CalcDlg", FakeCalcDlg)
    editor.SetText("1 1 1\n2 2 2\n3 3 3")
    editor.SetRectangularSelectionAnchor(anchor)
    editor.SetRectangularSelectionCaret(caret)
    editor.modify_digits()
    assert editor.GetText() == expected


def test_modify_digits_in_rectangle_after_umlauts(
    editor: stc.Stc, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stc, "CalcDlg", FakeCalcDlg)
    editor.SetText("ää1 1\naa1 1")
    editor.SetRectangularSelectionAnchor(editor.FindColumn(0, 2))
    editor.SetRectangularSelectionCaret(editor.FindColumn(1, 3))
    editor.modify_digits()
    assert editor.GetText() == "ää2 1\naa2 1"


def test_modify_digits_cancelled(
    editor: stc.Stc, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(FakeCalcDlg, "result", wx.ID_CANCEL)
    monkeypatch.setattr(stc, "CalcDlg", FakeCalcDlg)
    editor.SetText("1")
    editor.modify_digits()
    assert editor.GetText() == "1"


def test_calc_dialog(frame: wx.Frame) -> None:
    dlg = stc.CalcDlg(frame, "Modify digits")
    dlg.textctrl1.SetValue(" 1,5 ")
    dlg.cb1.SetValue(True)
    assert dlg.get_operation() == "1.5"
    assert dlg.is_minus_ignore()
    assert dlg.get_help_str() is not None
    ok = dlg.FindWindowById(wx.ID_OK, dlg)
    assert modal(dlg, lambda: click(ok)) == wx.ID_OK
    dlg = stc.CalcDlg(frame, "Modify digits")
    assert dlg.get_operation() == "1.5"
    dlg.Close()
    assert pump(lambda: gone(dlg))


def test_calc_dialog_position(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch
) -> None:
    for pos, kept in ((wx.Point(40, 30), True), (wx.Point(90000, 0), False)):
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
