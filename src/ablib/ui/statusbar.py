# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Creates a flexible statusbar with optional state button. Allow to add any
controls or sizer to statusbar fields.
"""

import wx


class StatusbarError(Exception):
    pass


class Statusbar(wx.StatusBar):
    def __init__(
        self,
        parent,
        fields=1,
        widths=None,
        style=wx.STB_SIZEGRIP
        | wx.STB_SHOW_TIPS
        | wx.STB_ELLIPSIZE_END
        | wx.FULL_REPAINT_ON_RESIZE,
    ):
        """
        parent = parent window
        fields = fields of the statusbar
        widths = a list of field widths
        style = statusbar style
        """
        super().__init__(parent, style=style)

        self.parent = parent

        self.size_changed = False
        self.children = {}
        self.widths = []  # stores the original values!

        widths = widths or []
        while len(widths) < fields:
            widths.append(-1)

        self.SetFieldsCount(fields)
        self.SetStatusWidths(widths)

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
        if field in self.children:
            raise StatusbarError("field '{}' has already a child".format(field))
        elif field < 0 or field > (self.GetFieldsCount() - 1):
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
