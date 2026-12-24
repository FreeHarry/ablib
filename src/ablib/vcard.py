"""Read vCard files up to version 3.0."""

import base64
import contextlib
import quopri
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, TextIO

from ablib.etc import StrPath

# Property types, e.g. ("HOME", "VOICE"); stored sorted
type TypeKey = tuple[str, ...]

# Properties that are read
PROPERTIES = ("N", "FN", "NICKNAME", "ADR", "TEL", "EMAIL", "NOTE")

# Encodings, which vCard 2.1 allows without "ENCODING="
ENCODINGS = ("7BIT", "8BIT", "QUOTED-PRINTABLE", "BASE64")


# Helper functions for vcard files
def join_vcard_files(
    files: Iterable[StrPath], newname: StrPath, delete_sources: bool = False
) -> None:
    """Join vCard files to one complete vCard file.

    Different versions and file encodings aren't considered.

    :param files: Files to join.
    :param newname: Name of the joined vCard file.
    :param delete_sources: Remove the given files, and their parent dirs if they
        are empty; ``newname`` is never removed.
    """
    # Equal paths compare equal; on Windows Path ignores case
    paths = [Path(f).resolve() for f in files]
    target = Path(newname).resolve()

    # Join files to one; the content of a given target comes first
    keep_target = target in paths and target.exists()
    paths = [p for p in paths if p != target]
    content = b""
    for vcard_file in [target, *paths] if keep_target else paths:
        content += vcard_file.read_bytes()
        if content and not content.endswith(b"\n"):
            content += b"\r\n"
    target.write_bytes(content)

    if delete_sources:
        # Delete files
        dirs: set[Path] = set()
        for f in paths:
            try:
                f.unlink()
                dirs.add(f.parent)
            except OSError:
                pass

        # Delete dirs
        for d in dirs:
            with contextlib.suppress(OSError):
                d.rmdir()


# ============================================================================ #


class Vcard:
    def __init__(self) -> None:
        """Hold the data of a vCard."""
        # List like => [familyname, firstname, additionalname, prefix, suffix]
        self.name = ["", "", "", "", ""]

        # Dictionaries like => {(ptype, ...):[pvalue, ...], ...}
        self.familyname: dict[TypeKey, list[str]] = {}
        self.nickname: dict[TypeKey, list[str]] = {}
        self.address: dict[TypeKey, list[list[str] | str]] = {}
        self.phone: dict[TypeKey, list[str]] = {}
        self.email: dict[TypeKey, list[str]] = {}

        # String => like '...'
        self.note = ""

    def __repr__(self) -> str:
        """Return the vCard data as readable text."""
        fmt = (
            "name: '{name}'\n"
            "familyname: '{familyname}'\n"
            "nickname: '{nickname}'\n"
            "address: '{address}'\n"
            "phone: '{phone}'\n"
            "email: '{email}'\n"
            "note: '{note}'\n"
        )
        return fmt.format(**self.__dict__)

    def __join_values(
        self, dic: Mapping[TypeKey, list[str]], sep: str = ", "
    ) -> str:
        """Return the values of all keys joined to one string."""
        s_list = []
        for values in dic.values():
            s_list.extend(values)
        return sep.join(s_list)

    # ========== #

    def set_name(self, name: list[str]) -> None:
        """Set the name.

        It is a list of [family name, first name, additional name, prefix,
        suffix].
        """
        self.name = name

    def set_familyname(
        self, key: Iterable[str], familyname: str, update: bool = True
    ) -> None:
        """Set or add a family name.

        ``key`` is a combination of types, e.g. ``(HOME,)``. ``update`` adds the
        value to an existing key; otherwise it replaces the values.
        """
        typkey = tuple(sorted(key))
        if update and typkey in self.familyname:
            self.familyname[typkey].append(familyname)
        else:
            self.familyname[typkey] = [familyname]

    def set_nickname(
        self, key: Iterable[str], nickname: str, update: bool = True
    ) -> None:
        """Set or add a nickname.

        For ``key`` and ``update`` see :meth:`set_familyname`.
        """
        typkey = tuple(sorted(key))
        if update and typkey in self.nickname:
            self.nickname[typkey].append(nickname)
        else:
            self.nickname[typkey] = [nickname]

    def set_address(
        self, key: Iterable[str], address: list[str] | str, update: bool = True
    ) -> None:
        """Set or add an address.

        It is a list of [post office box, extended address, street, locality,
        region, postal code, country name]. For ``key`` and ``update`` see
        :meth:`set_familyname`.
        """
        typkey = tuple(sorted(key))
        if update and typkey in self.address:
            self.address[typkey].append(address)
        else:
            self.address[typkey] = [address]

    def set_phone(
        self, key: Iterable[str], number: str, update: bool = True
    ) -> None:
        """Set or add a phone number.

        ``key`` is a combination of types, e.g. ``(HOME, VOICE)``. For
        ``update`` see :meth:`set_familyname`.
        """
        typkey = tuple(sorted(key))
        if update and typkey in self.phone:
            self.phone[typkey].append(number)
        else:
            self.phone[typkey] = [number]

    def set_email(
        self, key: Iterable[str], email: str, update: bool = True
    ) -> None:
        """Set or add an email address.

        ``key`` is a combination of types, e.g. ``(HOME, INTERNET)``. For
        ``update`` see :meth:`set_familyname`.
        """
        typkey = tuple(sorted(key))
        if update and typkey in self.email:
            self.email[typkey].append(email)
        else:
            self.email[typkey] = [email]

    def set_note(self, note: str) -> None:
        """Set the note."""
        self.note = note

    # ========== #

    def get_name(self) -> list[str]:
        """Return the name as a list, see :meth:`set_name`."""
        return self.name

    def get_name_str(self) -> str:
        """Return the full name, built from the parts of the name."""
        name = " ".join(self.name[:2]).strip()
        for add in self.name[2:]:
            if add:
                name += ", " + add
        return name

    def get_stdname_str(self) -> str:
        """Return the family name and the first name."""
        name = " ".join(self.name[:2]).strip()
        return name

    def get_familyname(self) -> dict[TypeKey, list[str]]:
        """Return the family names by type combination."""
        return self.familyname

    def get_familyname_section(self, key: Iterable[str]) -> list[str]:
        """Return the family names of a type combination, e.g. ``(HOME,)``."""
        return self.familyname.get(tuple(sorted(key)), [])

    def get_familyname_str(self, sep: str = ", ") -> str:
        """Return all family names, joined by ``sep``."""
        return self.__join_values(self.familyname, sep)

    def get_nickname(self) -> dict[TypeKey, list[str]]:
        """Return the nicknames by type combination."""
        return self.nickname

    def get_nickname_section(self, key: Iterable[str]) -> list[str]:
        """Return the nicknames of a type combination, e.g. ``(HOME,)``."""
        return self.nickname.get(tuple(sorted(key)), [])

    def get_nickname_str(self, sep: str = ", ") -> str:
        """Return all nicknames, joined by ``sep``."""
        return self.__join_values(self.nickname, sep)

    def get_address(self) -> dict[TypeKey, list[list[str] | str]]:
        """Return the addresses by type combination."""
        return self.address

    def get_address_section(self, key: Iterable[str]) -> list[list[str] | str]:
        """Return the addresses of a type combination, e.g. ``(HOME,)``.

        For the parts of an address see :meth:`set_address`.
        """
        return self.address.get(tuple(sorted(key)), [])

    def get_address_str(self, sep: str = ", ") -> str:
        """Return all addresses, joined by ``sep``."""
        # Addresses read from files are lists of parts
        texts = {
            key: [
                adr if isinstance(adr, str) else " ".join(filter(None, adr))
                for adr in values
            ]
            for key, values in self.address.items()
        }
        return self.__join_values(texts, sep)

    def get_phone(self) -> dict[TypeKey, list[str]]:
        """Return the phone numbers by type combination."""
        return self.phone

    def get_phone_section(self, key: Iterable[str]) -> list[str]:
        """Return the phone numbers of a type combination.

        ``key`` is e.g. ``(HOME, VOICE)``.
        """
        return self.phone.get(tuple(sorted(key)), [])

    def get_phone_str(self, sep: str = ", ") -> str:
        """Return all phone numbers, joined by ``sep``."""
        return self.__join_values(self.phone, sep)

    def get_email(self) -> dict[TypeKey, list[str]]:
        """Return the email addresses by type combination."""
        return self.email

    def get_email_section(self, key: Iterable[str]) -> list[str]:
        """Return the email addresses of a type combination.

        ``key`` is e.g. ``(HOME, INTERNET)``.
        """
        return self.email.get(tuple(sorted(key)), [])

    def get_email_str(self, sep: str = ", ") -> str:
        """Return all email addresses, joined by ``sep``."""
        return self.__join_values(self.email, sep)

    def get_note(self) -> str:
        """Return the note."""
        return self.note


class LimitedVcardReader:
    def __init__(self) -> None:
        """Read a limited set of vCard properties.

        They are: name, family name, nickname, address, phone, email and note.
        """
        self.files: Iterable[StrPath] = []
        self.vcards: list[Vcard] = []
        self.phone_area_code_repl_map: dict[str, str] = {}
        self.find_lb = re.compile(r"\r\n|\r|\n")

    def __estimate_enc(self, fname: StrPath) -> str:
        """Return the encoding of the vCard file, judged by its first version.

        Raise :exc:`Exception` if the version isn't supported.
        """
        version = None
        with Path(fname).open("rb") as fobj:
            for line in fobj:
                if line.upper().startswith(b"VERSION:"):
                    version = float(line.split(b":", 1)[1].strip())
                    break

        if not version or version > 3:
            raise Exception(f"version '{version}' not supported")

        encoding = "utf-8"
        return encoding

    def __read(self, fobj: TextIO) -> list[Vcard]:
        """Return the vCards of an open vCard file.

        Raise :exc:`Exception` if a vCard version isn't supported.
        """
        vcards = []
        # Items are: [name, parameter, value]
        properties: list[list[Any]] = []
        version: float | None = None
        quopri_multiline = False
        in_card = False
        for line in fobj:
            line = line.removeprefix("\ufeff")  # byte order mark
            line_uppercase = line.upper()
            if line_uppercase.startswith("BEGIN:VCARD"):
                properties = []
                version = None
                quopri_multiline = False
                in_card = True

            elif not in_card:
                continue

            elif line_uppercase.startswith("END:VCARD"):
                in_card = False
                if not version or version > 3:
                    raise Exception(f"version '{version}' not supported")

                # First search the labels of the groups
                labels = self.__get_labels(properties, version, fobj.encoding)

                # Fill vcard objects
                vcard = Vcard()
                for pname, pparam, pvalue in properties:
                    typ_pparam = self.__get_type_param(pparam, version)

                    # Check property group
                    if "." in pname:
                        # Split the group from property name
                        pgroup, pname = pname.split(".", 1)
                        # Add x-ablabel to typ parameter; ignore other
                        # property additions at the moment
                        if labels.get(pgroup):
                            typ_pparam.append(labels[pgroup])

                    # Others can be binary data, e.g. PHOTO
                    if pname not in PROPERTIES:
                        continue
                    pvalue = self.__decode(
                        pparam, pvalue, version, fobj.encoding
                    )
                    if pname not in ("N", "ADR"):  # split before unescaping
                        pvalue = self.__unescape(pvalue, version)

                    # Fill vcard
                    if pname == "N":
                        name = self.__split_pvalue(pvalue, version, 5)
                        vcard.set_name(name)

                    elif pname == "FN":
                        vcard.set_familyname(typ_pparam, pvalue)

                    elif pname == "NICKNAME":
                        vcard.set_nickname(typ_pparam, pvalue)

                    elif pname == "ADR":
                        address = self.__split_pvalue(pvalue, version, 7)
                        vcard.set_address(typ_pparam, address)

                    elif pname == "TEL":
                        for code in self.phone_area_code_repl_map:
                            # Remove international area codes
                            if pvalue.startswith(code):
                                repl_str = self.phone_area_code_repl_map[code]
                                pvalue = pvalue[len(code) :]
                                pvalue = pvalue.lstrip(r" -+\/")
                                pvalue = repl_str + pvalue
                                break
                        vcard.set_phone(typ_pparam, pvalue)

                    elif pname == "EMAIL":
                        vcard.set_email(typ_pparam, pvalue)

                    elif pname == "NOTE":
                        vcard.set_note(pvalue)

                vcards.append(vcard)

            elif quopri_multiline:
                # Unfolding multiple lines, encoded in quoted-printable
                properties[-1][2] += line
                if not line.rstrip().endswith("="):
                    quopri_multiline = False

            elif properties and line.startswith((" ", "\t")):
                # Unfolding multiple lines
                properties[-1][2] += line[1:]

            elif ":" in line:
                # Apart name, parameter and value
                pname, pvalue = line.split(":", 1)
                pname = pname.upper()  # do uppercase!
                pparam = []
                if ";" in pname:
                    pname, param = pname.split(";", 1)
                    pparam = param.split(";")

                # Reset version
                if pname == "VERSION":
                    version = float(pvalue.strip())

                # Check multiple lines, encoded in quoted-printable
                if self.__is_quoted_printable(
                    pparam
                ) and pvalue.rstrip().endswith("="):
                    quopri_multiline = True

                # Add to buffer
                properties.append([pname, pparam, pvalue])

        return vcards

    def __read_files(self) -> None:
        """Import the vCard files."""
        self.vcards = []
        for fname in self.files:
            encoding = self.__estimate_enc(fname)
            with Path(fname).open(encoding=encoding) as fobj:
                self.vcards.extend(self.__read(fobj))

    def __decode(
        self, pparam: list[str], pvalue: str, version: float, encoding: str
    ) -> str:
        """Return the decoded property value.

        :param pparam: Property parameters.
        :param pvalue: Property value.
        :param version: Version of the vCard.
        :param encoding: Encoding of the file.
        """
        charset = self.__get_charset(pparam, version, encoding)
        if self.__is_quoted_printable(pparam):
            # Lineseps inside quoted-printable string are necessary for
            # decoding; remove it only at the end!
            bytes_value = bytes(pvalue.rstrip("\r\n"), encoding)
            return quopri.decodestring(bytes_value).decode(charset)

        pvalue = self.find_lb.sub("", pvalue)  # remove all remaining lineseps
        if self.__is_base64(pparam):
            bytes_value = bytes(pvalue, encoding)
            return base64.decodebytes(bytes_value).decode(charset)
        return pvalue

    def __is_quoted_printable(self, pparam: list[str]) -> bool:
        """Return `True` if the value is encoded as QUOTED-PRINTABLE."""
        for spec in ("ENCODING=QUOTED-PRINTABLE", "QUOTED-PRINTABLE"):
            if spec in pparam:
                return True
        return False

    def __is_base64(self, pparam: list[str]) -> bool:
        """Return `True` if the value is encoded as BASE64."""
        # vCard 3.0 names it "B"
        specs = ("ENCODING=BASE64", "ENCODING=B", "BASE64")
        return any(spec in pparam for spec in specs)

    def __get_charset(
        self, pparam: list[str], version: float, encoding: str
    ) -> str:
        """Return the charset of the property value.

        :param pparam: Property parameters.
        :param version: Version of the vCard; a charset is defined only below
            3.0.
        :param encoding: Encoding of the file, used by default.
        """
        # Set default charset
        if version >= 3.0:
            return encoding

        # Search charset in pparam; just for vcard version <= 2.1
        charset = encoding
        for p in pparam:
            if p.startswith("CHARSET="):
                charset = p.split("=")[1].lower()
                break
        return charset

    def __get_type_param(self, pparam: list[str], version: float) -> list[str]:
        """Return the types in the property parameters.

        Below vCard version 3, they may be given without ``TYPE=``, like the
        encodings, which are left out.
        """
        type_pparam = []
        for p in pparam:
            if p.startswith("TYPE="):
                type_pparam.extend(p[5:].split(","))
            elif version < 3 and "=" not in p and p not in ENCODINGS:
                type_pparam.append(p)
        return type_pparam

    def __split_pvalue(
        self, pvalue: str, version: float, sections: int
    ) -> list[str]:
        """Return the unescaped sections of the property value.

        The result has exactly ``sections`` values.
        """
        values = [""]
        for part in re.findall(r"\\?.", pvalue, re.DOTALL):  # keeps escapes
            if part == ";":
                values.append("")
            else:
                values[-1] += part
        values = [self.__unescape(v, version) for v in values]
        return (values + sections * [""])[:sections]

    def __unescape(self, value: str, version: float) -> str:
        r"""Return the value without escapes.

        Below vCard version 3, only ``\;`` is an escape.
        """
        if version < 3:
            return value.replace(r"\;", ";")
        return re.sub(
            r"\\([\\,;:nN])",
            lambda m: "\n" if m[1] in "nN" else m[1],
            value,
        )

    def __get_labels(
        self, properties: list[list[Any]], version: float, encoding: str
    ) -> dict[str, str]:
        """Return the labels of the property groups by group name.

        :param properties: List like ``[(pname, pparam, pvalue), ...]``.
        :param version: Version of the vCard.
        :param encoding: Encoding of the file.
        """
        labels = {}
        for pname, pparam, pvalue in properties:
            pgroup, _sep, pname = pname.rpartition(".")
            if pgroup and pname == "X-ABLABEL":
                label = self.__decode(pparam, pvalue, version, encoding)
                labels[pgroup] = self.__unescape(label, version)
        return labels

    # ========== #

    def set_phone_area_code_repl_map(
        self, map: dict[str, str] | None = None
    ) -> None:
        """Set the replacements of international area codes.

        For example ``{"+49": "0"}``. After a change, call
        :meth:`read_vcard_files` again.
        """
        self.phone_area_code_repl_map = {} if map is None else map

    def read_vcard_files(self, files: Iterable[StrPath]) -> None:
        """Import the vCard files, replacing the vCards imported before.

        Raise :exc:`Exception` if a vCard version isn't supported.
        """
        self.files = files
        self.__read_files()

    def get_vcards(self) -> list[Vcard]:
        """Return the imported vCards."""
        return self.vcards

    def get_sorted_vcards(self) -> list[Vcard]:
        """Return the imported vCards sorted by full name."""
        sorted_vcards = sorted(
            self.vcards, key=lambda x: x.get_name_str().lower()
        )
        return sorted_vcards
