"""Handles the system theme (light or dark) and the gui colors according to it.

An application registers its own colors with 'add_colors'. The theme is set at
the start of the application; if the user switches the system theme while the
application is running, it shows a message that the new theme is used after a
restart (see 'watch_system_theme').
"""

import re
from collections.abc import Callable, Mapping

import wx
import wx.aui as aui
from wx import stc as stc

from ablib.etc import _  # init gettext translation
from ablib.ui import restart, scaling

# The color definitions like {name: (light theme, dark theme)}, filled by the
# applications. Instead of a rgb value a system color id can be given.
# A colour: an rgb(a) tuple or a system colour id (wx.SYS_COLOUR_*)
type ColorSpec = tuple[int, ...] | int

COLORS: dict[str, tuple[ColorSpec, ColorSpec]] = {}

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


def add_colors(colors: Mapping[str, tuple[ColorSpec, ColorSpec]]) -> None:
    """Register colours of an application.

    :param colors: A dict like {name: (light theme, dark theme)}.
    """
    COLORS.update(colors)


def is_dark() -> bool:
    """Return `True` if the system uses currently a dark theme."""
    return wx.SystemSettings.GetAppearance().IsDark()


def get_color(name: str) -> wx.Colour:
    """Return the color to the given name according the current theme."""
    value = COLORS[name][is_dark()]
    if isinstance(value, tuple):
        return wx.Colour(*value)
    return wx.SystemSettings.GetColour(value)


def get_contrast_color(bgcolor: wx.Colour | str) -> wx.Colour:
    """Return black or white, whichever is better readable on the color."""
    if wx.Colour(bgcolor).GetLuminance() > 0.5:
        return wx.Colour(0, 0, 0)
    return wx.Colour(255, 255, 255)


def get_stc_color(color: wx.Colour | str) -> wx.Colour:
    """Return the StyledTextCtrl text color as shown with the current theme.

    See 'set_stc_colors'.
    """
    colour = wx.Colour(color)
    if is_dark():
        html = colour.GetAsString(wx.C2S_HTML_SYNTAX).upper()
        colour = wx.Colour(STC_COLORS_DARK.get(html, html))
    return colour


def get_state() -> tuple[bool, int, int]:
    """Return a comparable value that changes when the system theme does."""
    return (
        is_dark(),
        wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW).GetRGBA(),
        wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOWTEXT).GetRGBA(),
    )


# ============================================================================ #


def set_fg(win: wx.Window, name: str | None) -> None:
    """Set the foreground colour of the window.

    ``name`` is a name in COLORS, or `None` to reset to the default colour.
    """
    win.SetForegroundColour(get_color(name) if name else wx.NullColour)


def set_bg(win: wx.Window, name: str | None) -> None:
    """Set the background colour of the window; see :func:`set_fg`."""
    win.SetBackgroundColour(get_color(name) if name else wx.NullColour)


def set_stc_colors(
    ctrl: stc.StyledTextCtrl, styles: dict[int, str] | None = None
) -> None:
    """Set the colors of a StyledTextCtrl according to the system theme.

    The font of the default style is used for all styles; the styles are
    stored in the attribute 'theme_stc' for setting them again (e.g. after a
    font change). The selection uses the system highlight colors, the caret
    the attribute 'caret_color' of the control or the text color.

    ``styles`` is a dict like {style number: style spec}, defined for a light
    theme.
    """
    # Own attribute on the control
    ctrl.theme_stc = styles or {}  # ty: ignore[missing-attribute]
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
    for number, spec in ctrl.theme_stc.items():  # ty: ignore[missing-attribute]
        if dark:
            for light, dark_color in STC_COLORS_DARK.items():
                spec = spec.replace(light, dark_color)
        ctrl.StyleSetSpec(number, spec)


def adapt_html(html: str) -> str:
    """Return the html code with colors suitable to the current theme."""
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


def get_dock_art(win: wx.Window) -> aui.AuiDefaultDockArt:
    """Return a new art provider for an AuiManager of the given window.

    The pane captions get enough space for an icon (see 'scaling.icon_size')
    and the text. Their text colors contrast to the caption colors; some GTK
    themes give text colors, which don't fit to these.
    """
    art = aui.AuiDefaultDockArt()
    art.SetMetric(
        aui.AUI_DOCKART_CAPTION_SIZE,
        max(win.FromDIP(scaling.icon_size()).height, win.GetCharHeight()) + 2,
    )
    for bg, fg in (
        (
            aui.AUI_DOCKART_ACTIVE_CAPTION_COLOUR,
            aui.AUI_DOCKART_ACTIVE_CAPTION_TEXT_COLOUR,
        ),
        (
            aui.AUI_DOCKART_INACTIVE_CAPTION_COLOUR,
            aui.AUI_DOCKART_INACTIVE_CAPTION_TEXT_COLOUR,
        ),
    ):
        art.SetColour(fg, get_contrast_color(art.GetColour(bg)))
    return art


def watch_system_theme(
    frame: wx.Window,
    app_name: str,
    restart_func: Callable[[], object] | None = None,
    is_busy: Callable[[], bool] | None = None,
    option: str = "system",
) -> None:
    """Show a message if the user switches the system theme while running.

    The new theme is used after a restart. Adapting all windows
    while running isn't reliable (e.g. native controls on Windows keep their
    theme), so it isn't done. The message waits for a quiet moment (no running
    process or open modal dialog, see 'restart.is_quiet').

    :param frame: Main window.
    :param app_name: Application name for the message.
    :param restart_func: Optional function that closes the application for
        restarting it (see 'restart.offer'); then the message offers to
        restart now.
    :param is_busy: See 'restart.is_quiet'.
    :param option: Theme option of the application (see THEMES); the system
        theme is watched only with "system", a fixed light or dark theme
        doesn't change with it.
    """
    if option != "system" and option in THEMES:
        return
    # Own attribute on the window
    frame.theme_state = get_state()  # ty: ignore[missing-attribute]

    def check() -> None:
        if not frame:
            return  # destroyed meanwhile
        state = get_state()
        if state != frame.theme_state:  # ty: ignore[missing-attribute]
            frame.theme_state = state  # show the message only once  # ty: ignore[invalid-assignment]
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

    def sys_colour_changed(evt: wx.SysColourChangedEvent) -> None:
        wx.CallAfter(check)
        evt.Skip()

    def activate(evt: wx.ActivateEvent) -> None:
        if evt.GetActive():
            wx.CallAfter(check)  # not all platforms are sending an event
        evt.Skip()

    frame.Bind(wx.EVT_SYS_COLOUR_CHANGED, sys_colour_changed)
    frame.Bind(wx.EVT_ACTIVATE, activate)
