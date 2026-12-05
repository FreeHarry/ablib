# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Handles the system theme (light or dark) and the gui colors according to it.

An application registers its own colors with 'add_colors'. The theme is set at
the start of the application; if the user switches the system theme while the
application is running, it shows a message that the new theme is used after a
restart (see 'watch_system_theme').
"""

import re

import wx
from wx import stc as stc
from wx.lib.agw import aui as aui

from ablib.etc import _  # init gettext translation
from ablib.ui import restart

# The color definitions like {name: (light theme, dark theme)}, filled by the
# applications. Instead of a rgb value a system color id can be given.
COLORS = {}

# The selectable themes like {option value: wx appearance}
THEMES = {
    "system": wx.App.Appearance.System,
    "light": wx.App.Appearance.Light,
    "dark": wx.App.Appearance.Dark,
}

# Replacements of the syntax colors of a StyledTextCtrl for dark themes
STC_COLORS_DARK = {
    "#000000": "#E0E0E0",
    "#008000": "#7DC97D",
    "#0000FF": "#82AAFF",
    "#FF0000": "#FF7373",
    "#8000FF": "#C49BFF",
    "#804000": "#D6A57A",
    "#FF8000": "#FFB066",
    "#FEFDE0": "#3A3920",
}

# Text colors of html pages and their replacements on dark themes
HTML_COLORS_DARK = {
    'color="#005500': 'color="#7dcda0',
    'color="#0000ff': 'color="#82aaff',
    'color="#ff0000': 'color="#ff7373',
}

# Indicator of a StyledTextCtrl for the smart highlighting (and found text)
INDIC_SMART_HIGHLIGHT = 0


def add_colors(colors):
    """
    Register colors of an application.
    colors = a dict like {name: (light theme, dark theme)}
    """
    COLORS.update(colors)


def is_dark():
    """Returns True if the system uses currently a dark theme"""
    return wx.SystemSettings.GetAppearance().IsDark()


def get_color(name):
    """Returns the color to the given name according the current theme"""
    value = COLORS[name][is_dark()]
    if isinstance(value, tuple):
        return wx.Colour(*value)
    return wx.SystemSettings.GetColour(value)


def get_contrast_color(bgcolor):
    """Returns black or white, whichever is better readable on the color"""
    if wx.Colour(bgcolor).GetLuminance() > 0.5:
        return wx.Colour(0, 0, 0)
    return wx.Colour(255, 255, 255)


def get_stc_color(color):
    """
    Returns the given text color of a StyledTextCtrl like it is shown with the
    current theme (see 'set_stc_colors').
    """
    color = wx.Colour(color)
    if is_dark():
        html = color.GetAsString(wx.C2S_HTML_SYNTAX).upper()
        color = wx.Colour(STC_COLORS_DARK.get(html, html))
    return color


def get_state():
    """Returns a comparable value that changes if the system theme is switched"""
    return (
        is_dark(),
        wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW).GetRGBA(),
        wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT).GetRGBA(),
    )


# ============================================================================ #


def set_fg(win, name):
    """
    Set the foreground color of the window.
    name = a name in COLORS or None to reset it to the default color
    """
    win.SetForegroundColour(get_color(name) if name else wx.NullColour)


def set_bg(win, name):
    """Same as 'set_fg' for the background color"""
    win.SetBackgroundColour(get_color(name) if name else wx.NullColour)


def set_stc_colors(ctrl, styles=None):
    """
    Set the colors of a StyledTextCtrl according to the system theme. The font
    of the default style is used for all styles; the styles are stored in the
    attribute 'theme_stc' for setting them again (e.g. after a font change).
    The selection uses the system highlight colors, the caret the attribute
    'caret_color' of the control or the text color.
    styles = a dict like {style number: style spec}, defined for a light theme
    """
    ctrl.theme_stc = styles or {}
    dark = is_dark()
    fg = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT)
    bg = wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW)
    ctrl.StyleSetForeground(stc.STC_STYLE_DEFAULT, fg)
    ctrl.StyleSetBackground(stc.STC_STYLE_DEFAULT, bg)
    ctrl.StyleClearAll()
    ctrl.StyleSetForeground(
        stc.STC_STYLE_LINENUMBER,
        wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT),
    )
    ctrl.StyleSetBackground(
        stc.STC_STYLE_LINENUMBER,
        wx.SystemSettings.GetColour(wx.SYS_COLOUR_BTNFACE),
    )

    # Selection, caret and caret line
    ctrl.SetSelForeground(
        True, wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHTTEXT)
    )
    ctrl.SetSelBackground(
        True, wx.SystemSettings.GetColour(wx.SYS_COLOUR_HIGHLIGHT)
    )
    ctrl.SetCaretForeground(getattr(ctrl, "caret_color", None) or fg)
    ctrl.SetCaretLineBackground("#33383D" if dark else "#F0F8FF")

    # Smart highlighting; another hue than the selection
    ctrl.IndicatorSetStyle(INDIC_SMART_HIGHLIGHT, stc.STC_INDIC_ROUNDBOX)
    ctrl.IndicatorSetForeground(
        INDIC_SMART_HIGHLIGHT, "#3CB371" if dark else "#00A000"
    )
    ctrl.IndicatorSetUnder(INDIC_SMART_HIGHLIGHT, True)
    ctrl.IndicatorSetAlpha(INDIC_SMART_HIGHLIGHT, 90 if dark else 70)
    ctrl.IndicatorSetOutlineAlpha(INDIC_SMART_HIGHLIGHT, 200)

    # Syntax colors
    for number, spec in ctrl.theme_stc.items():
        if dark:
            for light, dark_color in STC_COLORS_DARK.items():
                spec = spec.replace(light, dark_color)
        ctrl.StyleSetSpec(number, spec)


def adapt_html(html):
    """Returns the html code with colors suitable to the current theme"""
    if is_dark():
        for light, dark in HTML_COLORS_DARK.items():
            html = re.sub(re.escape(light), dark, html, flags=re.I)
    colors = [
        wx.SystemSettings.GetColour(idn).GetAsString(wx.C2S_HTML_SYNTAX)[:7]
        for idn in (
            wx.SYS_COLOUR_WINDOWTEXT,
            wx.SYS_COLOUR_WINDOW,
            wx.SYS_COLOUR_HOTLIGHT,
        )
    ]
    body = '<body text="{}" bgcolor="{}" link="{}">'.format(*colors)
    return html.replace("<body>", body, 1)


def get_dock_art():
    """
    Returns a new art provider for an AuiManager, which reads the current
    system colors. The default background has a gradient to almost white,
    which doesn't fit to dark themes.
    """
    art = aui.AuiDefaultDockArt()
    if is_dark():
        art.SetColour(
            aui.AUI_DOCKART_BACKGROUND_GRADIENT_COLOUR,
            art.GetColour(aui.AUI_DOCKART_BACKGROUND_COLOUR),
        )
    return art


def watch_system_theme(
    frame, app_name, restart_func=None, is_busy=None, option="system"
):
    """
    Show a message if the user switches the system theme while the application
    is running: the new theme is used after a restart. Adapting all windows
    while running isn't reliable (e.g. native controls on Windows keep their
    theme), so it isn't done. The message waits for a quiet moment (no running
    process or open modal dialog, see 'restart.is_quiet').
    frame = the main window
    app_name = the application name for the message
    restart_func = an optional function, which closes the application for
        restarting it (see 'restart.offer'); then the message offers to restart
        now
    is_busy = see 'restart.is_quiet'
    option = the theme option of the application (see THEMES); the system
        theme is watched only with "system", a fixed light or dark theme
        doesn't change with it
    """
    if option != "system" and option in THEMES:
        return
    frame.theme_state = get_state()

    def check():
        if not frame:
            return  # destroyed meanwhile
        state = get_state()
        if state != frame.theme_state:
            frame.theme_state = state  # show the message only once
            msg = _(
                "The system theme was changed.\nThe new theme is used "
                "after restarting the {app}."
            ).format(app=app_name)
            if restart_func:
                restart.offer(frame, msg, restart_func, is_busy)
            else:
                restart.call_when_quiet(
                    frame,
                    lambda: wx.MessageBox(
                        msg,
                        _("Information"),
                        wx.OK | wx.ICON_INFORMATION,
                        frame,
                    ),
                    is_busy,
                )

    def sys_colour_changed(evt):
        wx.CallAfter(check)
        evt.Skip()

    def activate(evt):
        if evt.GetActive():
            wx.CallAfter(check)  # not all platforms are sending an event
        evt.Skip()

    frame.Bind(wx.EVT_SYS_COLOUR_CHANGED, sys_colour_changed)
    frame.Bind(wx.EVT_ACTIVATE, activate)


# ============================================================================ #


class TabArt(aui.AuiDefaultTabArt):
    """
    Notebook tabs with colors of the current theme. The default tabs have a
    gradient to white, which makes the light text unreadable on dark themes.
    """

    def SetDefaultColours(self, base_colour=None):
        """Overwrites original wx-method"""
        super().SetDefaultColours(base_colour)
        if is_dark():
            base = self._base_colour
            self._background_top_colour = base.ChangeLightness(90)
            self._background_bottom_colour = base.ChangeLightness(110)
            self._tab_bottom_colour = base.ChangeLightness(125)
            self._tab_gradient_highlight_colour = base.ChangeLightness(125)
            self._tab_inactive_bottom_colour = base.ChangeLightness(105)
