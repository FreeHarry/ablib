"""Configuration of Sphinx."""

import importlib.metadata
import re
import sys
from pathlib import Path

from docutils import nodes
from pygments.lexer import RegexLexer, bygroups, include
from pygments.token import (
    Comment,
    Keyword,
    Name,
    Operator,
    Punctuation,
    String,
    Text,
    Whitespace,
)
from sphinx.application import Sphinx
from sphinx.environment import BuildEnvironment
from sphinx.errors import ConfigError
from sphinx.util import logging
from sphinx.util.docutils import SphinxDirective

from ablib import PKGNAME, VERSION

# ============================================================================ #
# Project

LICENSE = Path(__file__).resolve().parents[2] / "LICENSE.txt"


def read_copyright_years(path: Path) -> str:
    """Return the years of the copyright line, e.g. "2004-2027".

    Raise :exc:`~sphinx.errors.ConfigError` if they can't be read.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        raise ConfigError(f"Can't read the licence: {err}") from err
    years = re.findall(r"^Copyright © (\d{4}(?:-\d{4})?) ", text, re.M)
    if len(years) != 1:
        raise ConfigError(
            f"{path} must have exactly one line like 'Copyright © 2004-2027 "
            f"Name', found {len(years)}!"
        )
    return years[0]


project = PKGNAME
author = importlib.metadata.metadata(PKGNAME)["Author"]
copyright = f"{read_copyright_years(LICENSE)} {author}"
version = release = VERSION

# ============================================================================ #
# General

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.intersphinx",
    "sphinx.ext.viewcode",
    "sphinx_copybutton",
]
templates_path = ["templates"]
smartquotes = False
suppress_warnings = ["myst.header"]
pygments_style = "default"
pygments_dark_style = "monokai"

# ============================================================================ #
# HTML

html_theme = "furo"
html_title = f"{PKGNAME} {VERSION}"
html_static_path = ["static"]
html_css_files = ["furo-custom.css"]

# ============================================================================ #
# Extensions

autodoc_class_signature = "separated"
# Values can hold data of the build machine, e.g. paths
autodoc_default_options = {"no-value": True}
autodoc_member_order = "bysource"
autodoc_typehints = "description"
if sys.platform != "win32":
    # Makes the Windows-only modules importable
    autodoc_mock_imports = [
        "pythoncom",
        "pywintypes",
        "win32api",
        "win32clipboard",
        "win32com",
        "win32file",
        "win32gui",
        "win32wnet",
        "winreg",
    ]
intersphinx_mapping = {"python": ("https://docs.python.org/3", None)}

# ============================================================================ #
# Screenshots: taken by 'dev/scripts/screenshots.py', named after the objects

THEMES = ["light", "dark"]
SCREENSHOTS = {
    path.stem.removesuffix("-light")
    for path in Path(__file__).parent.glob("images/ui/*-light.png")
}
_unused = set(SCREENSHOTS)


def screenshot_label(name: str) -> str:
    """Return the link target of the screenshot."""
    return "screenshot-" + name.lower().replace(".", "-")


def link_screenshot(
    app: Sphinx,
    what: str,
    name: str,
    obj: object,
    options: object,
    lines: list[str],
) -> None:
    """Append a link to the screenshot to the description of its object."""
    if name in SCREENSHOTS:
        lines += ["", f":ref:`Screenshot <{screenshot_label(name)}>`", ""]
        _unused.discard(name)


def report_unused(app: Sphinx, env: BuildEnvironment) -> list[str]:
    """Warn of screenshots without a documented object."""
    for name in sorted(_unused):
        logging.getLogger(__name__).warning("unused screenshot: %s", name)
    return []


class Screenshots(SphinxDirective):
    """A section for each screenshot with a link to the described object."""

    def run(self) -> list[nodes.Node]:
        """Return the sections, sorted by title."""
        sections = {}
        for name in SCREENSHOTS:
            _package, module, title = name.rsplit(".", 2)
            if title.islower():  # functions are unclear without their module
                title = f"{module}.{title}"
            lines = [f".. _{screenshot_label(name)}:", ""]
            lines += [title, "=" * len(title), "", f":py:obj:`{name}`", ""]
            for theme in THEMES:  # the page shows the image of its theme
                lines += [
                    f".. image:: /images/ui/{name}-{theme}.png",
                    f"   :class: screenshot only-{theme}",
                    f"   :alt: Screenshot of {title}",
                    "",
                ]
            sections[title.lower()] = lines
        text = "\n".join(
            line for title in sorted(sections) for line in sections[title]
        )
        return self.parse_text_to_nodes(text, allow_section_headings=True)


# Rules of Inno Setup scripts without Pascal code
INNO_SETUP_TOKENS = {
    "root": [
        (r"\s+", Whitespace),
        (r";.*", Comment.Single),
        (r"\[\w+\]", Keyword),
        (r"(#error)(.*)", bygroups(Keyword.Namespace, String)),
        (
            r"(#define)(\s+)(\w+)",
            bygroups(Keyword.Namespace, Whitespace, Name.Constant),
            "expression",
        ),
        (r"#\w+", Keyword.Namespace, "expression"),
        (r"(\w+)(=)", bygroups(Name.Attribute, Operator), "value"),
    ],
    "value": [
        (r"\n", Whitespace, "#pop"),
        (r"\{#", String.Interpol, "inline"),
        (r"\{\w+\}", Name.Builtin),
        (r"[^{\n]+|\{", Text),
    ],
    "inline": [
        (r"\}", String.Interpol, "#pop"),
        include("operands"),
    ],
    "expression": [
        (r"\n", Whitespace, "#pop"),
        include("operands"),
    ],
    "operands": [
        (r"[^\S\n]+", Whitespace),
        (r"\"[^\"\n]*\"|'[^'\n]*'", String),
        (r"\w+(?=\()", Name.Function),
        (r"\w+", Name.Constant),
        (r"[(),]", Punctuation),
        (r"[-+*/!=<>&|?:]+", Operator),
    ],
}


class InnoSetupLexer(RegexLexer):
    """Highlight Inno Setup scripts, which Pygments doesn't support."""

    name = "Inno Setup"
    tokens = INNO_SETUP_TOKENS


def setup(app: Sphinx) -> None:
    """Register the extensions of this file."""
    app.add_lexer("iss", InnoSetupLexer)
    app.add_directive("screenshots", Screenshots)
    app.connect("autodoc-process-docstring", link_screenshot)
    app.connect("env-updated", report_unused)
