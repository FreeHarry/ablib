# ============================================================================ #
# Author and Copyright © 2003-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Image library builder.

This script collects the images inside a project and builds an image library
stored in a python file.

It needs a config file as first argument, which contains the controlling
options. See `ablib.buildimglib.build_image_db_from_cfg` about the specification
of this config file.
"""

import sys

import ablib.buildimglib


def build(fname):
    """Run build of image library."""
    ablib.buildimglib.build_image_db_from_cfg(fname)


def launch():
    """Run as cli-tool."""
    argv = sys.argv[1:]
    if len(argv) != 1:
        print("To less/much arguments. Give me a single config file!")
    else:
        build(argv[1])


# ============================================================================ #

if __name__ == "__main__":
    launch()
