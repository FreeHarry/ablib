"""Tests for :mod:`ablib.ospath`."""

import atexit
import io
import os
import re
import shutil
import subprocess
import sys
import types
import webbrowser
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import IO, Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

import ablib
from ablib import ospath


class Recorder:
    """Callable that records its calls and returns a fixed result."""

    def __init__(
        self, result: object = None, error: Exception | None = None
    ) -> None:
        self.calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        self.result = result
        self.error = error

    def __call__(self, *args: object, **kwargs: object) -> object:
        self.calls.append((args, kwargs))
        if self.error:
            raise self.error
        return self.result


@pytest.fixture
def popen(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    recorder = Recorder()
    monkeypatch.setattr(subprocess, "Popen", recorder)
    return recorder


@pytest.fixture
def posix(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the POSIX branches on any system.

    Not for :data:`os.name`: :mod:`pathlib` fails with a wrong one.
    """
    monkeypatch.setattr(ospath, "IS_WIN32", False)
    monkeypatch.setattr(sys, "platform", "linux")


@pytest.fixture
def fake_winnt(monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
    """Use a stub winnt module, as on Windows."""
    winnt = types.SimpleNamespace(
        del2recycler=Recorder((0, False)),
        get_drives=lambda: [(Path("C:\\"), ospath.DRIVE_FIXED)],
        get_volume_name=lambda path: "System",
        get_special_folders=lambda: [("Desktop", Path("C:\\Desktop"))],
    )
    monkeypatch.setattr(ospath, "IS_WIN32", True)
    monkeypatch.setitem(sys.modules, "ablib.winnt", winnt)
    monkeypatch.setattr(ablib, "winnt", winnt, raising=False)
    return winnt


def make_tree(root: Path, paths: Iterable[str]) -> Path:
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


@pytest.mark.parametrize(
    ("side", "expected"), [("R", "...ij"), ("c", "a...j"), ("L", "ab...")]
)
def test_trimname_sides(side: str, expected: str) -> None:
    assert ospath.trimname("abcdefghij", 5, side) == expected


def test_trimname_invalid_side() -> None:
    with pytest.raises(ValueError, match="X"):
        ospath.trimname("abcdefghij", 5, "X")


def test_trimname_short_name_and_long_ellipsis() -> None:
    assert ospath.trimname("abc", 5) == "abc"
    assert ospath.trimname("abcdef", 2) == ".."


@given(
    st.text(max_size=30),
    st.integers(min_value=0, max_value=40),
    st.sampled_from("RCL"),
)
def test_trimname_never_exceeds_maxlen(
    name: str, maxlen: int, side: str
) -> None:
    trimmed = ospath.trimname(name, maxlen, side)
    assert len(trimmed) == min(len(name), maxlen)


def test_trimpath() -> None:
    path = "/" + "x" * 60
    assert ospath.trimpath(path, 20, "/") == "/..." + "x" * 16
    assert ospath.trimpath("/short") == "/short"
    assert ospath.trimpath(Path("short")) == "short"


def test_validpath(tmp_path: Path) -> None:
    (tmp_path / "file").write_text("", encoding="utf-8")
    assert ospath.validpath(str(tmp_path)) == tmp_path
    assert ospath.validpath("file", "/missing", tmp_path) == tmp_path / "file"
    assert ospath.validpath("none", str(tmp_path)) is None
    assert ospath.validpath("/none", str(tmp_path)) is None


def test_splitdir() -> None:
    path = "/a/b/c/d"
    assert ospath.splitdir(path, "b") == (Path("/a"), Path("b/c/d"))
    assert ospath.splitdir(Path(path), re.compile("c+")) == (
        Path("/a/b"),
        Path("c/d"),
    )


def test_splitdir_tolerant_and_strict() -> None:
    path = Path("/a/bxb/c")
    assert ospath.splitdir(path, "x") == (Path("/a"), Path("bxb/c"))
    assert ospath.splitdir(path, "x", tolerant=False) == (path, None)
    assert ospath.splitdir(path, re.compile("z")) == (path, None)


def test_splitdir_relative_and_trailing_separator() -> None:
    assert ospath.splitdir("a/b/", "a") == (Path(), Path("a/b"))
    assert ospath.splitdir("/", "a") == (Path("/"), None)


@given(st.lists(st.sampled_from(["x", "ab", "abc", "y"]), max_size=5))
def test_splitdir_joins_to_path(names: list[str]) -> None:
    path = Path("/", *names)
    head, tail = ospath.splitdir(path, "ab")
    assert (head / tail if tail else head) == path
    assert tail is None or "ab" in tail.parts[0]


def test_copyfile_copies_only_changed_files(tmp_path: Path) -> None:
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


def test_expand(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", "/home/fictional")
    monkeypatch.setenv("USERPROFILE", "/home/fictional")
    monkeypatch.setenv("ABLIB_TEST_DIR", "sub")
    assert ospath.expand("~/$ABLIB_TEST_DIR") == Path("/home/fictional/sub")
    assert ospath.expand(Path("$ABLIB_TEST_DIR")) == Path("sub")


@given(st.text(alphabet="ab/.", max_size=12))
def test_expand_without_variables_is_path(text: str) -> None:
    assert ospath.expand(text) == Path(text)


@pytest.mark.parametrize(
    ("mode", "repl", "expected"),
    [
        (0, None, "/d/c.txt"),
        (0, ("c", "e"), "/d/e.txt"),
        (1, None, "/d/a/b/c.txt"),
        (2, None, "/d/a/b/c.txt"),
        ("/a", None, "/d/b/c.txt"),
        (Path("/a"), None, "/d/b/c.txt"),
        ("/x", None, "/d/a/b/c.txt"),
    ],
)
def test_fnform(
    mode: int | str | Path, repl: tuple[str, str] | None, expected: str
) -> None:
    assert ospath.fnform("/a/b/c.txt", mode, "/d", repl) == Path(expected)


def test_fnform_mode_path_needs_whole_dir_names() -> None:
    assert ospath.fnform("/ab/c", "/a", "/d") == Path("/d/ab/c")


@given(
    st.lists(st.sampled_from(["a", "b", "c.txt"]), min_size=1, max_size=4),
    st.sampled_from([0, 1, 2]),
)
def test_fnform_stays_inside_dstdir(names: list[str], mode: int) -> None:
    result = ospath.fnform(Path("/", *names), mode, "/d")
    assert result.parent == Path("/d") or Path("/d") in result.parents


def test_fnform_on_windows_strips_both_separators(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(os, "name", "nt")
    assert ospath.fnform("\\a/", 2, "d") == Path("d", "a")


def test_fnform_invalid_mode() -> None:
    with pytest.raises(ValueError, match="mode"):
        ospath.fnform("a", 3)


# ============================================================================ #
# Starting and opening


def test_startfile_posix(
    popen: Recorder, posix: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "name", "posix")
    ospath.startfile("/x")
    monkeypatch.setattr(sys, "platform", "darwin")
    ospath.startfile("/y")
    assert [c[0][0] for c in popen.calls] == [
        ["xdg-open", "/x"],
        ["open", "/y"],
    ]


def test_startfile_windows(
    popen: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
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


def test_open_in_file_manager_posix(
    tmp_path: Path, posix: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = Recorder()
    monkeypatch.setattr(ospath, "startfile", started)
    (tmp_path / "file").write_text("", encoding="utf-8")
    ospath.open_in_file_manager(str(tmp_path))
    ospath.open_in_file_manager(tmp_path / "file")
    ospath.open_in_file_manager(str(tmp_path / "missing"))
    assert [c[0][0] for c in started.calls] == [tmp_path] * 2


def test_startfile_takes_path(
    popen: Recorder, posix: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = Path("/x")
    monkeypatch.setattr(os, "name", "posix")
    ospath.startfile(path)
    assert popen.calls[0][0][0] == ["xdg-open", str(path)]


def test_open_in_file_manager_windows(
    tmp_path: Path, popen: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ospath, "IS_WIN32", True)
    (tmp_path / "file").write_text("", encoding="utf-8")
    ospath.open_in_file_manager(str(tmp_path))
    ospath.open_in_file_manager(str(tmp_path / "file"))
    ospath.open_in_file_manager(str(tmp_path / "missing"))
    commands = [c[0][0] for c in popen.calls]
    assert commands[0].startswith("explorer.exe /E, ")
    assert commands[1].startswith("explorer.exe /E, /select, ")
    assert len(commands) == 2


def test_open_default_webbrowser(monkeypatch: pytest.MonkeyPatch) -> None:
    opened = Recorder()
    monkeypatch.setattr(webbrowser, "open_new_tab", opened)
    monkeypatch.setattr(os, "name", "posix")
    ospath.open_default_webbrowser("https://example.org")
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setattr(os, "startfile", Recorder(), raising=False)
    ospath.open_default_webbrowser("https://example.org")
    monkeypatch.setattr(os, "startfile", Recorder(error=OSError()))
    ospath.open_default_webbrowser("https://example.org")
    assert len(opened.calls) == 2


@pytest.fixture
def restart(monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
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


def test_restart_app_replaces_process(
    restart: types.SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    ospath.restart_app()
    args = [sys.executable, ospath._ARGV0]
    assert restart.execv.calls == [((sys.executable, args), {})]
    assert len(restart.exitfuncs.calls) == 1


def test_restart_app_frozen_and_own_args(
    restart: types.SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    ospath.restart_app()
    ospath.restart_app(["/bin/app", "-x"])
    assert restart.execv.calls[0][0] == (sys.executable, [sys.executable])
    assert restart.execv.calls[1][0] == ("/bin/app", ["/bin/app", "-x"])


def test_restart_app_windows_waits_for_child(
    restart: types.SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "name", "nt")
    ospath.restart_app(["app.exe"])
    assert restart.call.calls == [((["app.exe"],), {})]
    assert restart.exit.calls == [((3,), {})]


# ============================================================================ #
# Trash and links


def test_can_trash(posix: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert not ospath.can_trash()
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/gio")
    assert ospath.can_trash()


def test_trash_without_paths() -> None:
    assert ospath.trash([]) == []


def test_trash_with_gio(posix: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ospath, "can_trash", lambda: True)
    run = Recorder(subprocess.CompletedProcess([], 0, stderr=""))
    monkeypatch.setattr(subprocess, "run", run)
    assert ospath.trash(["-a", Path("b")]) == []
    assert run.calls[0][0][0] == ["gio", "trash", "--", "-a", "b"]
    run.result = subprocess.CompletedProcess([], 1, stderr="failed\n")
    assert ospath.trash(["x"]) == ["failed"]


def test_trash_deletes_permanently(
    tmp_path: Path, posix: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ospath, "can_trash", lambda: False)
    make_tree(tmp_path, ["dir/file", "file"])
    (tmp_path / "link").symlink_to(tmp_path / "dir")
    paths = [tmp_path / "link", str(tmp_path / "dir"), tmp_path / "file"]
    assert ospath.trash(paths) == []
    assert list(tmp_path.iterdir()) == []
    (error,) = ospath.trash([str(tmp_path / "missing")], allowundo=False)
    assert "missing" in error


def test_trash_on_windows(fake_winnt: types.SimpleNamespace) -> None:
    assert ospath.trash(["a"]) == []
    assert fake_winnt.del2recycler.calls == [
        (("a",), {"allowundo": True, "silent": True})
    ]
    fake_winnt.del2recycler.result = (5, False)
    (error,) = ospath.trash(["a"], allowundo=False)
    assert "5" in error


def test_links_only_on_windows(
    posix: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert not ospath.is_link("a.lnk")
    assert ospath.strip_link_ext("a.lnk") == "a.lnk"
    monkeypatch.setattr(ospath, "IS_WIN32", True)
    assert ospath.is_link("a.LNK")
    assert ospath.strip_link_ext("a.lnk") == "a"
    assert ospath.strip_link_ext("a.txt") == "a.txt"
    assert ospath.strip_link_ext(Path("a.lnk")) == "a"


# ============================================================================ #
# Application directories


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    return tmp_path


def test_xdg_user_dirs(home: Path) -> None:
    assert ospath._get_xdg_user_dirs() == {"DESKTOP": home / "Desktop"}
    config = home / ".config"
    config.mkdir()
    (config / "user-dirs.dirs").write_text(
        '# comment\nXDG_DOCUMENTS_DIR="$HOME/Docs"\nXDG_X\nXDG_MUSIC_DIR=""\n',
        encoding="utf-8",
    )
    dirs = ospath._get_xdg_user_dirs()
    assert dirs["DOCUMENTS"] == home / "Docs"
    assert "MUSIC" not in dirs


def test_user_config_dir_per_platform(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert ospath.user_config_dir("app", "brand") == (
        home / ".config" / "brand" / "app"
    )
    monkeypatch.setenv("XDG_CONFIG_HOME", "/xdg")
    assert ospath.user_config_dir() == Path("/xdg")
    monkeypatch.setattr(sys, "platform", "darwin")
    assert ospath.user_config_dir("app") == (
        home / "Library" / "Preferences" / "app"
    )
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", "/appdata")
    assert ospath.user_config_dir("app") == Path("/appdata/app")
    monkeypatch.delenv("APPDATA")
    assert ospath.user_config_dir() == home


def test_user_config_dir_moves_into_brand(
    home: Path, posix: None, caplog: pytest.LogCaptureFixture
) -> None:
    old = home / ".config" / "app"
    old.mkdir(parents=True)
    with caplog.at_level("INFO"):
        path = ospath.user_config_dir("app", "brand", move=True)
    assert path == home / ".config" / "brand" / "app"
    assert path.is_dir()
    assert not old.exists()
    assert "moved" in caplog.text


def test_user_config_dir_never_moves_into_itself(
    home: Path, posix: None
) -> None:
    old = home / ".config" / "app"
    old.mkdir(parents=True)
    assert ospath.user_config_dir("app", "app", move=True) == old / "app"
    assert list(old.iterdir()) == []


def test_site_config_dir_per_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert ospath.site_config_dir("app", "brand") == Path("/etc/xdg/brand/app")
    monkeypatch.setattr(sys, "platform", "darwin")
    assert ospath.site_config_dir() == Path("/Library/Preferences")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("PROGRAMDATA", "/data")
    assert ospath.site_config_dir("app") == Path("/data/app")
    monkeypatch.delenv("PROGRAMDATA")
    assert ospath.site_config_dir() == Path.home() / "ProgramData"


# ============================================================================ #
# Drives and special folders


MOUNTS = """\
/dev/sda1 / ext4 rw 0 0
/dev/sdb1 /media/user/USB\\040Stick vfat rw 0 0
server:/share /mnt/share nfs rw 0 0
/dev/sr0 /run/media/user/DVD iso9660 ro 0 0
//server/x /srv/x\\134y cifs rw 0 0
tmpfs /tmp tmpfs rw 0 0

"""


def fake_open(text: str | None = None) -> Callable[..., IO[str]]:
    def opener(*args: object, **kwargs: object) -> IO[str]:
        if text is None:
            raise OSError("no file")
        return io.StringIO(text)

    return opener


def test_get_drives_from_proc_mounts(
    home: Path, posix: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "open", fake_open(MOUNTS))
    assert ospath.get_drives() == [
        (Path("/"), ospath.DRIVE_FIXED),
        (home, ospath.DRIVE_FIXED),
        (Path("/media/user/USB Stick"), ospath.DRIVE_REMOVABLE),
        (Path("/mnt/share"), ospath.DRIVE_REMOTE),
        (Path("/run/media/user/DVD"), ospath.DRIVE_CDROM),
        (Path("/srv/x\\y"), ospath.DRIVE_REMOTE),
    ]


def test_get_drives_from_macos_volumes(
    home: Path, posix: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "open", fake_open())
    is_dir = Path.is_dir
    monkeypatch.setattr(
        Path, "is_dir", lambda p: p == Path("/Volumes") or is_dir(p)
    )
    monkeypatch.setattr(Path, "iterdir", lambda p: iter([p / "Disk"]))
    assert ospath.get_drives()[2:] == [
        (Path("/Volumes/Disk"), ospath.DRIVE_REMOVABLE)
    ]


def test_get_drives_without_mounts(
    home: Path, posix: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "open", fake_open())
    monkeypatch.setattr(Path, "is_dir", lambda p: False)
    assert len(ospath.get_drives()) == 2


def test_get_volume_name(posix: None) -> None:
    assert ospath.get_volume_name("/media/stick/") == "stick"
    assert ospath.get_volume_name(Path("/")) == os.sep


def test_get_special_folders(
    home: Path, posix: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_tree(home, ["Desktop/", ".config/", "tmp/"])
    monkeypatch.setenv("TMPDIR", str(home / "tmp"))
    assert dict(ospath.get_special_folders()) == {
        "Home": home,
        "Desktop": home / "Desktop",
        "Application data": home / ".config",
        "Temporary directory": home / "tmp",
    }


def test_windows_drives_and_folders(fake_winnt: types.SimpleNamespace) -> None:
    assert ospath.get_drives() == [(Path("C:\\"), ospath.DRIVE_FIXED)]
    assert ospath.get_volume_name("C:\\") == "System"
    assert ospath.get_special_folders() == [("Desktop", Path("C:\\Desktop"))]


# ============================================================================ #
# Sizes


def test_size_units() -> None:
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
def test_ab_selects_unit(size: int, expected: str) -> None:
    assert ospath.ab(size) == expected


def test_ab_with_bytes() -> None:
    assert ospath.ab(2000, with_bytes=True) == "2 KB (2000 B)"


def test_sizes_of_paths(tmp_path: Path) -> None:
    make_tree(tmp_path, ["a/1234", "b"])
    assert ospath.b(str(tmp_path / "b")) == "1 B"
    assert ospath.b(tmp_path) == "7 B"
    assert ospath.b("\0") == "0 B"


# ============================================================================ #
# Filters


def test_optimize_filterstr() -> None:
    assert ospath.get_optimize_filterstr("abc") == "*abc*"
    assert ospath.get_optimize_filterstr("a?c") == "a?c"
    assert ospath.get_optimize_filterstr("[a]") == "*[[]a[]]*"
    assert ospath.get_optimize_filterstr("[a]*") == "[[]a[]]*"
    assert ospath.get_optimize_filterstr("") == ""


def test_filter2pattern() -> None:
    pfilter = ospath.get_filter2pattern("*.py|*.txt||!*config*")
    assert pfilter.match("a.py")
    assert pfilter.match("A.TXT")
    assert not pfilter.match("config.py")
    assert not pfilter.match("a.c")
    assert ospath.get_filter2pattern("").match("anything")
    assert ospath.get_filter2pattern("!*.pyc").match("a.py")
    pfilter = ospath.get_filter2pattern("*[old]*")
    assert pfilter.match("a [old].txt")
    assert not pfilter.match("old.txt")


def test_filter_kinds() -> None:
    assert ospath.Filter("*").include is True
    assert not ospath.Filter(None).match("a")
    regex = ospath.Filter(re.compile("a+$"), ["*b*"])
    assert regex.match("aa")
    assert not regex.match("ab")
    assert ospath.Filter(("x*", "y*"), re.compile("y")).match("x1")
    assert not ospath.Filter(True, True).match("a")


@pytest.mark.parametrize("pattern", [["a", 1], [1, 2], 5])
def test_filter_rejects_wrong_types(pattern: object) -> None:
    with pytest.raises(ValueError, match="type"):
        # Deliberately a wrong type
        ospath.Filter(pattern)  # ty: ignore[invalid-argument-type]


@pytest.fixture
def dirs(tmp_path: Path) -> Path:
    return make_tree(tmp_path, ["[old]/", "o/", "abc/sub/", "axc/", "file.txt"])


def relative(paths: Iterable[str | Path], root: str | Path) -> list[str]:
    return sorted(str(Path(p).relative_to(root)) for p in paths)


def test_dirs2pattern_wildcards(dirs: Path) -> None:
    def find(pattern: str) -> list[str]:
        return relative(ospath.get_dirs2pattern(str(dirs / pattern)), dirs)

    assert find("a?c") == ["abc", "axc"]
    assert find("*b*") == ["abc"]
    assert find("*/sub") == [str(Path("abc", "sub"))]
    assert find("[old]") == ["[old]"]
    assert find("[o*") == ["[old]"]
    assert find("*]") == ["[old]"]
    assert find("abc") == ["abc"]
    assert find("missing") == []
    assert find("file.txt/*") == []
    assert ospath.get_dirs2pattern("") == []


def test_dirs2pattern_relative_and_normalized(
    dirs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(dirs)
    assert relative(ospath.get_dirs2pattern("a*"), "") == ["abc", "axc"]
    found = ospath.get_dirs2pattern(str(dirs / "x" / ".." / "a*"), True)
    assert relative(found, dirs) == ["abc", "axc"]


@pytest.mark.skipif(os.name == "nt", reason="chmod can't lock a dir")
def test_dirs2pattern_unreadable_parent(dirs: Path) -> None:
    (dirs / "abc").chmod(0)
    try:
        assert ospath.get_dirs2pattern(str(dirs / "abc" / "*")) == []
    finally:
        (dirs / "abc").chmod(0o700)


def test_info2pattern(dirs: Path) -> None:
    info, exclude = ospath.get_info2pattern(f"!{dirs}/a*/**|*.txt|!x*")
    assert exclude
    assert info.subdir
    info, exclude = ospath.get_info2pattern(f"{dirs}/x/../abc", True)
    assert not exclude
    assert not info.subdir
    assert info.roots == [dirs / "abc"]


def test_info2pattern_on_windows_converts_slashes(
    dirs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # pathlib itself fails with a patched os.name, so only the pattern counts
    monkeypatch.setattr(os, "name", "nt")
    info, _exclude = ospath.get_info2pattern(f"{dirs}/abc/**")
    assert info.subdir


# ============================================================================ #
# Info and entries


def test_entry(tmp_path: Path) -> None:
    entry = ospath.Entry(str(tmp_path))
    assert entry.path == tmp_path
    assert entry.name == tmp_path.name
    assert entry.is_file()
    assert not entry.is_dir()
    assert entry.stat().st_mode
    empty = ospath.Entry(str(tmp_path), typ=2, name="x")
    assert (empty.name, empty.is_dir(), empty.is_empty_dir()) == ("x", 1, 1)


@pytest.fixture
def walk_tree(tmp_path: Path) -> Path:
    root = make_tree(
        tmp_path / "root",
        ["a.txt", "b.pyc", "sub/c.txt", "sub/deep/d.txt", "empty/"],
    )
    (root / "link").symlink_to(root / "sub")
    return root


def test_info_buffers(walk_tree: Path) -> None:
    info = ospath.Info(str(walk_tree), fp=["*.txt"])
    assert relative(info.files, walk_tree) == [
        "a.txt",
        str(Path("sub", "c.txt")),
        str(Path("sub", "deep", "d.txt")),
    ]
    assert relative(info.dirs, walk_tree) == [
        "empty",
        "sub",
        str(Path("sub", "deep")),
    ]
    assert relative(info.emptydirs, walk_tree) == ["empty"]
    assert info.size == len("a.txt") + len("sub/c.txt") + len("sub/deep/d.txt")
    assert info.errors == {}
    assert len(list(info)) == 6


@pytest.mark.parametrize(
    "prop", ["emptydirs", "dirs", "files", "errors", "size"]
)
def test_info_properties_load_buffers_lazily(
    walk_tree: Path, prop: str
) -> None:
    info = ospath.Info(str(walk_tree))
    getattr(info, prop)
    assert info.buffers_loaded


def test_info_without_subdirs_and_base_names(walk_tree: Path) -> None:
    info = ospath.Info(
        str(walk_tree),
        fp=ospath.Filter("*.txt"),
        dp="e*",
        subdir=False,
        match_whole_path=False,
    )
    assert sorted(entry.name for entry in info) == ["a.txt", "empty"]


def test_info_roots_files_and_errors(walk_tree: Path) -> None:
    info = ospath.Info(
        str(walk_tree / "a.txt"),
        str(walk_tree / "b.pyc"),
        str(walk_tree / "missing"),
        str(walk_tree / "link"),
        fp="*.txt",
    )
    assert relative(info.files, walk_tree) == ["a.txt"]
    assert list(info.errors) == [walk_tree / "missing"]
    assert list(ospath.Info(str(walk_tree / "missing")).walk()) == []


def test_info_follows_links(walk_tree: Path) -> None:
    (walk_tree / "sub" / "loop").symlink_to(walk_tree)
    (walk_tree / "empty" / "f.txt").symlink_to(walk_tree / "a.txt")
    (walk_tree / "broken").symlink_to(walk_tree / "missing")
    info = ospath.Info(walk_tree, fp="*.txt", follow_links=True)
    assert relative(info.files, walk_tree) == [
        "a.txt",
        str(Path("empty", "f.txt")),
        str(Path("link", "c.txt")),
        str(Path("link", "deep", "d.txt")),
        str(Path("sub", "c.txt")),
        str(Path("sub", "deep", "d.txt")),
    ]
    assert list(info.errors) == [walk_tree / "broken"]
    link = walk_tree / "link"
    assert not ospath.Info(link).files
    assert len(ospath.Info(link, fp="*.txt", follow_links=True).files) > 0


def test_info_skips_empty_roots(
    walk_tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(walk_tree)
    assert ospath.Info("").roots == []
    assert ospath.Info("", Path("a.txt")).roots == [Path("a.txt")]


def test_info_unreadable_dir(
    walk_tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scandir = os.scandir

    def failing(path: str | Path) -> Iterator[os.DirEntry[str]]:
        if str(path).endswith("sub"):
            raise PermissionError(13, "denied", str(path))
        return scandir(path)

    monkeypatch.setattr(os, "scandir", failing)
    info = ospath.Info(str(walk_tree))
    assert list(info.errors) == [walk_tree / "sub"]
    assert list(ospath.Info(str(walk_tree / "sub")).walk()) == []


# ============================================================================ #
# File cache


def test_file_cache(tmp_path: Path) -> None:
    src = tmp_path / "data.cfg"
    src.write_text("1", encoding="utf-8")
    cache = ospath.FileCache(str(tmp_path / "cache"))
    assert cache.modified(str(src), "", str(tmp_path / "missing"))
    assert cache.get(str(src)) == src
    cache.add(str(src))
    cache.add(src)
    cached = cache.get(str(src))
    assert cached != src
    assert cached.parent == tmp_path / "cache"
    assert cached.exists()
    assert not cache.modified(str(src))
    cache.reset_file_stat(src)
    assert cache.modified(str(src))


def test_file_cache_without_dir(tmp_path: Path) -> None:
    src = tmp_path / "data.cfg"
    src.write_text("1", encoding="utf-8")
    cache = ospath.FileCache("")
    assert cache.cachedir is None
    cache.add(str(tmp_path / "missing"))
    cache.add(str(src))
    assert not cache.modified(src)
    assert cache.get(str(src)) == src


def test_file_cache_ignores_errors(tmp_path: Path) -> None:
    src = tmp_path / "data.cfg"
    src.write_text("1", encoding="utf-8")
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    ospath.FileCache(str(blocker / "cache")).add(str(src))
    cache = ospath.FileCache(str(tmp_path / "none"), auto_create=False)
    cache.add(str(src))
    assert cache.get(str(src)) == src
