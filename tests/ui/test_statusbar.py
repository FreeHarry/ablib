# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

import wx

from ablib.ui import statusbar as statusbar
from ablib.ui import theme
from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_statusbar_with_state(self):
        widths = [300, -1]
        sb = statusbar.Statusbar(self.frame, 2, widths, state=True)
        self.frame.SetStatusBar(sb)
        self.assertEqual(widths, [300, -1])  # not changed
        self.assertEqual(sb.GetFieldsCount(), 3)

        sb.reposition()
        panel = sb.get_state_panel()
        rect = panel.GetRect()
        self.assertEqual(rect.width, rect.height)  # circle
        self.assertFalse(panel.AcceptsFocus())  # display only
        field = sb.GetFieldRect(2)  # the state field
        self.assertEqual(rect, field.Deflate(sb.FromDIP(2)))  # small gap

        gauge = wx.Gauge(sb)
        sb.set_child(1, gauge)
        with self.assertRaises(statusbar.StatusbarError):
            sb.set_child(2, wx.Gauge(sb))  # the state field
        with self.assertRaises(statusbar.StatusbarError):
            sb.set_child(3, wx.Gauge(sb))  # no field

        sb.show_children(1, state=False)
        sb.set_state(False)
        self.assertEqual(panel.get_colour(), statusbar.default_state_colour(0))
        sb.set_state(True)
        self.assertEqual(panel.get_colour(), statusbar.default_state_colour(1))
        sb.set_state(True, wx.BLUE)
        self.assertEqual(panel.get_colour(), wx.BLUE)
        if wtc.SHOW_WIDGETS:
            self.frame.Show()

    def test_default_state_colours(self):
        ready = statusbar.default_state_colour(True)
        working = statusbar.default_state_colour(False)
        if theme.is_dark():
            self.assertEqual(ready, wx.Colour("#3CB371"))
            self.assertEqual(working, wx.Colour("#FF7373"))
        else:
            self.assertEqual(ready, wx.GREEN)
            self.assertEqual(working, wx.RED)

    def test_statusbar_without_state(self):
        sb = statusbar.Statusbar(self.frame, 2)
        with self.assertRaises(statusbar.StatusbarError):
            sb.set_state(True)


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
