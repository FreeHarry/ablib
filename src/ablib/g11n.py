# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
The g11n (globalization) implements simplified, easy to use and prepackaged
internationalization (i18n) and localization (l10n) support.
"""

import gettext
import locale
import logging

import wx

logger = logging.getLogger(__name__)

# Map locale category ids to its descriptive name.
CATEGORIES = {}
for name in [
    "LC_ALL",
    "LC_COLLATE",
    "LC_CTYPE",
    "LC_MESSAGES",
    "LC_MONETARY",
    "LC_NUMERIC",
    "LC_TIME",
]:
    try:
        CATEGORIES[getattr(locale, name)] = name
    except AttributeError:
        # Not available on this platform. We will skip it.
        pass

# ============================================================================ #


def init_locale(lang="", category=locale.LC_ALL):
    """
    Initialize locale and return True if the language specific locale is found
    and set - according the given arguments. If the corresponding locale name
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


def init_translation(domain, localedir=None, languages=None, fallback=True):
    """
    Initialize translation and return True if the language is found and set
    according the given arguments.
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


def get_languages_from_file(path, default=[], sep=";"):
    """
    Read languages from a specific language file and return it as a list
    of languages. Before returning the list is extended at minimum to the
    given default languages.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            languages = [ln.strip() for ln in f.read().split(sep) if ln.strip()]
    except OSError:
        languages = []
    if len(languages) < len(default):
        languages += default[len(languages) :]  # extend at minimum to default
    return languages


def set_languages_to_file(path, languages, sep=";"):
    """Write a list of languages to a specific language file"""
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(sep.join(languages))
    except OSError:
        pass


def get_wx_language_info(lang):
    """Return a `wx.Locale.GetLanguageInfo` object"""
    if isinstance(lang, int):
        return wx.Locale.GetLanguageInfo(lang)
    else:
        return wx.Locale.FindLanguageInfo(lang)


# ============================================================================ #


class Translation:
    def __init__(self, langfile, localedir, domain):
        """
        Sets the translation object.
        langfile = path to the language config file
        localedir = the directory of the locale folder
        domain = the domain
        """
        self.langfile = langfile
        self.localedir = localedir
        self.domain = domain

        self._default = "en"  # the language in the source code
        self._language = None

    def init_translation(self):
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

    def init_wx_locale(self):
        """Initialize the ``wx.Locale`` object and return it."""
        wx_locale = wx.Locale(self.wx_language_info.Language)
        return wx_locale

    def read_language(self):
        """Read language from specific config file and return it"""
        return get_languages_from_file(self.langfile, [self._default])[0]

    def write_language(self, language):
        """Write language to specific config file"""
        set_languages_to_file(self.langfile, [language])

    def set_language(self, language, write_to_file=False):
        """Set the given language and write it optionally to the config file"""
        self._language = language
        if write_to_file:
            self.write_language(language)

    # ========== #

    @property
    def language(self):
        """Return the user interface language"""
        if self._language is None:
            raise ValueError("Not yet initialized language found.")
        return self._language

    @property
    def language_name(self):
        """Returns the english name of the language"""
        langinfo = get_wx_language_info(self.language)
        if langinfo is None:
            return self.language
        return langinfo.Description

    @property
    def wx_language_info(self):
        """Return language as a `wx.Locale.GetLanguageInfo` object"""
        return get_wx_language_info(self.language)
