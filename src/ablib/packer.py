# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
A python packer extension to handle zipfiles with callback functionality and
support the setting of the compress level.
"""

# Moduls
import os
import time
import zipfile
import zlib

# Specific filename forming. We import it for offering it inside this module.
from ablib.ospath import fnform  # noqa: F401

IS_WINNT = os.name == "nt"
if IS_WINNT:
    import win32file


# ============================================================================ #


class IOAgent:
    """
    Special IO agent, that acts as a file object with callback functionality.
    """

    def __init__(self, callback, *args, **kwargs):
        self.__callback = callback
        self.__args = args
        self.__kwargs = kwargs

    def __enter__(self):
        self.__file_obj = open(*self.__args, **self.__kwargs)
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


class ProcessBreak(Exception):
    """Use it to breaks a current compress or decompress process"""

    pass


class ZipFile(zipfile.ZipFile):
    """
    Extension to the default python zipfile modul.
    Adds possibility to
        - change compression level
        - allow (de)compressing with a callback function
    """

    def __init__(self, file, mode="r", compr_level=7, allow_zip64=True):
        """
        file = the same as in module zipfile
        mode = the same as in module zipfile
        compr_level = 0-9 available -> 0=fast, 9=maximal
        allow_zip64 = the same as in module zipfile
        """
        compr_method = self.__set_compression_level(compr_level)
        super().__init__(file, mode, compr_method, allow_zip64)

    def __set_compression_level(self, level):
        """
        Set the level for zip compression.
        level = The level of compression (possible 0-9).
                0 is low compression, 9 is high compression
        """
        zlib.Z_DEFAULT_COMPRESSION = level
        if level > 0 and level < 10:
            return zipfile.ZIP_DEFLATED
        elif level == 0:
            return zipfile.ZIP_STORED
        else:
            raise ValueError("compression level must be beetween 0-9")

    # ========== #

    def get_archive_comment(self, encoding="utf-8"):
        """
        Get the comment of ziparchive.
        encoding = default is utf-8
        """
        return self.comment.decode(encoding)

    def set_archive_comment(self, comment, encoding="utf-8"):
        """
        Set the comment of ziparchive.
        comment = The comment you want set
        encoding = default is utf-8
        """
        self.comment = comment.encode(encoding)

    def zip(
        self,
        filename,
        arcmember=None,
        callback=None,
        store_winnt_file_attrs=False,
    ):
        """
        Put the bytes from file to the archive.
        filename = the filename or dirname
        arcmember = name or zinfo object
        callback = expects a callback function with one argument
                   callback => callback(value=bufsize)
                   Default is None
        store_winnt_file_attrs = if True, store the file attributes for winnt
                                 as external_attr inside the archive. It is
                                 ignored on posix platforms.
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
                    err.strerror += " (probably file time)"
                    err.filename = filename
                    raise err

        # Store special file attributes for windows nt
        if store_winnt_file_attrs and IS_WINNT:
            zinfo.external_attr = win32file.GetFileAttributesW(filename)

        # If filename is a directory, add it and return
        if zinfo.is_dir():
            with self.open(zinfo, mode="w") as zwf:
                pass  # directory has no content!
            return True

        # Write data from filesystem to zipfile
        try:
            with self.open(zinfo, mode="w") as zwf:
                with IOAgent(callback, filename, "rb") as f:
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
        """
        Unzip/extract the archive member.
        arcmember = name or zinfo object
        filename = the resulting filename or dirname if arcmember is a
                   directory
        callback = expects a callback function with one argument
                   callback => callback(value=bufsize)
                   Default is None
        pwd = password used for encrypted files
        restore_mdate = if True, restore the membes file date
        """
        # Make sure we have an info object
        if isinstance(arcmember, zipfile.ZipInfo):
            zinfo = arcmember
        else:
            zinfo = self.getinfo(arcmember)

        # If filename is a directory, create it and return
        if zinfo.is_dir():
            if not os.path.isdir(filename):
                os.makedirs(filename)
            return True

        # Create necessary directory tree for file writing
        fdir = os.path.dirname(filename)
        if fdir and not os.path.exists(fdir):
            os.makedirs(fdir)

        # Remove an existing file before rewriting
        if os.path.exists(filename):
            os.remove(filename)

        # Write data from zipfile to filesystem
        try:
            with self.open(zinfo, mode="r", pwd=pwd) as zef:
                with IOAgent(callback, filename, "wb") as f:
                    while True:
                        buf = zef.read(64 * 1024)
                        if not buf:
                            break
                        f.write(buf)
        except ProcessBreak:
            try:
                os.remove(filename)
            except Exception:
                pass
            return

        # Restore the original file date
        if restore_mdate:
            mtime = time.mktime(zinfo.date_time + (-1, -1, -1))
            os.utime(filename, (time.time(), mtime))
        return True
