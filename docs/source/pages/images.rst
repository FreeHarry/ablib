**************
Images in apps
**************

Apps keep their images in ``src/<app>/resources/images``. One
:class:`~ablib.ui.imglib.ImageLibrary` per app loads them by file name without
extension:

.. code-block:: python

   from ablib.ui.imglib import ImageLibrary

   imglib = ImageLibrary("myapp")
   button.SetBitmap(imglib.bundle("file-open"))

Outlines in ``#444445`` are lightened on dark themes.

Subfolders are ignored by default. With ``recursive=True`` their images are
loaded, too, and named by their relative path:

.. code-block:: python

   imglib = ImageLibrary("myapp", recursive=True)
   button.SetBitmap(imglib.bundle("toolbar/open"))

Sdist and wheel
===============

``MANIFEST.in`` needs this line:

.. code-block:: text

   graft src/myapp/resources

Frozen apps
===========

Apps frozen with cx_Freeze must add their images to its zip file. If they use
dialogs of ``ablib``, they need its icons, too. In the setup script, with
:func:`~ablib.pkginfo.find_pkg_data_files`:

.. code-block:: python

   ZIP_DATA_MAP = {
       (Path(ablib.__file__).parent, "ablib"): [
           "recursive-include resources/images *",
       ],
       (Path("src", "myapp"), "myapp"): [
           "recursive-include resources/images *",
       ],
   }

   build_exe_options = {
       "zip_includes": pkginfo.find_pkg_data_files(ZIP_DATA_MAP),
   }

Missing images raise :exc:`FileNotFoundError` when the first one is needed.
