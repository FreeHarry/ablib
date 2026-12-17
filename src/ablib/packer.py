"""Zip files with progress callbacks and a settable compression level."""

# Modules
import contextlib
import os
import time
import zipfile
import zlib
from pathlib import Path

from ablib.etc import ProcessBreak

# Specific filename forming. We import it for offering it inside this module.
from ablib.ospath import fnform  # noqa: F401

IS_WINNT = os.name == "nt"


# ============================================================================ #


class IOAgent:
    """IO agent that acts as a file object with a callback.

    The arguments after the callback are those of `Path.open`, the first one
    being the path.
    """

    def __init__(self, callback, path, *args, **kwargs):
        self.__callback = callback
        self.__path = Path(path)
        self.__args = args
        self.__kwargs = kwargs

    def __enter__(self):
        self.__file_obj = self.__path.open(*self.__args, **self.__kwargs)
        return self

    def __exit__(self, *args):
        self.__file_obj.close()

    def __getattr__(self, attr):
        return getattr(self.__file_obj, attr)

    def __iter__(self):
        return iter(self.__file_obj)

    def write(self, data):
        if data:
            self.__file_obj.write(data)
            if self.__callback:
                self.__callback(len(data))

    def read(self, size=-1):
        data = self.__file_obj.read(size)
        if self.__callback:
            self.__callback(len(data))
        return data


# ============================================================================ #


class ZipFile(zipfile.ZipFile):
    """Extension to the default Python zipfile module.

    It adds a settable compression level and (de)compression with a callback
    function.
    """

    def __init__(self, file, mode="r", compr_level=7, allow_zip64=True):
        """Open the zip file.

        :param file: Same as in module zipfile.
        :param mode: Same as in module zipfile.
        :param compr_level: 0-9; 0 is fast, 9 is maximal.
        :param allow_zip64: Same as in module zipfile.
        """
        compr_method = self.__set_compression_level(compr_level)
        super().__init__(file, mode, compr_method, allow_zip64)

    def __set_compression_level(self, level):
        """Set the level for zip compression.

        :param level: Compression level 0-9; 0 is low, 9 is high.
        """
        zlib.Z_DEFAULT_COMPRESSION = level
        if level > 0 and level < 10:
            return zipfile.ZIP_DEFLATED
        elif level == 0:
            return zipfile.ZIP_STORED
        else:
            raise ValueError("compression level must be between 0-9")

    # ========== #

    def get_archive_comment(self, encoding="utf-8"):
        """Return the comment of the zip archive.

        :param encoding: Default is utf-8.
        """
        return self.comment.decode(encoding)

    def set_archive_comment(self, comment, encoding="utf-8"):
        """Set the comment of the zip archive.

        :param comment: Comment to set.
        :param encoding: Default is utf-8.
        """
        self.comment = comment.encode(encoding)

    def zip(
        self,
        filename,
        arcmember=None,
        callback=None,
        store_winnt_file_attrs=False,
    ):
        """Put the bytes from a file into the archive.

        :param filename: File or dir name.
        :param arcmember: Name or zinfo object.
        :param callback: Function with one argument, called as
            callback(value=bufsize); default is None.
        :param store_winnt_file_attrs: Store the Windows file attributes as
            external_attr in the archive; ignored on POSIX platforms.
        """
        # Make sure we have an info object
        if isinstance(arcmember, zipfile.ZipInfo):
            zinfo = arcmember
        else:
            try:
                zinfo = zipfile.ZipInfo.from_file(filename, arcmember)
                zinfo.compress_type = self.compression
            except OSError as err:
                if err.errno == 22:
                    err.strerror = f"{err.strerror} (probably file time)"
                    err.filename = filename
                    raise err

        # Store special file attributes for windows nt
        if store_winnt_file_attrs and IS_WINNT:
            zinfo.external_attr = os.lstat(filename).st_file_attributes

        # If filename is a directory, add it and return
        if zinfo.is_dir():
            with self.open(zinfo, mode="w") as zwf:
                pass  # directory has no content!
            return True

        # Write data from filesystem to zipfile
        try:
            with (
                self.open(zinfo, mode="w") as zwf,
                IOAgent(callback, filename, "rb") as f,
            ):
                while True:
                    buf = f.read(64 * 1024)
                    if not buf:
                        break
                    zwf.write(buf)
        except ProcessBreak:
            return
        return True

    def unzip(
        self, arcmember, filename, callback=None, pwd=None, restore_mdate=False
    ):
        """Extract the archive member.

        :param arcmember: Name or zinfo object.
        :param filename: Resulting file name, or dir name if arcmember is a
            directory.
        :param callback: Function with one argument, called as
            callback(value=bufsize); default is None.
        :param pwd: Password for encrypted files.
        :param restore_mdate: Restore the member's file date.
        """
        # Make sure we have an info object
        if isinstance(arcmember, zipfile.ZipInfo):
            zinfo = arcmember
        else:
            zinfo = self.getinfo(arcmember)

        filename = Path(filename)
        # If filename is a directory, create it and return
        if zinfo.is_dir():
            filename.mkdir(parents=True, exist_ok=True)
            return True

        # Create necessary directory tree for file writing
        filename.parent.mkdir(parents=True, exist_ok=True)

        # Remove an existing file before rewriting
        filename.unlink(missing_ok=True)

        # Write data from zipfile to filesystem
        try:
            with (
                self.open(zinfo, mode="r", pwd=pwd) as zef,
                IOAgent(callback, filename, "wb") as f,
            ):
                while True:
                    buf = zef.read(64 * 1024)
                    if not buf:
                        break
                    f.write(buf)
        except ProcessBreak:
            with contextlib.suppress(Exception):
                filename.unlink()
            return

        # Restore the original file date
        if restore_mdate:
            mtime = time.mktime((*zinfo.date_time, -1, -1, -1))
            os.utime(filename, (time.time(), mtime))
        return True
