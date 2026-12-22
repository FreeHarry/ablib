"""Tests for :mod:`ablib.ui.scaling`."""

import pytest
import wx
from hypothesis import given
from hypothesis import strategies as st

from ablib.ui import scaling


@given(st.integers(-1, 5000), st.integers(-1, 5000))
def test_size_tuple(width: int, height: int) -> None:
    expected = (width, height)
    assert scaling.size_tuple(wx.Size(width, height)) == expected
    assert scaling.size_tuple((width, height)) == expected
    assert scaling.size_tuple([width, height]) == expected


def test_dlu_takes_size_and_tuple(frame: wx.Frame) -> None:
    assert scaling.dlu(frame, wx.Size(40, 20)) == scaling.dlu(frame, (40, 20))
    assert scaling.dlu(frame, (-1, -1)) == wx.Size(-1, -1)


@pytest.mark.parametrize("value", [-1, 40])
def test_dlu_number(frame: wx.Frame, value: int) -> None:
    width = scaling.dlu(frame, (value, 1)).width
    assert scaling.dlu(frame, value) == width
