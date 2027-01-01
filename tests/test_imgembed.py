"""Tests for :mod:`ablib.imgembed`."""

import base64
import re
import runpy
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from ablib import imgembed

SOURCE = """\
a = bmp("edit")
b = bmp("save", "x")
c = bmp("")
d = bmp("skip_me")
e = bmp(1, "num")
f = bmp(
    "multi"
)
g = bmp("bad" !)
h = bmp("last")
i = other("edit")
"""


def write(path: Path, data: str | bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_bytes(data)
    return path


def test_import_needs_no_wx() -> None:
    code = (
        "import sys, ablib.tools.buildimglib;"
        "assert 'ablib.imgembed' in sys.modules;"
        "sys.exit('wx' in sys.modules)"
    )
    proc = subprocess.run([sys.executable, "-c", code], check=False)
    assert proc.returncode == 0


# ============================================================================ #
# Finding image names


def test_scanner_finds_first_string_arguments(tmp_path: Path) -> None:
    pyfile = write(tmp_path / "app.py", SOURCE)
    scanner = imgembed.SourceNameScanner("bmp(", ")", exclude="skip")
    assert scanner.findall(pyfile) == ["edit", "save", "num", "multi", "last"]
    assert scanner.is_exclude("skip_it")
    assert not scanner.is_exclude("edit")


def test_scanner_with_regex_and_last_argument(tmp_path: Path) -> None:
    pyfile = write(tmp_path / "app.py", SOURCE)
    scanner = imgembed.SourceNameScanner(
        re.compile(r"\bbmp\("), re.compile(r"\)"), obj_arg_id=-1
    )
    assert scanner.findall(pyfile) == [
        "edit",
        "x",
        "skip_me",
        "num",
        "multi",
        "last",
    ]
    assert not scanner.is_exclude("x")


def test_scanner_excludes_bytes_names(tmp_path: Path) -> None:
    pyfile = write(
        tmp_path / "app.py", 'a = bmp(b"skip_me")\nb = bmp(b"keep")\n'
    )
    scanner = imgembed.SourceNameScanner("bmp(", ")", exclude="skip")
    assert scanner.findall(pyfile) == [b"keep"]


KEYWORD_SOURCE = """\
a = tool(_("Save"), bmp="esave")
b = tool(label="Open", bmp="eopen")
c = tool(_("Copy"), "ecopy")
d = tool(_("Name"), bmp=name)
e = tool(_("Empty"), bmp="")
"""


def test_scanner_finds_keyword_arguments(tmp_path: Path) -> None:
    pyfile = write(tmp_path / "app.py", KEYWORD_SOURCE)
    scanner = imgembed.SourceNameScanner(
        "tool(", ")", obj_arg_id=-1, obj_arg_name="bmp"
    )
    assert scanner.findall(pyfile) == ["esave", "eopen", "ecopy"]


def test_scanner_keyword_from_outer_call_only(tmp_path: Path) -> None:
    pyfile = write(tmp_path / "app.py", 'tool(_("Save", bmp="no"), "yes")\n')
    scanner = imgembed.SourceNameScanner(
        "tool(", ")", obj_arg_id=-1, obj_arg_name="bmp"
    )
    assert scanner.findall(pyfile) == ["yes"]


def test_scanner_without_end(tmp_path: Path) -> None:
    pyfile = write(tmp_path / "app.py", 'bmp("open"')
    assert imgembed.SourceNameScanner("bmp(", ")").findall(pyfile) == []


def test_find_imgnames(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first = write(tmp_path / "pkg" / "a.py", 'bmp("edit")\nbmp("save")\n')
    write(tmp_path / "pkg" / "sub" / "b.py", 'bmp("edit")\nbmp("open")\n')
    write(tmp_path / "pkg" / "notes.txt", 'bmp("never")\n')
    run = write(tmp_path / "run.py", 'bmp("run")\n')
    other = write(tmp_path / "other.txt", 'bmp("never")\n')
    monkeypatch.setattr(sys, "argv", [str(run)])
    scanner = imgembed.SourceNameScanner("bmp(", ")")
    names = imgembed.find_imgnames(
        [str(tmp_path / "pkg"), str(run), str(other)], [scanner.findall], ".svg"
    )
    assert sorted(names) == ["edit.svg", "open.svg", "save.svg"]
    names = imgembed.find_imgnames(
        [first, str(run)], [scanner.findall], ign_runscript=False
    )
    assert names == ["edit", "save", "run"]


def test_find_imgnames_with_iterator_and_bytes(tmp_path: Path) -> None:
    write(tmp_path / "a.py", 'bmp(b"edit")\n')
    write(tmp_path / "b.py", 'bmp("save")\n')
    scanner = imgembed.SourceNameScanner("bmp(", ")")
    names = imgembed.find_imgnames([tmp_path], iter([scanner.findall]), ".svg")
    assert sorted(names) == ["edit.svg", "save.svg"]


# ============================================================================ #
# Extracting images


def test_extract_images_from_zipfile(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "icons.zip"
    with zipfile.ZipFile(source, "w") as fzip:
        fzip.writestr("img/a.svg", "<svg/>")
        fzip.writestr("img/sub/b.svg", "<svg/>")
    out = tmp_path / "out"
    imgembed.extract_images_from_zipfile(
        ["a.svg", "sub\\b.svg", "missing.svg"], str(out), str(source), "img"
    )
    assert (out / "a.svg").read_text(encoding="utf-8") == "<svg/>"
    assert (out / "sub" / "b.svg").exists()
    assert "Error finding 'missing.svg' in source." in capsys.readouterr().out


def test_extract_images_from_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write(tmp_path / "src" / "sub" / "a.svg", "<svg/>")
    monkeypatch.setenv("ABLIB_ICONS", str(tmp_path / "src"))
    out = tmp_path / "out"
    imgembed.extract_images_from_path(
        ["sub/a.svg", "missing.svg"], str(out), "$ABLIB_ICONS"
    )
    assert (out / "sub" / "a.svg").read_text(encoding="utf-8") == "<svg/>"
    assert "Error finding 'missing.svg' in source." in capsys.readouterr().out


# ============================================================================ #
# Building the image module


def module_names(path: Path) -> list[str]:
    """Return the image names added by the generated module."""
    text = path.read_text(encoding="utf-8")
    return re.findall(r'^    r"(.+)",$', text, re.M)


def test_build_image_db(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    images = tmp_path / "images"
    write(images / "a.svg", "<svg/>")
    write(images / "b.png", b"\x89PNG" * 30)
    write(images / "sub" / "c.svg", "<svg/>")
    out = tmp_path / "imglib.py"
    imgembed.build_image_db(
        [str(images / "a.svg"), str(images / "sub"), str(images / "*.png")],
        str(images),
        str(out),
    )
    text = out.read_text(encoding="utf-8")
    compile(text, str(out), "exec")
    assert text.startswith(imgembed.IMGLIB_CAPTION.split("{")[0])
    assert module_names(out) == ["a", "sub/c", "b"]
    encoded = base64.b64encode(b"\x89PNG" * 30).decode()
    assert f'    b"{encoded[:72]}"' in text
    assert "Add -> a.svg" in capsys.readouterr().out

    imgembed.build_image_db(
        [str(images / "a.svg")], None, str(out), append=True, ign_fext=False
    )
    assert module_names(out)[-1].endswith("a.svg")
    assert out.read_text(encoding="utf-8").count("def add(") == 1


def test_build_image_db_is_formatted(tmp_path: Path) -> None:
    write(tmp_path / "long.svg", "<svg>" + "x" * 200 + "</svg>")
    write(tmp_path / "short.svg", "<svg/>")
    out = tmp_path / "imglib.py"
    imgembed.build_image_db(
        [tmp_path / "long.svg", tmp_path / "short.svg"], tmp_path, out
    )
    cmd = [sys.executable, "-m", "ruff", "format", "--check", "--isolated"]
    cmd += ["--line-length", "80", str(out)]
    assert subprocess.run(cmd, check=False).returncode == 0


def test_build_image_db_names_outside_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(tmp_path / "images" / "a.svg", "<svg/>")
    out = tmp_path / "imglib.py"
    monkeypatch.chdir(tmp_path / "images")
    imgembed.build_image_db([tmp_path / "images" / "a.svg"], None, out)
    imgembed.build_image_db(["a.svg"], tmp_path / "other", out, append=True)
    imgembed.build_image_db(["../images/a.svg"], "../x/..", out, append=True)
    assert module_names(out) == ["a", "../images/a", "images/a"]


def test_build_image_db_names_on_other_drive(tmp_path: Path) -> None:
    write(tmp_path / "a.svg", "<svg/>")
    out = tmp_path / "imglib.py"
    imgembed.build_image_db([tmp_path / "a.svg"], "//server/share", out)
    assert module_names(out) == [(tmp_path / "a").as_posix()]


def test_build_image_db_from_cfg(tmp_path: Path) -> None:
    write(tmp_path / "images" / "a.svg", "<svg/>")
    write(tmp_path / "images" / "b.png", b"png")
    write(tmp_path / "images" / "c.txt", "x")
    cfg = write(
        tmp_path / "dev" / "images.cfg",
        "[Base]\nimagedir=../images\nimagepattern=*.svg; *.png;\n"
        "outputfile=../imglib.py\n[Other]\nx=1\n",
    )
    imgembed.build_image_db_from_cfg(str(cfg))
    assert module_names(tmp_path / "imglib.py") == ["a", "b"]


def test_build_image_db_from_cfg_errors(tmp_path: Path) -> None:
    with pytest.raises(Exception, match="doesn't exist!"):
        imgembed.build_image_db_from_cfg(str(tmp_path / "missing.cfg"))
    cfg = tmp_path / "images.cfg"
    for text, option in (
        ("[Base]\nimagedir=\n", "imagedir"),
        ("[Base]\nimagedir=x\n", "outputfile"),
    ):
        write(cfg, text)
        with pytest.raises(Exception, match=f"'{option}' is missing"):
            imgembed.build_image_db_from_cfg(str(cfg))


def test_getimgdatastr(tmp_path: Path) -> None:
    path = write(tmp_path / "image.bin", b"\x00\x01\x02")
    assert imgembed.getimgdatastr(str(path)) == "image = (\n'AAEC')\n\n"
    expected = "image = (\n'AAEC')\n\n" * 2
    assert imgembed.getimgdatastr([path, path]) == expected
    assert imgembed.getimgdatastr(path, path) == expected


def test_build_image_db_skips_dirs_matching_a_pattern(tmp_path: Path) -> None:
    write(tmp_path / "a.svg", "<svg/>")
    (tmp_path / "dir.svg").mkdir()
    out = tmp_path / "imglib.py"
    imgembed.build_image_db([tmp_path / "*.svg"], tmp_path, out)
    assert module_names(out) == ["a"]


def test_generated_disabled_image_has_the_enabled_size(
    wx_app: object, tmp_path: Path
) -> None:
    write(
        tmp_path / "a.svg",
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">'
        '<rect width="9" height="9"/></svg>',
    )
    out = tmp_path / "imglib.py"
    imgembed.build_image_db([str(tmp_path / "a.svg")], str(tmp_path), str(out))
    module = runpy.run_path(str(out))
    for scale in (1, 1.25, 1.5, 1.75, 2, 2.5, 3):
        enabled, disabled = (
            module["bundle"]("a", state).GetPreferredBitmapSizeAtScale(scale)
            for state in (False, True)
        )
        assert disabled == enabled
