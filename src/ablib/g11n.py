"""Set up an application's user interface language.

Apps call it once at start: :class:`Translation` reads the chosen language from
a language file, installs the gettext translation (:code:`_` and friends) and
sets the matching Python locale; GUI apps then create the :class:`wx.Locale`.

wx is imported only by the functions that need it, so CLI tools can use the
translation helpers without the :code:`gui` extra.
"""

import contextlib
import gettext
import locale
import logging
from collections.abc import Iterable, Sequence
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING

from ablib.etc import StrPath

if TYPE_CHECKING:
    import wx

logger = logging.getLogger(__name__)

# Map locale category ids to its descriptive name.
CATEGORIES: dict[int, str] = {}
for name in [
    "LC_ALL",
    "LC_COLLATE",
    "LC_CTYPE",
    "LC_MESSAGES",
    "LC_MONETARY",
    "LC_NUMERIC",
    "LC_TIME",
]:
    # Skip categories that aren't available on this platform
    with contextlib.suppress(AttributeError):
        CATEGORIES[getattr(locale, name)] = name

# Gettext domain of this library's own texts
DOMAIN = "ablib"

# ============================================================================ #


def init_locale(lang: int | str = "", category: int = locale.LC_ALL) -> bool:
    """Set the Python locale for a language; return `True` on success.

    Used to format numbers and dates in the UI language. wx's language
    database maps the language to locale names; if the exact name cannot be
    set, a similar one for the language is tried. Needs wx.
    """
    langinfo = get_wx_language_info(lang)
    if langinfo is not None:
        # Set python-locale from wxpython-locale.
        # We first try to use the corresponding locale name. If this is failing
        # we try a similar locale.
        for lcode in [
            langinfo.LocaleName,
            langinfo.CanonicalName,
            langinfo.CanonicalName + ".utf8",
            langinfo.CanonicalWithRegion,
            langinfo.CanonicalWithRegion + ".utf8",
        ]:
            try:
                locale.setlocale(category, lcode)
                logger.debug(
                    "Language '%s' interpreted as wxpython-locale '%s' and "
                    "set as python-locale '%s' for category '%s'.",
                    lang,
                    langinfo.LocaleName,
                    lcode,
                    CATEGORIES.get(category, category),
                )
                return True
            except locale.Error:
                pass
        logger.warning(
            "Language '%s' interpreted as wxpython-locale '%s' (%s) couldn't "
            "be initialized as python-locale.",
            lang,
            langinfo.LocaleName,
            langinfo.Description,
        )
    return False


def _find_own_translation(
    localedir: StrPath | None, languages: Sequence[str] | None
) -> gettext.NullTranslations | None:
    """Return the translation of this library's own texts, if there is one.

    Frozen apps may lack the package's data files, so ``localedir`` is searched
    as well.
    """
    # A missing directory raises FileNotFoundError, like a missing language
    with contextlib.suppress(FileNotFoundError):
        source = resources.files(__package__) / "locale"
        with resources.as_file(source) as path:
            return gettext.translation(DOMAIN, path, languages)
    with contextlib.suppress(FileNotFoundError):
        return gettext.translation(DOMAIN, localedir, languages)
    logger.debug("No '%s' translation found for %s.", DOMAIN, languages)
    return None


def init_translation(
    domain: str,
    localedir: StrPath | None = None,
    languages: str | Sequence[str] | None = None,
    fallback: bool = True,
) -> bool:
    """Install the gettext translation; return `True` if the language is found.

    Used to translate the app's texts: installs :code:`_`, :code:`ngettext`,
    :code:`pgettext` and :code:`npgettext` into the builtin namespace. Texts
    missing in the app's translation are taken from this library's own one.
    Needs no wx.
    """
    if isinstance(languages, str):
        languages = [languages]
    translation = gettext.translation(
        domain, localedir, languages, fallback=fallback
    )
    is_found = isinstance(translation, gettext.GNUTranslations)
    # Without the app's translation, dialogs would differ from the app's texts
    if is_found:
        own_translation = _find_own_translation(localedir, languages)
        if own_translation is not None:
            translation.add_fallback(own_translation)
    translation.install(names=["ngettext", "pgettext", "npgettext"])
    return is_found


def get_languages_from_file(
    path: StrPath, default: Sequence[str] = (), sep: str = ";"
) -> list[str]:
    """Return the languages stored in a language file.

    Used to read the user's language choice; a list shorter than ``default`` is
    filled up from it. Needs no wx.
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
        languages = [ln.strip() for ln in text.split(sep) if ln.strip()]
    except (OSError, UnicodeDecodeError):
        languages = []
    if len(languages) < len(default):
        languages += default[len(languages) :]  # extend at minimum to default
    return languages


def set_languages_to_file(
    path: StrPath, languages: Iterable[str], sep: str = ";"
) -> None:
    """Store the user's language choice in a language file.

    Write errors are ignored. Needs no wx.
    """
    with contextlib.suppress(OSError):
        Path(path).write_text(sep.join(languages), encoding="utf-8")


def get_wx_language_info(lang: int | str) -> "wx.LanguageInfo":
    """Return wx's language info for a language id or name; needs wx.

    Used for the locale names and the English language name; `None` for an
    unknown language.
    """
    import wx  # noqa: PLC0415 - wx only for the functions that need it

    if isinstance(lang, int):
        return wx.Locale.GetLanguageInfo(lang)
    else:
        return wx.Locale.FindLanguageInfo(lang)


# ============================================================================ #


class Translation:
    """UI language of an app, from its start to a user's switch."""

    def __init__(
        self, langfile: StrPath, localedir: StrPath | None, domain: str
    ) -> None:
        """Set where the translations and the language choice are stored.

        :param langfile: File that stores the language choice.
        :param localedir: Directory of the translations; `None` uses gettext's
            default.
        :param domain: Gettext domain, the name of the translation files.
        """
        self.langfile = langfile
        self.localedir = localedir
        self.domain = domain

        self._default = "en"  # the language in the source code
        self._language: str | None = None

    def init_translation(self) -> None:
        """Set the translation and the locale of the stored language; needs wx.

        Called once at the app's start. If the translation is missing, the
        gettext fallback is used and the locale falls back to the default
        language, so texts and formats stay consistent.
        """
        language = self.read_language()
        is_succeeded = [
            init_locale(language),
            init_translation(self.domain, self.localedir, language),
        ]
        if language != self._default and is_succeeded[1] is False:
            language = self._default
            init_locale(language)
        self._language = language

    def init_wx_locale(self) -> "wx.Locale":
        """Create the :class:`wx.Locale` for wx's own texts; needs wx.

        GUI apps call it after creating the :class:`wx.App` and keep the object.
        """
        import wx  # noqa: PLC0415 - wx only for the functions that need it

        wx_locale = wx.Locale(self.wx_language_info.Language)
        return wx_locale

    def read_language(self) -> str:
        """Read the stored language from the language file."""
        return get_languages_from_file(self.langfile, [self._default])[0]

    def write_language(self, language: str) -> None:
        """Store the language in the language file."""
        set_languages_to_file(self.langfile, [language])

    def set_language(self, language: str, write_to_file: bool = False) -> None:
        """Set the UI language, e.g. after a user's switch; optionally store it.

        The new language takes effect at the next start.
        """
        self._language = language
        if write_to_file:
            self.write_language(language)

    # ========== #

    @property
    def language(self) -> str:
        """Return the user interface language.

        Raise :exc:`ValueError` if it isn't initialised yet.
        """
        if self._language is None:
            raise ValueError("Not yet initialized language found.")
        return self._language

    @property
    def language_name(self) -> str:
        """Return the English name of the language, e.g. for menus; needs wx."""
        langinfo = get_wx_language_info(self.language)
        if langinfo is None:
            return self.language
        return langinfo.Description

    @property
    def wx_language_info(self) -> "wx.LanguageInfo":
        """Return wx's language info of the UI language; needs wx."""
        return get_wx_language_info(self.language)
