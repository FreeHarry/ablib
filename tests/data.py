# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Shared test data.
"""

from collections import OrderedDict
from pathlib import Path

import wx


def sample_options():
    """Return a dictionary of options for testing purpose"""
    return {
        "01": None,
        "02": True,
        "03": False,
        "04": 999,
        "05": 999.999,
        "06": "'String'",
        "07": "'String with special chars: öäüß^^°$§%$µ'",
        "08": """'"Docstring"'""",
        "09": (
            None,
            True,
            False,
            999,
            -999.999,
            "'String'",
            """'"Docstring"'""",
        ),
        "10": [
            None,
            True,
            False,
            999,
            999.999,
            "'String'",
            """'"Docstring"'""",
        ],
        "11": [(), [[1, 2, 3, 4]], {"Test": 1234, "(1, 2, 3)": "Ja/Nein"}],
        "12": [wx.Point(12, 13), wx.Size(-1, -1), wx.Rect(-1, -1, -1, -1)],
        "13": r"c:\winnt\system32\test",
        "14": {"1": 2},
        "15": {"öäü": "♥♫☻"},
        "16": set([None, True, False, 999, "'String'", """'"Docstring"'"""]),
        "17": OrderedDict([("öäü", "♥♫☻"), (1, "HALLO")]),
        "18": ["I'am  list", OrderedDict([("öäü", "♥♫☻"), (1, "HALLO")])],
        "19": Path(r"c:\winnt\system32\test"),
        "20": [Path(r"c:\windows"), Path(r"./testpath")],
        "group_1/01": None,
        "group_1/02": True,
        "group_1/03": False,
        "group_2/further/parts/etc": r"c:\winnt\system32\test",
    }
