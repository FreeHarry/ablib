"""Tests for :mod:`ablib.ui.listctrl`."""

import pytest
import wx

from ablib.ui import listctrl
from tests.ui.conftest import FakeEvent, private, pump

ITEMS = [("b", 2), ("A", 3), ("c", 1)]


@pytest.fixture
def lst(frame: wx.Frame) -> listctrl.VListCtrl[tuple[str, int]]:
    columns = [
        listctrl.Column(
            "Name", 50, wx.LIST_FORMAT_LEFT, lambda d: d[0], lambda d: d[0]
        ),
        listctrl.Column(
            "Size",
            wx.LIST_AUTOSIZE_USEHEADER,
            wx.LIST_FORMAT_RIGHT,
            lambda d: str(d[1]),
            [lambda d: d[1]],
        ),
        listctrl.Column("Raw", 30, wx.LIST_FORMAT_LEFT, lambda d: "", image=0),
    ]
    ctrl = listctrl.VListCtrl(frame, columns, size=(300, 200))
    frame.SetSize((320, 240))
    frame.Show()
    ctrl.update_list(ITEMS)
    return ctrl


def names(ctrl: listctrl.VListCtrl[tuple[str, int]]) -> list[str]:
    return [data[0] for data in ctrl.get_all_data()]


def test_columns(lst: listctrl.VListCtrl[tuple[str, int]]) -> None:
    assert lst.GetColumnCount() == 3
    assert lst.columns[0].sorter is not None
    assert len(lst.columns[0].sorter) == 1
    assert lst.columns[2].sorter is None
    assert lst.OnGetItemText(1, 1) == "3"
    assert lst.get_item_text_from_data_agent(lst.data_agents[0], 0) == "b"
    assert lst.OnGetItemImage(0) == -1


def test_update_with_filter(lst: listctrl.VListCtrl[tuple[str, int]]) -> None:
    lst.update_list(ITEMS, filter_func=lambda d: d[1] > 1)
    assert names(lst) == ["b", "A"]
    lst.update_list()  # keeps the data
    assert lst.GetItemCount() == 2


def test_sorting(lst: listctrl.VListCtrl[tuple[str, int]]) -> None:
    images = wx.ImageList(16, 16)
    images.Add(wx.ArtProvider.GetBitmap(wx.ART_GO_UP, size=(16, 16)))
    lst.AssignImageList(images, wx.IMAGE_LIST_SMALL)
    lst.set_sort_images(0, 0)
    lst.set_sort_state(0)
    lst.Select(0)  # "b"
    lst.update_list()
    assert names(lst) == ["A", "b", "c"]
    assert lst.get_selection_name() == "b"

    column_click = private(lst, "column_click")
    column_click(FakeEvent(GetColumn=0))
    assert names(lst) == ["c", "b", "A"]
    column_click(FakeEvent(GetColumn=1))
    assert names(lst) == ["c", "b", "A"]
    column_click(FakeEvent(GetColumn=1))
    assert names(lst) == ["A", "b", "c"]
    column_click(FakeEvent(GetColumn=2))  # natural order
    assert names(lst) == ["b", "A", "c"]
    lst.sort_list_items(0, False)
    lst.sort_list_items(2, True)  # column with an image
    lst.sort_list_items(0, False)

    lst.set_sort_state(None)
    assert names(lst) == ["b", "A", "c"]
    column_click(FakeEvent(GetColumn=0))  # sorting disabled
    assert names(lst) == ["b", "A", "c"]


def test_sort_wrapper_keeps_other_values(
    lst: listctrl.VListCtrl[tuple[str, int]],
) -> None:
    agent = listctrl.DataAgent(("X", 5), 0)
    assert lst.column_sort_wrapper(agent, lambda d: d[0]) == "x"
    assert lst.column_sort_wrapper(agent, lambda d: d[1]) == 5


def test_selection(lst: listctrl.VListCtrl[tuple[str, int]]) -> None:
    assert lst.get_selection() is None
    assert lst.get_selection_name() is None
    assert lst.get_selection_data() is None
    assert lst.get_selection_data_tuple() is None
    assert lst.get_selection_data_agent() is None

    lst.select_names("A", "c")
    assert lst.get_selections() == [1, 2]
    assert lst.get_selections_names() == ["A", "c"]
    assert lst.get_selections_data() == ITEMS[1:]
    assert lst.get_selections_data_tuple() == [(1, ITEMS[1]), (2, ITEMS[2])]
    assert len(lst.get_selections_data_agents()) == 2
    assert len(lst.find_items()) == 2
    assert lst.get_selection() == 1
    assert lst.get_selection_data() == ITEMS[1]
    assert lst.get_selection_data_tuple() == (1, ITEMS[1])
    assert lst.get_selection_data_agent() is lst.data_agents[1]

    lst.invert_selection()
    assert lst.get_selections() == [0]
    lst.select_data(ITEMS[2])
    assert lst.get_selections() == [2]
    lst.select_data_agents(lst.data_agents[0])
    assert lst.get_selections() == [0]
    lst.select_by_function(lambda d: d[1] > 1)
    assert lst.get_selections() == [0, 1]
    lst.rotate_select_unselect_all()
    assert lst.get_selections() == [0, 1, 2]
    lst.rotate_select_unselect_all()
    assert lst.get_selections() == []
    lst.Select(2)
    lst.ensure_selection_visible()
    lst.ensure_selection_visible(at_top=False)


def test_select_item_from_point(
    lst: listctrl.VListCtrl[tuple[str, int]], monkeypatch: pytest.MonkeyPatch
) -> None:
    hit = [(1, wx.LIST_HITTEST_ONITEMLABEL)]
    monkeypatch.setattr(lst, "HitTest", lambda point: hit[0])
    near, far = wx.Point(2, 0), wx.Point(5000, 0)
    assert lst.select_item_from_point(near) == [1]
    assert lst.select_item_from_point(near) == [1]  # already selected
    lst.select_all(False)
    assert lst.select_item_from_point(near, on_item_label=True) == [1]
    lst.select_all(False)
    assert lst.select_item_from_point(far, on_item_label=True) is None
    for flags in (wx.LIST_HITTEST_NOWHERE, 0):  # GTK may set no flags
        hit[0] = (wx.NOT_FOUND, flags)
        lst.Select(0)
        assert lst.select_item_from_point(near) is None
        assert lst.get_selections() == []


def test_keys_and_wheel(lst: listctrl.VListCtrl[tuple[str, int]]) -> None:
    key_down = private(lst, "key_down")
    evt = FakeEvent(GetKeyCode=ord("A"), ControlDown=True, ShiftDown=False)
    key_down(evt)
    assert evt.skipped
    assert lst.GetSelectedItemCount() == 3
    key_down(FakeEvent(GetKeyCode=ord("A"), ControlDown=True, ShiftDown=True))
    assert lst.GetSelectedItemCount() == 0
    key_down(FakeEvent(GetKeyCode=ord("B"), ControlDown=False))

    wheel = private(lst, "mouse_wheel")
    evt = FakeEvent(ControlDown=True, GetWheelRotation=120)
    wheel(evt)
    assert evt.skipped
    wheel(FakeEvent(ControlDown=False))


def test_state_images(
    lst: listctrl.VListCtrl[tuple[str, int]], monkeypatch: pytest.MonkeyPatch
) -> None:
    changed = []
    lst.Bind(
        listctrl.EVT_LIST_ITEM_STATE_IMG_CHANGED,
        lambda evt: changed.append((evt.item_id, evt.state)),
    )
    lst.set_item_state_images([5, 6])
    assert lst.OnGetItemImage(0) == 5
    monkeypatch.setattr(
        lst, "HitTest", lambda pos: (0, wx.LIST_HITTEST_ONITEMICON)
    )
    left_down = private(lst, "left_down")
    left_down(FakeEvent(GetPosition=(0, 0), ControlDown=False))
    assert lst.get_item_image_state(0) == 1
    left_down(FakeEvent(GetPosition=(0, 0), ControlDown=False))
    assert lst.get_item_image_state(0) == 0
    lst.set_item_image_state(0, 1)
    left_down(FakeEvent(GetPosition=(0, 0), ControlDown=True))
    assert lst.get_item_image_state(0) == 0
    assert pump(lambda: len(changed) == 3)
    assert changed == [(0, 1), (0, 0), (0, 0)]

    monkeypatch.setattr(
        lst, "HitTest", lambda pos: (0, wx.LIST_HITTEST_ONITEMLABEL)
    )
    evt = FakeEvent(GetPosition=(0, 0))
    left_down(evt)
    assert evt.skipped


def test_auto_resize(lst: listctrl.VListCtrl[tuple[str, int]]) -> None:
    # Header autosize width differs between wx versions.
    lst.SetColumnWidth(1, 50)
    lst.set_auto_resize_columns()
    assert lst.auto_resize_cols == []
    lst.set_auto_resize_columns(0, -1, 2)
    assert lst.auto_resize_cols == [0, 2]
    private(lst, "column_begin_drag")(FakeEvent())
    assert lst.column_is_dragging
    private(lst, "size_change")(FakeEvent())  # ignored while dragging
    private(lst, "column_end_drag")(FakeEvent())
    assert not lst.column_is_dragging
    private(lst, "size_change")(FakeEvent())
    pump(timeout=0.1)
    width = lst.GetClientSize().width - lst.GetColumnWidth(1)
    assert lst.GetColumnWidth(0) + lst.GetColumnWidth(2) == width

    lst.SetSize((10, 10))
    lst.do_auto_resize()  # too small, nothing happens
    lst.set_auto_resize_columns()
    private(lst, "column_begin_drag")(FakeEvent())
    private(lst, "column_end_drag")(FakeEvent())


def test_auto_resize_without_columns(frame: wx.Frame) -> None:
    ctrl = listctrl.VListCtrl(frame, [], size=(100, 100))
    ctrl.do_auto_resize()
    assert ctrl.GetColumnCount() == 0


def test_item_attributes(lst: listctrl.VListCtrl[tuple[str, int]]) -> None:
    assert lst.OnGetItemAttr(0) is None
    lst.enable_zebra_style(color2=wx.Colour(1, 2, 3))
    even, odd_attr = lst.OnGetItemAttr(0), lst.OnGetItemAttr(1)
    assert even is not None
    assert odd_attr is not None
    assert even.GetBackgroundColour() == wx.Colour(1, 2, 3)
    odd = odd_attr.GetBackgroundColour()
    assert odd == wx.Colour(lst.get_default_zebra_color())
    lst.enable_zebra_style(False)
    assert lst.alternate_row_colors is None

    font = wx.Font(wx.FontInfo(10).Bold().Italic().Underlined())
    attr = lst.get_item_attr(0, fgcolor=wx.RED, font=font)
    assert attr is not None
    assert attr.GetTextColour() == wx.RED
    assert attr.GetFont().GetUnderlined()
    assert lst.get_item_attr(0, fgcolor=wx.RED, font=font) is attr


def test_item_attr_depends_on_the_font_style(
    lst: listctrl.VListCtrl[tuple[str, int]],
) -> None:
    attrs = [
        lst.get_item_attr(0, font=wx.Font(wx.FontInfo(10).Bold(bold)))
        for bold in (True, True, False)
    ]
    assert attrs[0] is attrs[1]
    assert attrs[0] is not attrs[2]


def test_grid_style(lst: listctrl.VListCtrl[tuple[str, int]]) -> None:
    gridstyle = wx.LC_HRULES | wx.LC_VRULES
    lst.enable_grid_style()
    assert lst.HasFlag(gridstyle)
    lst.enable_grid_style()
    lst.enable_grid_style(False)
    assert not lst.HasFlag(wx.LC_HRULES)
    lst.enable_grid_style(False)
    # One of both lines only
    lst.SetWindowStyleFlag(lst.GetWindowStyleFlag() | wx.LC_HRULES)
    lst.enable_grid_style(False)
    assert not lst.GetWindowStyleFlag() & gridstyle


def test_images(lst: listctrl.VListCtrl[tuple[str, int]]) -> None:
    assert not lst.has_image_list()
    assert (
        lst.get_image_width() == lst.FromDIP(listctrl.scaling.icon_size()).width
    )
    images = wx.ImageList(20, 20)
    images.Add(wx.ArtProvider.GetBitmap(wx.ART_NEW, size=(20, 20)))
    lst.AssignImageList(images, wx.IMAGE_LIST_SMALL)
    assert lst.get_image_width() == 20
    bundle = wx.BitmapBundle(
        wx.ArtProvider.GetBitmap(wx.ART_NEW, size=(24, 24))
    )
    lst.SetSmallImages([bundle])
    assert lst.has_image_list()
    assert lst.get_image_width() == 24


def test_virtual_items(lst: listctrl.VListCtrl[tuple[str, int]]) -> None:
    lst.update_list([])
    assert lst.append_virtual_item(("x", 0)) == 0
    assert lst.append_virtual_item(("y", 0), select=False) == 1
    assert lst.get_selections() == [0]
    assert lst.insert_virtual_item(0, ("w", 0)) == 0
    assert lst.insert_virtual_item(9, ("z", 0), select=False) == 9
    assert [agent.id for agent in lst.data_agents] == [0, 1, 2, 3]
    assert lst.delete_virtual_item(3).data == ("z", 0)
    lst.update_list([])
    lst.insert_virtual_item(0, ("only", 0))
    assert names(lst) == ["only"]

    lst.set_data_to_index(0, ("new", 1))
    agent = listctrl.DataAgent(("agent", 2), 7)
    # A placeholder row; the agent below replaces it
    lst.append_virtual_item(None)  # ty: ignore[invalid-argument-type]
    lst.set_data_agent_to_index(1, agent)
    assert lst.get_data_agent_from_index(1) is agent
    assert lst.get_all_data_tuples() == [(0, ("new", 1)), (1, ("agent", 2))]
    assert lst.get_all_data_agents()[1] is agent


def test_post_item_selected_event(
    lst: listctrl.VListCtrl[tuple[str, int]],
) -> None:
    selected = []
    lst.Bind(
        wx.EVT_LIST_ITEM_SELECTED, lambda evt: selected.append(evt.GetIndex())
    )
    lst.Select(2)
    pump(timeout=0.1)
    selected.clear()
    lst.post_item_selected_event()
    lst.post_item_selected_event(1)
    assert pump(lambda: len(selected) == 2)
    assert selected == [2, 1]
