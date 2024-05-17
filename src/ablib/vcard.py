# ============================================================================ #
# Author and Copyright © 2004-2024 Harald Hanöfner
# MIT License
# ============================================================================ #

"""
A reader for vCard files.
"""

import base64
import os
import quopri
import re


# Helper functions for vcard files
def join_vcard_files(files, newname, delete_sources=False):
    """
    Join all vCard files in dir to one complete vCard file. But with no regard
    to different version and file encodings!
    files =  vCard files
    newname = new vCard name for summary
    delete_sources = if it True, remove all given vCard files and her
                     parent dirs, if they are emtpy.
                     If newname in files, this file doesn't removed.
    """
    # Make equal path formatting
    files = [os.path.normcase(os.path.abspath(f)) for f in files]
    newname = os.path.normcase(os.path.abspath(newname))

    # Join files to one
    if newname in files:
        files.remove(newname)
    elif os.path.exists(newname):
        os.remove(newname)
    with open(newname, "ab+") as cfile_obj:
        for vcard_file in files:
            with open(vcard_file, "rb") as vfile_obj:
                cfile_obj.write(vfile_obj.read())

    if delete_sources:
        # Delete files
        dirs = set()
        for f in files:
            try:
                os.remove(f)
                dirs.add(os.path.dirname(f))
            except OSError:
                pass

        # Delete dirs
        for d in dirs:
            try:
                os.rmdir(d)
            except OSError:
                pass


# ============================================================================ #


class Vcard:
    def __init__(self):
        """Init vcard object"""
        # List like => [familyname, firstname, additionalname, prefix, suffix]
        self.name = ["", "", "", "", ""]

        # Dictionaries like => {(ptype, ...):[pvalue, ...], ...}
        self.familyname = {}
        self.nickname = {}
        self.address = {}
        self.phone = {}
        self.email = {}

        # String => like '...'
        self.note = ""

    def __repr__(self):
        """Returns a representation of vcard object"""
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

    def __join_values(self, dic, sep=", "):
        """Returns a string of joined subvalues of all dictionary values"""
        s_list = []
        for values in dic.values():
            s_list.extend(values)
        return sep.join(s_list)

    # ========== #

    def set_name(self, name):
        """
        Set name attributes.
        name = a list like => [familyname, firstname, additionalname, prefix,
                suffix]
        """
        self.name = name

    def set_familyname(self, key, familyname, update=True):
        """
        Set family name attributes.
        key = a tuple of type combinations. e.g. (HOME,)
        familyname = the family name
        update = if True add familyname to existing key, else overwrite that key
        """
        key = tuple(sorted(key))
        if update and key in self.familyname:
            self.familyname[key].append(familyname)
        else:
            self.familyname[key] = [familyname]

    def set_nickname(self, key, nickname, update=True):
        """
        Set nickname attributes.
        key = a tuple of type combinations. e.g. (HOME,)
        nickname = the nickname
        update = if True add nickname to existing key, else overwrite that key
        """
        key = tuple(sorted(key))
        if update and key in self.nickname:
            self.nickname[key].append(nickname)
        else:
            self.nickname[key] = [nickname]

    def set_address(self, key, address, update=True):
        """
        Set address attributes.
        key = a tuple of type combinations. e.g. (HOME,)
        address = a list like => [post_office_box, extended, street, locality,
                  region, postal_code, country_name]
        update = if True add address to existing key, else overwrite that key
        """
        key = tuple(sorted(key))
        if update and key in self.address:
            self.address[key].append(address)
        else:
            self.address[key] = [address]

    def set_phone(self, key, number, update=True):
        """
        Set or add a number.
        key = a tuple of type combinations. e.g. (HOME, VOICE)
        number = the phone number
        update = if True add number to existing key, else overwrite that key
        """
        key = tuple(sorted(key))
        if update and key in self.phone:
            self.phone[key].append(number)
        else:
            self.phone[key] = [number]

    def set_email(self, key, email, update=True):
        """
        Set or add a email address.
        key = a tuple of type combinations. e.g. (HOME, INTERNET)
        email = the email address
        update = if True add email to existing key, else overwrite that key
        """
        key = tuple(sorted(key))
        if update and key in self.email:
            self.email[key].append(email)
        else:
            self.email[key] = [email]

    def set_note(self, note):
        """
        Set note attribute.
        note = a note string
        """
        self.note = note

    # ========== #

    def get_name(self):
        """
        Returns the name data, a list like => [familyname, firstname,
        additionalname, prefix, suffix]
        """
        return self.name

    def get_name_str(self):
        """Returns the fullname, build from property 'name'"""
        name = " ".join(self.name[:2]).strip()
        for add in self.name[2:]:
            if add:
                name += ", " + add
        return name

    def get_stdname_str(self):
        """Returns the standard name. That is family name and first name"""
        name = " ".join(self.name[:2]).strip()
        return name

    def get_familyname(self):
        """Returns a dict of family names"""
        return self.familyname

    def get_familyname_section(self, key):
        """
        Returns a list of family names to key.
        key = a tuple of type combinations. e.g. (HOME, VOICE)
        """
        key = tuple(sorted(key))
        return self.familyname.get(key, [])

    def get_familyname_str(self, sep=", "):
        """Returns a string of all familynames"""
        return self.__join_values(self.familyname, sep)

    def get_nickname(self):
        """Returns a dict of nicknames"""
        return self.nickname

    def get_nickname_section(self, key):
        """
        Returns a list of nicknames to key.
        key = a tuple of type combinations. e.g. (HOME, VOICE)
        """
        key = tuple(sorted(key))
        return self.nickname.get(key, [])

    def get_nickname_str(self, sep=", "):
        """Returns a string of all nicknames"""
        return self.__join_values(self.nickname, sep)

    def get_address(self):
        """Returns a dict of addresses"""
        return self.address

    def get_address_section(self, key):
        """
        Returns a list of address data to key, like => [post_office_box,
        extended, street, locality, region, postal_code, country_name]
        key = a tuple of type combinations. e.g. (HOME,)
        """
        key = tuple(sorted(key))
        return self.address.get(key, [])

    def get_address_str(self, sep=", "):
        """Returns a string of all addresses"""
        return self.__join_values(self.address, sep)

    def get_phone(self):
        """Returns a dict of phone numbers"""
        return self.phone

    def get_phone_section(self, key):
        """
        Returns a list of phone numbers to key.
        key = a tuple of type combinations. e.g. (HOME, VOICE)
        """
        key = tuple(sorted(key))
        return self.phone.get(key, [])

    def get_phone_str(self, sep=", "):
        """Returns a string of all phone numbers"""
        return self.__join_values(self.phone, sep)

    def get_email(self):
        """Returns a dict of email addresses"""
        return self.email

    def get_email_section(self, key):
        """
        Returns a list of email addresses to key.
        key = a tuple of type combinations. e.g. (HOME, INTERNET)
        """
        key = tuple(sorted(key))
        return self.email.get(key, [])

    def get_email_str(self, sep=", "):
        """Returns a string of all email addresses"""
        return self.__join_values(self.email, sep)

    def get_note(self):
        """Returns the note string"""
        return self.note


class LimitedVcardReader:
    def __init__(self):
        """
        At the moment this reader import only follow properties:
        name, familyname, nickname, address, phone, email, note
        """
        self.files = []
        self.vcards = []
        self.phone_area_code_repl_map = {}
        self.find_lb = re.compile(r"\r\n|\r|\n")

    def __estimate_enc(self, fname):
        """
        Estimate and return the file encoding to first version definition of
        vcard file.
        fname = filename
        """
        version = None
        with open(fname, "rb") as fobj:
            for line in fobj:
                if line.upper().startswith(b"VERSION:"):
                    version = float(line.split(b":", 1)[1].strip())
                    break

        if not version or version > 3:
            raise Exception("version '{}' not supported".format(version))

        encoding = "utf-8"
        return encoding

    def __read(self, fobj):
        """
        Read and import a vCard file from given file object and returns a list
        of founded vcard objects.
        For detailed information see => https://tools.ietf.org/html/rfc6350
        """
        vcards = []
        for line in fobj:
            line_uppercase = line.upper()
            if line_uppercase.startswith("BEGIN:VCARD"):
                properties = []  # items are: [name, parameter, value]
                version = None
                quopri_multiline = False

            elif line_uppercase.startswith("END:VCARD"):
                if not version or version > 3:
                    raise Exception(
                        "version '{}' not supported".format(version)
                    )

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

                        # Add x-ablabel to typ paramter; ignore other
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

    def __read_files(self):
        """Read and import vCard files"""
        self.vcards = []
        for fname in self.files:
            with open(fname, "r", encoding=self.__estimate_enc(fname)) as fobj:
                self.vcards.extend(self.__read(fobj))

    def __decode(self, pparam, pvalue, version, encoding):
        """
        Decode encoded vcard text.
        pparam = property parameter
        pvalue = property value
        version = version number
        encoding = estimate encoding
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

    def __is_quoted_printable(self, pparam):
        """Returns True if QUOTED-PRINTABLE is active"""
        for spec in ("ENCODING=QUOTED-PRINTABLE", "QUOTED-PRINTABLE"):
            if spec in pparam:
                return True
        return False

    def __is_base64(self, pparam):
        """Returns True if BASE64 is active"""
        for spec in ("ENCODING=BASE64", "BASE64"):
            if spec in pparam:
                return True
        return False

    def __get_charset(self, pparam, version, encoding):
        """
        Return the charset of vcard.
        pparam = property parameter
        version = version number
        encoding = estimate encoding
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

    def __get_type_param(self, pparam, version):
        """
        Get type parameters as list.
        pparam = property parameter
        version = version number
        """
        type_pparam = []
        for p in pparam:
            if p.startswith("TYPE="):
                type_pparam.extend(p[5:].split(","))
            elif version < 3 and "=" not in p:
                type_pparam.append(p)
        return type_pparam

    def __split_pvalue(self, pvalue, sections=None, sep=";"):
        """
        Split the property value
        pvalue = property value
        sections = number of maximal sections
        sep = splitting seperator
        """
        values = pvalue.split(sep)
        if sections:
            values = (values + sections * [""])[:sections]
        return values

    def __get_groups(self, properties, version, encoding):
        """
        Search groups in properties and return them as a nested dict
        like {group:{pname:(typ, pvalue), ..}, ..}
        properties = a list of tuples like [(pname, pparam, pvalue), ..]
        version = version number
        encoding = current encoding
        """
        groups = {}
        for pname, pparam, pvalue in properties:
            if "." in pname:
                pvalue = self.__decode(pparam, pvalue, version, encoding)
                typ_pparam = self.__get_type_param(pparam, version)
                pgroup, pname = pname.split(".", 1)
                groups.setdefault(pgroup, {})[pname] = (typ_pparam, pvalue)
        return groups

    # ========== #

    def set_phone_area_code_repl_map(self, map={}):
        """
        Set a `dict`, which maps an international area code to a replacement
        string, e.g. {"+49": "0"}.

        After changing the map, method :meth:`read_vcard_files` must be called
        again.
        """
        self.phone_area_code_repl_map = map

    def read_vcard_files(self, files):
        """
        Read, import and initialize vCard files
        files = vCard filenames
        """
        self.files = files
        self.__read_files()

    def get_vcards(self):
        """
        Returns imported vCard files as Vcard objects
        (instances of class 'Vcard')
        """
        return self.vcards

    def get_sorted_vcards(self):
        """
        Returns imported vCard files as Vcard objects sorted to fullname
        (instances of class 'Vcard')
        """
        sorted_vcards = sorted(
            self.vcards, key=lambda x: x.get_name_str().lower()
        )
        return sorted_vcards
