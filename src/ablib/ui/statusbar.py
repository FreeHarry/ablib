# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Creates a flexible statusbar with optional state button. Allow to add any
controls or sizer to statusbar fields.
"""

import wx

from ablib.etc import _  # init gettext translation
from ablib.ui import theme


class StatusbarError(Exception):
    pass


def default_state_colour(ready):
    """
    Return the default colour of the state indicator: green (ready) or red
    (working); lighter shades on dark themes
    """
    if theme.is_dark():
        return wx.Colour("#3CB371" if ready else "#FF7373")
    return wx.Colour(wx.GREEN if ready else wx.RED)


class StateIndicator(wx.Window):
    """A small window that shows a filled circle in the state colour"""

    def __init__(self, parent, colour=None):
        """colour = the state colour; default is the ready colour"""
        super().__init__(parent, style=wx.BORDER_NONE)
        self.colour = wx.Colour(colour or default_state_colour(True))
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.Bind(wx.EVT_PAINT, self.paint)

    def AcceptsFocus(self):
        """
        Overwrites original wx-method.
        The indicator only shows a state, so it never takes the focus.
        """
        return False

    def AcceptsFocusFromKeyboard(self):
        """
        Overwrites original wx-method.
        The indicator only shows a state, so it never takes the focus.
        """
        return False

    # ========== #

    def paint(self, evt):
        """Draw the circle on the background of the parent"""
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

    def get_colour(self):
        """Return the state colour"""
        return self.colour

    def set_colour(self, colour):
        """Set the state colour and redraw the circle"""
        self.colour = wx.Colour(colour)
        self.Refresh()


class Statusbar(wx.StatusBar):
    def __init__(
        self,
        parent,
        fields=1,
        widths=None,
        state=False,
        style=wx.STB_SIZEGRIP
        | wx.STB_SHOW_TIPS
        | wx.STB_ELLIPSIZE_END
        | wx.FULL_REPAINT_ON_RESIZE,
    ):
        """
        parent = parent window
        fields = fields of the statusbar
        widths = a list of field widths
        state = if True, an additional last field shows a circle in the state
                colour, that can be used to show the process state (see
                set_state); the circle nearly fills the whole field
        style = statusbar style
        """
        super().__init__(parent, style=style)

        self.parent = parent

        self.size_changed = False
        self.children = {}
        self.widths = []  # stores the original values!
        self.state_panel = None

        widths = list(widths or [])[:fields]
        while len(widths) < fields:
            widths.append(-1)

        if state:
            self.state_panel = StateIndicator(self)
            widths.append(self.FromDIP(20))
            fields += 1

        self.SetFieldsCount(fields)
        self.SetStatusWidths(widths)

        if self.state_panel:
            self.set_state(True)

        self.Bind(wx.EVT_SIZE, self.size_change)
        self.Bind(wx.EVT_IDLE, self.idle)

        wx.CallAfter(self.reposition)  # for initialization

    # ========== #

    def SetStatusWidths(self, widths):
        """
        Overwrites original wx-method.
        Sets the widths of the fields in the status line.
        """
        self.widths = widths
        super().SetStatusWidths(widths)

    # ========== #

    def __get_state_rect(self):
        """
        Return the rectangle of the state circle: the state field, a little
        smaller on all sides. The field width is adapted to its height, so
        that the circle has the same small gap on all sides.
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

    def size_change(self, evt):
        """If size has changed"""
        self.reposition()
        self.size_changed = True
        evt.Skip()

    def idle(self, evt):
        """If size has changed"""
        if self.size_changed:
            self.reposition()
        evt.Skip()

    def reposition(self):
        """Reposition the children"""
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

    def set_child(self, field, child):
        """
        Set the given child window to the given statusbar field.
        field = the statusbar field
        child = any control or sizer; its parent have to be the statusbar
        Returns the child itself.
        """
        fields = self.GetFieldsCount() - (1 if self.state_panel else 0)
        if field in self.children:
            raise StatusbarError("field '{}' has already a child".format(field))
        elif field < 0 or field >= fields:
            raise StatusbarError("invalid field index {}".format(field))
        self.children[field] = child
        wx.CallAfter(self.reposition)
        return child

    def get_child(self, field):
        """Get the child from the given field"""
        child = self.children.get(field)
        if not child:
            raise StatusbarError("field '{}' hasn't a child".format(field))
        return child

    def get_child_to_point(self, point):
        """
        Get the child from the given point within the statusbar or None if
        there is no child
        """
        return self.children.get(self.get_field_to_point(point))

    def get_field_to_point(self, point):
        """Get the field number from the given point within the statusbar"""
        for field in range(self.GetFieldsCount()):
            rect = self.GetFieldRect(field)
            if rect.Contains(point):
                return field

    def show_children(self, *fields, state=True):
        """Shows or hides all children from the given fields"""
        for field in fields:
            child = self.get_child(field)
            if isinstance(child, wx.Sizer):
                child.ShowItems(state)
            else:
                child.Show(state)
        wx.CallAfter(self.reposition)

    def fit_fields(self, *fields, space=5, minsize=None, maxsize=None):
        """Fit all given fields to its best size"""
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

    def get_state_panel(self):
        """Return the state panel"""
        if not self.state_panel:
            raise StatusbarError("state panel wasn't set")
        return self.state_panel

    def set_state(self, ready, colour=None):
        """
        Set the process state of the state circle. If not ready, the busy
        cursor is shown at the parent window.
        ready = True if ready, False if working
        colour = an optional colour; default is green (ready) or red (working),
                 see default_state_colour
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
