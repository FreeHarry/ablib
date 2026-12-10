# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import os
import tempfile
import unittest
from unittest import mock

from ablib import txfile as txfile


class ToolDbTests(unittest.TestCase):
    """The tool db, written beside a txf file of type Tool"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.template = self.path("template.cnf")
        self.write_bytes("template.cnf", b"TEMPLATE")
        self.write_bytes("src.tool", b"SOURCE")

    def tearDown(self):
        self._tmp.cleanup()

    def path(self, name):
        return os.path.join(self.dir, name)

    def write_bytes(self, name, data):
        with open(self.path(name), "wb") as f:
            f.write(data)

    def read(self, name, mode="rb"):
        encoding = None if "b" in mode else txfile.ENCODING
        with open(self.path(name), mode, encoding=encoding) as f:
            return f.read()

    def no_tebis(self):
        """No local Tebis installation is found"""
        return mock.patch.object(txfile, "find_tool_db_template", lambda: None)

    def make_txf(self, name, db_name=None, typ="Tool"):
        lines = [
            "* Tebis {} Exchange Format".format(typ),
            "Version              : 2.3",
        ]
        if db_name:
            lines.append("ExportFileName       : '{}'".format(db_name))
            lines.append("ExportFileUUID       : '1234'")
        with open(self.path(name), "w", encoding=txfile.ENCODING) as f:
            f.write("\n".join(lines) + "\n")
        txf = txfile.TxfFile(self.path(name))
        txf.read()
        return txf

    def test_source_db_is_copied(self):
        txf = self.make_txf("src.txf", self.path("src.tool"))
        missing = txf.write(self.path("a.txf"), tool_db=self.template)
        self.assertIsNone(missing)
        self.assertEqual(self.read("a.tool"), b"SOURCE")
        self.assertIn(self.path("a.tool"), self.read("a.txf", "r"))

    def test_template_without_source_db(self):
        txf = self.make_txf("nodb.txf")
        missing = txf.write(self.path("b.txf"), tool_db=self.template)
        self.assertIsNone(missing)
        self.assertEqual(self.read("b.tool"), b"TEMPLATE")
        self.assertNotIn("ExportFile", self.read("b.txf", "r"))

    def test_auto_without_installation_returns_missing_db(self):
        txf = self.make_txf("nodb.txf", self.path("missing.tool"))
        with self.no_tebis():
            missing = txf.write(self.path("c.txf"))
        self.assertEqual(missing, self.path("c.tool"))
        self.assertFalse(os.path.exists(self.path("c.tool")))
        self.assertNotIn("ExportFile", self.read("c.txf", "r"))

    def test_missing_template_raises_before_writing(self):
        txf = self.make_txf("nodb.txf")
        with self.assertRaises(txfile.ToolDbMissingError):
            txf.write(self.path("d.txf"), tool_db=self.path("none.cnf"))
        self.assertFalse(os.path.exists(self.path("d.txf")))
        self.assertEqual(txf.fname, self.path("nodb.txf"))

    def test_auto_takes_found_installation(self):
        txf = self.make_txf("nodb.txf")
        find = mock.patch.object(
            txfile, "find_tool_db_template", lambda: self.template
        )
        with find:
            self.assertIsNone(txf.write(self.path("e.txf")))
        self.assertEqual(self.read("e.tool"), b"TEMPLATE")

    def test_other_types_get_no_db(self):
        txf = self.make_txf("job.txf", typ="Job")
        missing = txf.write(self.path("f.txf"), tool_db=self.path("none.cnf"))
        self.assertIsNone(missing)
        self.assertFalse(os.path.exists(self.path("f.tool")))

    def test_find_newest_tebis_installation(self):
        for version in ("Tebis V4.0", "Tebis V4.1", "Tebis V3.5"):
            tdir = os.path.join(self.dir, "Tebis_AG", version, "templates")
            os.makedirs(tdir)
            with open(os.path.join(tdir, "database.cnf"), "wb"):
                pass
        env = {"ProgramFiles": self.dir}
        with mock.patch.dict(os.environ, env, clear=True):
            found = txfile.find_tool_db_template()
        self.assertIn("Tebis V4.1", found)
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(txfile.find_tool_db_template())

    def test_provide_tool_db(self):
        dst = self.path("g.tool")
        self.assertIsNone(txfile.provide_tool_db(dst, template=self.template))
        self.assertEqual(self.read("g.tool"), b"TEMPLATE")
        self.assertIsNone(txfile.provide_tool_db(dst, source=dst))
        with self.no_tebis():
            missing = txfile.provide_tool_db(self.path("h.tool"))
        self.assertEqual(missing, self.path("h.tool"))
        with self.assertRaises(txfile.ToolDbMissingError):
            txfile.provide_tool_db(dst, template=self.path("none.cnf"))

    def test_missing_tool_db_lines(self):
        lines = txfile.missing_tool_db_lines("x.tool", "set it here")
        self.assertIn("-> x.tool", lines)
        self.assertEqual(lines[-1], "   set it here.")


if __name__ == "__main__":
    unittest.main()
