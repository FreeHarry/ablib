# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains specific classes and functions for handle CAD-environment things. It
currently supports opening cadfiles in the Tebis-Cad-System.
"""

import codecs
import configparser
import copy
import glob
import logging
import os
import re
import shutil
import subprocess
from collections.abc import Mapping

import win32api

import ablib.etc
import ablib.ospath

logger = logging.getLogger(__name__)

# This is the default configuration buffer for the Tebis-Cad-System. It
# designates all necessary sections and options.
TEBIS_DEFAULT_CONFIG = {
    "General": {
        "appdir": "",
        "cnfbuilder": "",
        "publicdir": "",
        "userdir": "",
        "tempdir": "",
        "cctdir": "",
        "workdir": "",
    },
    "ReplaceTable": {},
    "CCT": {},
}

# ============================================================================ #
# Helper functions


def detect_encoding(fname):
    """
    Detect and return the correct encoding for Tebis config files. It checks to
    the encoding 'utf-8-sig' (uft-8 with BOM) and returns it. Otherwise `None `
    is returned, which stands for the platform dependent default encoding.

    The reason is, because since Tebis V4.1 the used encoding for some Tebis
    config files seems to be 'utf-8-sig', whereas it is for previous versions
    the platform dependent default encoding.
    """
    encoding = None
    if os.path.exists(fname):
        with open(fname, "rb") as f:
            if f.read(3) == codecs.BOM_UTF8:
                encoding = "utf-8-sig"
    return encoding


def read_tebis_version_ini(appdir):
    """
    Read and return the current Tebis version information, loaded from the
    'version.ini' according the given application base dir.
    """
    tebis_ini = os.path.join(appdir, "version.ini")
    cfgfile = configparser.ConfigParser(strict=False, interpolation=None)
    cfgfile.read([tebis_ini], encoding=detect_encoding(tebis_ini))
    return cfgfile


def make_drive_logical(path, surrogate=None):
    """
    Ensure the drive part of the given path is a logical drive letter. If not
    convert it from the UNC share point part before returning the path. In case
    of errors return the surrogate path.
    """
    sharepoint, tail = os.path.splitdrive(path)
    if len(sharepoint) == 2 and sharepoint.endswith(":"):
        return path
    drives = win32api.GetLogicalDriveStrings().split("\0")[:-1]
    for drive in drives:
        try:
            if os.path.samefile(drive, sharepoint):
                return os.path.join(drive, tail)
        except OSError:
            pass
    return surrogate


# ============================================================================ #


class ConfigError(Exception):
    pass


class TebisConfig(Mapping):
    def __init__(self, default={}):
        """
        Contains the tebis configuration, loaded from one or more config files.
        """
        # Initialize the default structure; the hierarchy is the same as
        # in module configparser
        self.default = default
        self.config = {}
        self.clear()

    def __str__(self):
        lines = []
        for section in self.sections():
            lines.append(section)
            for option, value in self.items(section):
                lines.append("  {:20s}: {}".format(option, value))
        return "\n".join(lines)

    def __repr__(self):
        return str(self)

    def __getitem__(self, key):
        return self.config[key]

    def __len__(self):
        return len(self.config)

    def __iter__(self):
        return iter(self.config)

    # ========== #

    def clear(self):
        """Clear the config dictionary"""
        self.config.clear()
        self.config.update(copy.deepcopy(self.default))

    def add(self, *paths):
        """
        Add the configuration from the given paths in its order. The
        options from the subsequent files will overwrite previous options.
        """
        # Reject empty and invalid paths
        paths = [p for p in paths if p and os.path.exists(p)]
        if not paths:
            return

        # Read config files
        cfgfile = configparser.ConfigParser(strict=False, interpolation=None)
        cfgfile.read(paths, encoding="utf-8")
        for section in cfgfile.sections():
            for option, value in cfgfile.items(section):
                self.set(section.strip(), option.strip(), value.strip())

    def set(self, section, option, value):
        """Set the value to the section and option"""
        if section == "General":
            if option not in self.default["General"]:
                logger.warning("Option '%s' is not valid", option)
                return
            value = os.path.expandvars(value)
        elif section == "ReplaceTable":
            findstr, replstr = ablib.etc.save_eval(value)
            findregex = re.compile(findstr, flags=re.M)
            value = [findregex, replstr]
        elif section.startswith("CCT"):
            if value.startswith("#"):
                return
            elif section.count(":") > 1:
                raise ConfigError(
                    "Multiple colons in section '{}'".format(section)
                )
            section = ":".join(
                [e.strip() for e in section.split(":")]
            )  # normalize it!
            value = os.path.expandvars(value)

        options = self.config.setdefault(section, {})
        options[option] = value

    def sections(self):
        """Return the list of sections"""
        return list(self.config.keys())

    def items(self, section):
        """Return the list of items to the given section"""
        return list(self.config[section].items())

    def options(self, section):
        """Return the list of options to the given section"""
        return list(self.config[section].keys())

    def values(self, section):
        """Return the list of values to the given section"""
        return list(self.config[section].values())


class TebisEnv:
    def __init__(self, cfgpath, cfgpath_user="", cachedir=None):
        """
        Initialize the tebis environment for opening tebis cadfiles.

        cfgpath = the common configuration file
        cfgpath_user = the user configuration file
        cachedir = path to a directory which stores cached data of the loaded
                   configuration files for the case that them aren't accessible
                   while using in a environment.
        """
        self.cfgpath = cfgpath
        self.cfgpath_user = cfgpath_user
        self.cachedir = cachedir
        self.filecache = ablib.ospath.FileCache(self.cachedir)

        # Holds the current active configuration
        self._configbuf = None

    def get_config(self):
        """
        Return the current configuration buffer. It will automatically updated
        if the underlying config files are changed.
        """
        if self._configbuf is None or self.filecache.modified(
            self.cfgpath, self.cfgpath_user
        ):
            self.reset_config(self.cfgpath, self.cfgpath_user)
        return self._configbuf

    def reset_config(self, cfgpath=None, cfgpath_user=None):
        """
        Clear the current configuration buffer and optionally reset the
        configuration files.
        """
        if cfgpath is not None:
            self.cfgpath = cfgpath
            self.filecache.add(self.cfgpath)
            if self.cachedir:
                cfgpath = self.filecache.get(self.cfgpath)
        if cfgpath_user is not None:
            self.cfgpath_user = cfgpath_user
            self.filecache.add(self.cfgpath_user)
            if self.cachedir:
                cfgpath_user = self.filecache.get(self.cfgpath_user)

        if self._configbuf is None:
            self._configbuf = TebisConfig(TEBIS_DEFAULT_CONFIG)
        else:
            self._configbuf.clear()
        self._configbuf.add(
            cfgpath or self.cfgpath, cfgpath_user or self.cfgpath_user
        )

    def get_cct_data(self):
        """Return a list of cctgroup/cctfile pairs."""
        cctpairs = []
        config = self.get_config()
        general_options = config["General"]
        for section in config.sections():
            if section.startswith("CCT"):
                cctgroup = section.split(":")[1] if ":" in section else None
                for option, value in config.items(section):
                    if option in general_options:
                        continue
                    elif not value:
                        cctpairs.append((None, "---"))
                    else:
                        cctpairs.append((cctgroup, value))
        return cctpairs

    def popen_cad(
        self,
        cadfile,
        cctfile,
        cctgroup=None,
        workdir=None,
        wait=False,
        suppress_msg=False,
    ):
        """
        Open the given cadfile in a new process and in accordance to the given
        cct-templates. It returns the process id.

        cadfile = the cadfile path. It can be any type of file which are
                  possible to open with Tebis. If the file doesn't exist
                  normally Tebis tries to create a new file.
        cctfile = the cctfile path
        cctgroup = the group where the cctfile belongs to
        workdir = by default the workdir is the dir of the cadfile. You can
                  set a specific one here.
        wait = if True it will wait for child process to terminate
        suppress_msg = suppress stdout and stderr messages from the child
                       process
        """
        # Without cfgfile the last loaded configuration is returned.
        # On this place it is always done previously.
        config = self.get_config()

        # Make a copy, because some options will changed inside this function
        general = copy.copy(config["General"])

        # Update options from the copied section 'General' with the options
        # from the given cctgroup if there are one.
        if cctgroup is not None:
            cctsection = config[":".join(["CCT", cctgroup])]
            for option in config["General"]:
                if option in cctsection:
                    general[option] = cctsection[option]

        # Check cctfile
        if cctfile:
            cctfile = os.path.join(general["cctdir"], cctfile)
            cctpattern = os.path.join(os.path.dirname(cctfile), "*.cct")
            for cct in glob.glob(cctpattern):
                self.filecache.add(cct)
            if self.cachedir:
                cctfile = self.filecache.get(cctfile)

        if not (cctfile and os.path.exists(cctfile)):
            raise OSError("Tebis CCT template doesn't exist!")

        # Read the cctfile and try to create local library and template dirs;
        # it prevents various bugs because of nonexisting paths if Tebis
        # doesn't found this paths before opening.
        with open(cctfile, "r", encoding=detect_encoding(cctfile)) as f:
            cctfile_buf = f.read()
        local_dirs = re.findall(
            "^ *PATH/(LIBRARIES|TEMPLATES) *: *(.+) *$", cctfile_buf, re.M
        )
        for name, path in local_dirs:
            if not os.path.exists(path):
                try:
                    os.makedirs(path)
                except OSError:
                    pass

        # Correct and initialize workdir
        if workdir is not None:
            workdir = make_drive_logical(
                workdir, os.path.expanduser(os.path.join("~", "Documents"))
            )
            general["workdir"] = os.path.join(
                workdir, general["workdir"]
            ).rstrip(r"\/")

        # Build user configuration file path
        tebisinfo = read_tebis_version_ini(general["appdir"])
        userconfigtebis = os.path.join(
            general["userdir"], tebisinfo["APPLICATION"]["displayname"]
        )
        usertebiscfg = os.path.join(
            userconfigtebis, "config", tebisinfo["APPLICATION"]["name"] + ".cfg"
        )

        # Copy tebis user configuration from old release when possible
        if tebisinfo.get("APPLICATION", "previous", fallback=None):
            userconfigtebis_prev = os.path.join(
                general["userdir"], tebisinfo["APPLICATION"]["previous"]
            )
            if not os.path.exists(userconfigtebis):
                if os.path.exists(userconfigtebis_prev):
                    try:
                        shutil.copytree(userconfigtebis_prev, userconfigtebis)
                    except shutil.Error:
                        pass  # We ignore errors here
                else:
                    raise FileNotFoundError(
                        "The Tebis user configuration directory '{}' doesn't "
                        "exist and couldn't be created automatically. Please "
                        "start Tebis once during the Tebis Starter.".format(
                            tebisinfo["APPLICATION"]["displayname"]
                        )
                    )

        # Set and if necessary, correct cnf-builder path
        cnfbuilder = os.path.join(
            os.path.dirname(general["cnfbuilder"]),
            tebisinfo["EXECUTABLES"]["cnfbuilder"],
        )
        if os.path.normcase(general["cnfbuilder"]) != os.path.normcase(
            cnfbuilder
        ):
            logger.warning(
                "Path of 'cnfbuilder' was automatically corrected according "
                "what is specified in Tebis 'version.ini'."
            )

        # Common, additional arguments for the following child processes
        kwargs = {}
        if suppress_msg:
            kwargs["stdout"] = subprocess.DEVNULL
            kwargs["stderr"] = subprocess.DEVNULL

        # Convert the user configuration file with tebis cnf-builder
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = subprocess.SW_HIDE
        command = [
            cnfbuilder,
            "-cct",
            cctfile,
            "-ccd",
            os.path.join(general["appdir"], "version.ccd"),
            "-cfg",
            usertebiscfg,
        ]
        p = subprocess.Popen(command, startupinfo=startupinfo, **kwargs)
        p.wait()

        # Do replacing in user configuration file based on the replace table.
        encoding = detect_encoding(usertebiscfg)
        with open(usertebiscfg, "r", encoding=encoding) as f:
            userconfig_buf = f.read()
        for regex, replstr in config["ReplaceTable"].values():
            replstr = replstr.format(**general)
            replstr_escaped = ablib.etc.escape_replstr(replstr)
            userconfig_buf = regex.sub(replstr_escaped, userconfig_buf)
        with open(usertebiscfg, "w", encoding=encoding) as f:
            f.write(userconfig_buf)

        # Run the main app
        app = tebisinfo["EXECUTABLES"]["mainapp"]
        app_path = os.path.join(general["appdir"], app)
        command = [app_path, cadfile]
        environment = dict(os.environ, tebis_src_workdir=general["workdir"])
        p = subprocess.Popen(command, env=environment, **kwargs)
        if wait:
            p.wait()
        return p.pid
