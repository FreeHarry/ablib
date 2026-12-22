"""Flexible status bar with an optional state button.

Any controls or sizers can be added to its fields.
"""

from collections.abc import Sequence
from typing import override

import wx

from ablib.etc import _  # init gettext translation
from ablib.ui import theme

# A field child: any control or sizer
type Child = wx.Window | wx.Sizer


class StatusbarError(Exception):
    pass


def default_state_colour(ready: bool) -> wx.Colour:
    """Return the default colour of the state indicator.

    Green means ready, red working; dark themes get lighter shades.
    """
    if theme.is_dark():
        return wx.Colour("#3CB371" if ready else "#FF7373")
    return wx.Colour(wx.GREEN if ready else wx.RED)


class StateIndicator(wx.Window):
    """A small window that shows a filled circle in the state colour."""

    def __init__(
        self, parent: wx.Window, colour: wx.Colour | str | None = None
    ) -> None:
        """Show the state ``colour``; default is the ready colour."""
        super().__init__(parent, style=wx.BORDER_NONE)
        self.colour = wx.Colour(colour or default_state_colour(True))
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.Bind(wx.EVT_PAINT, self.paint)

    @override
    def AcceptsFocus(self) -> bool:
        """Never take the focus; the indicator only shows a state."""
        return False

    @override
    def AcceptsFocusFromKeyboard(self) -> bool:
        """Never take the focus; the indicator only shows a state."""
        return False

    # ========== #

    def paint(self, evt: wx.PaintEvent) -> None:
        """Draw the circle on the background of the parent."""
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.Brush(self.GetParent().GetBackgroundColour()))
        dc.Clear()
        gc = wx.GraphicsContext.Create(dc)
        width, height = self.GetClientSize()
        diameter = min(width, height) - 1
        if diameter > 0:
            gc.SetBrush(wx.Brush(self.colour))
            gc.SetPen(wx.Pen(self.colour.ChangeLightness(70)))
            gc.DrawEllipse(
                (width - diameter) / 2,
                (height - diameter) / 2,
                diameter,
                diameter,
            )

    def get_colour(self) -> wx.Colour:
        """Return the state colour."""
        return self.colour

    def set_colour(self, colour: wx.Colour | str) -> None:
        """Set the state colour and redraw the circle."""
        self.colour = wx.Colour(colour)
        self.Refresh()


class Statusbar(wx.StatusBar):
    def __init__(
        self,
        parent: wx.Window,
        fields: int = 1,
        widths: Sequence[int] | None = None,
        state: bool = False,
        style: int = wx.STB_SIZEGRIP
        | wx.STB_SHOW_TIPS
        | wx.STB_ELLIPSIZE_END
        | wx.FULL_REPAINT_ON_RESIZE,
    ) -> None:
        """Create the status bar.

        :param parent: Parent window.
        :param fields: Fields of the status bar.
        :param widths: List of field widths.
        :param state: Add a last field with a circle in the state colour,
            showing the process state (see set_state); the circle nearly fills
            the whole field.
        :param style: Status bar style.
        """
        super().__init__(parent, style=style)

        self.parent = parent

        self.size_changed = False
        self.children: dict[int, Child] = {}
        self.widths: list[int] = []  # stores the original values!
        self.state_panel: StateIndicator | None = None

        field_widths = list(widths or [])[:fields]
        while len(field_widths) < fields:
            field_widths.append(-1)

        if state:
            self.state_panel = StateIndicator(self)
            field_widths.append(self.FromDIP(20))
            fields += 1

        self.SetFieldsCount(fields)
        self.SetStatusWidths(field_widths)

        if self.state_panel:
            self.set_state(True)

        self.Bind(wx.EVT_SIZE, self.size_change)
        self.Bind(wx.EVT_IDLE, self.idle)

        wx.CallAfter(self.reposition)  # for initialization

    # ========== #

    @override
    def SetStatusWidths(self, widths: list[int]) -> None:
        """Set the widths of the fields in the status line."""
        self.widths = widths
        super().SetStatusWidths(widths)

    # ========== #

    def __get_state_rect(self) -> wx.Rect:
        """Return the rectangle of the state circle.

        It is the state field, a little smaller on all sides. The field width
        is adapted to its height, so the circle has the same small gap on all
        sides.
        """
        field = self.GetFieldsCount() - 1
        rect = self.GetFieldRect(field)
        if rect.height > 0 and rect.width != rect.height:
            widths = list(self.widths)
            widths[-1] = max(1, widths[-1] + rect.height - rect.width)
            self.SetStatusWidths(widths)
            rect = self.GetFieldRect(field)
        return rect.Deflate(self.FromDIP(2))

    # ========== #

    def size_change(self, evt: wx.SizeEvent) -> None:
        """If size has changed."""
        self.reposition()
        self.size_changed = True
        evt.Skip()

    def idle(self, evt: wx.IdleEvent) -> None:
        """If size has changed."""
        if self.size_changed:
            self.reposition()
        evt.Skip()

    def reposition(self) -> None:
        """Reposition the children."""
        nolog = wx.LogNull()  # noqa: F841 - suppress the SB_GETRECT message
        if self.state_panel:  # first, as it can change the field widths
            self.state_panel.SetSize(self.__get_state_rect())
        if self.children:
            for field, child in self.children.items():
                rect = self.GetFieldRect(field)
                if isinstance(child, wx.Sizer):
                    child.SetDimension(*rect)
                else:
                    child.SetSize(rect)
        self.size_changed = False

    # ========== #

    def set_child[C: Child](self, field: int, child: C) -> C:
        """Set the child window to the status bar field; return the child.

        :param field: Status bar field.
        :param child: Any control or sizer; its parent must be the status bar.
        :raises StatusbarError: If the field is invalid or has a child.
        """
        fields = self.GetFieldsCount() - (1 if self.state_panel else 0)
        if field in self.children:
            raise StatusbarError(f"field '{field}' has already a child")
        elif field < 0 or field >= fields:
            raise StatusbarError(f"invalid field index {field}")
        self.children[field] = child
        wx.CallAfter(self.reposition)
        return child

    def get_child(self, field: int) -> Child:
        """Return the child of the field or raise :exc:`StatusbarError`."""
        child = self.children.get(field)
        if not child:
            raise StatusbarError(f"field '{field}' hasn't a child")
        return child

    def get_child_to_point(self, point: wx.Point) -> Child | None:
        """Return the child at the point in the status bar, or `None`."""
        return self.children.get(self.get_field_to_point(point))

    def get_field_to_point(self, point: wx.Point) -> int | None:
        """Get the field number from the given point within the statusbar."""
        for field in range(self.GetFieldsCount()):
            rect = self.GetFieldRect(field)
            if rect.Contains(point):
                return field
        return None

    def show_children(self, *fields: int, state: bool = True) -> None:
        """Show or hides all children from the given fields."""
        for field in fields:
            child = self.get_child(field)
            if isinstance(child, wx.Sizer):
                child.ShowItems(state)
            else:
                child.Show(state)
        wx.CallAfter(self.reposition)

    def fit_fields(
        self,
        *fields: int,
        space: int = 5,
        minsize: int | None = None,
        maxsize: int | None = None,
    ) -> None:
        """Fit all given fields to its best size."""
        widths = []
        for field, width in enumerate(self.widths):
            if field in fields:
                child = self.children.get(field)
                if child:
                    width = child.GetSize().Width
                else:
                    text = self.GetStatusText(field)
                    width = self.GetTextExtent(text).Width
                width += space
                if minsize:
                    width = max(width, minsize)
                if maxsize:
                    width = min(width, maxsize)
            widths.append(width)
        self.SetStatusWidths(widths)
        wx.CallAfter(self.reposition)

    def get_state_panel(self) -> StateIndicator:
        """Return the state panel or raise :exc:`StatusbarError` if not set."""
        if not self.state_panel:
            raise StatusbarError("state panel wasn't set")
        return self.state_panel

    def set_state(
        self, ready: bool, colour: wx.Colour | str | None = None
    ) -> None:
        """Set the process state of the state circle.

        If not ready, the parent window shows the busy cursor.

        :param ready: `True` if ready, `False` if working.
        :param colour: Optional colour; default is green (ready) or red
            (working), see default_state_colour.
        """
        panel = self.get_state_panel()
        if ready:
            self.parent.SetCursor(wx.NullCursor)
            panel.set_colour(colour or default_state_colour(True))
            panel.SetToolTip(_("Ready!"))
        else:
            self.parent.SetCursor(wx.Cursor(wx.CURSOR_WAIT))
            panel.set_colour(colour or default_state_colour(False))
            panel.SetToolTip(_("Working..."))
        self.parent.Update()
