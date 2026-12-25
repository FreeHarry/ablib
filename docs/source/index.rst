*****
ablib
*****

``ablib`` (Assorted Base Library) is a shared base library for Python desktop
applications and tools: logging, configuration, paths, translation, packaging
helpers and wxPython dialogs and controls.

- Core modules work without wxPython, except ``imgembed``.
- GUI parts, ``imgembed`` and ``buildimglib`` need the ``gui`` extra.
- Fully typed; ships a ``py.typed`` marker.
- Runs on Windows and Linux; ``winnt`` and ``ui.filetype`` are
  Windows-only.

.. toctree::
   :caption: Contents
   :maxdepth: 1

   pages/installation
   pages/images
   pages/translation
   pages/api-core
   pages/api-ui
   pages/api-tools
   pages/md-includes/CHANGELOG

Indices: :ref:`genindex`, :ref:`modindex`
