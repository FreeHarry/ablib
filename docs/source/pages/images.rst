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

By default, only the SVG files directly in this folder are loaded. Set a glob
``pattern`` for other file types or subfolders, whose images are named by their
relative path:

.. code-block:: python

   imglib = ImageLibrary("myapp", pattern="**/*.svg")
   button.SetBitmap(imglib.bundle("toolbar/open"))

The files are read once. After changing them, call
:meth:`~ablib.ui.imglib.ImageLibrary.refresh` to read them again.

Sdist and wheel
===============

The build backend ``uv_build`` packs the images without any settings. With
``setuptools``, ``MANIFEST.in`` needs this line:

.. code-block:: text

   graft src/myapp/resources

Frozen apps
===========

Freeze tools may leave out the images. Add those of the app to its package, as
``myapp/resources/images``. If the app uses dialogs of ``ablib``, add its icons
to the package ``ablib`` in the same way. The packages may be in a folder or a
zip file.

Example for cx_Freeze with the packages in its zip file, using
:func:`~ablib.pkginfo.find_pkg_data_files`:

.. code-block:: python

   PKG_ZIP_DATA_MAP = {
       (Path(ablib.__file__).parent, "ablib"): [
           "recursive-include resources/images *",
       ],
       (Path("src", "myapp"), "myapp"): [
           "recursive-include resources/images *",
       ],
   }

   build_exe_options = {
       "zip_includes": pkginfo.find_pkg_data_files(PKG_ZIP_DATA_MAP),
   }

Missing images raise :exc:`FileNotFoundError` when the first one is needed.
