"""Build an image library from the images of a project.

The library is a Python file with embedded images. The only argument is the
config file, described at :func:`ablib.imgembed.build_image_db_from_cfg`.
"""

import argparse
from pathlib import Path

from ablib import imgembed
from ablib.etc import StrPath


def build(fname: StrPath) -> None:
    """Build the image library as set in the config file."""
    imgembed.build_image_db_from_cfg(fname)


def launch() -> None:
    """Run as command line tool."""
    parser = argparse.ArgumentParser(
        prog=Path(__file__).stem,
        description="Build an image library from the images of a project.",
    )
    parser.add_argument("config", help="config file of the image library")
    args = parser.parse_args()
    if not Path(args.config).is_file():
        parser.error(f"The config file '{args.config}' doesn't exist!")
    build(args.config)


# ============================================================================ #

if __name__ == "__main__":
    launch()
