"""Copy or move files with a progress dialog."""

import contextlib
import errno
import os
import secrets
import shutil
import time
from collections.abc import Iterable
from pathlib import Path

import wx

from ablib import ospath, progressbar
from ablib.etc import ProcessBreakError, StrPath, _  # init gettext translation
from ablib.ui import repldialog, scaling, top_window
from ablib.ui.wxbmp import BitmapPanel

if os.name == "nt":
    import pywintypes
    import win32file

    IS_WINNT = True
    COPY_ERRORS = (OSError, pywintypes.error)
else:
    IS_WINNT = False
    COPY_ERRORS = (OSError,)


# ============================================================================ #


def is_kept_link(path: Path) -> bool:
    """Return `True` for a link to a folder or to nothing.

    It is copied as link; of a link to a file, the file is copied.
    """
    return path.is_symlink() and not path.is_file()


class CopyDialog(wx.Dialog):
    """Dialog that shows the progress of a copy operation."""

    def __init__(
        self, parent: wx.Window | None, title: str, message: str = ""
    ) -> None:
        """Show ``message`` next to the copy icon."""
        super().__init__(
            parent,
            -1,
            title,
            (-1, -1),
            size=(-1, -1),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.STAY_ON_TOP,
        )
        self.SetIcon(top_window().GetIcon())

        # Variables
        self.parent = parent
        self.stop = False
        self.copy_process_isrun = False
        self.replstate = wx.ID_NO

        # Bitmap
        self.bmp_panel = BitmapPanel(self, wx.ART_COPY)

        # Message text
        self.text1 = wx.StaticText(self, -1, message, style=wx.ALIGN_LEFT)

        # Copy file basename
        self.text2 = wx.StaticText(self, -1, "", style=wx.ALIGN_LEFT)

        # From 'folder' to 'folder'
        self.text3 = wx.StaticText(self, -1, "", style=wx.ALIGN_LEFT)

        # Progress
        self.g1 = wx.Gauge(self, -1, 100, size=scaling.dlu(self, (200, 8)))
        self.progressbar = progressbar.GuiBar(wxgauge=self.g1)

        # Runtime, remain time, progress in %
        self.text4 = wx.StaticText(self, -1, "", style=wx.ALIGN_LEFT)

        # Cancel-Button
        self.cancel_btn = wx.Button(self, wx.ID_CANCEL, _("Cancel"))
        self.Bind(wx.EVT_BUTTON, self.break_process, self.cancel_btn)
        self.cancel_btn.Enable(False)

        # Background color
        self.SetBackgroundColour(self.bmp_panel.GetBackgroundColour())
        self.Bind(wx.EVT_CLOSE, self.break_process)

        # Sizing
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.bmp_panel, 0, wx.EXPAND | wx.RIGHT, 15)
        sizer.Add(self.text1, 1, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 0)

        sizer2 = wx.BoxSizer(wx.VERTICAL)
        sizer2.Add(self.text2, 0, wx.EXPAND | wx.ALL, 0)
        sizer2.Add(self.text3, 0, wx.EXPAND | wx.TOP, 3)

        sizer3 = wx.BoxSizer(wx.HORIZONTAL)
        sizer3.Add(self.text4, 1, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 5)
        sizer3.Add(self.cancel_btn, 0, wx.EXPAND | wx.ALL, 5)

        sizer4 = wx.BoxSizer(wx.VERTICAL)
        sizer4.Add(sizer, 0, wx.EXPAND | wx.TOP | wx.LEFT | wx.RIGHT, 10)
        sizer4.Add(sizer2, 1, wx.EXPAND | wx.TOP | wx.LEFT | wx.RIGHT, 10)
        sizer4.Add(self.g1, 0, wx.EXPAND | wx.TOP | wx.LEFT | wx.RIGHT, 10)
        sizer4.Add(sizer3, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 5)

        sizer5 = wx.BoxSizer(wx.VERTICAL)
        sizer5.Add(sizer4, 1, wx.EXPAND | wx.ALL, 5)

        self.SetAutoLayout(True)
        self.SetSizerAndFit(sizer5)
        self.Layout()
        self.Centre()
        self.Show()

    # ========== #

    def __show_error(self, msg: str) -> None:
        """Show an error message."""
        with wx.MessageDialog(
            self, msg, _("Error"), wx.OK | wx.ICON_ERROR
        ) as dlg:
            dlg.ShowModal()

    def __search_paths(
        self, objects: Iterable[StrPath], dst: Path, move: bool
    ) -> tuple[list[Path], list[tuple[Path, Path]], int]:
        """Search the paths (folders or files) to copy.

        Return a tuple of the new paths of the objects, the (source,
        destination) pairs of all folders and files, and the total size in
        bytes.
        """
        srcobj: list[Path] = []
        dstobj: list[tuple[Path, Path]] = []
        size = 0
        # Replace colons in src names on Windows
        repl = (":", "") if IS_WINNT else None
        for obj in map(Path, objects):
            src = obj.parent
            newobj = None
            # Test whether sourcedir is destination dir
            if src.resolve() == dst.resolve():
                if move:
                    # Test move objects
                    msg = _("Source and destination are identical!")
                    self.__show_error(msg)
                    return [], [], 0

                newobj = self.__build_new_name(obj)
            # Add newname of copyobject to source list
            srcobj.append(newobj or ospath.fnform(obj, src, dst, repl))

            # Link that isn't followed
            if is_kept_link(obj):
                dstobj.append((obj, srcobj[-1]))

            # Search directory
            elif obj.is_dir():
                # Add first folder to destination list
                if newobj:
                    dstobj.append((obj, newobj))
                else:
                    dstobj.append((obj, ospath.fnform(obj, src, dst, repl)))

                # Iterate through all subfolder
                for root, dirs, files in obj.walk():
                    # Search folder
                    for dname in dirs:
                        d = root / dname
                        newd = ospath.fnform(d, src, dst, repl)
                        # Create new name, if obj exists and srcdir is dstdir
                        if newd.exists() and newobj:
                            newd = newobj / d.relative_to(obj)
                        # Add folder to destination list
                        dstobj.append((d, newd))

                    # Search files
                    for fname in files:
                        f = root / fname
                        is_link = is_kept_link(f)
                        if not is_link:
                            with contextlib.suppress(Exception):
                                size += f.stat().st_size
                        newf = ospath.fnform(f, src, dst, repl)
                        # Create new name, if obj exists and srcdir is dstdir
                        if newobj and (is_link or newf.exists()):
                            newf = newobj / f.relative_to(obj)
                        # Add file to destination list
                        dstobj.append((f, newf))

            # Search file
            elif obj.is_file():
                f = obj
                size += f.stat().st_size
                newf = ospath.fnform(f, src, dst, repl)
                # Create new name, if obj exists and srcdir is dstdir
                if newf.exists() and newobj:
                    newf = newobj
                # Add file to destination list
                dstobj.append((f, newf))

        return srcobj, dstobj, size

    def __build_new_name(self, name: Path) -> Path:
        """Return a free path for a copy in the same folder."""
        stem, ext = name.name, ""
        if name.is_file():
            stem, ext = name.stem, name.suffix
        c = 2
        while True:
            newname = name.with_name(f"{stem} ({c}){ext}")
            c += 1
            if not newname.exists(follow_symlinks=False):
                return newname

    def __build_temp_name(self, folder: Path) -> Path:
        """Return a free path for a temporary file in the folder."""
        while True:
            # Short, as the destination's own name may be at the length limit
            temp = folder / f"{secrets.token_hex(4)}.tmp"
            if not temp.exists(follow_symlinks=False):
                return temp

    def __del_old_file(
        self, name: StrPath, ignore_error: bool = False
    ) -> bool | None:
        """Delete the file, also a read-only one.

        Return `True`, or `None` if an error was ignored.
        """
        try:
            path = Path(name)
            # Not the target of a link
            if path.exists(follow_symlinks=False):
                if IS_WINNT:
                    win32file.SetFileAttributesW(str(path), 0)
                path.unlink()
        except Exception:
            if not ignore_error:
                raise
            return None
        return True

    def __set_copy_info(self, src: Path, dst: Path) -> None:
        """Show the source and the destination file."""
        folder1 = src.parent.name or str(src.parent)
        folder2 = dst.parent.name or str(dst.parent)
        self.text2.SetLabelText(dst.name)
        msg = _('From "{src}" to "{dst}"').format(src=folder1, dst=folder2)
        self.text3.SetLabelText(msg)

    def __set_progress(
        self, curval: float = 0, maxval: float = 0, reset: bool = False
    ) -> None:
        """Start, update or reset the progress bar.

        ``maxval`` starts it, ``reset`` ends it, otherwise ``curval`` is shown.
        Raise :exc:`~ablib.etc.ProcessBreakError` if the user stops the process.
        """
        if maxval:
            self.copy_process_isrun = True
            self.stop = False
            self.progressbar.reset(maxval)
            self.cancel_btn.Enable(True)
        elif reset:
            self.copy_process_isrun = False
            self.cancel_btn.Enable(False)
        else:
            if self.stop:
                with wx.MessageDialog(
                    self,
                    _("Really break process?"),
                    _("Break process"),
                    wx.YES_NO | wx.ICON_INFORMATION,
                ) as dlg:
                    answer = dlg.ShowModal()
                if answer == wx.ID_YES:
                    raise ProcessBreakError("user termination!")
                self.stop = False

            if self.progressbar.set(curval):
                # Show current size to totalsize if progress was updated
                totalsize = ospath.mb(self.progressbar.mval, 2)
                cursize = ospath.mb(self.progressbar.cval, 2)
                percent = round(self.progressbar.pval)
                msg = _("{size} from {tsize} ({percent}%)").format(
                    size=cursize, tsize=totalsize, percent=percent
                )
                self.text4.SetLabel(msg)

    def __check_overwrite(self, src: Path, dst: Path) -> bool | None:
        """Ask whether to overwrite the destination file, if it exists."""
        is_link = is_kept_link(src)
        src_stat = src.stat(follow_symlinks=not is_link)
        progress = 0 if is_link else src_stat.st_size
        # Test existence of path and whether to show the replace dialog
        if dst.exists() and self.replstate != wx.ID_YESTOALL:
            if self.replstate == wx.ID_NOTOALL:
                self.__set_progress(progress)
                return

            # Message
            src_date = time.strftime(
                "%d.%m.%Y %H:%M", time.localtime(src_stat.st_mtime)
            )
            dst_date = time.strftime(
                "%d.%m.%Y %H:%M", time.localtime(dst.stat().st_mtime)
            )
            msg = _(
                "Existing file\n\n"
                "{dst}\nSize: {dstsize}\nDate: {dstdate}\n\n"
                "replace with?\n\n"
                "{src}\nSize: {srcsize}\nDate: {srcdate}\n\n"
            ).format(
                dst=dst,
                dstsize=ospath.kb(dst),
                dstdate=dst_date,
                src=src,
                srcsize=ospath.kb(src_stat.st_size),
                srcdate=src_date,
            )

            # Show dialog
            msg = wx.Control.EscapeMnemonics(msg)  # paths may contain "&"
            dlg = repldialog.ReplDialog(self, _("Replace file?"), msg=msg)
            self.replstate = dlg.ShowModal()
            dlg.Destroy()
            self.Update()
            if self.replstate in (wx.ID_NO, wx.ID_NOTOALL):
                self.__set_progress(progress)
                return
            elif self.replstate == wx.ID_CANCEL:
                return
        return True

    def __copy_link(self, src: Path, dst: Path, move: bool) -> bool:
        """Copy the link itself, or move it."""
        try:
            if dst.exists(follow_symlinks=False):
                # The same link by a linked folder; it would be lost
                if os.path.samestat(src.lstat(), dst.lstat()):
                    self.__show_error(
                        _("Source and destination are identical!")
                    )
                    return False
                if dst.is_dir() and not dst.is_symlink():
                    msg = os.strerror(errno.EEXIST)
                    raise FileExistsError(errno.EEXIST, msg, str(dst))
            if move:
                with contextlib.suppress(OSError):
                    src.replace(dst)
                    return True
            # Created first, as it may fail, e.g. without the right on Windows
            temp = self.__build_temp_name(dst.parent)
            temp.symlink_to(src.readlink(), target_is_directory=src.is_dir())
            # Renamed, as Windows can't replace a link to a folder
            backup = None
            try:
                if dst.exists(follow_symlinks=False):
                    backup = dst.rename(self.__build_temp_name(dst.parent))
                temp.rename(dst)
            except COPY_ERRORS:
                self.__del_old_file(temp, True)
                if backup:
                    backup.rename(dst)
                raise
            if backup:
                self.__del_old_file(backup, True)
            if move:
                self.__del_old_file(src, True)
            return True
        except COPY_ERRORS as err:
            self.__show_error(str(err))
            return False

    def __copy_file(
        self, src: Path, dst: Path, move: bool = False
    ) -> bool | None:
        """Copy the file, or move it."""
        # The same file by a link; deleting the old one would lose the source
        if dst.exists() and src.samefile(dst):
            self.__show_error(_("Source and destination are identical!"))
            return None

        # Copy file
        target = None
        try:
            # Rename if possible; across file systems or drives it fails, so
            # the file is copied and deleted then
            if move:
                with contextlib.suppress(OSError):
                    src.replace(dst)
                    self.__set_progress(dst.stat().st_size)
                    return True

            # Unreadable files must fail before anything is written
            try:
                src.open("rb").close()
            except OSError as err:
                self.__show_error(str(err))
                return None

            # The old file is kept until the copy is complete
            is_old = dst.exists(follow_symlinks=False)
            target = self.__build_temp_name(dst.parent) if is_old else dst

            # Open files to copy
            with src.open("rb") as fsrc, target.open("wb") as fdst:
                while True:
                    buf = fsrc.read(64 * 1024)
                    if not buf:
                        break
                    fdst.write(buf)
                    self.__set_progress(len(buf))  # progress

            # Copy file attributes from src to dst
            shutil.copystat(src, target)
            if IS_WINNT:
                attr = win32file.GetFileAttributesW(str(src))
                win32file.SetFileAttributesW(str(target), attr)
            if is_old:
                if IS_WINNT:  # a read-only file can't be replaced
                    win32file.SetFileAttributesW(str(dst), 0)
                target.replace(dst)
            # If should move, delete src
            if move:
                self.__del_old_file(src, True)
            return True

        except ProcessBreakError:
            if target:  # else it is already moved
                self.__del_old_file(target, True)

        except COPY_ERRORS as err:
            self.__show_error(str(err))
            if target:
                self.__del_old_file(target, True)

    # ========== #

    def break_process(self, evt: wx.Event) -> None:
        """Stop the process; the user is asked to confirm."""
        if self.copy_process_isrun:
            self.stop = True
        else:
            self.close_dialog()

    def move(self, objects: Iterable[StrPath], folder: StrPath) -> list[Path]:
        """Move the files and folders into ``folder``; return the new paths."""
        return self.copy(objects, folder, move=True)

    def copy(
        self, objects: Iterable[StrPath], folder: StrPath, move: bool = False
    ) -> list[Path]:
        """Copy the files and folders into ``folder``, or move them.

        Links to folders are copied as links. Return the new paths.
        """
        self.Update()
        self.replstate = wx.ID_NO

        newobjects, paths, total_size = self.__search_paths(
            objects, Path(folder), move
        )
        self.__set_progress(maxval=total_size)
        dirs: list[Path] = []
        try:
            for src, dst in paths:
                # Copy new link
                if is_kept_link(src):
                    if not self.__check_overwrite(src, dst):
                        if self.replstate == wx.ID_CANCEL:
                            break
                        continue
                    self.__set_copy_info(src, dst)
                    if not self.__copy_link(src, dst, move):
                        break
                # Copy new directory
                elif src.is_dir():
                    dirs.append(src)
                    dst.mkdir(parents=True, exist_ok=True)
                # Copy new file
                elif src.is_file():
                    # Test existence
                    if not self.__check_overwrite(src, dst):
                        if self.replstate == wx.ID_CANCEL:
                            break
                        continue
                    # Copy
                    self.__set_copy_info(src, dst)
                    if not self.__copy_file(src, dst, move):
                        break

        except ProcessBreakError:
            pass  # stopped while skipping a file
        except COPY_ERRORS as err:
            self.__show_error(str(err))

        # Remove empty directories
        if move and dirs:
            dirs.reverse()
            for dname in dirs:
                with contextlib.suppress(Exception):
                    dname.rmdir()
        self.__set_progress(reset=True)
        return newobjects

    def close_dialog(self) -> None:
        """Close the dialog."""
        if self:
            self.Destroy()
