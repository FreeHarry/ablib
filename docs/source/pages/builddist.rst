*************
Building apps
*************

``builddist`` builds everything you publish of an app with one command: the
zipped documentation, sdist and wheel, and on Windows the frozen app, its zip
file and its installer. A project without a Windows app only needs ``uv build``.

Requirements
============

- ``ablib`` is a dependency of the project, see :doc:`installation`.
- ``name`` and ``version`` are set in ``[project]``; a dynamic version is
  rejected.
- For the Windows app: Windows, ``cx-freeze`` and the table ``[tool.cxfreeze]``,
  see `Windows app`_.
- For the installer: Inno Setup and ``setup.iss``, see `Installer`_.

Parts that the project doesn't have are skipped with a message, as is the Windows
app on Linux. Only missing tools, ``cx-freeze`` and Inno Setup, are errors on
Windows if the project needs them.

Usage
=====

Run it anywhere in the project:

.. code-block:: bash

   uv run builddist                     # all steps
   uv run builddist --docs --wheel      # only these steps
   uv run builddist --no-win-installer  # all steps except this one

The packages are then in ``dist/<name>-<version>``. The steps always run in this
order:

.. list-table::
   :header-rows: 1

   * - Flag
     - Result
     - Skipped without
   * - ``--clean``
     - Removes this folder; other versions in ``dist`` stay
     -
   * - ``--docs``
     - ``<name>-<version>-docs.zip``
     - ``docs/make.py`` or ``docs-scripts``
   * - ``--sdist``, ``--wheel``
     - Python packages, built by ``uv build``
     -
   * - ``--win-app``
     - Folder ``win-app`` with the app and its documentation
     - Windows, ``[tool.cxfreeze]``
   * - ``--win-zip``
     - ``<name>-<version>-win-app.zip``
     - Windows app
   * - ``--win-installer``
     - Installer, as named in ``setup.iss``
     - Windows app, ``setup.iss``

To pack an app again that is built already, use ``--win-zip`` or
``--win-installer`` alone. ``--no-win-app`` also needs ``--no-clean``, as the app
would be removed.

Exit codes: 0 no error, 1 the build failed, 2 wrong usage or settings; in the
latter case, nothing was changed.

Settings
========

The settings are in the table ``[tool.ablib.builddist]`` of ``pyproject.toml``.
All are optional; without the table, the defaults apply. Unknown names and wrong
values are errors. All paths are relative to the project folder.

A complete example:

.. code-block:: toml

   [tool.ablib.builddist]
   skip-steps = ["win-zip"]
   docs-scripts = [["docs/make.py"]]
   docs-output = "docs/build/html"
   win-app-docs-dir = "docs"
   win-app-pre-scripts = [["dev/scripts/fetch_assets.py", "all"]]
   win-app-post-scripts = [["dev/scripts/sign.py", "{app}"]]
   win-installer-post-scripts = [["dev/scripts/sign.py", "{output}"]]

   [tool.ablib.builddist.files]
   "." = ["CHANGELOG.md", "LICENSE.txt"]
   myapp = ["locale/**/*.mo"]
   ablib = ["locale/**/*.mo"]

   [tool.ablib.builddist.zip-files]
   myapp = ["resources/images/**"]
   ablib = ["resources/images/**"]

Steps
-----

``skip-steps``
   Steps to leave out when ``builddist`` runs without flags that choose steps.
   They are named like the flags, without the dashes in front: ``clean``,
   ``docs``, ``sdist``, ``wheel``, ``win-app``, ``win-zip``, ``win-installer``.
   A flag still runs its step: ``--win-zip`` zips the app even if ``win-zip`` is
   listed here. Default: none.

Documentation
-------------

``docs-scripts``
   Commands that build the HTML documentation, see `Own scripts`_ for their form.
   Default: ``[["docs/make.py"]]``; if this file doesn't exist, the project has
   no documentation. An empty list turns the documentation off.

   The scripts must remove old output themselves, otherwise pages that no longer
   exist are packed, too. If several commands write to ``docs-output``, each may
   only remove its own part, e.g. one subfolder per language:

   .. code-block:: toml

      docs-scripts = [
        ["dev/scripts/translate.py"],
        ["docs/make.py", "en"],
        ["docs/make.py", "de"],
      ]

``docs-output``
   Folder in which the scripts put the HTML files. Its content is zipped and
   copied into the Windows app. Default: ``"docs/build/html"``.

``win-app-docs-dir``
   Folder for the documentation inside the Windows app, relative to the
   executable. Default: ``"docs"``.

The Windows app always gets the documentation, even if the step ``docs`` is left
out; that step only creates the zip file.

Own scripts
-----------

``docs-scripts`` and the following settings are lists of commands, which run one
after the other. A command is a list, too: a Python script, which must exist,
followed by its arguments. Default of the following settings: no commands.

``win-app-pre-scripts``
   Run before the app is frozen, e.g. to fetch or generate files that are packed
   with it.

``win-app-post-scripts``
   Run when the folder of the app is complete, including its documentation, but
   before it is packed; e.g. to sign the executable.

``win-installer-post-scripts``
   Run when the installer is built, e.g. to sign it.

Two placeholders are replaced in the arguments:

- ``{output}``: the folder ``dist/<name>-<version>``, which also contains the
  installer
- ``{app}``: the folder of the app, only in ``win-app-post-scripts``

The scripts run in the project folder with the Python of the project, and only
if their step runs. A failing script stops the build; an app that isn't complete
is removed.

Data files
----------

cx_Freeze packs Python modules, but may leave out other files, such as images
and translations. Name them in one of these tables:

``files``
   Puts the files beside the executable. Use it for files that users open or
   that the app reads by their path, e.g. licences and translations.

``zip-files``
   Puts the files into ``library.zip``, where cx_Freeze stores the modules. Use
   it for files read as package data, e.g. the images of
   :class:`~ablib.ui.imglib.ImageLibrary`. The package itself must be in
   ``library.zip``, too, see ``zip-include-packages`` in `Windows app`_.

Both tables have the same form, ``source = [patterns]``:

- The source is a package, looked up in ``src`` and then among the installed
  ones, or a folder of the project, which starts with a dot: ``"."`` is the
  project folder, ``"./extra"`` a folder in it.
- The patterns are those of :meth:`pathlib.Path.glob`, relative to the source:
  ``*.ico`` matches files directly in it, ``locale/**/*.mo`` those in all
  subfolders of ``locale``. A pattern without any files is an error.

The files keep their path relative to the source. Only ``zip-files`` puts the
name of the source in front of it:

.. list-table::
   :header-rows: 1

   * - Table
     - Entry
     - Example of a file in the app
   * - ``files``
     - ``"." = ["LICENSE.txt"]``
     - ``LICENSE.txt``
   * - ``files``
     - ``"./extra" = ["*.bat"]``
     - ``start.bat``
   * - ``files``
     - ``myapp = ["locale/**/*.mo"]``
     - ``locale/de/LC_MESSAGES/myapp.mo``
   * - ``zip-files``
     - ``myapp = ["resources/images/**"]``
     - ``library.zip/myapp/resources/images/open.svg``

Which files of ``ablib`` an app needs is explained in :doc:`images` and
:doc:`translation`.

Windows app
===========

The app is frozen with `cx_Freeze <https://cx-freeze.readthedocs.io>`_: the
result runs without an installed Python. Add ``cx-freeze`` to the development
dependencies and describe the executable:

.. code-block:: toml

   [dependency-groups]
   dev = ["cx-freeze>=8.7 ; sys_platform == 'win32'"]

   [[tool.cxfreeze.executables]]
   script = "src/myapp/__main__.py"
   base = "gui"  # no console window
   target-name = "myapp"
   icon = "src/myapp/resources/app.ico"

   [tool.cxfreeze.build_exe]
   excludes = ["tkinter"]
   # All packages in library.zip, as 'zip-files' needs it
   zip-include-packages = ["*"]
   zip-exclude-packages = []

``builddist`` sets the options ``build_exe``, ``path``, ``include_files`` and
``zip_includes`` of cx_Freeze itself; they are errors in this table. Use ``files``
and ``zip-files`` instead of the last two.

Installer
=========

It needs `Inno Setup <https://jrsoftware.org/isinfo.php>`_ with ``iscc`` on
``PATH``, and ``setup.iss`` in the project folder. The script gets no arguments:
it finds the version and the folders itself, so that it also compiles in Inno
Setup. ``MyAppName`` in lower case must be the ``name`` of the project, as the
folder in ``dist`` is named after it.

This is the beginning of such a script; the sections for files and shortcuts
follow as usual, with ``{#MyAppSourceDir}`` as the source of the files:

.. code-block:: iss

   ; Settings of this project
   #define MyAppName "MyApp"
   #define MyAppExeName "myapp.exe"

   ; Derived from 'pyproject.toml' and the folders of 'builddist'
   #define MyAppVersion StringChange(ReadIni(AddBackslash(SourcePath) + "pyproject.toml", "project", "version"), '"', '')
   #define MyAppOutputDir AddBackslash(SourcePath) + "dist\" + LowerCase(MyAppName) + "-" + MyAppVersion
   #define MyAppSourceDir MyAppOutputDir + "\win-app"
   #if !FileExists(MyAppSourceDir + "\" + MyAppExeName)
     #error No app of this version, run builddist --win-app
   #endif

   [Setup]
   AppName={#MyAppName}
   AppVersion={#MyAppVersion}
   OutputDir={#MyAppOutputDir}
   OutputBaseFilename={#LowerCase(MyAppName)}-{#MyAppVersion}-win-installer
   ; Must be numeric, but MyAppVersion can be '2.9.0rc1': use the exe's file version
   VersionInfoVersion={#GetVersionNumbersString(MyAppSourceDir + "\" + MyAppExeName)}
