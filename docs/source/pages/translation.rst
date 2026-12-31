*******************
Translation in apps
*******************

``ablib`` translates its own texts into German, Spanish, French, Hungarian,
Italian, Dutch, Polish, European Portuguese (``pt_PT``), Russian and Turkish.
:func:`ablib.g11n.init_translation` installs them together with the texts of the
app.

- Apps need no ``ablib`` texts in their catalogues; if they have some, those
  win.
- A language is used only if the app has a catalogue for it, too.

Frozen apps
===========

Freeze tools may leave out the catalogues of ``ablib``; its texts then stay in
English. Add its ``locale/**/*.mo`` files to one of these places, searched in
this order:

1. The package ``ablib``, as ``ablib/locale``; in a folder or a zip file.
2. The app's locale folder, the ``localedir`` of
   :func:`~ablib.g11n.init_translation`.

Folders load faster than zip files.

Example for the app's locale folder with :doc:`builddist`:

.. code-block:: toml

   [tool.ablib.builddist.files]
   ablib = ["locale/**/*.mo"]
   myapp = ["locale/**/*.mo"]

The icons of ``ablib`` must be in its package, see :doc:`images`.
