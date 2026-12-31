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

Example for :doc:`builddist`, which puts the packages into a zip file:

.. code-block:: toml

   [tool.ablib.builddist.zip-files]
   ablib = ["resources/images/**"]
   myapp = ["resources/images/**"]

Missing images raise :exc:`FileNotFoundError` when the first one is needed.
