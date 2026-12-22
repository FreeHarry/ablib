"""Build an image library from the images of a project.

The library is a Python file with embedded images. The only argument is the
config file, described at :func:`ablib.img.embed.build_image_db_from_cfg`.
"""

import sys

from ablib.etc import StrPath
from ablib.img import embed


def build(fname: StrPath) -> None:
    """Build the image library as set in the config file."""
    embed.build_image_db_from_cfg(fname)


def launch() -> None:
    """Run as command line tool."""
    argv = sys.argv[1:]
    if len(argv) != 1:
        print("To less/much arguments. Give me a single config file!")
    else:
        build(argv[0])


# ============================================================================ #

if __name__ == "__main__":
    launch()
