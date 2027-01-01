*******************
Translation in apps
*******************

Apps are translated with :mod:`gettext`: the source code contains the English
texts, and a catalogue per language their translations. :mod:`ablib.g11n` loads
the catalogue of the chosen language, sets the matching formats for numbers and
dates, and adds the translations of the dialogs of ``ablib``.

Marking texts
=============

Put each text that users see into ``_()``:

.. code-block:: python

   from ablib.etc import _

   def show_result(frame, count):
       frame.SetStatusText(_("{} files copied").format(count))

Insert values after the translation, as above; an f-string can't be translated.
Texts at module level, e.g. in constants, are translated only once, on import;
without a loaded catalogue, they stay in English.

Catalogues
==========

Each language has a folder with a ``.po`` file, which is edited, and a ``.mo``
file, which the app reads. Both are named after the domain, usually the app:

.. code-block:: text

   src/myapp/locale/de/LC_MESSAGES/myapp.po
   src/myapp/locale/de/LC_MESSAGES/myapp.mo

`Poedit <https://poedit.net>`_ collects the texts from the source code, updates
them later with "Update from code", and writes the ``.mo`` file when saving.

Setup at the start
==================

A GUI app needs one :class:`~ablib.g11n.Translation`:

.. code-block:: python

   import sys
   from pathlib import Path

   import wx

   from ablib.g11n import Translation
   from ablib.ospath import user_config_dir

   if hasattr(sys, "frozen"):
       LOCALEDIR = Path(sys.executable).parent / "locale"
   else:
       LOCALEDIR = Path(__file__).parent / "locale"

   CONFIG_DIR = user_config_dir("myapp")
   CONFIG_DIR.mkdir(parents=True, exist_ok=True)

   translation = Translation(CONFIG_DIR / "language", LOCALEDIR, "myapp")
   translation.init_translation()  # before any text is used

   app = wx.App()
   wx_locale = translation.init_wx_locale()  # keep this object

:meth:`~ablib.g11n.Translation.init_wx_locale` translates the texts of wx itself,
e.g. of its standard buttons.

Command-line tools without wx call only the function
:func:`ablib.g11n.init_translation`. Without ``languages``, it uses the
environment variables of gettext, such as ``LANG``:

.. code-block:: python

   init_translation("myapp", LOCALEDIR)

Switching the language
======================

The chosen language is stored in the language file, the first argument of
:class:`~ablib.g11n.Translation`. Without this file, the app starts in English;
the language of the system isn't used.

.. code-block:: python

   translation.set_language("de", write_to_file=True)

The app shows the new language after a restart, which :mod:`ablib.ui.restart` can
offer to the user.

Texts of ablib
==============

``ablib`` has its own texts in German, Spanish, French, Hungarian, Italian,
Dutch, Polish, European Portuguese (``pt_PT``), Russian and Turkish. They are
loaded together with those of the app:

- Apps need no ``ablib`` texts in their catalogues; if they have some, those
  win.
- A language is used only if the app has a catalogue for it, too.

Frozen apps
===========

Freeze tools may leave out the catalogues. With :doc:`builddist`, put those of
the app and of ``ablib`` beside the executable, where ``LOCALEDIR`` of the
example above finds them:

.. code-block:: toml

   [tool.ablib.builddist.files]
   myapp = ["locale/**/*.mo"]
   ablib = ["locale/**/*.mo"]

Without its catalogues, the texts of ``ablib`` stay in English. They are searched
in this order:

1. The package ``ablib``, as ``ablib/locale``; in a folder or a zip file.
2. The app's locale folder, ``LOCALEDIR`` in the example.

Folders load faster than zip files.

The icons and html pages of ``ablib`` must be in its package, see :doc:`images`.
