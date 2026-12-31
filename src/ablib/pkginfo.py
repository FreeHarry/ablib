"""Handle versions and dates of packages."""

import datetime
from typing import Self

# The versions are handled by 'packaging' (PEP 440); offered here for the
# applications, which compare their config versions.
from packaging.version import VERSION_PATTERN, InvalidVersion, Version

__all__ = [
    "VERSION_PATTERN",
    "Date",
    "InvalidVersion",
    "Version",
]

# ============================================================================ #


class Date(datetime.date):
    """Date that can be created from a string like "YYYY-MM-DD"."""

    def __new__(cls, datestr: str | int, *args: int) -> Self:
        """Accept the arguments of :class:`datetime.date`, too."""
        if isinstance(datestr, str):
            return super().__new__(cls, *map(int, datestr.split("-")))
        # Used by date itself, e.g. for arithmetic, today() and unpickling
        return super().__new__(cls, datestr, *args)
