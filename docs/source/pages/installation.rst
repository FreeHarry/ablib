************
Installation
************

``ablib`` is added to a project as a dependency. It needs Python 3.13.4 or newer
and `uv <https://docs.astral.sh/uv/>`_ for the commands on these pages.

It is not published on PyPI; install a release from GitHub, with its tag from the
`list of releases <https://github.com/FreeHarry/ablib/releases>`_:

.. code-block:: bash

   uv add "ablib @ git+https://github.com/FreeHarry/ablib@<tag>"

   # With wxPython, for the modules in ablib.ui
   uv add "ablib[gui] @ git+https://github.com/FreeHarry/ablib@<tag>"

.. warning::

   Don't install ``ablib`` by its bare name: a package of that name on PyPI
   would not be this one.

The ``gui`` extra is needed for all windows, dialogs, controls and icons. The
other modules and the command-line tools work without it.

wxPython on Linux
=================

On Linux, wxPython uses the GTK 3 libraries of the system. PyPI has ready-made
packages for x86_64 with glibc 2.39 or newer. On other systems, ``uv`` builds
wxPython from source, which takes long and needs a C++ compiler and the
development files of GTK 3.

Updating
========

Check the :doc:`changelog <md-includes/CHANGELOG>` for incompatible changes, then
run the same ``uv add`` command with the new tag.

Projects that use ../ablib
==========================

Some projects refer to a local copy in ``pyproject.toml``:

.. code-block:: toml

   [tool.uv.sources]
   ablib = {path = "../ablib", editable = true}

To build them from source, clone ``ablib`` next to them:

.. code-block:: bash

   git clone https://github.com/FreeHarry/ablib
