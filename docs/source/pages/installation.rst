************
Installation
************

``ablib`` needs Python 3.13.4 or newer. It is not published on PyPI; install a
release from GitHub, with its tag from the
`list of releases <https://github.com/FreeHarry/ablib/releases>`_:

.. code-block:: bash

   uv add "ablib @ git+https://github.com/FreeHarry/ablib@<tag>"

   # With wxPython, for the modules in ablib.ui
   uv add "ablib[gui] @ git+https://github.com/FreeHarry/ablib@<tag>"

.. warning::

   Don't install ``ablib`` by its bare name: a package of that name on PyPI
   would not be this one.

Projects that use ../ablib
==========================

Some projects refer to a local copy in ``pyproject.toml``:

.. code-block:: toml

   [tool.uv.sources]
   ablib = {path = "../ablib", editable = true}

To build them from source, clone ``ablib`` next to them:

.. code-block:: bash

   git clone https://github.com/FreeHarry/ablib
