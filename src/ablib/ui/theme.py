"""System theme (light or dark) and the GUI colours suitable to it.

An application registers its own colours with :func:`add_colors`. The theme is
set at the start of the application; if the user switches the system theme while
the application is running, it shows a message that the new theme is used after
a restart (see :func:`watch_system_theme`).
"""

import re
from collections.abc import Callable, Mapping

import wx
import wx.aui as aui
from wx import stc as stc

from ablib.etc import _  # init gettext translation
from ablib.ui import restart, scaling

# A colour: an rgb(a) tuple or a system colour id (wx.SYS_COLOUR_*)
type ColorSpec = tuple[int, ...] | int

#: The colour definitions like ``{name: (light theme, dark theme)}``, filled by
#: the applications with :func:`add_colors`.
COLORS: dict[str, tuple[ColorSpec, ColorSpec]] = {}

#: The selectable themes like ``{option value: wx appearance}``; the options are
#: "system", "light" and "dark".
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

#: Indicator of a :class:`wx.stc.StyledTextCtrl` for the smart highlighting (and
#: found text).
INDIC_SMART_HIGHLIGHT = 0


def add_colors(colors: Mapping[str, tuple[ColorSpec, ColorSpec]]) -> None:
    """Register colours like ``{name: (light theme, dark theme)}``."""
    COLORS.update(colors)


def is_dark() -> bool:
    """Return `True` if the system currently uses a dark theme."""
    return wx.SystemSettings.GetAppearance().IsDark()


def get_color(name: str) -> wx.Colour:
    """Return the colour of the name for the current theme."""
    value = COLORS[name][is_dark()]
    if isinstance(value, tuple):
        return wx.Colour(*value)
    return wx.SystemSettings.GetColour(value)


def get_contrast_color(bgcolor: wx.Colour | str) -> wx.Colour:
    """Return black or white, whichever is more readable on the colour."""
    if wx.Colour(bgcolor).GetLuminance() > 0.5:
        return wx.Colour(0, 0, 0)
    return wx.Colour(255, 255, 255)


def get_stc_color(color: wx.Colour | str) -> wx.Colour:
    """Return the text colour as :func:`set_stc_colors` shows it."""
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

    ``name`` is a name in :data:`COLORS`, or `None` for the default colour.
    """
    win.SetForegroundColour(get_color(name) if name else wx.NullColour)


def set_bg(win: wx.Window, name: str | None) -> None:
    """Set the background colour of the window; see :func:`set_fg`."""
    win.SetBackgroundColour(get_color(name) if name else wx.NullColour)


def set_stc_colors(
    ctrl: stc.StyledTextCtrl, styles: dict[int, str] | None = None
) -> None:
    """Set the colours of the control according to the system theme.

    The font of the default style is used for all styles; the styles are stored
    in the attribute :code:`theme_stc` for setting them again (e.g. after a font
    change). The selection uses the system highlight colours, the caret the
    attribute :code:`caret_color` of the control or the text colour.

    ``styles`` is a dict like ``{style number: style spec}``, defined for a
    light theme.
    """
    styles = styles or {}
    # Own attribute on the control
    ctrl.theme_stc = styles  # ty: ignore[missing-attribute]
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
    for number, spec in styles.items():
        if dark:
            spec = re.sub(
                "#[0-9A-Fa-f]{6}",
                lambda m: STC_COLORS_DARK.get(m[0].upper(), m[0]),
                spec,
            )
        ctrl.StyleSetSpec(number, spec)


def adapt_html(html: str) -> str:
    """Return the HTML code with colours suitable to the current theme."""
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
    """Return a new art provider for the AUI manager of the window.

    The pane captions have enough space for an icon (see
    :func:`ablib.ui.scaling.icon_size`) and the text, whose colour contrasts
    with the caption.
    """
    art = aui.AuiDefaultDockArt()
    # In DIP; wx scales it for the window
    art.SetMetric(
        aui.AUI_DOCKART_CAPTION_SIZE,
        max(scaling.icon_size().height, win.ToDIP(win.GetCharHeight())) + 2,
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

    The new theme is used after a restart, not before. The message waits for a
    quiet moment (no running process or open modal dialog, see
    :func:`ablib.ui.restart.is_quiet`). It is dropped if the theme used by the
    application is active again.

    :param frame: Main window.
    :param app_name: Application name for the message.
    :param restart_func: Optional function that closes the application for
        restarting it (see :func:`ablib.ui.restart.offer`); then the message
        offers to restart now.
    :param is_busy: See :func:`ablib.ui.restart.is_quiet`.
    :param option: Theme option of the application (see :data:`THEMES`); the
        system theme is watched only with "system".
    """
    # Adapting all windows while running isn't reliable, e.g. native controls
    # on Windows keep their theme
    if option != "system" and option in THEMES:
        return
    used_state = known_state = get_state()
    is_pending = False

    def show() -> None:
        nonlocal is_pending
        is_pending = False
        if get_state() == used_state:
            return
        msg = _(
            "The system theme was changed.\nThe new theme is used "
            "after restarting the {app}."
        ).format(app=app_name)
        if restart_func:
            restart.offer(frame, msg, restart_func, is_busy)
        else:
            wx.MessageBox(
                msg, _("Information"), wx.OK | wx.ICON_INFORMATION, frame
            )

    def check() -> None:
        nonlocal known_state, is_pending
        if not frame:
            return  # destroyed meanwhile
        state = get_state()
        if state == known_state:
            return
        known_state = state  # show the message only once
        if state != used_state and not is_pending:
            is_pending = True
            restart.call_when_quiet(frame, show, is_busy)

    def sys_colour_changed(evt: wx.SysColourChangedEvent) -> None:
        wx.CallAfter(check)
        evt.Skip()

    def activate(evt: wx.ActivateEvent) -> None:
        if evt.GetActive():
            wx.CallAfter(check)  # not all platforms are sending an event
        evt.Skip()

    frame.Bind(wx.EVT_SYS_COLOUR_CHANGED, sys_colour_changed)
    frame.Bind(wx.EVT_ACTIVATE, activate)
