"""Tests for :mod:`ablib.g11n`."""

import ast
import builtins
import gettext
import locale
import shutil
import string
import struct
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    import wx

from ablib import etc, g11n

# An empty but valid gettext catalogue
EMPTY_MO = struct.pack("<7I", 0x950412DE, 0, 0, 28, 28, 0, 28)

SRCDIR = Path(g11n.__file__).parent
OWN_LANGUAGES = sorted(path.name for path in (SRCDIR / "locale").iterdir())


@pytest.fixture(autouse=True)
def keep_builtins(monkeypatch: pytest.MonkeyPatch) -> None:
    """Restore the installed gettext functions."""
    for name in ["_", "ngettext", "pgettext", "npgettext", "gettext"]:
        value = getattr(builtins, name, None)
        monkeypatch.setattr(builtins, name, value, raising=False)


class FakeSetlocale:
    """Record the locale calls; accept only codes in :attr:`valid`."""

    def __init__(self) -> None:
        self.calls = []
        self.valid = set()

    def __call__(self, category: int, code: str) -> str:
        self.calls.append((category, code))
        if code not in self.valid:
            raise locale.Error(code)
        return code


@pytest.fixture
def setlocale(monkeypatch: pytest.MonkeyPatch) -> FakeSetlocale:
    fake = FakeSetlocale()
    monkeypatch.setattr(g11n.locale, "setlocale", fake)
    return fake


@pytest.fixture
def localedir(tmp_path: Path) -> Path:
    path = tmp_path / "locale" / "de" / "LC_MESSAGES"
    path.mkdir(parents=True)
    (path / "app.mo").write_bytes(EMPTY_MO)
    return tmp_path / "locale"


def test_import_and_translation_need_no_wx(localedir: Path) -> None:
    code = (
        "import sys, ablib.g11n as g;"
        f"g.init_translation('app', {str(localedir)!r}, 'de');"
        "sys.exit('wx' in sys.modules)"
    )
    proc = subprocess.run([sys.executable, "-c", code], check=False)
    assert proc.returncode == 0


def test_categories() -> None:
    assert g11n.CATEGORIES[locale.LC_ALL] == "LC_ALL"


def test_get_wx_language_info(wx_app: "wx.App") -> None:
    wx = pytest.importorskip("wx")
    info = g11n.get_wx_language_info("de_DE")
    assert info.Language == wx.LANGUAGE_GERMAN_GERMANY
    by_number = g11n.get_wx_language_info(wx.LANGUAGE_GERMAN_GERMANY)
    assert by_number.CanonicalName == "de_DE"
    assert g11n.get_wx_language_info("xx-nonsense") is None


def test_init_locale_tries_similar_names(
    wx_app: "wx.App", setlocale: FakeSetlocale, caplog: pytest.LogCaptureFixture
) -> None:
    setlocale.valid.add("de_DE.utf8")
    with caplog.at_level("DEBUG", logger="ablib.g11n"):
        assert g11n.init_locale("de_DE", locale.LC_TIME)
    codes = [code for _category, code in setlocale.calls]
    assert codes[-1] == "de_DE.utf8"
    assert setlocale.calls[0][0] == locale.LC_TIME
    assert "for category 'LC_TIME'" in caplog.text


def test_init_locale_fails(
    wx_app: "wx.App", setlocale: FakeSetlocale, caplog: pytest.LogCaptureFixture
) -> None:
    assert not g11n.init_locale("de_DE")
    assert len(setlocale.calls) == 5
    assert "couldn't be initialized" in caplog.text
    assert not g11n.init_locale("xx-nonsense")
    assert len(setlocale.calls) == 5


def test_init_translation(localedir: Path) -> None:
    assert g11n.init_translation("app", localedir, "de")
    assert vars(builtins)["_"]("text") == "text"
    assert callable(vars(builtins)["pgettext"])
    assert not g11n.init_translation("app", localedir, ["fr"])
    with pytest.raises(FileNotFoundError):
        g11n.init_translation("app", localedir, "fr", fallback=False)


# ============================================================================ #
# Translation of the library's own texts


def make_mo(msgid: str, msgstr: str) -> bytes:
    """Return a gettext catalogue with one text."""
    key, value = msgid.encode(), msgstr.encode()
    start = 7 * 4 + 2 * 8
    return (
        struct.pack("<7I", 0x950412DE, 0, 1, 28, 36, 0, start)
        + struct.pack("<2I", len(key), start)
        + struct.pack("<2I", len(value), start + len(key) + 1)
        + key
        + b"\0"
        + value
        + b"\0"
    )


def source_texts() -> set[str]:
    """Return all translatable texts of the library."""
    return {
        ast.literal_eval(node.args[0])
        for path in SRCDIR.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_"
    }


def fields(text: str) -> list[str]:
    """Return the sorted format fields of a text."""
    return sorted(
        name
        for _, name, _, _ in string.Formatter().parse(text)
        if name is not None
    )


def test_own_texts_are_translated(localedir: Path) -> None:
    assert g11n.init_translation("app", localedir, "de")
    assert etc._("Cancel") == "Abbrechen"


def test_app_translation_wins(localedir: Path) -> None:
    path = localedir / "de" / "LC_MESSAGES" / "app.mo"
    path.write_bytes(make_mo("Cancel", "Verwerfen"))
    assert g11n.init_translation("app", localedir, "de")
    assert etc._("Cancel") == "Verwerfen"
    assert etc._("Help") == "Hilfe"


def test_own_texts_stay_english_without_app_translation(
    tmp_path: Path,
) -> None:
    assert not g11n.init_translation("app", tmp_path, "de")
    assert etc._("Cancel") == "Cancel"


def test_own_translation_from_app_directory(
    localedir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Like a frozen app without the package's data files
    monkeypatch.setattr(g11n.resources, "files", lambda _name: tmp_path / "no")
    path = localedir / "de" / "LC_MESSAGES" / "ablib.mo"
    path.write_bytes(make_mo("Cancel", "Stopp"))
    assert g11n.init_translation("app", localedir, "de")
    assert etc._("Cancel") == "Stopp"


def test_missing_own_translation_is_logged(
    localedir: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(g11n.resources, "files", lambda _name: tmp_path / "no")
    with caplog.at_level("DEBUG", logger="ablib.g11n"):
        assert g11n.init_translation("app", localedir, "de")
    assert "No 'ablib' translation" in caplog.text
    assert etc._("Cancel") == "Cancel"


@pytest.mark.parametrize("with_data", [True, False])
def test_own_translation_of_zipped_package(
    localedir: Path, tmp_path: Path, with_data: bool
) -> None:
    ignore = shutil.ignore_patterns(
        "ui", "tools", "__pycache__", *([] if with_data else ["locale"])
    )
    shutil.copytree(SRCDIR, tmp_path / "lib" / "ablib", ignore=ignore)
    archive = shutil.make_archive(
        str(tmp_path / "library"), "zip", tmp_path / "lib"
    )
    code = (
        f"import sys; sys.path.insert(0, {archive!r});"
        "from ablib import etc, g11n;"
        "assert '.zip' in g11n.__file__;"
        f"g11n.init_translation('app', {str(localedir)!r}, 'de');"
        "print(etc._('Cancel'))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == ("Abbrechen" if with_data else "Cancel")


@pytest.mark.parametrize("language", OWN_LANGUAGES)
def test_own_translation_is_complete(language: str) -> None:
    translation = gettext.translation("ablib", SRCDIR / "locale", [language])
    # The catalogue's keys, as a text may equal its translation
    catalogue = vars(translation)["_catalog"]
    texts = source_texts()
    assert len(texts) > 100
    assert texts - set(catalogue) == set()
    for text in texts:
        assert fields(catalogue[text]) == fields(text), text


def test_languages_file(tmp_path: Path) -> None:
    path = tmp_path / "language"
    assert g11n.get_languages_from_file(path, ("en",)) == ["en"]
    g11n.set_languages_to_file(path, ["de", "fr"])
    assert path.read_text(encoding="utf-8") == "de;fr"
    assert g11n.get_languages_from_file(path, ["pt", "en", "it"]) == [
        "de",
        "fr",
        "it",
    ]
    path.write_text(" de |; |", encoding="utf-8")
    assert g11n.get_languages_from_file(path, sep="|") == ["de", ";"]


def test_set_languages_to_unwritable_file(tmp_path: Path) -> None:
    g11n.set_languages_to_file(tmp_path / "missing" / "language", ["de"])
    assert not (tmp_path / "missing").exists()


# ============================================================================ #
# Translation


@pytest.fixture
def translation(tmp_path: Path, localedir: Path) -> g11n.Translation:
    return g11n.Translation(tmp_path / "language", localedir, "app")


def test_translation_language(translation: g11n.Translation) -> None:
    with pytest.raises(ValueError, match="Not yet initialized"):
        _language = translation.language
    translation.set_language("de")
    assert translation.language == "de"
    assert translation.read_language() == "en"
    translation.set_language("fr", write_to_file=True)
    assert translation.read_language() == "fr"


def test_translation_found(
    wx_app: "wx.App", translation: g11n.Translation, setlocale: FakeSetlocale
) -> None:
    translation.write_language("de")
    setlocale.valid.add("de_DE")
    translation.init_translation()
    assert translation.language == "de"
    assert translation.language_name == "German"


def test_translation_falls_back_to_default(
    wx_app: "wx.App", translation: g11n.Translation, setlocale: FakeSetlocale
) -> None:
    translation.write_language("fr")
    translation.init_translation()
    assert translation.language == "en"
    assert setlocale.calls[-1][1].startswith("en")


def test_translation_names(
    wx_app: "wx.App",
    translation: g11n.Translation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wx = pytest.importorskip("wx")
    translation.set_language("xx-nonsense")
    assert translation.language_name == "xx-nonsense"
    assert translation.wx_language_info is None
    translation.set_language("de")
    info = translation.wx_language_info
    assert info is not None

    created = []

    class FakeLocale:
        def __init__(self, language: int) -> None:
            created.append(language)

        FindLanguageInfo = staticmethod(wx.Locale.FindLanguageInfo)

    monkeypatch.setattr(wx, "Locale", FakeLocale)
    assert isinstance(translation.init_wx_locale(), FakeLocale)
    assert created == [info.Language]


def test_languages_file_with_other_encoding(tmp_path: Path) -> None:
    path = tmp_path / "language"
    path.write_bytes("ä".encode("cp1252"))
    assert g11n.get_languages_from_file(path, ["en"]) == ["en"]
