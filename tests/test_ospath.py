"""Tests for ``ablib.ospath``."""

import atexit
import io
import os
import re
import shutil
import subprocess
import sys
import types
import webbrowser

import pytest
from hypothesis import given
from hypothesis import strategies as st

import ablib
from ablib import ospath


class Recorder:
    """Callable that records its calls and returns a fixed result."""

    def __init__(self, result=None, error=None):
        self.calls = []
        self.result = result
        self.error = error

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.error:
            raise self.error
        return self.result


@pytest.fixture
def popen(monkeypatch):
    recorder = Recorder()
    monkeypatch.setattr(subprocess, "Popen", recorder)
    return recorder


@pytest.fixture
def fake_winnt(monkeypatch):
    """Use a stub winnt module, as on Windows."""
    winnt = types.SimpleNamespace(
        del2recycler=Recorder((0, False)),
        get_drives=lambda: [("C:\\", ospath.DRIVE_FIXED)],
        get_volume_name=lambda path: "System",
        get_special_folders=lambda: [("Desktop", "C:\\Desktop")],
    )
    monkeypatch.setattr(ospath, "IS_WIN32", True)
    monkeypatch.setitem(sys.modules, "ablib.winnt", winnt)
    monkeypatch.setattr(ablib, "winnt", winnt, raising=False)
    return winnt


def make_tree(root, paths):
    """Create files and dirs (trailing '/') below root."""
    for path in paths:
        target = root / path
        if path.endswith("/"):
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(path, encoding="utf-8")
    return root


# ============================================================================ #
# Various mixed functions


def test_samepath(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert ospath.samepath("a", tmp_path / "a")
    assert not ospath.samepath("a", "b")


def test_trim_end_keeps_posix_path():
    assert ospath.trim_end("/a/b/") == "/a/b/"
    assert ospath.trim_end("") == ""


def test_trim_end_on_windows(monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    assert ospath.trim_end("C:\\dir\\/") == "C:\\dir"
    assert ospath.trim_end("C:\\") == "C:" + os.sep


@pytest.mark.parametrize(
    ("side", "expected"), [("R", "...ij"), ("c", "a...j"), ("L", "ab...")]
)
def test_trimname_sides(side, expected):
    assert ospath.trimname("abcdefghij", 5, side) == expected


def test_trimname_short_name_and_long_ellipsis():
    assert ospath.trimname("abc", 5) == "abc"
    assert ospath.trimname("abcdef", 2) == ".."


@given(
    st.text(max_size=30),
    st.integers(min_value=0, max_value=40),
    st.sampled_from("RCL"),
)
def test_trimname_never_exceeds_maxlen(name, maxlen, side):
    trimmed = ospath.trimname(name, maxlen, side)
    assert len(trimmed) == min(len(name), maxlen)


def test_trimpath():
    path = "/" + "x" * 60
    assert ospath.trimpath(path, 20) == "/..." + "x" * 16
    assert ospath.trimpath("/short") == "/short"


def test_validpath(tmp_path):
    (tmp_path / "file").write_text("", encoding="utf-8")
    assert ospath.validpath(str(tmp_path)) == str(tmp_path)
    assert ospath.validpath("file", "/missing", str(tmp_path)) == str(
        tmp_path / "file"
    )
    assert ospath.validpath("none", str(tmp_path)) is None
    assert ospath.validpath("/none", str(tmp_path)) is None


def test_splitdir():
    path = os.path.join("/a", "b", "c", "d")
    assert ospath.splitdir(path, "b") == ("/a", os.path.join("b", "c", "d"))
    assert ospath.splitdir(path, re.compile("c+")) == (
        "/a/b",
        os.path.join("c", "d"),
    )


def test_splitdir_tolerant_and_strict():
    path = os.path.join("/a", "bxb", "c")
    assert ospath.splitdir(path, "x") == ("/a", os.path.join("bxb", "c"))
    assert ospath.splitdir(path, "x", tolerant=False) == (path, "")
    assert ospath.splitdir(path, re.compile("z")) == (path, "")


def test_copyfile_copies_only_changed_files(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    src.write_text("data", encoding="utf-8")
    ospath.copyfile(src, dst)
    assert dst.read_text(encoding="utf-8") == "data"
    recorder = Recorder()
    ospath.copyfile(src, dst, recorder)
    assert recorder.calls == []
    dst.write_text("other", encoding="utf-8")
    ospath.copyfile(src, dst, recorder)
    assert len(recorder.calls) == 1


def test_expand(monkeypatch):
    monkeypatch.setenv("HOME", "/home/fictional")
    monkeypatch.setenv("ABLIB_TEST_DIR", "sub")
    assert ospath.expand("~/$ABLIB_TEST_DIR") == "/home/fictional/sub"


@pytest.mark.parametrize(
    ("mode", "repl", "expected"),
    [
        (0, None, "/d/c.txt"),
        (0, ("c", "e"), "/d/e.txt"),
        (1, None, "/d/a/b/c.txt"),
        (2, None, "/d/a/b/c.txt"),
        ("/a", None, "/d/b/c.txt"),
        ("/x", None, "/d/a/b/c.txt"),
    ],
)
def test_fnform(mode, repl, expected):
    assert ospath.fnform("/a/b/c.txt", mode, "/d", repl) == expected


def test_fnform_on_windows_strips_both_separators(monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    assert ospath.fnform("\\a/", 2, "d") == os.path.join("d", "a")


def test_fnform_invalid_mode():
    with pytest.raises(ValueError, match="mode"):
        ospath.fnform("a", 3)


# ============================================================================ #
# Starting and opening


def test_startfile_posix(popen, monkeypatch):
    ospath.startfile("/x")
    monkeypatch.setattr(sys, "platform", "darwin")
    ospath.startfile("/y")
    assert [c[0][0] for c in popen.calls] == [
        ["xdg-open", "/x"],
        ["open", "/y"],
    ]


def test_startfile_windows(popen, monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    started = Recorder()
    monkeypatch.setattr(os, "startfile", started, raising=False)
    ospath.startfile("x.txt")
    assert started.calls == [(("x.txt",), {})]
    monkeypatch.setattr(os, "startfile", Recorder(error=OSError("no app")))
    with pytest.raises(OSError, match="no app"):
        ospath.startfile("x.txt")
    ospath.startfile("x.txt", open_with_fallback=True)
    assert popen.calls[0][0][0][0] == "rundll32.exe"


def test_open_in_file_manager_posix(tmp_path, monkeypatch):
    started = Recorder()
    monkeypatch.setattr(ospath, "startfile", started)
    (tmp_path / "file").write_text("", encoding="utf-8")
    ospath.open_in_file_manager(str(tmp_path))
    ospath.open_in_file_manager(str(tmp_path / "file"))
    ospath.open_in_file_manager(str(tmp_path / "missing"))
    assert [c[0][0] for c in started.calls] == [str(tmp_path)] * 2


def test_open_in_file_manager_windows(tmp_path, popen, monkeypatch):
    monkeypatch.setattr(ospath, "IS_WIN32", True)
    (tmp_path / "file").write_text("", encoding="utf-8")
    ospath.open_in_file_manager(str(tmp_path))
    ospath.open_in_file_manager(str(tmp_path / "file"))
    ospath.open_in_file_manager(str(tmp_path / "missing"))
    commands = [c[0][0] for c in popen.calls]
    assert commands[0].startswith("explorer.exe /E, ")
    assert commands[1].startswith("explorer.exe /E, /select, ")
    assert len(commands) == 2


def test_open_default_webbrowser(monkeypatch):
    opened = Recorder()
    monkeypatch.setattr(webbrowser, "open_new_tab", opened)
    ospath.open_default_webbrowser("https://example.org")
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setattr(os, "startfile", Recorder(), raising=False)
    ospath.open_default_webbrowser("https://example.org")
    monkeypatch.setattr(os, "startfile", Recorder(error=OSError()))
    ospath.open_default_webbrowser("https://example.org")
    assert len(opened.calls) == 2


@pytest.fixture
def restart(monkeypatch):
    calls = types.SimpleNamespace(
        execv=Recorder(),
        exitfuncs=Recorder(),
        call=Recorder(3),
        exit=Recorder(),
    )
    monkeypatch.setattr(os, "execv", calls.execv)
    monkeypatch.setattr(atexit, "_run_exitfuncs", calls.exitfuncs)
    monkeypatch.setattr(subprocess, "call", calls.call)
    monkeypatch.setattr(os, "_exit", calls.exit)
    return calls


def test_restart_app_replaces_process(restart, monkeypatch):
    monkeypatch.setattr(sys, "stdout", None)
    ospath.restart_app()
    args = [sys.executable, ospath._ARGV0]
    assert restart.execv.calls == [((sys.executable, args), {})]
    assert len(restart.exitfuncs.calls) == 1


def test_restart_app_frozen_and_own_args(restart, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    ospath.restart_app()
    ospath.restart_app(["/bin/app", "-x"])
    assert restart.execv.calls[0][0] == (sys.executable, [sys.executable])
    assert restart.execv.calls[1][0] == ("/bin/app", ["/bin/app", "-x"])


def test_restart_app_windows_waits_for_child(restart, monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    ospath.restart_app(["app.exe"])
    assert restart.call.calls == [((["app.exe"],), {})]
    assert restart.exit.calls == [((3,), {})]


# ============================================================================ #
# Trash and links


def test_can_trash(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert not ospath.can_trash()
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/gio")
    assert ospath.can_trash()


def test_trash_without_paths():
    assert ospath.trash([]) == []


def test_trash_with_gio(monkeypatch):
    monkeypatch.setattr(ospath, "can_trash", lambda: True)
    run = Recorder(subprocess.CompletedProcess([], 0, stderr=""))
    monkeypatch.setattr(subprocess, "run", run)
    assert ospath.trash(["-a"]) == []
    assert run.calls[0][0][0] == ["gio", "trash", "--", "-a"]
    run.result = subprocess.CompletedProcess([], 1, stderr="failed\n")
    assert ospath.trash(["x"]) == ["failed"]


def test_trash_deletes_permanently(tmp_path, monkeypatch):
    monkeypatch.setattr(ospath, "can_trash", lambda: False)
    make_tree(tmp_path, ["dir/file", "file"])
    paths = [str(tmp_path / "dir"), str(tmp_path / "file")]
    assert ospath.trash(paths) == []
    assert list(tmp_path.iterdir()) == []
    (error,) = ospath.trash([str(tmp_path / "missing")], allowundo=False)
    assert "missing" in error


def test_trash_on_windows(fake_winnt):
    assert ospath.trash(["a"]) == []
    assert fake_winnt.del2recycler.calls == [
        (("a",), {"allowundo": True, "silent": True})
    ]
    fake_winnt.del2recycler.result = (5, False)
    (error,) = ospath.trash(["a"], allowundo=False)
    assert "5" in error


def test_links_only_on_windows(monkeypatch):
    assert not ospath.is_link("a.lnk")
    assert ospath.strip_link_ext("a.lnk") == "a.lnk"
    monkeypatch.setattr(ospath, "IS_WIN32", True)
    assert ospath.is_link("a.LNK")
    assert ospath.strip_link_ext("a.lnk") == "a"
    assert ospath.strip_link_ext("a.txt") == "a.txt"


# ============================================================================ #
# Application directories


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    return tmp_path


def test_xdg_user_dirs(home):
    assert ospath._get_xdg_user_dirs() == {"DESKTOP": str(home / "Desktop")}
    config = home / ".config"
    config.mkdir()
    (config / "user-dirs.dirs").write_text(
        '# comment\nXDG_DOCUMENTS_DIR="$HOME/Docs"\nXDG_X\n',
        encoding="utf-8",
    )
    assert ospath._get_xdg_user_dirs()["DOCUMENTS"] == str(home / "Docs")


def test_user_config_dir_per_platform(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert ospath.user_config_dir("app", "brand") == str(
        home / ".config" / "brand" / "app"
    )
    monkeypatch.setenv("XDG_CONFIG_HOME", "/xdg")
    assert ospath.user_config_dir() == "/xdg"
    monkeypatch.setattr(sys, "platform", "darwin")
    assert ospath.user_config_dir("app") == str(
        home / "Library" / "Preferences" / "app"
    )
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", "/appdata")
    assert ospath.user_config_dir("app") == "/appdata/app"
    monkeypatch.delenv("APPDATA")
    assert ospath.user_config_dir() == str(home)


def test_user_config_dir_moves_into_brand(home, caplog):
    old = home / ".config" / "app"
    old.mkdir(parents=True)
    with caplog.at_level("INFO"):
        path = ospath.user_config_dir("app", "brand", move=True)
    assert path == str(home / ".config" / "brand" / "app")
    assert os.path.isdir(path)
    assert not old.exists()
    assert "moved" in caplog.text


def test_site_config_dir_per_platform(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert ospath.site_config_dir("app", "brand") == "/etc/xdg/brand/app"
    monkeypatch.setattr(sys, "platform", "darwin")
    assert ospath.site_config_dir().startswith("/Library/Preferences")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("PROGRAMDATA", "/data")
    assert ospath.site_config_dir("app") == "/data/app"


# ============================================================================ #
# Drives and special folders


MOUNTS = """\
/dev/sda1 / ext4 rw 0 0
/dev/sdb1 /media/user/USB\\040Stick vfat rw 0 0
server:/share /mnt/share nfs rw 0 0
/dev/sr0 /run/media/user/DVD iso9660 ro 0 0
//server/x /srv/x cifs rw 0 0
tmpfs /tmp tmpfs rw 0 0

"""


def fake_open(text=None):
    def opener(*args, **kwargs):
        if text is None:
            raise OSError("no file")
        return io.StringIO(text)

    return opener


def test_get_drives_from_proc_mounts(home, monkeypatch):
    monkeypatch.setattr(ospath, "open", fake_open(MOUNTS), raising=False)
    assert ospath.get_drives() == [
        ("/", ospath.DRIVE_FIXED),
        (str(home), ospath.DRIVE_FIXED),
        ("/media/user/USB Stick", ospath.DRIVE_REMOVABLE),
        ("/mnt/share", ospath.DRIVE_REMOTE),
        ("/run/media/user/DVD", ospath.DRIVE_CDROM),
        ("/srv/x", ospath.DRIVE_REMOTE),
    ]


def test_get_drives_from_macos_volumes(home, monkeypatch):
    monkeypatch.setattr(ospath, "open", fake_open(), raising=False)
    isdir = os.path.isdir
    monkeypatch.setattr(os.path, "isdir", lambda p: p == "/Volumes" or isdir(p))
    monkeypatch.setattr(os, "listdir", lambda p: ["Disk"])
    assert ospath.get_drives()[2:] == [
        ("/Volumes/Disk", ospath.DRIVE_REMOVABLE)
    ]


def test_get_drives_without_mounts(home, monkeypatch):
    monkeypatch.setattr(ospath, "open", fake_open(), raising=False)
    monkeypatch.setattr(os.path, "isdir", lambda p: False)
    assert len(ospath.get_drives()) == 2


def test_get_volume_name():
    assert ospath.get_volume_name("/media/stick/") == "stick"
    assert ospath.get_volume_name("/") == os.sep


def test_get_special_folders(home, monkeypatch):
    make_tree(home, ["Desktop/", ".config/", "tmp/"])
    monkeypatch.setenv("TMPDIR", str(home / "tmp"))
    assert dict(ospath.get_special_folders()) == {
        "Home": str(home),
        "Desktop": str(home / "Desktop"),
        "Application data": str(home / ".config"),
        "Temporary directory": str(home / "tmp"),
    }


def test_windows_drives_and_folders(fake_winnt):
    assert ospath.get_drives() == [("C:\\", ospath.DRIVE_FIXED)]
    assert ospath.get_volume_name("C:\\") == "System"
    assert ospath.get_special_folders() == [("Desktop", "C:\\Desktop")]


# ============================================================================ #
# Sizes


def test_size_units():
    assert ospath.b(12) == "12 B"
    assert ospath.kb(1) == "1 KB"
    assert ospath.kb(1, 2) == "0.01 KB"
    assert ospath.kb(0) == "0 KB"
    assert ospath.mb(1_500_000, 1) == "1.5 MB"
    assert ospath.gb(2 * 10**9) == "2 GB"
    assert ospath.tb(10**12, 1) == "1.0 TB"


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (999, "999 B"),
        (1000, "1 KB"),
        (2_000_000, "2 MB"),
        (2_000_000_000, "2.0 GB"),
        (3 * 10**12, "3.00 TB"),
    ],
)
def test_ab_selects_unit(size, expected):
    assert ospath.ab(size) == expected


def test_ab_with_bytes():
    assert ospath.ab(2000, with_bytes=True) == "2 KB (2000 B)"


def test_sizes_of_paths(tmp_path):
    make_tree(tmp_path, ["a/1234", "b"])
    assert ospath.b(str(tmp_path / "b")) == "1 B"
    assert ospath.b(str(tmp_path)) == "7 B"
    assert ospath.b("\0") == "0 B"


# ============================================================================ #
# Filters


def test_optimize_filterstr():
    assert ospath.get_optimize_filterstr("abc") == "*abc*"
    assert ospath.get_optimize_filterstr("a?c") == "a?c"
    assert ospath.get_optimize_filterstr("") == ""


def test_filter2pattern():
    pfilter = ospath.get_filter2pattern("*.py|*.txt||!*config*")
    assert pfilter.match("a.py")
    assert pfilter.match("A.TXT")
    assert not pfilter.match("config.py")
    assert not pfilter.match("a.c")
    assert ospath.get_filter2pattern("").match("anything")
    assert ospath.get_filter2pattern("!*.pyc").match("a.py")


def test_filter_kinds():
    assert ospath.Filter("*").include is True
    assert not ospath.Filter(None).match("a")
    regex = ospath.Filter(re.compile("a+$"), ["*b*"])
    assert regex.match("aa")
    assert not regex.match("ab")
    assert ospath.Filter(("x*", "y*"), re.compile("y")).match("x1")
    assert not ospath.Filter(True, True).match("a")


@pytest.mark.parametrize("pattern", [["a", 1], [1, 2], 5])
def test_filter_rejects_wrong_types(pattern):
    with pytest.raises(ValueError, match="type"):
        ospath.Filter(pattern)


@pytest.fixture
def dirs(tmp_path):
    return make_tree(tmp_path, ["[old]/", "o/", "abc/sub/", "axc/", "file.txt"])


def relative(paths, root):
    return sorted(os.path.relpath(p, root) for p in paths)


def test_dirs2pattern_wildcards(dirs):
    def find(pattern):
        return relative(ospath.get_dirs2pattern(str(dirs / pattern)), dirs)

    assert find("a?c") == ["abc", "axc"]
    assert find("*b*") == ["abc"]
    assert find("*/sub") == [os.path.join("abc", "sub")]
    assert find("[old]") == ["[old]"]
    assert find("[o*") == ["[old]"]
    assert find("*]") == ["[old]"]
    assert find("abc") == ["abc"]
    assert find("missing") == []
    assert find("file.txt/*") == []


def test_dirs2pattern_relative_and_normalized(dirs, monkeypatch):
    monkeypatch.chdir(dirs)
    assert relative(ospath.get_dirs2pattern("a*"), ".") == ["abc", "axc"]
    found = ospath.get_dirs2pattern(str(dirs / "x" / ".." / "a*"), True)
    assert relative(found, dirs) == ["abc", "axc"]


def test_dirs2pattern_unreadable_parent(dirs, monkeypatch):
    monkeypatch.setattr(os, "scandir", Recorder(error=OSError()))
    assert ospath.get_dirs2pattern(str(dirs / "*")) == []


def test_info2pattern(dirs):
    info, exclude = ospath.get_info2pattern(f"!{dirs}/a*/**|*.txt|!x*")
    assert exclude
    assert info.subdir
    info, exclude = ospath.get_info2pattern(f"{dirs}/x/../abc", True)
    assert not exclude
    assert not info.subdir
    assert info.roots == [str(dirs / "abc")]


def test_info2pattern_on_windows_converts_slashes(dirs, monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    info, _exclude = ospath.get_info2pattern(f"{dirs}/abc")
    assert info.roots == [str(dirs / "abc")]


# ============================================================================ #
# Info and entries


def test_entry(tmp_path):
    entry = ospath.Entry(str(tmp_path))
    assert entry.name == tmp_path.name
    assert entry.is_file()
    assert not entry.is_dir()
    assert entry.stat().st_mode
    empty = ospath.Entry(str(tmp_path), typ=2, name="x")
    assert (empty.name, empty.is_dir(), empty.is_empty_dir()) == ("x", 1, 1)


@pytest.fixture
def walk_tree(tmp_path):
    root = make_tree(
        tmp_path / "root",
        ["a.txt", "b.pyc", "sub/c.txt", "sub/deep/d.txt", "empty/"],
    )
    os.symlink(root / "sub", root / "link")
    return root


def test_info_buffers(walk_tree):
    info = ospath.Info(str(walk_tree), fp=["*.txt"])
    assert relative(info.files, walk_tree) == [
        "a.txt",
        os.path.join("sub", "c.txt"),
        os.path.join("sub", "deep", "d.txt"),
    ]
    assert relative(info.dirs, walk_tree) == [
        "empty",
        "sub",
        os.path.join("sub", "deep"),
    ]
    assert relative(info.emptydirs, walk_tree) == ["empty"]
    assert info.size == len("a.txt") + len("sub/c.txt") + len("sub/deep/d.txt")
    assert info.errors == {}
    assert len(list(info)) == 6


@pytest.mark.parametrize(
    "prop", ["emptydirs", "dirs", "files", "errors", "size"]
)
def test_info_properties_load_buffers_lazily(walk_tree, prop):
    info = ospath.Info(str(walk_tree))
    getattr(info, prop)
    assert info.buffers_loaded


def test_info_without_subdirs_and_base_names(walk_tree):
    info = ospath.Info(
        str(walk_tree),
        fp=ospath.Filter("*.txt"),
        dp="e*",
        subdir=False,
        match_whole_path=False,
    )
    assert sorted(entry.name for entry in info) == ["a.txt", "empty"]


def test_info_roots_files_and_errors(walk_tree):
    info = ospath.Info(
        str(walk_tree / "a.txt"),
        str(walk_tree / "b.pyc"),
        str(walk_tree / "missing"),
        str(walk_tree / "link"),
        fp="*.txt",
    )
    assert relative(info.files, walk_tree) == ["a.txt"]
    assert list(info.errors) == [str(walk_tree / "missing")]
    assert list(ospath.Info(str(walk_tree / "missing")).walk()) == []


def test_info_unreadable_dir(walk_tree, monkeypatch):
    scandir = os.scandir

    def failing(path):
        if str(path).endswith("sub"):
            raise PermissionError(13, "denied", str(path))
        return scandir(path)

    monkeypatch.setattr(os, "scandir", failing)
    info = ospath.Info(str(walk_tree))
    assert list(info.errors) == [str(walk_tree / "sub")]
    assert list(ospath.Info(str(walk_tree / "sub")).walk()) == []


# ============================================================================ #
# File cache


def test_file_cache(tmp_path):
    src = tmp_path / "data.cfg"
    src.write_text("1", encoding="utf-8")
    cache = ospath.FileCache(str(tmp_path / "cache"))
    assert cache.modified(str(src), "", str(tmp_path / "missing"))
    assert cache.get(str(src)) == str(src)
    cache.add(str(src))
    cache.add(str(src))
    cached = cache.get(str(src))
    assert cached != str(src)
    assert os.path.exists(cached)
    assert not cache.modified(str(src))
    cache.reset_file_stat(str(src))
    assert cache.modified(str(src))
    assert cache.get("") == ""


def test_file_cache_without_dir(tmp_path):
    src = tmp_path / "data.cfg"
    src.write_text("1", encoding="utf-8")
    cache = ospath.FileCache("")
    cache.add(str(tmp_path / "missing"))
    cache.add(str(src))
    assert not cache.modified(str(src))
    assert cache.get(str(src)) == str(src)


def test_file_cache_ignores_errors(tmp_path):
    src = tmp_path / "data.cfg"
    src.write_text("1", encoding="utf-8")
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    ospath.FileCache(str(blocker / "cache")).add(str(src))
    cache = ospath.FileCache(str(tmp_path / "none"), auto_create=False)
    cache.add(str(src))
    assert cache.get(str(src)) == str(src)
