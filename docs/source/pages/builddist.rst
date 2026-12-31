*************
Building apps
*************

``uv run builddist`` builds all packages of an app that uses ``ablib`` into
``dist/<name>-<version>``:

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
     - ``docs-script``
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

Without flags, all steps run in this order, except the ``skip-steps`` of the
settings. Flags run only these steps, even skipped ones; ``--no-docs`` etc. leave
further steps out. The app gets its documentation in any case.

To pack an app that is built already, use ``--win-zip`` or ``--win-installer``.
``--no-win-app`` also needs ``--no-clean``, as the app would be removed.

Exit codes: 0 no error, 1 the build failed, 2 wrong usage or settings; in the
latter case, nothing was changed.

Projects without a Windows app only need ``uv build``.

Settings
========

All values in ``pyproject.toml`` are optional:

.. code-block:: toml

   [tool.ablib.builddist]
   skip-steps = ["win-zip"]         # default: none; named like the flags
   docs-script = "docs/make.py"     # default; builds the documentation
   docs-output = "docs/build/html"  # default; output of the script
   win-app-docs-dir = "docs"        # default; its folder in the Windows app
   # Python scripts with arguments: before freezing the app, when the app is
   # complete and when the installer is built
   win-app-pre-scripts = [["dev/scripts/fetch_assets.py", "all"]]
   win-app-post-scripts = [["dev/scripts/sign.py", "{app}"]]
   win-installer-post-scripts = [["dev/scripts/sign.py", "{output}"]]

   # Data files beside the executable
   [tool.ablib.builddist.files]
   "." = ["CHANGELOG.md", "LICENSE.txt"]
   "./extra" = ["*.bat"]
   myapp = ["locale/**/*.mo", "resources/*.ico"]
   ablib = ["locale/**/*.mo"]

   # Data files in library.zip, below the package name
   [tool.ablib.builddist.zip-files]
   myapp = ["resources/images/**"]
   ablib = ["resources/images/**"]

``docs-script`` must remove its old output itself, otherwise pages that no longer
exist are packed, too. ``builddist`` only deletes folders inside ``dist``.

The other scripts run in the project folder, and only together with their step. A
failing script stops the build; an app that isn't complete is removed. These
placeholders are replaced in the arguments:

- ``{output}``: the folder ``dist/<name>-<version>``, also of the installer
- ``{app}``: the folder of the app, only in ``win-app-post-scripts``

The keys of the file tables are packages, looked up in ``src`` and then among the
installed ones, or folders of the project, which start with a dot. The patterns
are those of :meth:`pathlib.Path.glob`; one without any files is an error. The
files keep their path relative to the package or folder.

Windows app
===========

The app is frozen with cx_Freeze, configured in its own table. ``builddist`` sets
``build_exe``, ``path``, ``include_files`` and ``zip_includes``, which can't be
set there:

.. code-block:: toml

   [dependency-groups]
   dev = ["cx-freeze>=8.7 ; sys_platform == 'win32'"]

   [[tool.cxfreeze.executables]]
   script = "src/myapp/__main__.py"
   base = "gui"
   target-name = "myapp"
   icon = "src/myapp/resources/app.ico"

   [tool.cxfreeze.build_exe]
   excludes = ["tkinter"]
   zip-include-packages = ["*"]
   zip-exclude-packages = []

Installer
=========

It needs `Inno Setup <https://jrsoftware.org/isinfo.php>`_ with ``iscc`` on
``PATH``. ``setup.iss`` gets no arguments: it finds the version and the folders
itself, so that it also compiles in Inno Setup:

.. code-block:: text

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
