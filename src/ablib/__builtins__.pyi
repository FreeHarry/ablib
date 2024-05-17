# ============================================================================ #
# Author and Copyright © 2023-2024 Harald Hanöfner
# MIT License
#
# Offer the ability to add new symbols to builtins by simply adding this type
# stub file named __builtins__.pyi locally. See ...
# - https://github.com/microsoft/pylance-release/issues/1383
# - https://github.com/microsoft/pylance-release/issues/2103
# - https://peps.python.org/pep-0484/#stub-files
#
# This allows e.g. Pylance recognizing auto-installed functions by gettext
# module.
#
# ============================================================================ #

def _(message: str, /) -> str: ...
def ngettext(singular: str, plural: str, n: int, /) -> str: ...
def pgettext(context: str, message: str, /) -> str: ...
