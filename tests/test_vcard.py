"""Tests for :mod:`ablib.vcard`."""

from pathlib import Path

import pytest

from ablib import vcard
from tests.conftest import RESOURCES_DIR

CARDS = """\
BEGIN:VCARD
VERSION:2.1
N:Doe;Jane;Q;Dr.;PhD
FN;CHARSET=ISO-8859-1;QUOTED-PRINTABLE:J=E4ne Doe
NICKNAME;HOME:Janie
NICKNAME;HOME:JD
ADR;WORK:;;Main St 1;Town;;12345;Land
TEL;HOME;VOICE:+49 (0) 123
TEL;CELL:+1 555
EMAIL;INTERNET:very.long@exa
 mple.com
NOTE;QUOTED-PRINTABLE:Line one=0D=0A=
line two
item1.EMAIL:jane2@example.com
item1.X-ABLABEL:Private
item1.TEL:888
PHOTO;ENCODING=BASE64:/9j/4A==
END:VCARD
begin:vcard
version:3.0
n:Roe;Rick
fn;encoding=base64:UmljayBSb2U=
tel;type=work,voice:0049 89 1
item2.tel:777
END:VCARD
"""


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def cards(tmp_path: Path) -> list[vcard.Vcard]:
    reader = vcard.LimitedVcardReader()
    reader.set_phone_area_code_repl_map({"+49": "0", "0049": "0"})
    reader.read_vcard_files([write(tmp_path / "cards.vcf", CARDS)])
    return reader.get_vcards()


def test_read_names_and_encodings(cards: list[vcard.Vcard]) -> None:
    jane, rick = cards
    assert jane.get_name() == ["Doe", "Jane", "Q", "Dr.", "PhD"]
    assert jane.get_familyname() == {(): ["Jäne Doe"]}
    assert jane.get_note() == "Line one\r\nline two"
    assert rick.get_name() == ["Roe", "Rick", "", "", ""]
    assert rick.get_familyname_str() == "Rick Roe"


def test_read_typed_properties(cards: list[vcard.Vcard]) -> None:
    jane, rick = cards
    assert jane.get_nickname_section(("HOME",)) == ["Janie", "JD"]
    assert jane.get_address_section(("WORK",)) == [
        ["", "", "Main St 1", "Town", "", "12345", "Land"]
    ]
    assert jane.get_phone() == {
        ("HOME", "VOICE"): ["0(0) 123"],
        ("CELL",): ["+1 555"],
        ("Private",): ["888"],
    }
    assert jane.get_email() == {
        ("INTERNET",): ["very.long@example.com"],
        ("Private",): ["jane2@example.com"],
    }
    assert rick.get_phone_section(("VOICE", "WORK")) == ["089 1"]
    assert rick.get_phone_section(()) == ["777"]


def test_read_ignores_bom_and_lines_outside_of_cards(tmp_path: Path) -> None:
    card = "BEGIN:VCARD\nVERSION:3.0\nN:Doe;Jane\nEND:VCARD\n"
    path = write(
        tmp_path / "a.vcf", f"\ufeff{card}X:1\nEND:VCARD\n\ufeff{card}"
    )
    reader = vcard.LimitedVcardReader()
    reader.read_vcard_files([path])
    names = [c.get_stdname_str() for c in reader.get_vcards()]
    assert names == ["Doe Jane", "Doe Jane"]


def test_read_unsupported_versions(tmp_path: Path) -> None:
    reader = vcard.LimitedVcardReader()
    newer = write(tmp_path / "v4.vcf", "BEGIN:VCARD\nVERSION:4.0\nEND:VCARD\n")
    none = write(tmp_path / "none.vcf", "BEGIN:VCARD\nEND:VCARD\n")
    mixed = write(
        tmp_path / "mixed.vcf",
        "BEGIN:VCARD\nVERSION:3.0\nEND:VCARD\nBEGIN:VCARD\nEND:VCARD\n",
    )
    for path in (newer, none, mixed):
        with pytest.raises(Exception, match="not supported"):
            reader.read_vcard_files([path])


@pytest.mark.parametrize("name", ["test_v2-1.vcf", "test_v3-0.vcf"])
def test_read_resource_files(name: str) -> None:
    path = RESOURCES_DIR / name
    count = path.read_text(encoding="utf-8").upper().count("BEGIN:VCARD")
    reader = vcard.LimitedVcardReader()
    reader.set_phone_area_code_repl_map()
    reader.read_vcard_files([path])
    cards = reader.get_sorted_vcards()
    assert len(cards) == count
    names = [card.get_name_str().lower() for card in cards]
    assert names == sorted(names)


# ============================================================================ #
# Cards


def test_vcard_values() -> None:
    card = vcard.Vcard()
    card.set_name(["Doe", "Jane", "", "Dr.", ""])
    card.set_familyname(("B", "A"), "Jane Doe")
    card.set_familyname(("A", "B"), "J. Doe")
    card.set_nickname((), "JD")
    card.set_nickname((), "Janie", update=False)
    card.set_address(("HOME",), ["", "", "Main St"])
    card.set_address(("HOME",), ["x"], update=False)
    card.set_phone(("HOME",), "1")
    card.set_phone(("HOME",), "2")
    card.set_phone(("HOME",), "3", update=False)
    card.set_email(("WORK",), "a@example.com")
    card.set_email(("WORK",), "b@example.com")
    card.set_email(("WORK",), "c@example.com", update=False)
    card.set_note("note")
    assert card.get_name_str() == "Doe Jane, Dr."
    assert card.get_stdname_str() == "Doe Jane"
    assert card.get_familyname_section(("B", "A")) == ["Jane Doe", "J. Doe"]
    assert card.get_familyname_str(" | ") == "Jane Doe | J. Doe"
    assert card.get_nickname() == {(): ["Janie"]}
    assert card.get_nickname_str() == "Janie"
    assert card.get_address() == {("HOME",): [["x"]]}
    assert card.get_phone_str() == "3"
    assert card.get_email_section(("WORK",)) == ["c@example.com"]
    assert card.get_email_str() == "c@example.com"
    assert card.get_email_section(("HOME",)) == []
    assert "name: '['Doe', 'Jane', '', 'Dr.', '']'" in repr(card)
    assert "note: 'note'" in repr(card)


def test_vcard_address_string() -> None:
    card = vcard.Vcard()
    card.set_address(("HOME",), "Main St 1")
    card.set_address(("WORK",), "Market 2")
    assert card.get_address_str() == "Main St 1, Market 2"


def test_vcard_address_string_from_parts(cards: list[vcard.Vcard]) -> None:
    jane, rick = cards
    assert jane.get_address_str() == "Main St 1 Town 12345 Land"
    assert rick.get_address_str() == ""
    jane.set_address(("HOME",), ["", "", "Elm Rd 2", "Village"])
    jane.set_address(("HOME",), "Box 3")
    assert jane.get_address_str(" | ") == (
        "Main St 1 Town 12345 Land | Elm Rd 2 Village | Box 3"
    )


# ============================================================================ #
# Joining files


def test_join_vcard_files(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    first = write(tmp_path / "a" / "1.vcf", "A\n")
    second = write(tmp_path / "b.vcf", "B\n")
    target = write(tmp_path / "all.vcf", "old\n")
    vcard.join_vcard_files([first, second], target)
    assert target.read_text(encoding="utf-8") == "A\nB\n"
    vcard.join_vcard_files([target, first], target, delete_sources=True)
    assert target.read_text(encoding="utf-8") == "A\nB\nA\n"
    assert not (tmp_path / "a").exists()
    assert second.exists()


def test_join_vcard_files_without_line_end(tmp_path: Path) -> None:
    first = write(tmp_path / "1.vcf", "A")
    target = write(tmp_path / "all.vcf", "T")
    vcard.join_vcard_files([target, first, target], target, delete_sources=True)
    assert target.read_bytes() == b"T\r\nA\r\n"


def test_read_base64_of_version_3(tmp_path: Path) -> None:
    text = (
        "BEGIN:VCARD\nVERSION:3.0\nN:Roe\n"
        "NOTE;ENCODING=b:UmljayBSb2U=\nEND:VCARD\n"
    )
    reader = vcard.LimitedVcardReader()
    reader.read_vcard_files([write(tmp_path / "card.vcf", text)])
    assert reader.get_vcards()[0].get_note() == "Rick Roe"


@pytest.mark.parametrize(
    ("version", "name", "street", "note"),
    [
        ("3.0", ["Doe; Roe", "J\\"], "Elm Rd 1, b\nYard", "a, b; c\\n\nd"),
        (
            "2.1",
            ["Doe; Roe", "J\\\\"],
            r"Elm Rd 1\, b\nYard",
            r"a\, b; c\\n\nd",
        ),
    ],
)
def test_read_escaped_values(
    tmp_path: Path, version: str, name: list[str], street: str, note: str
) -> None:
    text = (
        f"BEGIN:VCARD\nVERSION:{version}\n"
        "N:Doe\\; Roe;J\\\\;\n"
        "ADR:;;Elm Rd 1\\, b\\nYard;Town\n"
        "NOTE:a\\, b\\; c\\\\n\\nd\n"
        "END:VCARD\n"
    )
    reader = vcard.LimitedVcardReader()
    reader.read_vcard_files([write(tmp_path / "card.vcf", text)])
    card = reader.get_vcards()[0]
    assert card.get_name()[:3] == [*name, ""]
    assert card.get_address_section(())[0][2:4] == [street, "Town"]
    assert card.get_note() == note
