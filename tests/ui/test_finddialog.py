"""Tests for :mod:`ablib.ui.finddialog`."""

import html
import re

import pytest
import wx
from hypothesis import given
from hypothesis import strategies as st

from ablib.ui import finddialog
from tests.ui.conftest import click, fake_event, gone, modal, pump


@pytest.fixture(autouse=True)
def options(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """Keep the module options and the regex cache per test."""
    monkeypatch.setattr(finddialog, "OPTIONS", dict(finddialog.OPTIONS))
    monkeypatch.setattr(finddialog, "_re_cache", {})
    return finddialog.OPTIONS


@pytest.fixture
def messages(monkeypatch: pytest.MonkeyPatch, wx_app: wx.App) -> list[str]:
    shown = []
    monkeypatch.setattr(
        wx.MessageDialog,
        "ShowModal",
        lambda dlg: shown.append(dlg.GetMessage()),
    )
    return shown


def data(find: str, **kwargs: object) -> finddialog.FindData:
    return finddialog.FindData(find_strings=[find], **kwargs)


# ============================================================================ #
# Find data


def test_find_data_history() -> None:
    fd = finddialog.FindData()
    assert fd.get_find_string("x") == "x"
    assert fd.get_replace_string("y") == "y"
    fd.set_find_string("")
    for value in ["a", "b", "a"]:
        fd.set_find_string(value, maxnum=2)
        fd.set_replace_string(value, maxnum=2)
    assert fd.get_find_strings() == ["a", "b"]
    assert fd.get_replace_strings() == ["a", "b"]
    fd.set_find_strings(["1", "2", "3"], maxnum=2)
    fd.set_replace_strings(["1", "2", "3"], maxnum=1)
    assert (fd.get_find_string(), fd.get_replace_strings()) == ("1", ["1"])
    fd.set_data({"match_case": True})
    assert fd.get_data()["match_case"]


def test_find_data_has_own_history() -> None:
    first = finddialog.FindData()
    first.set_find_string("a")
    first.set_replace_string("b")
    second = finddialog.FindData()
    assert second.get_find_strings() == []
    assert second.get_replace_strings() == []


def test_regex_errors(messages: list[str]) -> None:
    fd = data("(", match_regular_expr=True, repl_strings=["\\9"])
    assert finddialog.FindService().get_re_object(fd) is None
    fd.show_reg_ex_err(re.error("bad"), show_repl_str=True)
    assert messages[0].startswith("Missing )")
    assert "Replace: '\\9'" in messages[1]


def test_events() -> None:
    fd = data("a")
    evt = finddialog.FindEvent(finddialog.EVT_TYPE_FIND, fd)
    assert evt.get_find_data() is not fd
    assert evt.get_find_data().get_find_string() == "a"
    pseudo = finddialog.PseudoFindEvent(fd)
    assert pseudo.get_find_data().get_find_string() == "a"


# ============================================================================ #
# Find service


def test_regex_options_and_cache() -> None:
    service = finddialog.FindService()
    fd = data("a.b", match_whole_word=True)
    regex = service.get_re_object(fd)
    assert regex is not None
    assert regex.pattern == r"\ba\.b\b"
    assert regex.flags & re.IGNORECASE
    assert service.get_re_object(fd) is regex
    fd = data("a.b", match_regular_expr=True, match_case=True)
    regex = service.get_re_object(fd, "utf-8")
    assert regex is not None
    assert regex.pattern == b"a.b"


def test_whole_word_with_alternatives() -> None:
    fd = data("foo|bar", match_regular_expr=True, match_whole_word=True)
    regex = finddialog.FindService().get_re_object(fd)
    assert regex is not None
    assert regex.findall("foo bar foolish crowbar") == ["foo", "bar"]


@pytest.mark.parametrize(
    ("text", "start", "kwargs", "sel", "eof"),
    [
        ("xax xa", 0, {}, (1, 2), False),
        ("xax xa", 2, {}, (5, 6), False),
        ("xax xa", 6, {}, (1, 2), True),
        ("xax xa", 6, {"match_down": False}, (5, 6), False),
        ("xax xa", 4, {"match_down": False}, (1, 2), False),
        ("xax xa", 1, {"match_down": False}, (5, 6), True),
        (b"xa\xc3\xa4a", 0, {}, (1, 2), False),
    ],
)
def test_do_find(
    text: str | bytes,
    start: int,
    kwargs: dict[str, bool],
    sel: tuple[int, int],
    eof: bool,
) -> None:
    fd = data("a", **kwargs)
    found = finddialog.FindService().do_find(text, fd, start)
    assert (found.sel, found.eof) == (sel, eof)


def test_do_find_empty_matches() -> None:
    fd = data("x*", match_regular_expr=True)
    service = finddialog.FindService()
    assert service.do_find("ab xx", fd, 0).sel == (3, 5)
    fd.match_down = False
    assert service.do_find("xx ab", fd, 5).sel == (0, 2)
    assert service.do_find("ab x", fd, 4, show_msg=False).sel == (3, 4)


def test_do_find_backwards_in_parts() -> None:
    fd = data("a", match_down=False)
    service = finddialog.FindService(backward_buf_len=3)
    assert service.do_find("a.......b", fd, 9).sel == (0, 1)
    fd = data("a+", match_down=False, match_regular_expr=True)
    assert service.do_find(".aaaaa..", fd, 8).sel == (1, 6)


def test_do_find_backwards_without_text_to_match() -> None:
    fd = data("x*", match_down=False, match_regular_expr=True)
    found = finddialog.FindService().do_find("ab", fd, 2, show_msg=False)
    assert found.sel is None


@given(
    st.text("ab ", max_size=20),
    st.sampled_from(["a", "ab", "b a"]),
    st.integers(1, 5),
)
def test_do_find_backwards_matches_str_rfind(
    text: str, word: str, size: int
) -> None:
    fd = data(word, match_case=True, match_wrap=False, match_down=False)
    service = finddialog.FindService(backward_buf_len=size)
    found = service.do_find(text, fd, len(text), show_msg=False)
    index = text.rfind(word)
    assert found.sel == (None if index < 0 else (index, index + len(word)))


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({}, "Search string not found!"),
        ({"match_wrap": False}, "not found below"),
        ({"match_wrap": False, "match_down": False}, "not found above"),
    ],
)
def test_not_found(
    messages: list[str], kwargs: dict[str, bool], message: str
) -> None:
    found = finddialog.FindService().do_find("text", data("z", **kwargs), 2)
    assert found.sel is None
    assert found.eof
    assert message in messages[0]
    assert "Pattern: 'z'" in messages[0]


def test_invalid_regex_finds_nothing(messages: list[str]) -> None:
    fd = data("(", match_regular_expr=True)
    found = finddialog.FindService().do_find("text", fd, 0)
    assert (found.sel, found.regex) == (None, None)


@given(st.text("ab ", max_size=20), st.text("ab", min_size=1, max_size=3))
def test_do_find_matches_str_find(text: str, word: str) -> None:
    fd = data(word, match_case=True, match_wrap=False)
    found = finddialog.FindService().do_find(text, fd, 0, show_msg=False)
    index = text.find(word)
    assert found.sel == (None if index < 0 else (index, index + len(word)))


def test_expand(messages: list[str]) -> None:
    service = finddialog.FindService()
    fd = data("(a)(b)", match_regular_expr=True)
    found = service.do_find("xab", fd, 0)
    assert found.expand(r"\2\1") == "ba"
    found = service.do_find(b"xab", fd, 0)
    assert found.expand(r"\2\1") == "ba"
    assert found.expand(r"\3") is None
    assert "Replace" in messages[0]
    fd = data("ab")
    assert service.do_find("xab", fd, 0).expand(r"\1") == r"\1"


# ============================================================================ #
# Dialog


@pytest.fixture
def received(frame: wx.Frame) -> list[tuple[str, finddialog.FindData]]:
    events = []
    for binder in [
        finddialog.EVT_FIND,
        finddialog.EVT_FIND_NEXT,
        finddialog.EVT_COUNT,
        finddialog.EVT_FIND_REPLACE,
        finddialog.EVT_FIND_REPLACE_ALL,
        finddialog.EVT_FIND_REPLACE_IN_ALL_OPEN_FILES,
        finddialog.EVT_FIND_CLOSE,
    ]:
        frame.Bind(binder, lambda evt: events.append(record(evt)))
    return events


def record(evt: finddialog.FindEvent) -> tuple[str, finddialog.FindData]:
    """Return the event's type name and data; the event dies after."""
    names = {
        getattr(finddialog, name): name
        for name in dir(finddialog)
        if name.startswith("EVT_TYPE_")
    }
    return names[evt.GetEventType()], evt.get_find_data()


def event_names(events: list[tuple[str, finddialog.FindData]]) -> list[str]:
    return [name for name, _data in events]


def test_find_panel_buttons(
    frame: wx.Frame,
    received: list[tuple[str, finddialog.FindData]],
    options: dict[str, object],
) -> None:
    fd = data("x", match_down=False)
    dlg = finddialog.FindReplaceDialog(frame, fd, insel=True, title="Find")
    assert dlg.GetTitle() == "Find"
    panel = dlg.win1
    panel.find_ctrl.SetValue("word")
    click(panel.find_btn_prev)
    click(panel.find_btn_next)
    click(panel.count_btn)
    assert pump(lambda: len(received) == 3)
    assert event_names(received) == [
        "EVT_TYPE_FIND",
        "EVT_TYPE_FIND_NEXT",
        "EVT_TYPE_COUNT",
    ]
    first = received[0][1]
    assert first.get_find_string() == "word"
    assert not first.match_down
    assert received[1][1].match_down
    panel.find_ctrl.SetValue("")
    assert not panel.count_btn.IsEnabled()
    panel.slider.SetValue(100)
    panel.slider_change(fake_event(wx.ScrollEvent))
    panel.slider.SetValue(255)
    panel.slider_change(fake_event(wx.ScrollEvent))
    assert options["transparency"] == 255


def test_replace_panel_buttons(
    frame: wx.Frame, received: list[tuple[str, finddialog.FindData]]
) -> None:
    dlg = finddialog.FindReplaceDialog(frame, data("x"), replace=True)
    panel = dlg.win2
    panel.repl_ctrl.SetValue("y")
    for btn in [
        "repl_btn_prev",
        "repl_btn_next",
        "repl_all_btn",
        "repl_in_all_files_btn",
    ]:
        click(getattr(panel, btn))
    assert pump(lambda: len(received) == 4)
    assert event_names(received) == [
        "EVT_TYPE_FIND_REPLACE",
        "EVT_TYPE_FIND_REPLACE",
        "EVT_TYPE_FIND_REPLACE_ALL",
        "EVT_TYPE_FIND_REPLACE_IN_ALL_OPEN_FILES",
    ]
    assert received[0][1].get_replace_string() == "y"
    assert not received[0][1].match_down


def test_replace_page_keeps_the_find_data(frame: wx.Frame) -> None:
    fd = data("x", match_case=True, match_wrap=False)
    dlg = finddialog.FindReplaceDialog(frame, fd, replace=True)
    assert dlg.win2.match_case_ctrl.GetValue()
    assert not dlg.win2.wrap_ctrl.GetValue()


def test_page_change_transfers_data(
    frame: wx.Frame, options: dict[str, object]
) -> None:
    options["position"] = wx.Point(5, 5)
    dlg = finddialog.FindReplaceDialog(frame, data("x"), insel=True)
    dlg.win1.find_ctrl.SetValue("moved")
    dlg.win1.sel_ctrl.SetValue(True)
    dlg.page_changed(fake_event(wx.BookCtrlEvent, GetSelection=1))
    assert dlg.win2.find_ctrl.GetValue() == "moved"
    assert dlg.win2.sel_ctrl.GetValue()
    dlg.win2.find_ctrl.SetValue("back")
    dlg.page_changed(fake_event(wx.BookCtrlEvent, GetSelection=0))
    assert dlg.get_find_data().get_find_string() == "back"


@pytest.mark.parametrize("replace", [False, True])
def test_cancel_closes(
    frame: wx.Frame,
    received: list[tuple[str, finddialog.FindData]],
    options: dict[str, object],
    replace: bool,
) -> None:
    dlg = finddialog.FindReplaceDialog(frame, data("x"), replace=replace)
    panel = dlg.win2 if replace else dlg.win1
    assert modal(dlg, lambda: click(panel.cancel_btn)) == wx.ID_CANCEL
    assert options["position"] == dlg.GetPosition()
    assert pump(lambda: received)
    assert event_names(received) == ["EVT_TYPE_FIND_CLOSE"]


@pytest.mark.parametrize("replace", [False, True])
def test_close_window(
    frame: wx.Frame,
    received: list[tuple[str, finddialog.FindData]],
    replace: bool,
) -> None:
    dlg = finddialog.FindReplaceDialog(frame, data("x"), replace=replace)
    dlg.Close()
    assert pump(lambda: gone(dlg))


def test_multiline_editing(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch
) -> None:
    dlg = finddialog.FindReplaceDialog(frame, data("one"), replace=True)
    panel = dlg.win2
    panel.find_ctrl.SetValue("")

    def edit(text_dlg: finddialog.TextEditDialog) -> int:
        text_dlg.textview.SetText(text_dlg.get_text() + "\ntwo")
        return wx.ID_OK

    monkeypatch.setattr(finddialog.TextEditDialog, "ShowModal", edit)
    panel.edit_multiline_text(
        fake_event(wx.CommandEvent, GetEventObject=panel.find_btn_multiline)
    )
    assert panel.find_ctrl.GetValue() == "\ntwo"
    assert panel.count_btn.IsEnabled()
    panel.edit_multiline_text(
        fake_event(wx.CommandEvent, GetEventObject=panel.repl_btn_multiline)
    )
    assert panel.repl_ctrl.GetValue() == "\ntwo"


def test_text_edit_dialog(frame: wx.Frame, options: dict[str, object]) -> None:
    dlg = finddialog.TextEditDialog(frame, "Edit", "a\nb")
    assert dlg.get_text() == "a\nb"
    click(dlg.btn_wrap, wx.wxEVT_TOGGLEBUTTON, 0)
    assert not options["wordWrap"]
    click(dlg.btn_allchars, wx.wxEVT_TOGGLEBUTTON, 1)
    assert options["viewAllChars"]
    assert dlg.textview.GetViewEOL()
    assert modal(dlg, lambda: click(dlg.btn_ok)) == wx.ID_OK
    dlg = finddialog.TextEditDialog(frame, "Edit", "")
    assert modal(dlg, lambda: click(dlg.btn_close)) == wx.ID_CANCEL
    dlg = finddialog.TextEditDialog(frame, "Edit", "")
    dlg.Close()
    assert pump(lambda: gone(dlg))


@pytest.mark.parametrize("replace", [True, False])
def test_width_is_independent_of_the_texts(
    frame: wx.Frame, options: dict[str, object], replace: bool
) -> None:
    widths = []
    for text in ("a", "long text " * 50):
        data = finddialog.FindData(find_strings=[text], repl_strings=[text])
        dlg = finddialog.FindReplaceDialog(frame, data, replace=replace)
        dlg.Show()
        pump(timeout=0.2)
        widths.append(dlg.GetSize().width)
        dlg.Destroy()
    assert widths[0] == widths[1]


@pytest.mark.parametrize("position", [wx.Point(90000, 0), wx.Point(40, -100)])
def test_lost_position_is_not_restored(
    frame: wx.Frame, options: dict[str, object], position: wx.Point
) -> None:
    options["position"] = position
    dlg = finddialog.FindReplaceDialog(frame)
    assert dlg.GetPosition() != options["position"]


@pytest.mark.parametrize("position", [wx.Point(-8, 100), (40, -3)])
def test_partly_visible_position_is_restored(
    frame: wx.Frame,
    options: dict[str, object],
    position: wx.Point | tuple[int, int],
) -> None:
    options["position"] = position
    dlg = finddialog.FindReplaceDialog(frame)
    assert dlg.GetPosition() == position


def test_patterns_of_the_regex_info_are_valid(frame: wx.Frame) -> None:
    dlg = finddialog.RegexInfoDialog(frame)
    cells = re.findall(r"<tr><td>(.*?)</td>", dlg.message)
    assert len(cells) == 18
    for cell in cells:
        for pattern in html.unescape(cell).split():
            # Quantifiers and back references need something before them
            re.compile(f"(a){pattern}")
    dlg.Destroy()
