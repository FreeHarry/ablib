"""Classes and functions for the CAD environment.

It currently supports opening CAD files in the Tebis CAD system.
"""

import codecs
import configparser
import contextlib
import copy
import logging
import os
import re
import shutil
import subprocess
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, cast

import ablib.etc
import ablib.ospath
from ablib.ospath import StrPath

logger = logging.getLogger(__name__)

# This is the default configuration buffer for the Tebis-Cad-System. It
# designates all necessary sections and options.
# Sections of options; values are strings or [regex, replacement] pairs
type Sections = dict[str, dict[str, Any]]

TEBIS_DEFAULT_CONFIG: Sections = {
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


def detect_encoding(fname: StrPath) -> str:
    """Detect and return the correct encoding for Tebis config files.

    It checks for the encoding 'utf-8-sig' (utf-8 with BOM) and returns it.
    Otherwise the Windows encoding is returned.

    The reason is, because since Tebis V4.1 the used encoding for some Tebis
    config files seems to be 'utf-8-sig', whereas it is for previous versions
    the Windows encoding.
    """
    encoding = ablib.etc.WIN_ENCODING
    fname = Path(fname)
    if fname.exists():
        with fname.open("rb") as f:
            if f.read(3) == codecs.BOM_UTF8:
                encoding = "utf-8-sig"
    return encoding


def read_tebis_version_ini(appdir: StrPath) -> configparser.ConfigParser:
    """Return the Tebis version info from 'version.ini' in the app base dir."""
    tebis_ini = Path(appdir, "version.ini")
    cfgfile = configparser.ConfigParser(strict=False, interpolation=None)
    cfgfile.read([tebis_ini], encoding=detect_encoding(tebis_ini))
    return cfgfile


def make_drive_logical(
    path: StrPath, surrogate: StrPath | None = None
) -> Path | None:
    """Return the path with its UNC share point replaced by a drive letter.

    In case of errors, return the surrogate path.
    """
    path = Path(path)
    if len(path.drive) == 2 and path.drive.endswith(":"):
        return path
    for drive in os.listdrives():
        try:
            if Path(drive).samefile(path.drive):
                return Path(drive, path.relative_to(path.anchor))
        except OSError:
            pass
    return None if surrogate is None else Path(surrogate)


# ============================================================================ #


class ConfigError(Exception):
    pass


class TebisConfig(Mapping[str, dict[str, Any]]):
    def __init__(self, default: Sections | None = None) -> None:
        """Contain the Tebis configuration loaded from one or more files."""
        # Initialize the default structure; the hierarchy is the same as
        # in module configparser
        self.default = {} if default is None else default
        self.config: Sections = {}
        self.clear()

    def __str__(self) -> str:
        lines = []
        for section in self.sections():
            lines.append(section)
            for option, value in self.items(section):
                lines.append(f"  {option:20s}: {value}")
        return "\n".join(lines)

    def __repr__(self) -> str:
        return str(self)

    def __getitem__(self, key: str) -> dict[str, Any]:
        return self.config[key]

    def __len__(self) -> int:
        return len(self.config)

    def __iter__(self) -> Iterator[str]:
        return iter(self.config)

    # ========== #

    def clear(self) -> None:
        """Clear the config dictionary."""
        self.config.clear()
        self.config.update(copy.deepcopy(self.default))

    def add(self, *paths: StrPath | None) -> None:
        """Add the configuration from the given paths in their order.

        Options of later files overwrite earlier ones.
        """
        # Reject empty and invalid paths; Path("") would be the working dir
        valid = [p for p in paths if p and Path(p).exists()]
        if not valid:
            return

        # Read config files
        cfgfile = configparser.ConfigParser(strict=False, interpolation=None)
        cfgfile.read(valid, encoding="utf-8")
        for section in cfgfile.sections():
            for option, value in cfgfile.items(section):
                self.set(section.strip(), option.strip(), value.strip())

    def set(self, section: str, option: str, value: str) -> None:
        """Set the value to the section and option.

        Raise :exc:`ConfigError` if a CCT section contains multiple colons.
        """
        item: object = value
        if section == "General":
            if option not in self.default["General"]:
                logger.warning("Option '%s' is not valid", option)
                return
            item = os.path.expandvars(value)
        elif section == "ReplaceTable":
            findstr, replstr = cast(
                "tuple[str, str]", ablib.etc.save_eval(value)
            )
            findregex = re.compile(findstr, flags=re.M)
            item = [findregex, replstr]
        elif section.startswith("CCT"):
            if value.startswith("#"):
                return
            elif section.count(":") > 1:
                raise ConfigError(f"Multiple colons in section '{section}'")
            section = ":".join(
                [e.strip() for e in section.split(":")]
            )  # normalize it!
            item = os.path.expandvars(value)

        options = self.config.setdefault(section, {})
        options[option] = item

    def sections(self) -> list[str]:
        """Return the list of sections."""
        return list(self.config.keys())

    # Public API: per section, unlike Mapping.items
    def items(self, section: str) -> list[tuple[str, Any]]:  # ty: ignore[incompatible-method-override]
        """Return the list of items to the given section."""
        return list(self.config[section].items())

    def options(self, section: str) -> list[str]:
        """Return the list of options to the given section."""
        return list(self.config[section].keys())

    # Public API: per section, unlike Mapping.values
    def values(self, section: str) -> list[Any]:  # ty: ignore[incompatible-method-override]
        """Return the list of values to the given section."""
        return list(self.config[section].values())


class TebisEnv:
    def __init__(
        self,
        cfgpath: StrPath,
        cfgpath_user: StrPath = "",
        cachedir: StrPath | None = None,
    ) -> None:
        """Initialise the Tebis environment for opening Tebis CAD files.

        :param cfgpath: Common configuration file.
        :param cfgpath_user: User configuration file; empty for none.
        :param cachedir: Directory for cached copies of the loaded
            configuration files, used when they aren't accessible.
        """
        self.cfgpath = cfgpath
        self.cfgpath_user = cfgpath_user
        self.cachedir = cachedir
        self.filecache = ablib.ospath.FileCache(self.cachedir)

        # Holds the current active configuration
        self._configbuf: TebisConfig | None = None

    def get_config(self) -> TebisConfig:
        """Return the current configuration buffer.

        It is updated automatically if the underlying config files change.
        """
        if self._configbuf is None or self.filecache.modified(
            self.cfgpath, self.cfgpath_user
        ):
            self.reset_config(self.cfgpath, self.cfgpath_user)
        # Set by reset_config
        return cast("TebisConfig", self._configbuf)

    def reset_config(
        self,
        cfgpath: StrPath | None = None,
        cfgpath_user: StrPath | None = None,
    ) -> None:
        """Clear the configuration buffer; optionally reset the config files."""
        if cfgpath is not None:
            self.cfgpath = cfgpath
            self.filecache.add(self.cfgpath)
            if self.cachedir and self.cfgpath:
                cfgpath = self.filecache.get(self.cfgpath)
        if cfgpath_user is not None:
            self.cfgpath_user = cfgpath_user
            self.filecache.add(self.cfgpath_user)
            if self.cachedir and self.cfgpath_user:
                cfgpath_user = self.filecache.get(self.cfgpath_user)

        if self._configbuf is None:
            self._configbuf = TebisConfig(TEBIS_DEFAULT_CONFIG)
        else:
            self._configbuf.clear()
        self._configbuf.add(
            cfgpath or self.cfgpath, cfgpath_user or self.cfgpath_user
        )

    def get_cct_data(self) -> list[tuple[str | None, str]]:
        """Return a list of cctgroup/cctfile pairs."""
        cctpairs: list[tuple[str | None, str]] = []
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
        cadfile: StrPath,
        cctfile: StrPath | None,
        cctgroup: str | None = None,
        workdir: StrPath | None = None,
        wait: bool = False,
        suppress_msg: bool = False,
    ) -> int:
        """Open the cadfile in a new process according to the cct-templates.

        It returns the process id.

        :param cadfile: CAD file path; any file type Tebis can open. If the
            file doesn't exist, Tebis normally tries to create it.
        :param cctfile: Path of the cct file, relative to the cct dir.
        :param cctgroup: Group the cct file belongs to.
        :param workdir: Working dir; by default the dir of the CAD file.
        :param wait: Wait for the child process to terminate.
        :param suppress_msg: Suppress stdout and stderr messages of the child
            process.
        :raises OSError: If the cct file is missing.
        :raises FileNotFoundError: If the Tebis user configuration dir is
            missing and can't be created.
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

        # Check cctfile; Path("") would be the working dir
        if cctfile is None or not os.fspath(cctfile):
            raise OSError("Tebis CCT template doesn't exist!")
        cctfile = Path(general["cctdir"], cctfile)
        for cct in cctfile.parent.glob("*.cct"):
            self.filecache.add(cct)
        if self.cachedir:
            cctfile = self.filecache.get(cctfile)
        if not cctfile.exists():
            raise OSError("Tebis CCT template doesn't exist!")

        # Read the cctfile and try to create local library and template dirs;
        # it prevents various bugs because of nonexisting paths if Tebis
        # doesn't found this paths before opening.
        cctfile_buf = cctfile.read_text(encoding=detect_encoding(cctfile))
        local_dirs = re.findall(
            "^ *PATH/(LIBRARIES|TEMPLATES) *: *(.+) *$", cctfile_buf, re.M
        )
        for _name, path in local_dirs:
            with contextlib.suppress(OSError):
                Path(path).mkdir(parents=True, exist_ok=True)

        # Correct and initialize workdir
        # The options stay strings: they fill the replace table templates
        if workdir is not None:
            surrogate = Path.home() / "Documents"
            workdir = make_drive_logical(workdir, surrogate) or surrogate
            general["workdir"] = str(Path(workdir, general["workdir"]))

        # Build user configuration file path
        tebisinfo = read_tebis_version_ini(general["appdir"])
        userconfigtebis = Path(
            general["userdir"], tebisinfo["APPLICATION"]["displayname"]
        )
        usertebiscfg = (
            userconfigtebis
            / "config"
            / f"{tebisinfo['APPLICATION']['name']}.cfg"
        )

        # Copy tebis user configuration from old release when possible
        if tebisinfo.get("APPLICATION", "previous", fallback=None):
            userconfigtebis_prev = Path(
                general["userdir"], tebisinfo["APPLICATION"]["previous"]
            )
            if not userconfigtebis.exists():
                if userconfigtebis_prev.exists():
                    # Copy errors are ignored
                    with contextlib.suppress(shutil.Error):
                        shutil.copytree(userconfigtebis_prev, userconfigtebis)
                else:
                    raise FileNotFoundError(
                        "The Tebis user configuration directory '{}' doesn't "
                        "exist and couldn't be created automatically. Please "
                        "start Tebis once during the Tebis Starter.".format(
                            tebisinfo["APPLICATION"]["displayname"]
                        )
                    )

        # Set and if necessary, correct cnf-builder path
        cnfbuilder = (
            Path(general["cnfbuilder"]).parent
            / tebisinfo["EXECUTABLES"]["cnfbuilder"]
        )
        # On Windows Path compares ignoring case
        if Path(general["cnfbuilder"]) != cnfbuilder:
            logger.warning(
                "Path of 'cnfbuilder' was automatically corrected according "
                "what is specified in Tebis 'version.ini'."
            )

        # Common, additional arguments for the following child processes
        kwargs: dict[str, Any] = {}
        if suppress_msg:
            kwargs["stdout"] = subprocess.DEVNULL
            kwargs["stderr"] = subprocess.DEVNULL

        # Convert the user configuration file with tebis cnf-builder
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = subprocess.SW_HIDE
        command = [
            str(cnfbuilder),
            "-cct",
            str(cctfile),
            "-ccd",
            str(Path(general["appdir"], "version.ccd")),
            "-cfg",
            str(usertebiscfg),
        ]
        # Tebis' own tool, from its installation directory
        p = subprocess.Popen(command, startupinfo=startupinfo, **kwargs)  # noqa: S603
        p.wait()

        # Do replacing in user configuration file based on the replace table.
        encoding = detect_encoding(usertebiscfg)
        userconfig_buf = usertebiscfg.read_text(encoding=encoding)
        for regex, replstr in config["ReplaceTable"].values():
            replstr = replstr.format(**general)
            replstr_escaped = ablib.etc.escape_replstr(replstr)
            userconfig_buf = regex.sub(replstr_escaped, userconfig_buf)
        usertebiscfg.write_text(userconfig_buf, encoding=encoding)

        # Run the main app
        app = tebisinfo["EXECUTABLES"]["mainapp"]
        command = [str(Path(general["appdir"], app)), os.fspath(cadfile)]
        environment = dict(os.environ, tebis_src_workdir=general["workdir"])
        # Tebis' main app, from its installation directory
        p = subprocess.Popen(command, env=environment, **kwargs)  # noqa: S603
        if wait:
            p.wait()
        return p.pid
