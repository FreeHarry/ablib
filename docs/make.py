"""Build the documentation with Sphinx; warnings are errors.

Run ``uv run --extra gui docs/make.py [BUILDER]``. The builder defaults to
'html'; 'help' lists all builders and 'clean' removes the output, as each build
does first.
"""

import sys
from pathlib import Path

from sphinx.cmd.build import main

DOCS = Path(__file__).resolve().parent
OPTIONS = ["-a", "-E", "-W"]

# ============================================================================ #
# Building


def build(builder: str = "html") -> int:
    """Run ``builder`` and return its exit code."""
    folders = [str(DOCS / "source"), str(DOCS / "build")]
    if builder != "help" and (code := main(["-M", "clean", *folders])):
        return code
    return main(["-M", builder, *folders, *OPTIONS])


if __name__ == "__main__":
    sys.exit(build(*sys.argv[1:2]))
