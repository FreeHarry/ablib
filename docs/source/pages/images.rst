**************
Images in apps
**************

:class:`~ablib.ui.imglib.ImageLibrary` loads the icons of an app and adapts them
to the display scale and, for SVG files, to dark themes. It needs the ``gui``
extra, see :doc:`installation`.

Usage
=====

Put the images into ``src/<app>/resources/images`` and create one library for
the app. The images are named like their files, without extension:

.. code-block:: python

   from ablib.ui.imglib import ImageLibrary

   imglib = ImageLibrary("myapp")
   button.SetBitmap(imglib.bundle("file-open"))

The library can be created anywhere, but its images only after the
:class:`wx.App`.

.. list-table::
   :header-rows: 1

   * - Call
     - Result
   * - ``imglib.bundle("file-open")``
     - Bitmap bundle, sharp at every display scale; the best choice for controls
   * - ``imglib.bundle("file-open", base=24)``
     - The same in another size, e.g. for toolbars; default is 16
   * - ``imglib.bundle("file-open", disabled=True)``
     - Greyed out
   * - ``imglib.bmp("file-open")``, ``imglib.icon("file-open")``
     - Bitmap or icon in a fixed size, for functions that take no bundle

Dark themes
===========

Draw the outlines of SVG files in ``#444445``: on dark themes, exactly this
colour is replaced by a light one, so that they stay visible. All other colours
and other file types stay as they are.

File types and subfolders
=========================

By default, only the SVG files directly in this folder are loaded. Set a glob
``pattern`` for other file types or subfolders, whose images are named by their
relative path:

.. code-block:: python

   imglib = ImageLibrary("myapp", pattern="**/*.svg")
   button.SetBitmap(imglib.bundle("toolbar/open"))

The files are read once. After changing them, call
:meth:`~ablib.ui.imglib.ImageLibrary.refresh` to read them again.

Images in a Python file
=======================

The command ``buildimglib`` embeds images, by default PNG files, in a Python
file instead, see :func:`ablib.imgembed.build_image_db_from_cfg`. The app then
needs no data files, but the file must be built again after each change. For SVG
icons, use :class:`~ablib.ui.imglib.ImageLibrary`.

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
and html pages to the package ``ablib`` in the same way, as
``ablib/resources``. The packages may be in a folder or a zip file.

Example for :doc:`builddist`, which puts the packages into a zip file:

.. code-block:: toml

   [tool.ablib.builddist.zip-files]
   ablib = ["resources/**"]
   myapp = ["resources/images/**"]

Missing images raise :exc:`FileNotFoundError` when the first one is needed.
