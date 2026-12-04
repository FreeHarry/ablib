# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Copy or move files with a progress dialog.
"""

import os
import shutil
import stat
import time

import wx

from ablib import ospath, progressbar
from ablib.etc import _  # init gettext translation
from ablib.ui import repldialog, scaling

if os.name == "nt":
    import win32file

    IS_WINNT = True
else:
    IS_WINNT = False


# ============================================================================ #


class ProcessBreak(Exception):
    """Use it to breaks the current copy process."""

    pass


class CopyDialog(wx.Dialog):
    def __init__(self, parent, title, message=""):
        """
        parent = parent window
        title = dialog title
        message = message to shown by the copy icon
        """

        super().__init__(
            parent,
            -1,
            title,
            (-1, -1),
            size=(-1, -1),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.STAY_ON_TOP,
        )
        self.SetIcon(wx.GetApp().GetTopWindow().GetIcon())

        # Variables
        self.parent = parent
        self.stop = False
        self.copy_process_isrun = False
        self.replstate = wx.ID_NO

        # Bitmap
        self.bmp_panel = BitmapPanel(self)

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

    def __search_paths(self, objects, dst, move):
        """
        Search paths (folder or files) and return a tuple of new names
        of objects, all founded folder and files, total size of founded objects.
        objects = objects to copy (list of folder and files)
        dst = The destination folder, in which to copy the objects
        move = If True, objects will be move, not copy
        """
        srcobj = []
        dstobj = []
        size = 0
        if IS_WINNT:
            repl = (":", "")  # replace colons in src names on windows!
        else:
            repl = None
        for obj in objects:
            src = os.path.dirname(obj)
            newobj = False
            # Test, wether sourcedir is destination dir
            if ospath.samepath(src, dst):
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
            if os.path.isdir(obj):
                # Add first folder to destination list
                if newobj:
                    dstobj.append((obj, newobj))
                else:
                    dstobj.append((obj, ospath.fnform(obj, src, dst, repl)))

                # Iterate through all subfolder
                for root, dirs, files in os.walk(obj):
                    # Search folder
                    for d in dirs:
                        d = os.path.join(root, d)
                        newd = ospath.fnform(d, src, dst, repl)
                        # Create new name, if obj exists and srcdir is dstdir
                        if os.path.exists(newd) and newobj:
                            newd = d.replace(obj, newobj, 1)
                        # Add folder to destination list
                        dstobj.append((d, newd))

                    # Search files
                    for f in files:
                        f = os.path.join(root, f)
                        try:
                            size += os.path.getsize(f)
                        except Exception:
                            pass
                        newf = ospath.fnform(f, src, dst, repl)
                        # Create new name, if obj exists and srcdir is dstdir
                        if os.path.exists(newf) and newobj:
                            newf = f.replace(obj, newobj, 1)
                        # Add file to destination list
                        dstobj.append((f, newf))

            # Search file
            elif os.path.isfile(obj):
                f = obj
                size += os.path.getsize(f)
                newf = ospath.fnform(f, src, dst, repl)
                # Create new name, if obj exists and srcdir is dstdir
                if os.path.exists(newf) and newobj:
                    newf = newobj
                # Add file to destination list
                dstobj.append((f, newf))

        return srcobj, dstobj, size

    def __build_new_name(self, name):
        """
        Build a new name of existing folder or file.
        name = verifying object
        """
        ext = ""
        if os.path.isfile(name):
            name, ext = os.path.splitext(name)
        c = 2
        while True:
            newname = "{} ({}){}".format(name, c, ext)
            c += 1
            if not os.path.exists(newname):
                return newname

    def __del_old_file(self, name, ignore_error=False):
        """
        Delete a file.
        name = the name of file
        ignore_error = if True, error will be ignored, else error will be raised
        """
        if not ignore_error:
            if os.path.exists(name):
                if IS_WINNT:
                    win32file.SetFileAttributesW(name, 0)
                else:
                    os.chmod(name, stat.S_IWRITE)
                os.remove(name)
        else:
            try:
                if os.path.exists(name):
                    if IS_WINNT:
                        win32file.SetFileAttributesW(name, 0)
                    else:
                        os.chmod(name, stat.S_IWRITE)
                    os.remove(name)
            except Exception:
                return
        return True

    def __set_copy_info(self, src, dst, old=[None]):
        """
        Set infos in copy dialog.
        src = sourcefile
        dst = destination file
        """
        src = os.path.dirname(src)
        dst, base = os.path.split(dst)
        self.text2.SetLabel(base)
        if old[0] != (src, dst):
            folder1 = os.path.basename(src) or src
            folder2 = os.path.basename(dst) or dst
            msg = _('From "{src}" to "{dst}"').format(src=folder1, dst=folder2)
            self.text3.SetLabel(msg)
            old[0] = (src, dst)

    def __set_progress(self, curval=0, maxval=0, reset=False):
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
                    raise ProcessBreak("user termination!")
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

    def __check_overwrite(self, src, dst):
        """
        Test, whether file is existing. Ask to overwrite.
        src = sourcefile
        dst = destination file
        """
        # Test, to show replace dialog
        if self.replstate == wx.ID_YESTOALL:
            return True
        elif self.replstate == wx.ID_NOTOALL:
            self.__set_progress(os.path.getsize(src))  # progress
            return
        # Test existence of path
        if os.path.exists(dst):
            # Message
            src_date = time.strftime(
                "%d.%m.%Y %H:%M", time.localtime(os.path.getmtime(src))
            )
            dst_date = time.strftime(
                "%d.%m.%Y %H:%M", time.localtime(os.path.getmtime(dst))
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
                self.__set_progress(os.path.getsize(src))  # progress
                return
            elif self.replstate == wx.ID_CANCEL:
                return
        return True

    def __copy_file(self, src, dst, move=False):
        """
        Copy file src to dst.
        src = sourcefile (filename)
        dst = destination file (filename)
        move = If True, src will be move, not copy
        """
        # Copy file
        try:
            # Reset dst file attribute
            self.__del_old_file(dst)

            # Move files, if src and dst has same drive
            if move:
                if src[0].lower() == dst[0].lower():
                    os.rename(src, dst)
                    self.__set_progress(os.path.getsize(dst))
                    return True

            # Open files to copy
            with open(src, "rb") as fsrc:
                with open(dst, "wb") as fdst:
                    while True:
                        buf = fsrc.read(64 * 1024)
                        if not buf:
                            break
                        fdst.write(buf)
                        self.__set_progress(len(buf))  # progress

            # Copy file attributes from src to dst
            shutil.copystat(src, dst)
            if IS_WINNT:
                attr = win32file.GetFileAttributesW(src)
                win32file.SetFileAttributesW(dst, attr)
            # If should move, delete src
            if move:
                self.__del_old_file(src, True)
            return True

        except ProcessBreak:
            if not move:
                self.__del_old_file(dst, True)  # delete defect file, if exist

        except Exception as err:
            dlg = wx.MessageDialog(
                self, str(err), _("Error"), wx.OK | wx.ICON_ERROR
            )
            dlg.ShowModal()
            if not move:
                self.__del_old_file(dst, True)  # delete defect file, if exist

    # ========== #

    def break_process(self, evt):
        """Break process by user."""
        if self.copy_process_isrun:
            self.stop = True
        else:
            self.close_dialog()

    def move(self, objects, folder):
        """
        Start process and move all files in objects to folder.
        objects = list of folder or file objects
        folder = destination folder
        """
        return self.copy(objects, folder, move=True)

    def copy(self, objects, folder, move=False):
        """
        Start process and copy or move all files in objects to folder.
        objects = list of folder or file objects
        folder = destination folder
        move = If True, objects will be move, not copy
        """
        self.Update()
        self.replstate = wx.ID_NO
        folder = folder.rstrip(r"\/" if IS_WINNT else os.sep) + os.sep

        newobjects, paths, total_size = self.__search_paths(
            objects, folder, move
        )
        self.__set_progress(maxval=total_size)
        dirs = []
        try:
            for src, dst in paths:
                # Copy new directory
                if os.path.isdir(src):
                    dirs.append(src)
                    if not os.path.exists(dst):
                        os.makedirs(dst)
                # Copy new file
                elif os.path.isfile(src):
                    # Test existence
                    if not self.__check_overwrite(src, dst):
                        if self.replstate == wx.ID_CANCEL:
                            break
                        continue
                    # Copy
                    self.__set_copy_info(src, dst)
                    if not self.__copy_file(src, dst, move):
                        break

        except Exception as err:
            dlg = wx.MessageDialog(
                self, str(err), _("Error"), wx.OK | wx.ICON_ERROR
            )
            dlg.ShowModal()

        # Remove empty directorys
        if move and dirs:
            dirs.reverse()
            for dname in dirs:
                try:
                    os.rmdir(dname)
                except Exception:
                    pass
        self.__set_progress(reset=True)
        return newobjects

    def close_dialog(self):
        """Close copy file dialog."""
        if self:
            self.Destroy()


class BitmapPanel(wx.Panel):
    def __init__(self, parent):
        """Bitmap to show for copy process."""
        super().__init__(parent, -1)

        bmp = wx.ArtProvider.GetBitmap(
            wx.ART_COPY, wx.ART_OTHER, self.FromDIP(wx.Size(32, 32))
        )
        self.bmp1 = wx.StaticBitmap(
            self, -1, bmp, (-1, -1), (bmp.GetWidth(), bmp.GetHeight())
        )

        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.bmp1, 0, wx.EXPAND | wx.ALL, 3)
