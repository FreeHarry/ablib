"""Tests for :mod:`ablib.ui.theme`."""

from collections.abc import Callable

import pytest
import wx
import wx.aui as aui
from wx import stc

from ablib.ui import restart, scaling, theme


@pytest.fixture
def dark(monkeypatch: pytest.MonkeyPatch, wx_app: wx.App) -> None:
    monkeypatch.setattr(theme, "is_dark", lambda: True)


@pytest.fixture
def light(monkeypatch: pytest.MonkeyPatch, wx_app: wx.App) -> None:
    monkeypatch.setattr(theme, "is_dark", lambda: False)


@pytest.fixture
def colors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(theme, "COLORS", {})
    theme.add_colors(
        {
            "mark": ((1, 2, 3), (4, 5, 6)),
            "window": (wx.SYS_COLOUR_WINDOW, wx.SYS_COLOUR_WINDOW),
        }
    )


def html(colour: wx.Colour) -> str:
    return colour.GetAsString(wx.C2S_HTML_SYNTAX)


# ============================================================================ #
# Colours


@pytest.mark.usefixtures("light", "colors")
def test_color_on_light_theme() -> None:
    assert theme.get_color("mark") == wx.Colour(1, 2, 3)


@pytest.mark.usefixtures("dark", "colors")
def test_color_on_dark_theme() -> None:
    assert theme.get_color("mark") == wx.Colour(4, 5, 6)


@pytest.mark.usefixtures("light", "colors")
def test_system_color() -> None:
    expected = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW)
    assert theme.get_color("window") == expected


@pytest.mark.parametrize(
    ("bgcolor", "expected"), [("#FFFFE0", "#000000"), ("#102030", "#FFFFFF")]
)
def test_contrast_color(wx_app: wx.App, bgcolor: str, expected: str) -> None:
    assert html(theme.get_contrast_color(bgcolor)) == expected


@pytest.mark.usefixtures("light", "colors")
def test_set_window_colors(frame: wx.Frame) -> None:
    default = frame.GetForegroundColour(), frame.GetBackgroundColour()
    theme.set_fg(frame, "mark")
    theme.set_bg(frame, "mark")
    assert frame.GetForegroundColour() == wx.Colour(1, 2, 3)
    assert frame.GetBackgroundColour() == wx.Colour(1, 2, 3)
    theme.set_fg(frame, None)
    theme.set_bg(frame, None)
    assert default == (frame.GetForegroundColour(), frame.GetBackgroundColour())


@pytest.mark.usefixtures("dark")
@pytest.mark.parametrize("color", ["#0000FF", "#0000ff", "#123456"])
def test_stc_colors_on_dark_theme(frame: wx.Frame, color: str) -> None:
    ctrl = stc.StyledTextCtrl(frame)
    theme.set_stc_colors(ctrl, {1: f"bold,fore:{color}"})
    shown = ctrl.StyleGetForeground(1)
    assert shown == theme.get_stc_color(color)
    assert (html(shown) == "#82AAFF") == (color != "#123456")
    assert ctrl.StyleGetBold(1)


@pytest.mark.usefixtures("light")
def test_stc_colors_on_light_theme(frame: wx.Frame) -> None:
    ctrl = stc.StyledTextCtrl(frame)
    theme.set_stc_colors(ctrl, {1: "fore:#0000ff"})
    assert html(ctrl.StyleGetForeground(1)) == "#0000FF"
    assert html(theme.get_stc_color("#0000ff")) == "#0000FF"


@pytest.mark.usefixtures("dark")
def test_adapt_html_on_dark_theme() -> None:
    page = theme.adapt_html('<body><font color="#0000FF">a</font></body>')
    assert 'color="#82aaff"' in page
    assert '<body text="#' in page


@pytest.mark.usefixtures("light")
def test_adapt_html_on_light_theme() -> None:
    assert 'color="#0000FF"' in theme.adapt_html('<font color="#0000FF">')


def test_dock_art_caption_is_in_dip(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 150 %: wx scales the metric itself
    monkeypatch.setattr(scaling, "icon_size", lambda: wx.Size(16, 16))
    monkeypatch.setattr(frame, "GetCharHeight", lambda: 30)
    monkeypatch.setattr(
        frame, "FromDIP", lambda size: wx.Size(*(v * 3 // 2 for v in size))
    )
    monkeypatch.setattr(frame, "ToDIP", lambda value: value * 2 // 3)
    art = theme.get_dock_art(frame)
    assert art.GetMetric(aui.AUI_DOCKART_CAPTION_SIZE) == 20 + 2


# ============================================================================ #
# Theme switch


class Switch:
    """The system theme and the messages about its changes."""

    def __init__(self, frame: wx.Frame) -> None:
        self.frame = frame
        self.state = "light"
        self.messages: list[str] = []
        self.waiting: list[Callable[[], object]] = []

    def set(self, state: str) -> None:
        self.state = state
        self.frame.ProcessEvent(wx.SysColourChangedEvent())

    def quiet(self) -> None:
        waiting, self.waiting = self.waiting, []
        for func in waiting:
            func()


@pytest.fixture
def switch(frame: wx.Frame, monkeypatch: pytest.MonkeyPatch) -> Switch:
    result = Switch(frame)
    monkeypatch.setattr(theme, "get_state", lambda: result.state)
    monkeypatch.setattr(wx, "CallAfter", lambda func: func())
    monkeypatch.setattr(
        wx, "MessageBox", lambda msg, *args: result.messages.append(msg)
    )
    monkeypatch.setattr(
        restart,
        "call_when_quiet",
        lambda frame, func, is_busy=None: result.waiting.append(func),
    )
    return result


def test_switched_theme_is_reported_once(switch: Switch) -> None:
    theme.watch_system_theme(switch.frame, "Fictional App")
    switch.set("light")
    switch.quiet()
    assert switch.messages == []
    switch.set("dark")
    switch.quiet()
    switch.frame.ProcessEvent(wx.ActivateEvent(wx.wxEVT_ACTIVATE, True))
    switch.quiet()
    assert len(switch.messages) == 1
    assert "Fictional App" in switch.messages[0]


def test_theme_switched_back_is_not_reported(switch: Switch) -> None:
    theme.watch_system_theme(switch.frame, "Fictional App")
    switch.set("dark")
    switch.quiet()
    switch.set("light")
    switch.quiet()
    assert len(switch.messages) == 1
    switch.set("dark")
    switch.quiet()
    assert len(switch.messages) == 2


def test_theme_switched_back_before_the_message(switch: Switch) -> None:
    theme.watch_system_theme(switch.frame, "Fictional App")
    switch.set("dark")
    switch.set("light")
    switch.quiet()
    assert switch.messages == []


def test_only_one_message_is_pending(switch: Switch) -> None:
    theme.watch_system_theme(switch.frame, "Fictional App")
    for state in ("dark", "light", "dark"):
        switch.set(state)
    switch.quiet()
    assert len(switch.messages) == 1


def test_switched_theme_offers_a_restart(
    switch: Switch, monkeypatch: pytest.MonkeyPatch
) -> None:
    restarted = []
    monkeypatch.setattr(restart, "ask", lambda parent, msg: True)
    theme.watch_system_theme(
        switch.frame, "Fictional App", lambda: restarted.append(1)
    )
    switch.set("dark")
    switch.quiet()
    switch.quiet()
    assert restarted == [1]


def test_fixed_theme_is_not_watched(switch: Switch) -> None:
    theme.watch_system_theme(switch.frame, "Fictional App", option="light")
    switch.set("dark")
    switch.quiet()
    assert switch.messages == []
