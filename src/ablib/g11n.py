"""Prepackaged globalisation: simple i18n and l10n support."""

import contextlib
import gettext
import locale
import logging
from collections.abc import Iterable, Sequence
from pathlib import Path

import wx

from ablib.etc import StrPath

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

# ============================================================================ #


def init_locale(lang: int | str = "", category: int = locale.LC_ALL) -> bool:
    """Initialize the locale; return True if the language's locale was set.

    The locale follows the given arguments. If the corresponding locale name
    cannot be set, the function tries to set a similar locale for the given
    language.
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


def init_translation(
    domain: str,
    localedir: StrPath | None = None,
    languages: str | Sequence[str] | None = None,
    fallback: bool = True,
) -> bool:
    """Initialise the translation; return True if the language is found.

    It installs the functions `_(), ngettext(), pgettext(), npgettext()` into
    the builtin namespace.
    """
    if isinstance(languages, str):
        languages = [languages]
    translation = gettext.translation(
        domain, localedir, languages, fallback=fallback
    )
    translation.install(names=["ngettext", "pgettext", "npgettext"])
    return isinstance(translation, gettext.GNUTranslations)


def get_languages_from_file(
    path: StrPath, default: Sequence[str] = (), sep: str = ";"
) -> list[str]:
    """Return the list of languages read from a language file.

    The list is extended at least by the given default languages.
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
        languages = [ln.strip() for ln in text.split(sep) if ln.strip()]
    except OSError:
        languages = []
    if len(languages) < len(default):
        languages += default[len(languages) :]  # extend at minimum to default
    return languages


def set_languages_to_file(
    path: StrPath, languages: Iterable[str], sep: str = ";"
) -> None:
    """Write a list of languages to a specific language file."""
    with contextlib.suppress(OSError):
        Path(path).write_text(sep.join(languages), encoding="utf-8")


def get_wx_language_info(lang: int | str) -> wx.LanguageInfo:
    """Return a `wx.Locale.GetLanguageInfo` object."""
    if isinstance(lang, int):
        return wx.Locale.GetLanguageInfo(lang)
    else:
        return wx.Locale.FindLanguageInfo(lang)


# ============================================================================ #


class Translation:
    def __init__(
        self, langfile: StrPath, localedir: StrPath | None, domain: str
    ) -> None:
        """Set the translation object.

        :param langfile: Path to the language config file.
        :param localedir: Directory of the locale folder.
        :param domain: Domain.
        """
        self.langfile = langfile
        self.localedir = localedir
        self.domain = domain

        self._default = "en"  # the language in the source code
        self._language: str | None = None

    def init_translation(self) -> None:
        """Initialize internationalization and localization.

        If setting internationalization (translation) failed, the gettext
        fallback mechanism is used inside. If it also failed and no translation
        is provided, the default language is set as locale (either from this
        class or if failed again, from system). This allows to set the
        translation according to the given language if necassary, even though
        the locale couldn't got set in the same way.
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

    def init_wx_locale(self) -> wx.Locale:
        """Initialize the ``wx.Locale`` object and return it."""
        wx_locale = wx.Locale(self.wx_language_info.Language)
        return wx_locale

    def read_language(self) -> str:
        """Read language from specific config file and return it."""
        return get_languages_from_file(self.langfile, [self._default])[0]

    def write_language(self, language: str) -> None:
        """Write language to specific config file."""
        set_languages_to_file(self.langfile, [language])

    def set_language(self, language: str, write_to_file: bool = False) -> None:
        """Set the given language and write it optionally to the config file."""
        self._language = language
        if write_to_file:
            self.write_language(language)

    # ========== #

    @property
    def language(self) -> str:
        """Return the user interface language."""
        if self._language is None:
            raise ValueError("Not yet initialized language found.")
        return self._language

    @property
    def language_name(self) -> str:
        """Returns the english name of the language."""
        langinfo = get_wx_language_info(self.language)
        if langinfo is None:
            return self.language
        return langinfo.Description

    @property
    def wx_language_info(self) -> wx.LanguageInfo:
        """Return language as a `wx.Locale.GetLanguageInfo` object."""
        return get_wx_language_info(self.language)
