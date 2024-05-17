# Assorted Base Library

The package Assorted Base Library (ablib) is a library that contains various,
general base modules and tools for general use in other projects.

## Requirements

To be done ...

## Build

Before executing the commands you have to enter inside the package via the
command line.

```bash
cd swttools
```

### Source package

```bash
python setup.py sdist
```

The source package will be generated in the directory `dist`. After it the
intermediate directory `*.egg-info` will appear inside the package. You may
remove these for your own.

## Install

### Local

Use the following command to install it locally in editable mode (`-e` or
`--editable`). At the best in a specific virtual environment.

```bash
pip install -e .
```

Note: For installing in editable mode you don't need to run a build process
before. Just run the above single command. Simple and easy. And all changes
inside the source will be directly reflected in the environment you installed
it.
