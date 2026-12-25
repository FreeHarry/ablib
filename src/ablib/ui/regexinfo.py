"""Info dialog and button about regular expressions."""

import string

import wx

from ablib.etc import _  # init gettext translation
from ablib.ui import scaling, scrollmsgdialog, theme

# ============================================================================ #


class InfoDialog(scrollmsgdialog.ScrolledMessageDialog):
    """Dialog that explains regular expressions."""

    def __init__(self, parent: wx.Window) -> None:
        """Create the dialog with its fixed text."""
        super().__init__(
            parent,
            _("Regular expression info - Quick reference"),
            "",
            msgmode="WEBVIEW",
            size=scaling.dlu(parent, (300, 160)),
        )

        self.set_message(get_re_info())

        self.SetEscapeId(wx.ID_NONE)

        self.Bind(wx.EVT_CHAR_HOOK, self.keystroke_all)

    def keystroke_all(self, evt: wx.KeyEvent) -> None:
        """Close the dialog with the escape key."""
        if evt.GetKeyCode() == wx.WXK_ESCAPE:
            if self.IsModal():
                self.EndModal(0)
            else:
                self.Destroy()
        evt.Skip()


class InfoButton(wx.StaticBitmap):
    """Button that opens :class:`InfoDialog`."""

    def __init__(
        self, parent: wx.Window, size: scaling.SizeSpec = (-1, -1)
    ) -> None:
        bmp = wx.ArtProvider.GetBitmap(
            wx.ART_TIP, size=wx.Window.FromDIP(scaling.icon_size(), parent)
        )
        super().__init__(parent, -1, bmp, size=size)

        self.parent = parent
        self.dlg: InfoDialog | None = None
        self._visit_cursor = wx.Cursor(wx.CURSOR_HAND)

        self.Bind(wx.EVT_MOTION, self.mouse_motion_event)
        self.Bind(wx.EVT_LEFT_DOWN, self.show_regex_help)

    def mouse_motion_event(self, evt: wx.MouseEvent) -> None:
        """Show the link cursor over the button."""
        if evt.Moving():
            self.SetCursor(self._visit_cursor)
        else:
            self.SetCursor(wx.NullCursor)
        evt.Skip()

    def show_regex_help(self, evt: wx.MouseEvent) -> None:
        """Show the info dialog; it is created only once."""
        if not self.dlg:
            self.dlg = InfoDialog(self)
            self.dlg.CenterOnParent()
        self.dlg.Show()
        evt.Skip()


# ============================================================================ #
# Regular expression info table as html source

RE_INFO = r"""
<!DOCTYPE html>
<html lang="en">
  <head>
    <meta content="text/html; charset=UTF-8" http-equiv="content-type">
    <title>Regular Expression Info</title>
    <meta content="Harald Hanöfner" name="author">
    <style>
      :root { color-scheme: $scheme; }
      body { font-family: $font; font-size: ${size}pt; margin: 4px; }
      table { border-collapse: collapse; }
      td { vertical-align: top; padding: 2px 4px; border: 1px solid $grid; }
      td:first-child { white-space: nowrap; }
      tbody td:first-child { font-family: monospace; font-weight: bold; }
    </style>
  </head>
  <body text="$fg" bgcolor="$bg" link="$link" vlink="$vlink">
    <table style="width: 100%;" border="1" cellpadding="2px" cellspacing="0">
      <thead>
        <tr>
          <td style="text-align:left;">
          <span style="font-weight: bold;">Metacharacter</span>
          </td>
          <td style="text-align: left;">
          <span style="font-weight: bold;">Description</span></td>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><font color="$mark">.</font></td>
          <td>(Dot.) In the default mode, this matches any character except a
            newline</td>
        </tr>
        <tr>
          <td><font color="$mark">^</font> </td>
          <td>Matches the start of the string</td>
        </tr>
        <tr>
          <td><font color="$mark">$</font> </td>
          <td>Matches the end of the string or just before the newline at the
            end of the string</td>
        </tr>
        <tr>
          <td><font color="$mark">*</font> </td>
          <td>Causes the resulting RE to match 0 or more repetitions of the
            preceding RE, as many repetitions as are possible. ab* will match
            'a', 'ab', or 'a' followed by any number of 'b's.</td>
        </tr>
        <tr>
          <td><font color="$mark">+</font> </td>
          <td>Causes the resulting RE to match 1 or more repetitions of the
            preceding RE. ab+ will match 'a' followed by any non-zero number of
            'b's; it will not match just 'a'.</td>
        </tr>
        <tr>
          <td><font color="$mark">?</font></td>
          <td>Causes the resulting RE to match 0 or 1 repetitions of the
            preceding RE. ab? will match either 'a' or 'ab'.</td>
        </tr>
        <tr>
          <td><font color="$mark">*?, +?, ??</font></td>
          <td>The '*', '+', and '?' qualifiers are all greedy; they match as
            much text as possible. Sometimes this behavior isn't desired; if the
            RE &lt;.*&gt; is matched against '&lt;h1&gt;title&lt;/h1&gt;', it
            will match the entire string, and not just '&lt;h1&gt;'. Adding '?'
            after the qualifier makes it perform the match in non-greedy or
            minimal fashion; as few characters as possible will be matched.
            Using .*? in the previous expression will match only
            '&lt;h1&gt;'.</td>
        </tr>
        <tr>
          <td><font color="$mark">{m}</font> </td>
          <td>Specifies that exactly m copies of the previous RE should be
            matched; fewer matches cause the entire RE not to match. For
            example, a{6} will match exactly six 'a' characters, but not
            five. </td>
        </tr>
        <tr>
          <td><font color="$mark">{m,n}</font> </td>
          <td>Causes the resulting RE to match from m to n repetitions of the
            preceding RE, attempting to match as many repetitions as possible.
            For example, a{3,5} will match from 3 to 5 'a' characters. </td>
        </tr>
        <tr>
          <td><font color="$mark">{m,n}?</font></td>
          <td>Causes the resulting RE to match from m to n repetitions of the
            preceding RE, attempting to match as few repetitions as possible.
            This is the non-greedy version of the previous qualifier. For
            example, on the 6-character string 'aaaaaa', a{3,5} will match 5 'a'
            characters, while a{3,5}? will only match 3 characters.</td>
        </tr>
        <tr>
          <td><font color="$mark">\</font></td>
          <td>Either escapes special characters (permitting you to match
            characters like '*', '?', and so forth), or signals a special
            sequence; special sequences are discussed below.</td>
        </tr>
        <tr>
          <td><font color="$mark">[amk]</font> </td>
          <td>Characters can be listed individually, e.g. [amk] will match 'a',
            'm', or 'k'. </td>
        </tr>
        <tr>
          <td><font color="$mark">[0-6] or [A-Za-z]</font></td>
          <td>Ranges of characters can be indicated by giving two characters and
            separating them by a '-', for example [a-z] will match any lowercase
            ASCII letter, [0-5][0-9] will match all the two-digits numbers from
            00 to 59, and [0-9A-Fa-f] will match any hexadecimal digit. If - is
            escaped (e.g.[a\-z]) or if it's placed as the first or last
            character (e.g. [a-]), it will match a literal '-'. Special
            characters lose their special meaning inside sets. For example,
            [(+*)] will match any of the literal characters '(', '+', '*', or
            ')'. Character classes such as \w or \S (defined below) are also
            accepted inside a set. To match a literal ']' inside a set, precede
            it with a backslash, or place it at the beginning of the set.</td>
        </tr>
        <tr>
          <td><font color="$mark">[^0-6] or [^A-Za-z]</font></td>
          <td>Characters that are not within a range can be matched by
            complementing the set. If the first character of the set is '^', all
            the characters that are not in the set will be matched. For example,
            [^5] will match any character except '5', and [^^] will match any
            character except '^'. ^ has no special meaning if it's not the first
            character in the set.</td>
        </tr>
        <tr>
          <td><font color="$mark">|</font></td>
          <td>A|B, where A and B can be arbitrary REs, creates a regular
            expression that will match either A or B. An arbitrary number of REs
            can be separated by the '|' in this way. This can be used inside
            groups (see below) as well. As the target string is scanned, REs
            separated by '|' are tried from left to right. When one pattern
            completely matches, that branch is accepted. This means that once A
            matches, B will not be tested further, even if it would produce a
            longer overall match. In other words, the '|' operator is never
            greedy.</td>
        </tr>
        <tr>
          <td><font color="$mark">(abc)</font></td>
          <td>Matches whatever regular expression is inside the parentheses, and
            indicates the start and end of a group; the contents of a group can
            be retrieved after a match has been performed, and can be matched
            later in the string with the \number special sequence, described
            below.</td>
        </tr>
        <tr>
          <td><font color="$mark">\number</font></td>
          <td>Matches the contents of the group of the same number. Groups are
            numbered starting from 1. For example, (.+) \1 matches 'the the' or
            '55 55', but not 'the end' (note the space after the group). This
            special sequence can only be used to match one of the first 99
            groups. If the first digit of number is 0, or number is 3 octal
            digits long, it will not be interpreted as a group match, but as the
            character with octal value number. Inside the '[' and ']' of a
            character class, all numeric escapes are treated as characters.</td>
        </tr>
        <tr>
          <td><font color="$mark">\A</font></td>
          <td>Matches only at the start of the string.</td>
        </tr>
        <tr>
          <td><font color="$mark">\b</font></td>
          <td>Matches the empty string, but only at the beginning or end of a
            word. A word is defined as a sequence of alphanumeric or underscore
            characters, so the end of a word is indicated by whitespace or a
            non-alphanumeric, non-underscore character. For example, r'\bfoo\b'
            matches 'foo', 'foo.', '(foo)', 'bar foo baz' but not 'foobar' or
            'foo3'.</td>
        </tr>
        <tr>
          <td><font color="$mark">\B</font></td>
          <td>Matches the empty string, but only when it is not at the beginning
            or end of a word. This means that 'py\B' matches 'python', 'py3',
            'py2', but not 'py', 'py.', or 'py!'.</td>
        </tr>
        <tr>
          <td><font color="$mark">\d</font> </td>
          <td>Matches any decimal digit; this is equivalent to the set
            [0-9]. </td>
        </tr>
        <tr>
          <td><font color="$mark">\D</font> </td>
          <td>Matches any non-digit character; this is equivalent to the set
            [^0-9]. </td>
        </tr>
        <tr>
          <td><font color="$mark">\s</font></td>
          <td>Matches any whitespace character, this is equivalent to the set
            [\t\n\r\f\v].
          </td>
        </tr>
        <tr>
          <td><font color="$mark">\S</font></td>
          <td>Matches any non-whitespace character; this is equivalent to the
            set [^\t\n\r\f\v].</td>
        </tr>
        <tr>
          <td><font color="$mark">\w </font> </td>
          <td>Matches any alphanumeric character and the underscore; this is
            equivalent to the set [a-zA-Z0-9_]. </td>
        </tr>
        <tr>
          <td><font color="$mark">\W</font> </td>
          <td>Matches any non-alphanumeric character; this is equivalent to the
            set [^a-zA-Z0-9_].</td>
        </tr>
        <tr>
          <td><font color="$mark">\Z</font></td>
          <td>Matches only at the end of the string.</td>
        </tr>
        <tr>
          <td><font color="$mark">\n</font></td>
          <td>ASCII Linefeed (LF)</td>
        </tr>
        <tr>
          <td><font color="$mark">\r</font></td>
          <td>ASCII Carriage Return (CR)</td>
        </tr>
        <tr>
          <td><font color="$mark">\t</font></td>
          <td>ASCII Horizontal Tab (TAB)</td>
        </tr>
      </tbody>
    </table>
    <p><a href="https://docs.python.org/3/library/re.html">
        https://docs.python.org/3/library/re.html</a><br>
      <a href="https://en.wikipedia.org/wiki/Regular_expression">
        https://en.wikipedia.org/wiki/Regular_expression</a> </p>
  </body>
</html>
""".strip()


def get_re_info() -> str:
    """Return the info page in colours suitable to the system theme."""
    colors: dict[str, object]
    if theme.is_dark():
        colors = {
            "link": "#82AAFF",
            "vlink": "#C49BFF",
            "mark": "#FF7373",
            "scheme": "dark",
        }
    else:
        colors = {
            "link": "#0000EE",
            "vlink": "#551A8B",
            "mark": "#FF0000",
            "scheme": "light",
        }
    # The default colors of the system theme
    for key, idn in (
        ("fg", wx.SYS_COLOUR_WINDOWTEXT),
        ("bg", wx.SYS_COLOUR_WINDOW),
        ("grid", wx.SYS_COLOUR_GRAYTEXT),
    ):
        color = wx.SystemSettings.GetColour(idn)
        colors[key] = color.GetAsString(wx.C2S_HTML_SYNTAX)[:7]
    font = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT)
    colors["font"] = f"'{font.GetFaceName()}', sans-serif"
    colors["size"] = font.GetFractionalPointSize()
    return string.Template(RE_INFO).safe_substitute(colors)
