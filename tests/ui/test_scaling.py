"""Tests for :mod:`ablib.ui.scaling`."""

import pytest
import wx
from hypothesis import given
from hypothesis import strategies as st

from ablib.ui import scaling
from tests.ui.conftest import pump


@given(st.integers(-1, 5000), st.integers(-1, 5000))
def test_size_tuple(width: int, height: int) -> None:
    expected = (width, height)
    assert scaling.size_tuple(wx.Size(width, height)) == expected
    assert scaling.size_tuple((width, height)) == expected
    assert scaling.size_tuple([width, height]) == expected


@pytest.mark.parametrize("base", [16, 24])
@pytest.mark.parametrize(
    ("char_height", "factor"), [(10, 1), (19, 1), (28, 1.5), (38, 2)]
)
def test_icon_size_follows_the_font(
    wx_app: wx.App,
    monkeypatch: pytest.MonkeyPatch,
    base: int,
    char_height: int,
    factor: float,
) -> None:
    monkeypatch.setattr(wx.ScreenDC, "GetCharHeight", lambda dc: char_height)
    monkeypatch.setattr(wx.Window, "ToDIP", lambda size, win: size)
    edge = round(base * factor)
    assert scaling.icon_size(base) == wx.Size(edge, edge)


def test_dlu_takes_size_and_tuple(frame: wx.Frame) -> None:
    assert scaling.dlu(frame, wx.Size(40, 20)) == scaling.dlu(frame, (40, 20))
    assert scaling.dlu(frame, (-1, -1)) == wx.Size(-1, -1)


@pytest.mark.parametrize("value", [-1, 40])
def test_dlu_number(frame: wx.Frame, value: int) -> None:
    width = scaling.dlu(frame, (value, 1)).width
    assert scaling.dlu(frame, value) == width


@pytest.mark.parametrize("missing", [0, 60])
def test_fit_notebook_pages(
    frame: wx.Frame, monkeypatch: pytest.MonkeyPatch, missing: int
) -> None:
    notebook = wx.Notebook(frame)
    page = wx.Panel(notebook)
    notebook.AddPage(page, "Page")
    frame.SetSize(400, 300)
    scaling.fit_notebook_pages(frame, notebook)
    monkeypatch.setattr(
        page,
        "GetBestSize",
        lambda: wx.Size(0, page.GetSize().height + missing),
    )
    frame.Show()
    grown = pump(lambda: frame.GetSize().height > 300, timeout=0.5)
    assert grown == bool(missing)
