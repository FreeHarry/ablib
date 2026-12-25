*******************
Translation in apps
*******************

``ablib`` translates its own texts into German, Spanish, French, Hungarian,
Italian, Dutch, Polish, Portuguese, Russian and Turkish.
:func:`ablib.g11n.init_translation` installs them together with the texts of the
app.

- Apps need no ``ablib`` texts in their catalogues; if they have some, those
  win.
- A language is used only if the app has a catalogue for it, too.

Frozen apps
===========

Apps frozen with cx_Freeze must add the catalogues of ``ablib`` to its zip file;
otherwise its texts stay in English. In the setup script, with
:func:`~ablib.pkginfo.find_pkg_data_files`:

.. code-block:: python

   ZIP_DATA_MAP = {
       (Path(ablib.__file__).parent, "ablib"): [
           "recursive-include locale *.mo",
       ],
   }

   build_exe_options = {
       "zip_includes": pkginfo.find_pkg_data_files(ZIP_DATA_MAP),
   }

The icons of ``ablib`` go into the same map, see :doc:`images`.
