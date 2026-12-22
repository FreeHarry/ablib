"""Zip files with progress callbacks and a settable compression level."""

# Modules
import contextlib
import os
import time
import zipfile
import zlib
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import IO, Any, Literal, Self, cast

from ablib.etc import ProcessBreakError, StrPath

# Specific filename forming. We import it for offering it inside this module.
from ablib.ospath import fnform  # noqa: F401

IS_WINNT = os.name == "nt"

# Called with the number of bytes read or written
type Callback = Callable[[int], object]


# ============================================================================ #


class IOAgent:
    """File object that calls ``callback`` with the size of each read or write.

    The other arguments are the path and those of :meth:`pathlib.Path.open`.
    """

    def __init__(
        self,
        callback: Callback | None,
        path: StrPath,
        mode: str = "r",
        buffering: int = -1,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> None:
        self.__callback = callback
        self.__path = Path(path)
        self.__args = (mode, buffering, encoding, errors, newline)

    def __enter__(self) -> Self:
        self.__file_obj: IO[Any] = self.__path.open(*self.__args)
        return self

    def __exit__(self, *args: object) -> None:
        self.__file_obj.close()

    # Proxies any attribute of the open file, like IO[Any] does
    def __getattr__(self, attr: str) -> Any:  # noqa: ANN401
        return getattr(self.__file_obj, attr)

    def __iter__(self) -> Iterator[Any]:
        return iter(self.__file_obj)

    def write(self, data: bytes | str) -> None:
        """Write the data and report its size."""
        if data:
            self.__file_obj.write(data)
            if self.__callback:
                self.__callback(len(data))

    def read(self, size: int = -1) -> bytes | str:
        """Return the read data and report its size."""
        data = self.__file_obj.read(size)
        if self.__callback:
            self.__callback(len(data))
        return data


# ============================================================================ #


class ZipFile(zipfile.ZipFile):
    """Zip file with a compression level and progress callbacks."""

    def __init__(
        self,
        file: StrPath | IO[bytes],
        mode: Literal["r", "w", "x", "a"] = "r",
        compr_level: int = 7,
        allow_zip64: bool = True,
    ) -> None:
        """Open the zip file.

        ``compr_level`` ranges from 0 (stored uncompressed) over 1 (fast) to 9
        (best) and applies to the whole process; another value raises a
        :exc:`ValueError`. The other arguments are those of
        :class:`zipfile.ZipFile`.
        """
        compr_method = self.__set_compression_level(compr_level)
        super().__init__(file, mode, compr_method, allow_zip64)

    def __set_compression_level(self, level: int) -> int:
        """Set the compression level process-wide; return the zip method.

        Raise :exc:`ValueError` if ``level`` isn't in the range 0-9.
        """
        # zipfile reads this constant when it compresses; it isn't Final
        zlib.Z_DEFAULT_COMPRESSION = level  # ty: ignore[invalid-assignment]
        if level > 0 and level < 10:
            return zipfile.ZIP_DEFLATED
        elif level == 0:
            return zipfile.ZIP_STORED
        else:
            raise ValueError("compression level must be between 0-9")

    # ========== #

    def get_archive_comment(self, encoding: str = "utf-8") -> str:
        """Return the comment of the zip archive."""
        return self.comment.decode(encoding)

    def set_archive_comment(
        self, comment: str, encoding: str = "utf-8"
    ) -> None:
        """Set the comment of the zip archive."""
        self.comment = comment.encode(encoding)

    def zip(
        self,
        filename: StrPath,
        arcmember: str | zipfile.ZipInfo | None = None,
        callback: Callback | None = None,
        store_winnt_file_attrs: bool = False,
    ) -> bool | None:
        """Add a file or directory to the archive; return `True` on success.

        :param filename: Path of the file or directory.
        :param arcmember: Name or zinfo object of the member; `None` uses
            ``filename``.
        :param callback: Function called with the number of bytes read; if it
            raises :exc:`~ablib.etc.ProcessBreakError`, the method stops and
            returns `None`.
        :param store_winnt_file_attrs: Store the Windows file attributes as
            external attributes of the member; ignored on POSIX platforms.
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
                raise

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
                    # Opened binary
                    buf = cast("bytes", f.read(64 * 1024))
                    if not buf:
                        break
                    zwf.write(buf)
        except ProcessBreakError:
            return
        return True

    def unzip(
        self,
        arcmember: str | zipfile.ZipInfo,
        filename: StrPath,
        callback: Callback | None = None,
        pwd: bytes | None = None,
        restore_mdate: bool = False,
    ) -> bool | None:
        """Extract a member of the archive; return `True` on success.

        An existing file is replaced; missing directories are created.

        :param arcmember: Name or zinfo object of the member.
        :param filename: Path of the resulting file or directory.
        :param callback: Function called with the number of bytes written; if it
            raises :exc:`~ablib.etc.ProcessBreakError`, the file is removed and
            the method returns `None`.
        :param pwd: Password for encrypted files.
        :param restore_mdate: Restore the modification date of the file.
        """
        # Make sure we have an info object
        if isinstance(arcmember, zipfile.ZipInfo):
            zinfo = arcmember
        else:
            zinfo = self.getinfo(arcmember)

        path = Path(filename)
        # If filename is a directory, create it and return
        if zinfo.is_dir():
            path.mkdir(parents=True, exist_ok=True)
            return True

        # Create necessary directory tree for file writing
        path.parent.mkdir(parents=True, exist_ok=True)

        # Remove an existing file before rewriting
        path.unlink(missing_ok=True)

        # Write data from zipfile to filesystem
        try:
            with (
                self.open(zinfo, mode="r", pwd=pwd) as zef,
                IOAgent(callback, path, "wb") as f,
            ):
                while True:
                    buf = zef.read(64 * 1024)
                    if not buf:
                        break
                    f.write(buf)
        except ProcessBreakError:
            with contextlib.suppress(Exception):
                path.unlink()
            return

        # Restore the original file date
        if restore_mdate:
            mtime = time.mktime((*zinfo.date_time, -1, -1, -1))
            os.utime(path, (time.time(), mtime))
        return True
