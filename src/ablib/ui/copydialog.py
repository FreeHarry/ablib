"""Copy or move files with a progress dialog."""

import contextlib
import os
import shutil
import stat
import time
from collections.abc import Iterable
from pathlib import Path

import wx

from ablib import ospath, progressbar
from ablib.etc import ProcessBreakError, StrPath, _  # init gettext translation
from ablib.img.wxbmp import BitmapPanel
from ablib.ui import repldialog, scaling, top_window

if os.name == "nt":
    import win32file  # ty: ignore[import-not-found] - pywin32 has no stubs

    IS_WINNT = True
else:
    IS_WINNT = False


# ============================================================================ #


class CopyDialog(wx.Dialog):
    # Shared by all dialogs, like the former mutable default argument
    _last_copy_info: tuple[Path, Path] | None = None

    def __init__(
        self, parent: wx.Window | None, title: str, message: str = ""
    ) -> None:
        """Create the copy dialog.

        :param parent: Parent window.
        :param title: Dialog title.
        :param message: Message shown next to the copy icon.
        """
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

    def __search_paths(
        self, objects: Iterable[StrPath], dst: Path, move: bool
    ) -> tuple[list[Path], list[tuple[Path, Path]], int]:
        """Search the paths (folders or files) to copy.

        Return a tuple of the new object names, all found folders and files
        and the total size of the found objects.

        :param objects: Objects to copy (list of folders and files).
        :param dst: Destination folder to copy the objects into.
        :param move: Move the objects instead of copying them.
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
                    dlg = wx.MessageDialog(
                        self, msg, _("Error"), wx.OK | wx.ICON_ERROR
                    )
                    dlg.ShowModal()
                    return [], [], 0

                newobj = self.__build_new_name(obj)
            # Add newname of copyobject to source list
            srcobj.append(newobj or ospath.fnform(obj, src, dst, repl))

            # Search directory
            if obj.is_dir():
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
                        with contextlib.suppress(Exception):
                            size += f.stat().st_size
                        newf = ospath.fnform(f, src, dst, repl)
                        # Create new name, if obj exists and srcdir is dstdir
                        if newf.exists() and newobj:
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
        """Build a new name for an existing folder or file.

        :param name: Object to verify.
        """
        stem, ext = name.name, ""
        if name.is_file():
            stem, ext = name.stem, name.suffix
        c = 2
        while True:
            newname = name.with_name(f"{stem} ({c}){ext}")
            c += 1
            if not newname.exists():
                return newname

    def __del_old_file(
        self, name: StrPath, ignore_error: bool = False
    ) -> bool | None:
        """Delete a file.

        :param name: Name of the file.
        :param ignore_error: Ignore errors, else raise them.
        """
        try:
            path = Path(name)
            if path.exists():
                if IS_WINNT:
                    win32file.SetFileAttributesW(str(path), 0)
                else:
                    path.chmod(stat.S_IWRITE)
                path.unlink()
        except Exception:
            if not ignore_error:
                raise
            return None
        return True

    def __set_copy_info(self, src: Path, dst: Path) -> None:
        """Set the info in the copy dialog.

        :param src: Source file.
        :param dst: Destination file.
        """
        srcdir, dstdir, base = src.parent, dst.parent, dst.name
        self.text2.SetLabel(base)
        if CopyDialog._last_copy_info != (srcdir, dstdir):
            folder1 = srcdir.name or str(srcdir)
            folder2 = dstdir.name or str(dstdir)
            msg = _('From "{src}" to "{dst}"').format(src=folder1, dst=folder2)
            self.text3.SetLabel(msg)
            CopyDialog._last_copy_info = (srcdir, dstdir)

    def __set_progress(
        self, curval: float = 0, maxval: float = 0, reset: bool = False
    ) -> None:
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
                dlg = wx.MessageDialog(
                    self,
                    _("Really break process?"),
                    _("Break process"),
                    wx.YES_NO | wx.ICON_INFORMATION,
                )
                if dlg.ShowModal() == wx.ID_YES:
                    raise ProcessBreakError("user termination!")
                else:
                    self.stop = False

            if self.progressbar.set(curval):
                # Show current size to totalsize if progress was updated
                totalsize = ospath.mb(self.progressbar.mval, 2)
                cursize = ospath.mb(curval, 2)
                percent = self.progressbar.pval
                msg = _("{size} from {tsize} ({percent}%)").format(
                    size=cursize, tsize=totalsize, percent=percent
                )
                self.text4.SetLabel(msg)

    def __check_overwrite(self, src: Path, dst: Path) -> bool | None:
        """Test whether the file exists; ask to overwrite it.

        :param src: Source file.
        :param dst: Destination file.
        """
        # Test, to show replace dialog
        if self.replstate == wx.ID_YESTOALL:
            return True
        elif self.replstate == wx.ID_NOTOALL:
            self.__set_progress(src.stat().st_size)  # progress
            return
        # Test existence of path
        if dst.exists():
            # Message
            src_date = time.strftime(
                "%d.%m.%Y %H:%M", time.localtime(src.stat().st_mtime)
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
                srcsize=ospath.kb(src),
                srcdate=src_date,
            )

            # Show dialog
            dlg = repldialog.ReplDialog(self, _("Replace file?"), msg=msg)
            self.replstate = dlg.ShowModal()
            dlg.Destroy()
            self.Update()
            if self.replstate in (wx.ID_NO, wx.ID_NOTOALL):
                self.__set_progress(src.stat().st_size)  # progress
                return
            elif self.replstate == wx.ID_CANCEL:
                return
        return True

    def __copy_file(
        self, src: Path, dst: Path, move: bool = False
    ) -> bool | None:
        """Copy file src to dst.

        :param src: Source file name.
        :param dst: Destination file name.
        :param move: Move src instead of copying it.
        """
        # Copy file
        try:
            # Reset dst file attribute
            self.__del_old_file(dst)

            # Rename if possible; across file systems or drives it fails, so
            # the file is copied and deleted then
            if move:
                with contextlib.suppress(OSError):
                    src.rename(dst)
                    self.__set_progress(dst.stat().st_size)
                    return True

            # Open files to copy
            with src.open("rb") as fsrc, dst.open("wb") as fdst:
                while True:
                    buf = fsrc.read(64 * 1024)
                    if not buf:
                        break
                    fdst.write(buf)
                    self.__set_progress(len(buf))  # progress

            # Copy file attributes from src to dst
            shutil.copystat(src, dst)
            if IS_WINNT:
                attr = win32file.GetFileAttributesW(str(src))
                win32file.SetFileAttributesW(str(dst), attr)
            # If should move, delete src
            if move:
                self.__del_old_file(src, True)
            return True

        except ProcessBreakError:
            if not move:
                self.__del_old_file(dst, True)  # delete defect file, if exist

        except Exception as err:  # noqa: BLE001 - shown to the user
            dlg = wx.MessageDialog(
                self, str(err), _("Error"), wx.OK | wx.ICON_ERROR
            )
            dlg.ShowModal()
            if not move:
                self.__del_old_file(dst, True)  # delete defect file, if exist

    # ========== #

    def break_process(self, evt: wx.Event) -> None:
        """Break process by user."""
        if self.copy_process_isrun:
            self.stop = True
        else:
            self.close_dialog()

    def move(self, objects: Iterable[StrPath], folder: StrPath) -> list[Path]:
        """Start the process and move all objects to the folder.

        :param objects: List of folder or file objects.
        :param folder: Destination folder.
        """
        return self.copy(objects, folder, move=True)

    def copy(
        self, objects: Iterable[StrPath], folder: StrPath, move: bool = False
    ) -> list[Path]:
        """Start the process and copy or move all objects to the folder.

        :param objects: List of folder or file objects.
        :param folder: Destination folder.
        :param move: Move the objects instead of copying them.
        :return: The new paths of the objects.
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
                # Copy new directory
                if src.is_dir():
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

        except Exception as err:  # noqa: BLE001 - shown to the user
            dlg = wx.MessageDialog(
                self, str(err), _("Error"), wx.OK | wx.ICON_ERROR
            )
            dlg.ShowModal()

        # Remove empty directories
        if move and dirs:
            dirs.reverse()
            for dname in dirs:
                with contextlib.suppress(Exception):
                    dname.rmdir()
        self.__set_progress(reset=True)
        return newobjects

    def close_dialog(self) -> None:
        """Close copy file dialog."""
        if self:
            self.Destroy()
