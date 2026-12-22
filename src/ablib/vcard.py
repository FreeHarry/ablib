"""A reader for vCard files."""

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


# Helper functions for vcard files
def join_vcard_files(
    files: Iterable[StrPath], newname: StrPath, delete_sources: bool = False
) -> None:
    """Join all vCard files in dir to one complete vCard file.

    It disregards different versions and file encodings!

    :param files: Files to join.
    :param newname: Name of the joined vCard file.
    :param delete_sources: Remove all given vCard files, and their parent dirs
        if they are empty; newname is never removed.
    """
    # Equal paths compare equal; on Windows Path ignores case
    paths = [Path(f).resolve() for f in files]
    target = Path(newname).resolve()

    # Join files to one
    if target in paths:
        paths.remove(target)
    else:
        target.unlink(missing_ok=True)
    with target.open("ab+") as cfile_obj:
        for vcard_file in paths:
            cfile_obj.write(vcard_file.read_bytes())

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
        """Init vcard object."""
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
        """Return a representation of vcard object."""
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
        """Return a string of joined subvalues of all dictionary values."""
        s_list = []
        for values in dic.values():
            s_list.extend(values)
        return sep.join(s_list)

    # ========== #

    def set_name(self, name: list[str]) -> None:
        """Set the name attributes.

        :param name: List of [familyname, firstname, additionalname, prefix,
            suffix].
        """
        self.name = name

    def set_familyname(
        self, key: Iterable[str], familyname: str, update: bool = True
    ) -> None:
        """Set the family name attributes.

        :param key: Tuple of type combinations, e.g. (HOME,).
        :param familyname: Family name.
        :param update: Add familyname to an existing key; else overwrite it.
        """
        typkey = tuple(sorted(key))
        if update and typkey in self.familyname:
            self.familyname[typkey].append(familyname)
        else:
            self.familyname[typkey] = [familyname]

    def set_nickname(
        self, key: Iterable[str], nickname: str, update: bool = True
    ) -> None:
        """Set the nickname attributes.

        :param key: Tuple of type combinations, e.g. (HOME,).
        :param nickname: Nickname.
        :param update: Add nickname to an existing key; else overwrite it.
        """
        typkey = tuple(sorted(key))
        if update and typkey in self.nickname:
            self.nickname[typkey].append(nickname)
        else:
            self.nickname[typkey] = [nickname]

    def set_address(
        self, key: Iterable[str], address: list[str] | str, update: bool = True
    ) -> None:
        """Set the address attributes.

        :param key: Tuple of type combinations, e.g. (HOME,).
        :param address: List of [post_office_box, extended, street, locality,
            region, postal_code, country_name].
        :param update: Add address to an existing key; else overwrite it.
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

        :param key: Tuple of type combinations, e.g. (HOME, VOICE).
        :param number: Phone number.
        :param update: Add number to an existing key; else overwrite it.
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

        :param key: Tuple of type combinations, e.g. (HOME, INTERNET).
        :param email: Email address.
        :param update: Add email to an existing key; else overwrite it.
        """
        typkey = tuple(sorted(key))
        if update and typkey in self.email:
            self.email[typkey].append(email)
        else:
            self.email[typkey] = [email]

    def set_note(self, note: str) -> None:
        """Set the note attribute.

        :param note: Note string.
        """
        self.note = note

    # ========== #

    def get_name(self) -> list[str]:
        """Return the name data.

        They are [familyname, firstname, additionalname, prefix, suffix].
        """
        return self.name

    def get_name_str(self) -> str:
        """Return the fullname, build from property 'name'."""
        name = " ".join(self.name[:2]).strip()
        for add in self.name[2:]:
            if add:
                name += ", " + add
        return name

    def get_stdname_str(self) -> str:
        """Return the standard name. That is family name and first name."""
        name = " ".join(self.name[:2]).strip()
        return name

    def get_familyname(self) -> dict[TypeKey, list[str]]:
        """Return a dict of family names."""
        return self.familyname

    def get_familyname_section(self, key: Iterable[str]) -> list[str]:
        """Return a list of the family names of key.

        :param key: Tuple of type combinations, e.g. (HOME, VOICE).
        """
        return self.familyname.get(tuple(sorted(key)), [])

    def get_familyname_str(self, sep: str = ", ") -> str:
        """Return a string of all familynames."""
        return self.__join_values(self.familyname, sep)

    def get_nickname(self) -> dict[TypeKey, list[str]]:
        """Return a dict of nicknames."""
        return self.nickname

    def get_nickname_section(self, key: Iterable[str]) -> list[str]:
        """Return a list of the nicknames of key.

        :param key: Tuple of type combinations, e.g. (HOME, VOICE).
        """
        return self.nickname.get(tuple(sorted(key)), [])

    def get_nickname_str(self, sep: str = ", ") -> str:
        """Return a string of all nicknames."""
        return self.__join_values(self.nickname, sep)

    def get_address(self) -> dict[TypeKey, list[list[str] | str]]:
        """Return a dict of addresses."""
        return self.address

    def get_address_section(self, key: Iterable[str]) -> list[list[str] | str]:
        """Return a list of the address data of key.

        Each address is a list of [post_office_box, extended, street,
        locality, region, postal_code, country_name].

        :param key: Tuple of type combinations, e.g. (HOME,).
        """
        return self.address.get(tuple(sorted(key)), [])

    def get_address_str(self, sep: str = ", ") -> str:
        """Return a string of all addresses."""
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
        """Return a dict of phone numbers."""
        return self.phone

    def get_phone_section(self, key: Iterable[str]) -> list[str]:
        """Return a list of the phone numbers of key.

        :param key: Tuple of type combinations, e.g. (HOME, VOICE).
        """
        return self.phone.get(tuple(sorted(key)), [])

    def get_phone_str(self, sep: str = ", ") -> str:
        """Return a string of all phone numbers."""
        return self.__join_values(self.phone, sep)

    def get_email(self) -> dict[TypeKey, list[str]]:
        """Return a dict of email addresses."""
        return self.email

    def get_email_section(self, key: Iterable[str]) -> list[str]:
        """Return a list of the email addresses of key.

        :param key: Tuple of type combinations, e.g. (HOME, INTERNET).
        """
        return self.email.get(tuple(sorted(key)), [])

    def get_email_str(self, sep: str = ", ") -> str:
        """Return a string of all email addresses."""
        return self.__join_values(self.email, sep)

    def get_note(self) -> str:
        """Return the note string."""
        return self.note


class LimitedVcardReader:
    def __init__(self) -> None:
        """Read a limited set of vCard properties.

        Only these properties are imported: name, familyname, nickname,
        address, phone, email, note.
        """
        self.files: Iterable[StrPath] = []
        self.vcards: list[Vcard] = []
        self.phone_area_code_repl_map: dict[str, str] = {}
        self.find_lb = re.compile(r"\r\n|\r|\n")

    def __estimate_enc(self, fname: StrPath) -> str:
        """Return the file encoding for the first version in a vCard file.

        :param fname: Filename.
        :raises Exception: If the vCard version isn't supported.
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
        """Read a vCard file object; return a list of the found vCard objects.

        For detailed information see https://tools.ietf.org/html/rfc6350.
        Raise :exc:`Exception` if the vCard version isn't supported.
        """
        vcards = []
        for line in fobj:
            line_uppercase = line.upper()
            if line_uppercase.startswith("BEGIN:VCARD"):
                # Items are: [name, parameter, value]
                properties: list[list[Any]] = []
                version: float | None = None
                quopri_multiline = False

            elif line_uppercase.startswith("END:VCARD"):
                if not version or version > 3:
                    raise Exception(f"version '{version}' not supported")

                # First search groups
                visitgroups = []
                groups = self.__get_groups(properties, version, fobj.encoding)

                # Fill vcard objects
                vcard = Vcard()
                for pname, pparam, pvalue in properties:
                    pvalue = self.__decode(
                        pparam, pvalue, version, fobj.encoding
                    )
                    typ_pparam = self.__get_type_param(pparam, version)

                    # Check property group
                    if "." in pname:
                        # Split the group from property name
                        pgroup, pname = pname.split(".", 1)

                        if pgroup in visitgroups:
                            continue
                        visitgroups.append(pgroup)

                        # Add x-ablabel to typ parameter; ignore other
                        # property additions at the moment
                        item = groups.get(pgroup, {})
                        label = item.get("X-ABLABEL")
                        if label:
                            typ_pparam.append(label[1])

                    # Fill vcard
                    if pname == "N":
                        name = self.__split_pvalue(pvalue, 5)
                        vcard.set_name(name)

                    elif pname == "FN":
                        vcard.set_familyname(typ_pparam, pvalue)

                    elif pname == "NICKNAME":
                        vcard.set_nickname(typ_pparam, pvalue)

                    elif pname == "ADR":
                        address = self.__split_pvalue(pvalue, 7)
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
        """Read and import vCard files."""
        self.vcards = []
        for fname in self.files:
            encoding = self.__estimate_enc(fname)
            with Path(fname).open(encoding=encoding) as fobj:
                self.vcards.extend(self.__read(fobj))

    def __decode(
        self, pparam: list[str], pvalue: str, version: float, encoding: str
    ) -> str:
        """Decode encoded vCard text.

        :param pparam: Property parameter.
        :param pvalue: Property value.
        :param version: Version number.
        :param encoding: Estimated encoding.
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
        """Return `True` if QUOTED-PRINTABLE is active."""
        for spec in ("ENCODING=QUOTED-PRINTABLE", "QUOTED-PRINTABLE"):
            if spec in pparam:
                return True
        return False

    def __is_base64(self, pparam: list[str]) -> bool:
        """Return `True` if BASE64 is active."""
        return any(spec in pparam for spec in ("ENCODING=BASE64", "BASE64"))

    def __get_charset(
        self, pparam: list[str], version: float, encoding: str
    ) -> str:
        """Return the charset of the vCard.

        :param pparam: Property parameter.
        :param version: Version number.
        :param encoding: Estimated encoding.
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
        """Return the type parameters as a list.

        :param pparam: Property parameter.
        :param version: Version number.
        """
        type_pparam = []
        for p in pparam:
            if p.startswith("TYPE="):
                type_pparam.extend(p[5:].split(","))
            elif version < 3 and "=" not in p:
                type_pparam.append(p)
        return type_pparam

    def __split_pvalue(
        self, pvalue: str, sections: int | None = None, sep: str = ";"
    ) -> list[str]:
        """Split the property value.

        :param pvalue: Property value.
        :param sections: Maximum number of sections.
        :param sep: Splitting separator.
        """
        values = pvalue.split(sep)
        if sections:
            values = (values + sections * [""])[:sections]
        return values

    def __get_groups(
        self, properties: list[list[Any]], version: float, encoding: str
    ) -> dict[str, dict[str, tuple[list[str], str]]]:
        """Return the groups in properties as a nested dict.

        The dict is like {group: {pname: (typ, pvalue), ...}, ...}.

        :param properties: List of tuples like [(pname, pparam, pvalue), ...].
        :param version: Version number.
        :param encoding: Current encoding.
        """
        groups: dict[str, dict[str, tuple[list[str], str]]] = {}
        for pname, pparam, pvalue in properties:
            if "." in pname:
                pvalue = self.__decode(pparam, pvalue, version, encoding)
                typ_pparam = self.__get_type_param(pparam, version)
                pgroup, pname = pname.split(".", 1)
                groups.setdefault(pgroup, {})[pname] = (typ_pparam, pvalue)
        return groups

    # ========== #

    def set_phone_area_code_repl_map(
        self, map: dict[str, str] | None = None
    ) -> None:
        """Set a dict mapping international area codes to replacements.

        For example {"+49": "0"}. After changing the map, call
        :meth:`read_vcard_files` again.
        """
        self.phone_area_code_repl_map = {} if map is None else map

    def read_vcard_files(self, files: Iterable[StrPath]) -> None:
        """Read, import and initialise vCard files."""
        self.files = files
        self.__read_files()

    def get_vcards(self) -> list[Vcard]:
        """Return the imported vCards as Vcard objects."""
        return self.vcards

    def get_sorted_vcards(self) -> list[Vcard]:
        """Return the imported vCards as Vcard objects, sorted by full name."""
        sorted_vcards = sorted(
            self.vcards, key=lambda x: x.get_name_str().lower()
        )
        return sorted_vcards
