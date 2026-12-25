"""Configuration of Sphinx."""

import importlib.metadata
import sys

from ablib import PKGNAME, VERSION

# ============================================================================ #
# Project

project = PKGNAME
author = importlib.metadata.metadata(PKGNAME)["Author"]
copyright = f"2004-2026 {author}"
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
