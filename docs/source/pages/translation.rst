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

Example for the app's locale folder with cx_Freeze and
:func:`~ablib.pkginfo.find_pkg_data_files`:

.. code-block:: python

   PKG_DATA_MAP = {
       Path("src", "myapp"): [
           "recursive-include locale *.mo",
       ],
       Path(ablib.__file__).parent: [
           "recursive-include locale *.mo",
       ],
   }

   build_exe_options = {
       "include_files": pkginfo.find_pkg_data_files(PKG_DATA_MAP),
   }

The icons of ``ablib`` must be in its package, see :doc:`images`.
