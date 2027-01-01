#!/usr/bin/env -S uv run --extra gui
"""Take the screenshots of the UI parts for the documentation (Linux only).

Run ``uv run --extra gui dev/scripts/screenshots.py [NAME ...]``, by default
for all parts, e.g. after changing a dialog. Each part is shown in an own X
server with the system's default settings and fictional data, so nothing of the
user's desktop gets into the images. Images without visible changes are kept.
"""

import argparse
import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Generator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import wx
from wx import stc as wxstc

from ablib.ui import (
    aboutdlg,
    busywin,
    checkdialog,
    checklist,
    choicedialog,
    console,
    copydialog,
    finddialog,
    htmlinfo,
    listctrl,
    msgdialog,
    popupbox,
    pwddialog,
    repldialog,
    restart,
    scrollmsgdialog,
    statusbar,
    stc,
)
from ablib.ui.pathdialog import linkdialog, pathctrl, pathdialog

ROOT = Path(__file__).resolve().parent.parent.parent
IMAGES = ROOT / "docs/source/images/ui"
THEMES = {"light": "Adwaita", "dark": "Adwaita:dark"}
TOOLS = ["Xvfb", "dbus-run-session", "xfwm4", "xprop", "import", "magick"]

# Time in ms until a window is completely drawn
DRAW_TIME = 2000
TIMEOUT = 60  # seconds per image
MIN_SIZE = 40  # pixels; smaller images show no window
# Largest invisible colour difference from 0 to 1: drawing varies by 1/255
TOLERANCE = 0.01
# Focus frames and popup positions vary at random: an image only counts as
# changed if it differs in all attempts
ATTEMPTS = 3

CONTINENTS = [
    "Africa",
    "Antarctica",
    "Asia",
    "Australia",
    "Europe",
    "North America",
    "South America",
]
PLANETS = [
    ("Mercury", 4879, 0),
    ("Venus", 12104, 0),
    ("Earth", 12756, 1),
    ("Mars", 6792, 2),
    ("Jupiter", 142984, 95),
    ("Saturn", 120536, 146),
]
FOLDERS = ["Desktop", "Documents", "Downloads", "Music", "Pictures"]
FILES = {
    "Archive/old.txt": 100,
    "Drawings/plan.txt": 100,
    "budget.csv": 18_400,
    "minutes.txt": 2_350,
    "notes.md": 5_120,
    "report.pdf": 482_000,
    "schedule.csv": 9_800,
}
CODE = '''\
"""Convert temperatures."""


def to_celsius(degrees: float) -> float:
    """Return degrees Celsius."""
    return (degrees - 32) * 5 / 9


for value in (32, 68, 212):
    print(value, to_celsius(value))
'''

# ============================================================================ #
# Parts to show: each function gets a hidden frame with a panel


def _fill(frame: wx.Frame, window: wx.Window, width: int, height: int) -> None:
    """Show the frame in the given client size, filled with the window."""
    sizer = wx.BoxSizer(wx.VERTICAL)
    sizer.Add(window, 1, wx.EXPAND | wx.ALL, 10)
    window.GetParent().SetSizer(sizer)
    frame.SetClientSize(width, height)
    frame.Show()


def show_about(frame: wx.Frame, panel: wx.Panel) -> None:
    info = {
        "title": "Sample App",
        "description": "Sorts fictional samples by size and colour.",
        "version": "1.2.0",
        "build": 1_767_225_600,
        "author": "Alex Example",
        "author_email": "alex@example.com",
        "copyright": "Copyright © 2026 Alex Example",
    }
    aboutdlg.show(frame, "About Sample App", info)


def show_busy(frame: wx.Frame, panel: wx.Panel) -> None:
    busywin.BusyWindow(frame, "Loading the samples ...")


def show_check_dialog(frame: wx.Frame, panel: wx.Panel) -> None:
    dlg = checkdialog.CheckDialog(
        frame, "Continents", "Choose the continents to export:", CONTINENTS
    )
    dlg.set_selection([0, 2])
    dlg.Show()


def show_choice_dialog(frame: wx.Frame, panel: wx.Panel) -> None:
    dlg = choicedialog.ChoiceDialog(
        frame, "Continent", "Choose a continent:", CONTINENTS
    )
    dlg.Show()


def show_copy_dialog(frame: wx.Frame, panel: wx.Panel) -> None:
    dlg = copydialog.CopyDialog(frame, "Copy", "Copying files ...")
    dlg.text2.SetLabelText("report.pdf")
    dlg.text3.SetLabelText('From "Documents" to "Backup"')
    dlg.text4.SetLabelText("2.4 MB from 4.0 MB (60%)")
    dlg.g1.SetValue(60)
    dlg.cancel_btn.Enable()
    dlg.Layout()


def show_find_tab(
    frame: wx.Frame, panel: wx.Panel, replace: bool = False
) -> None:
    data = finddialog.FindData(
        find_strings=["colour"], repl_strings=["shade"], match_case=True
    )
    dlg = finddialog.FindReplaceDialog(
        frame, data, replace, insel=True, title="Find and replace"
    )
    dlg.Show()


def show_replace_tab(frame: wx.Frame, panel: wx.Panel) -> None:
    show_find_tab(frame, panel, replace=True)


def show_text_edit_dialog(frame: wx.Frame, panel: wx.Panel) -> None:
    dlg = finddialog.TextEditDialog(
        frame, "Edit multiline text", "first line\nsecond line\nthird line"
    )
    dlg.Show()


def show_message(frame: wx.Frame, panel: wx.Panel) -> None:
    dlg = msgdialog.MsgDlg(
        frame,
        "The samples have been changed.\nSave them before closing?",
        "Save samples",
        checks=[("Create a backup", True), ("Don't ask again", False)],
        style=wx.YES_NO | wx.CANCEL | wx.ICON_QUESTION,
    )
    dlg.Show()


def show_popup_box(frame: wx.Frame, panel: wx.Panel) -> None:
    button = wx.Button(panel, -1, "Choose a continent")
    _fill(frame, button, 260, 50)
    wx.Yield()
    popupbox.ListBox(button, CONTINENTS, show_searchctrl=True).Show()


def show_password_dialog(frame: wx.Frame, panel: wx.Panel) -> None:
    dlg = pwddialog.PwdDialog(
        frame, "Password", "fictional", "Password of the sample archive:"
    )
    dlg.Show()


def _make_html_info(parent: wx.Window) -> htmlinfo.HtmlInfoDialog:
    rows = "".join(
        f"<tr><td>{name}</td><td>{diameter} km</td><td>{moons}</td></tr>"
        for name, diameter, moons in PLANETS
    )
    head = "<tr><th>Planet</th><th>Diameter</th><th>Moons</th></tr>"
    page = htmlinfo.get_page("Planets", f"<table>{head}{rows}</table>")
    size = wx.Size(400, 280)
    return htmlinfo.HtmlInfoDialog(parent, "Planets", page, size)


def show_html_info(frame: wx.Frame, panel: wx.Panel) -> None:
    _make_html_info(frame).Show()


def show_html_info_button(frame: wx.Frame, panel: wx.Panel) -> None:
    row = wx.Panel(panel)
    sizer = wx.BoxSizer(wx.HORIZONTAL)
    for win in (
        wx.StaticText(row, label="Planet:"),
        wx.TextCtrl(row, value="Mars"),
        htmlinfo.HtmlInfoButton(row, _make_html_info),
    ):
        sizer.Add(win, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
    row.SetSizer(sizer)
    _fill(frame, row, 220, 50)


def show_operator_info(frame: wx.Frame, panel: wx.Panel) -> None:
    stc.OperatorInfoDialog(frame).Show()


def show_regex_info(frame: wx.Frame, panel: wx.Panel) -> None:
    finddialog.RegexInfoDialog(frame).Show()


def show_replace_dialog(frame: wx.Frame, panel: wx.Panel) -> None:
    dlg = repldialog.ReplDialog(
        frame,
        "Replace file",
        msg='The file "report.pdf" already exists.\nReplace it?',
    )
    dlg.Show()


def show_restart_question(frame: wx.Frame, panel: wx.Panel) -> None:
    restart.ask(frame, "The new language is used after a restart.")


def show_scrolled_message(frame: wx.Frame, panel: wx.Panel) -> None:
    lines = [
        f"{name}: diameter {diameter} km, moons: {moons}"
        for name, diameter, moons in PLANETS * 3
    ]
    dlg = scrollmsgdialog.ScrolledMessageDialog(
        frame, "Planets", "\n".join(lines), size=wx.Size(460, 300)
    )
    dlg.Show()


def show_calc_dialog(frame: wx.Frame, panel: wx.Panel) -> None:
    stc.CalcDlg(frame, "Modify digits").Show()


def _create_files() -> Path:
    """Create fictional folders and files at home; return their folder."""
    for name in FOLDERS:
        (Path.home() / name).mkdir()
    folder = Path.home() / "Documents"
    for name, size in FILES.items():
        path = folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(bytes(size))
    for path in folder.rglob("*"):
        os.utime(path, (1_767_225_600, 1_767_225_600))
    return folder


def show_path_dialog(frame: wx.Frame, panel: wx.Panel) -> None:
    dlg = pathdialog.PathDialog(
        frame,
        "Open samples",
        default_dir=_create_files(),
        wildcard="All files|*|Text files|*.txt",
        config={"link_mru": [["Samples", "/srv/samples"]]},
    )
    # Instead of the temporary folder, whose name changes with each run; the
    # event would open the path
    dlg.Unbind(pathctrl.EVT_BUTTON_PATH, dlg.panel)
    dlg.panel.create_panel_buttons("/home/sample/Documents")
    dlg.main_list.SetColumnWidth(3, 130)  # complete date
    for col in (4, 5):  # creation and access time change with each run
        dlg.main_list.SetColumnWidth(col, 0)
    dlg.SetClientSize(1000, 480)
    dlg.Show()


def show_popup_pathlist(frame: wx.Frame, panel: wx.Panel) -> None:
    paths = [f"/srv/samples/{name}" for name in ("2024", "2025", "2026")]
    ctrl = pathctrl.PathCtrl(panel, path="/usr/share/doc", pathlist=paths)
    _fill(frame, ctrl, 460, 50)
    wx.Yield()
    pathctrl.PopupPathlist(ctrl, paths).Show()


def show_link_dialog(frame: wx.Frame, panel: wx.Panel) -> None:
    dlg = linkdialog.LinkDialog(
        frame, "New link", "Samples", "/srv/samples", curdir="/srv"
    )
    dlg.Show()


def show_check_list(frame: wx.Frame, panel: wx.Panel) -> None:
    lst = checklist.CheckList(panel, choices=CONTINENTS)
    for row in (0, 2, 4):
        lst.CheckItem(row)
    _fill(frame, lst, 300, 220)


def show_console(frame: wx.Frame, panel: wx.Panel) -> None:
    text = "Reading samples ...\n6 samples found\nSorting ...\nDone.\n"
    _fill(frame, console.Console(panel, text), 420, 180)


def show_list_ctrl(frame: wx.Frame, panel: wx.Panel) -> None:
    left, right = wx.LIST_FORMAT_LEFT, wx.LIST_FORMAT_RIGHT
    lst = listctrl.VListCtrl[tuple[str, int, int]](
        panel,
        [
            listctrl.Column("Planet", 70, left, lambda d: d[0]),
            listctrl.Column("Diameter (km)", 70, right, lambda d: str(d[1])),
            listctrl.Column("Moons", 50, right, lambda d: str(d[2])),
        ],
    )
    lst.enable_zebra_style()
    lst.update_list(PLANETS)
    lst.Select(2)
    _fill(frame, lst, 460, 220)


def show_statusbar(frame: wx.Frame, panel: wx.Panel) -> None:
    bar = statusbar.Statusbar(frame, fields=3, state=True)
    frame.SetStatusBar(bar)
    bar.SetStatusText("6 samples", 0)
    bar.SetStatusText("Sorted by size", 1)
    bar.set_child(2, wx.Gauge(bar, -1, 100)).SetValue(60)
    frame.SetClientSize(460, 60)
    frame.Show()


def show_editor(frame: wx.Frame, panel: wx.Panel) -> None:
    editor = stc.Stc(panel)
    editor.SetLexer(wxstc.STC_LEX_PYTHON)
    editor.SetKeyWords(0, "def for in return")
    face = console.get_default_font().GetFaceName()
    for style in range(wxstc.STC_STYLE_MAX):
        editor.StyleSetFaceName(style, face)
    for style, spec in {
        wxstc.STC_P_WORD: "fore:#0000FF,bold",
        wxstc.STC_P_TRIPLEDOUBLE: "fore:#008000",
        wxstc.STC_P_NUMBER: "fore:#FF0000",
    }.items():
        editor.StyleSetSpec(style, spec)
        editor.StyleSetForeground(
            style, stc.theme.get_stc_color(editor.StyleGetForeground(style))
        )
    editor.SetText(CODE)
    editor.GotoLine(5)
    _fill(frame, editor, 520, 260)
    wx.CallLater(DRAW_TIME // 2, editor.ScrollToLine, 0)


def show_path_ctrl(frame: wx.Frame, panel: wx.Panel) -> None:
    _fill(frame, pathctrl.PathCtrl(panel, path="/usr/share/doc"), 460, 50)


def show_password_field(frame: wx.Frame, panel: wx.Panel) -> None:
    _fill(frame, pwddialog.PwdField(panel, "fictional"), 300, 50)


# The full names of the documented objects, which are also the image names
PARTS: dict[str, Callable[[wx.Frame, wx.Panel], None]] = {
    "ablib.ui.aboutdlg.get_dlg": show_about,
    "ablib.ui.busywin.BusyWindow": show_busy,
    "ablib.ui.checkdialog.CheckDialog": show_check_dialog,
    "ablib.ui.checklist.CheckList": show_check_list,
    "ablib.ui.choicedialog.ChoiceDialog": show_choice_dialog,
    "ablib.ui.console.Console": show_console,
    "ablib.ui.copydialog.CopyDialog": show_copy_dialog,
    "ablib.ui.finddialog.FindReplaceDialog": show_find_tab,
    "ablib.ui.finddialog.RegexInfoDialog": show_regex_info,
    "ablib.ui.finddialog.TextEditDialog": show_text_edit_dialog,
    "ablib.ui.htmlinfo.HtmlInfoButton": show_html_info_button,
    "ablib.ui.htmlinfo.HtmlInfoDialog": show_html_info,
    "ablib.ui.listctrl.VListCtrl": show_list_ctrl,
    "ablib.ui.msgdialog.MsgDlg": show_message,
    "ablib.ui.pathdialog.linkdialog.LinkDialog": show_link_dialog,
    "ablib.ui.pathdialog.pathctrl.PathCtrl": show_path_ctrl,
    "ablib.ui.pathdialog.pathctrl.PopupPathlist": show_popup_pathlist,
    "ablib.ui.pathdialog.pathdialog.PathDialog": show_path_dialog,
    "ablib.ui.popupbox.ListBox": show_popup_box,
    "ablib.ui.pwddialog.PwdDialog": show_password_dialog,
    "ablib.ui.pwddialog.PwdField": show_password_field,
    "ablib.ui.repldialog.ReplDialog": show_replace_dialog,
    "ablib.ui.restart.ask": show_restart_question,
    "ablib.ui.scrollmsgdialog.ScrolledMessageDialog": show_scrolled_message,
    "ablib.ui.statusbar.Statusbar": show_statusbar,
    "ablib.ui.stc.CalcDlg": show_calc_dialog,
    "ablib.ui.stc.OperatorInfoDialog": show_operator_info,
    "ablib.ui.stc.Stc": show_editor,
}
# Windows without an own image: they are only used within others
INNER_PARTS = [
    "ablib.ui.finddialog.FindReplacePanel",
    "ablib.ui.pathdialog.pathctrl.PathPanel",
    "ablib.ui.pathdialog.pathlist.PathListCtrl",
    "ablib.ui.scrollmsgdialog.HtmlWindow",
    "ablib.ui.scrollmsgdialog.StcTextCtrl",
    "ablib.ui.statusbar.StateIndicator",
    "ablib.ui.wxbmp.BitmapPanel",
]
# Shown after the first view and placed beside it in the image
SECOND_VIEWS = {"ablib.ui.finddialog.FindReplaceDialog": show_replace_tab}

# ============================================================================ #
# Child process: shows one part in the private X server


def _wait_for_window_manager() -> None:
    """Wait until windows get title bars.

    Raise :exc:`TimeoutError` if they don't.
    """
    cmd = ["xprop", "-root", "_NET_SUPPORTING_WM_CHECK"]
    for _attempt in range(100):
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        if "window id" in result.stdout:
            return
        time.sleep(0.1)
    raise TimeoutError("xfwm4 doesn't start")


def _process_events(duration: int) -> None:
    """Let the windows draw for the time in ms."""
    end = time.monotonic() + duration / 1000
    while time.monotonic() < end:
        wx.GetApp().Yield(onlyIfNeeded=True)
        wx.MilliSleep(10)


def _grab(image: Path) -> None:
    """Save the windows with a transparent background.

    Raise :exc:`ValueError` if there are none.
    """
    cmd = ["import", "-window", "root", str(image)]
    subprocess.run(cmd, check=True)
    cmd = ["magick", str(image), "-trim", "+repage"]
    # The black background also shows at the rounded corners
    cmd += ["-bordercolor", "black", "-border", "1", "-alpha", "set"]
    cmd += ["-fill", "none", "-draw", "alpha 0,0 floodfill"]
    cmd += ["-shave", "1x1", "+repage", "-strip"]
    subprocess.run([*cmd, str(image)], check=True)
    if min(wx.Image(str(image)).GetSize().Get()) < MIN_SIZE:
        raise ValueError("no window visible")


def _join(left: Path, right: Path, image: Path) -> None:
    """Save both images side by side."""
    cmd = ["magick", "-background", "none", str(left)]
    cmd += ["(", str(right), "-splice", "20x0", ")"]
    subprocess.run([*cmd, "+append", "-strip", str(image)], check=True)


def show_part(name: str, image: Path) -> None:
    """Show the part, save its image and end the process."""
    subprocess.Popen(["xfwm4", "--compositor=off"])
    _wait_for_window_manager()
    app = wx.App(False)
    frame = wx.Frame(None, title="Sample App")
    panel = wx.Panel(frame)
    app.SetTopWindow(frame)
    # wxGTK fits dialogs only after it got the title bar size of a first window
    frame.Show()
    wx.MilliSleep(300)
    wx.Yield()
    frame.Hide()
    wx.UIActionSimulator().MouseMove(0, 0)  # no hover effects

    def finish() -> None:
        code = 1
        try:
            _grab(image)
            if name in SECOND_VIEWS:
                left = image.rename(image.with_stem("left"))
                for win in frame.GetChildren():
                    if isinstance(win, wx.Dialog):
                        win.Destroy()
                SECOND_VIEWS[name](frame, panel)
                _process_events(DRAW_TIME)
                right = image.with_stem("right")
                _grab(right)
                _join(left, right, image)
            code = 0
        except (OSError, ValueError, subprocess.SubprocessError) as err:
            print(err, file=sys.stderr, flush=True)
        finally:
            # Also ends modal dialogs; the X server ends the window manager
            os._exit(code)

    wx.CallLater(DRAW_TIME, finish)
    PARTS[name](frame, panel)
    app.MainLoop()


# ============================================================================ #
# Main process


@contextlib.contextmanager
def _x_server() -> Generator[str]:
    """Run a private X server; yield its display.

    Raise :exc:`OSError` if it doesn't start.
    """
    cmd = ["Xvfb", "-displayfd", "1", "-screen", "0", "1280x1024x24"]
    cmd += ["-dpi", "96", "-nolisten", "tcp"]
    with subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True
    ) as server:
        try:
            if server.stdout is None or not (
                number := server.stdout.readline().strip()
            ):
                raise OSError("Xvfb doesn't start")
            yield f":{number}"
        finally:
            server.terminate()


def _environment(display: str, theme: str, home: Path) -> dict[str, str]:
    """Return an environment without the user's settings."""
    config = home / ".config"
    config.mkdir(parents=True)
    dirs = [f'XDG_{name.upper()}_DIR="$HOME/{name}"\n' for name in FOLDERS]
    (config / "user-dirs.dirs").write_text("".join(dirs), encoding="utf-8")
    return {
        "DISPLAY": display,
        "GDK_BACKEND": "x11",
        "GIO_USE_VFS": "local",
        "GTK_THEME": THEMES[theme],
        "HOME": str(home),
        "LC_ALL": "C.UTF-8",
        "NO_AT_BRIDGE": "1",
        "PATH": os.environ["PATH"],
        "TZ": "UTC",
        "XDG_CONFIG_HOME": str(config),
    }


def _differs(image: Path, target: Path) -> bool:
    """Return `True` if the target is missing or looks different."""
    if not target.is_file():
        return True
    new, old = image.read_bytes(), target.read_bytes()
    if new == old:
        return False
    if new[16:24] != old[16:24]:  # width and height in the PNG header
        return True
    cmd = ["magick", "compare", "-metric", "PAE", str(image), str(target)]
    result = subprocess.run(
        [*cmd, "null:"], capture_output=True, text=True, check=False
    )
    if result.returncode > 1:  # 1: different
        result.check_returncode()
    # The largest difference of a pixel, e.g. "257 (0.00392157)"
    return float(result.stderr.split("(")[1].split(")")[0]) > TOLERANCE


def _take(name: str, theme: str, folder: Path) -> Path:
    """Take one image and return it.

    Raise :exc:`RuntimeError` if it fails.
    """
    image = folder / "image.png"
    cmd = ["dbus-run-session", "--", sys.executable, __file__]
    cmd += ["--show", str(image), name]
    with _x_server() as display:
        result = subprocess.run(
            cmd,
            env=_environment(display, theme, folder / "home"),
            timeout=TIMEOUT,
            capture_output=True,
            text=True,
            check=False,
        )
    if result.returncode or not image.is_file():
        raise RuntimeError(f"failed\n{result.stderr}")
    return image


def update(name: str, theme: str) -> bool:
    """Retake one image; return `True` if it changed and was saved.

    Raise :exc:`RuntimeError`, :exc:`OSError` or
    :exc:`subprocess.SubprocessError` if it fails.
    """
    target = IMAGES / f"{name}-{theme}.png"
    for attempt in range(1, ATTEMPTS + 1):
        with tempfile.TemporaryDirectory(
            prefix="samples-", ignore_cleanup_errors=True
        ) as folder:
            image = _take(name, theme, Path(folder))
            if not _differs(image, target):
                return False
            if attempt == ATTEMPTS or not target.is_file():
                shutil.copyfile(image, target)
                break
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", metavar="NAME", help="full name")
    parser.add_argument("--show", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if unknown := set(args.names) - set(PARTS):
        parser.error(f"unknown: {', '.join(sorted(unknown))}")
    if args.show:
        show_part(args.names[0], args.show)
        return 0

    if missing := [tool for tool in TOOLS if not shutil.which(tool)]:
        print(f"Missing tools: {', '.join(missing)}", file=sys.stderr)
        return 1
    IMAGES.mkdir(parents=True, exist_ok=True)
    jobs = [(name, theme) for name in args.names or PARTS for theme in THEMES]
    changed = failed = 0
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(update, *job) for job in jobs]
        for (name, theme), future in zip(jobs, futures, strict=True):
            try:
                if future.result():
                    changed += 1
                    print(f"Changed: {name}-{theme}.png")
            except (OSError, RuntimeError, subprocess.SubprocessError) as err:
                failed += 1
                print(f"{name}-{theme}.png: {err}", file=sys.stderr)
    print(f"{changed} of {len(jobs)} images changed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
