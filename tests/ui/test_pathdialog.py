# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""Contains tests to the designated module."""

import os
import unittest

import wx

from ablib.ui import pathdialog as pathdialog
from ablib.ui.pathdialog import linkdialog, pathctrl, pathdata
from tests import CACHE_DIR
from tests.ui import wtc


class BaseTests(wtc.WidgetTestCase):
    def test_pathdialog(self):
        testdir = CACHE_DIR / "pathdialog"
        (testdir / "subdir").mkdir(parents=True, exist_ok=True)
        (testdir / "file.txt").write_text("test", encoding="utf-8")
        (testdir / "file.csv").write_text("test", encoding="utf-8")
        (testdir / ".hidden").write_text("test", encoding="utf-8")

        config = {}
        dlg = pathdialog.PathDialog(
            self.frame,
            "Path dialog",
            str(testdir),
            wildcard="Text|*.txt|All files|*",
            style=pathdialog.OPEN | pathdialog.MULTIPLE,
            config=config,
        )
        wx.Yield()
        names = sorted(info.base for info in dlg.main_list.get_all_data())
        self.assertEqual(names, ["file.txt", "subdir"])

        dlg.SetFilterIndex(1)
        wx.Yield()
        names = sorted(info.base for info in dlg.main_list.get_all_data())
        self.assertEqual(names, ["file.csv", "file.txt", "subdir"])

        # Drives and special folders
        dlg.set_current_dir(None)
        self.assertTrue(dlg.main_list.GetItemCount())
        self.assertTrue(dlg.list2.GetItemCount())

        dlg.close_dialog()
        self.assertEqual(config["view_style"], wx.LC_REPORT)
        self.assertIn(str(testdir), config["path_mru"])

    def test_rename_no_overwrite(self):
        testdir = CACHE_DIR / "pathdialog_rename"
        testdir.mkdir(parents=True, exist_ok=True)
        (testdir / "a.txt").write_text("a", encoding="utf-8")
        (testdir / "b.txt").write_text("b", encoding="utf-8")
        buf = pathdata.DataBuffer()
        info = pathdata.PathInfo.from_path(str(testdir / "a.txt"), buf)
        self.assertTrue(info.rename("b.txt"))  # error message
        self.assertEqual((testdir / "b.txt").read_text(encoding="utf-8"), "b")
        self.assertIsNone(info.rename("c.txt"))
        self.assertEqual((testdir / "c.txt").read_text(encoding="utf-8"), "a")
        (testdir / "b.txt").unlink()
        (testdir / "c.txt").unlink()

    def test_links(self):
        parse = pathdialog.parse_link
        self.assertEqual(parse(["name", "/a|b.txt"]), ["name", "/a|b.txt"])
        self.assertEqual(parse(("", "/x/docs")), ["docs", "/x/docs"])
        # Formats of older versions
        self.assertEqual(parse("1|name|/a|b.txt"), ["name", "/a|b.txt"])
        self.assertEqual(parse((0, "a|b", "/x")), ["a|b", "/x"])
        self.assertEqual(parse("3|./sub|./sub"), ["./sub", "./sub"])
        self.assertEqual(parse([3, "./sub", ""]), ["./sub", "./sub"])
        # Invalid links
        self.assertIsNone(parse("3"))
        self.assertIsNone(parse(["x", "a", "b"]))
        self.assertIsNone(parse(["name", ""]))

        config = {
            "link_mru": ["0|tmp|/tmp", [1, "a|b.txt", "/d/a|b.txt"], "bad"]
        }
        dlg = pathdialog.PathDialog(self.frame, config=config)
        self.assertEqual(dlg.list3.GetItemCount(), 2)
        self.assertEqual(dlg.list3.GetItemText(1), "a|b.txt")
        dlg.close_dialog()
        self.assertEqual(
            config["link_mru"], [["tmp", "/tmp"], ["a|b.txt", "/d/a|b.txt"]]
        )
        # The saved links can be loaded again
        dlg = pathdialog.PathDialog(self.frame, config=config)
        self.assertEqual(dlg.list3.GetItemCount(), 2)
        dlg.close_dialog()

    def test_link_dialog(self):
        dlg = linkdialog.LinkDialog(self.frame, "Link", curdir="/tmp")
        dlg.set_origin("/tmp/docs")
        self.assertEqual(dlg.get_link(), ["docs", "/tmp/docs"])
        dlg.name_ctrl.SetValue("my docs")
        dlg.set_origin("../docs")  # the name is kept
        self.assertEqual(dlg.get_link(), ["my docs", "../docs"])
        dlg.Destroy()

        self.assertTrue(linkdialog.is_absolute(os.sep + "x"))
        self.assertTrue(linkdialog.is_absolute("~/x"))
        self.assertFalse(linkdialog.is_absolute("x/*/y"))
        self.assertEqual(linkdialog.describe(""), "")
        self.assertNotEqual(
            linkdialog.describe("x"), linkdialog.describe(os.sep)
        )

    def test_create_and_open_links(self):
        testdir = CACHE_DIR / "pathdialog_links"
        (testdir / "sub").mkdir(parents=True, exist_ok=True)
        (testdir / "file.txt").write_text("test", encoding="utf-8")
        dlg = pathdialog.PathDialog(
            self.frame,
            defaultDir=str(testdir),
            config={"link_mru": [["link%d" % i, "/"] for i in range(12)]},
        )
        # The link dialog is replaced by its result
        answers = []
        setattr(  # noqa: B010 - the mangled private name
            dlg,
            "_PathDialog__link_dialog",
            lambda title, name="", origin="": answers.pop(0),
        )

        # Create: absolute and relative links in one way
        answers += [["sub", str(testdir / "sub")], ["rel", "sub"], None]
        dlg.create_link()
        dlg.create_link()
        dlg.create_link()  # cancelled
        self.assertEqual(len(dlg.links), 14)
        self.assertEqual(
            dlg.links[12:], [["sub", str(testdir / "sub")], ["rel", "sub"]]
        )
        # The new link is selected (and scrolled into view)
        self.assertEqual(dlg.get_selection_ids(dlg.list3), [13])
        self.assertEqual(dlg.list3.GetItemText(13), "rel")
        self.assertIn("sub", dlg.get_link_tooltip(13))

        # Icons: relative, dir, missing
        self.assertEqual(dlg.get_link_icon("sub"), pathdata.IMG_RELATIVE)
        self.assertEqual(
            dlg.get_link_icon(str(testdir / "sub")), pathdata.IMG_FOLDER
        )
        self.assertEqual(
            dlg.get_link_icon(str(testdir / "missing")), pathdata.IMG_MISSING
        )

        # Edit: the same link becomes absolute
        answers.append(["file", str(testdir / "file.txt")])
        dlg.edit_link(None, 13)
        self.assertEqual(dlg.links[13], ["file", str(testdir / "file.txt")])
        answers.append(["rel", "sub"])
        dlg.edit_link(None, 13)

        # Open: the kind is evaluated from the origin
        dlg.open_link(12)
        self.assertEqual(dlg.GetDirectory(), str(testdir / "sub"))
        dlg.set_current_dir(str(testdir))
        dlg.open_link(13)  # relative to the current dir
        self.assertEqual(dlg.GetDirectory(), str(testdir / "sub"))

        # Add an item of the file list
        dlg.set_current_dir(str(testdir))
        index = dlg.set_selection_by_name(dlg.main_list, ["file.txt"])[0]
        answers.append(["file.txt", str(testdir / "file.txt")])
        dlg.add_path_to_links(None, index)
        self.assertEqual(dlg.links[-1], ["file.txt", str(testdir / "file.txt")])

        # Options button
        state = dlg.opt["expand_options"]
        dlg.expand_options(state=not state)
        self.assertEqual(dlg.button3.GetValue(), not state)
        dlg.close_dialog()

    def test_file_dialog_interface(self):
        testdir = CACHE_DIR / "pathdialog_interface"
        testdir.mkdir(parents=True, exist_ok=True)
        (testdir / "file.txt").write_text("test", encoding="utf-8")
        (testdir / "file.csv").write_text("test", encoding="utf-8")
        dlg = pathdialog.PathDialog(
            self.frame,
            defaultDir=str(testdir),
            style=pathdialog.SAVE,
            config={},
        )
        dlg.SetPath(str(testdir / "out.txt"))
        self.assertEqual(dlg.GetPath(), str(testdir / "out.txt"))

        dlg.SetWildcard("Text|*.txt|All|*")
        self.assertEqual(dlg.GetWildcard(), "Text|*.txt|All|*")
        self.assertEqual(dlg.cb2.GetCount(), 2)
        self.assertEqual(dlg.GetFilename(), "out.txt")
        names = sorted(info.base for info in dlg.main_list.get_all_data())
        self.assertEqual(names, ["file.txt"])

        # A typed name is kept, if the filter changes
        dlg.cb1.SetValue("typed.csv")
        dlg.SetFilterIndex(1)
        self.assertEqual(dlg.GetFilename(), "typed.csv")
        dlg.close_dialog()

    def test_view_styles(self):
        testdir = CACHE_DIR / "pathdialog_views"
        testdir.mkdir(parents=True, exist_ok=True)
        (testdir / "file.txt").write_text("test", encoding="utf-8")
        for style in (wx.LC_ICON, wx.LC_LIST, wx.LC_REPORT):
            config = {"view_style": style}
            dlg = pathdialog.PathDialog(
                self.frame, defaultDir=str(testdir), config=config
            )
            for other in (wx.LC_ICON, wx.LC_LIST, wx.LC_REPORT):
                dlg.main_list.set_view_style(other)
                dlg.set_current_dir(None)
                dlg.set_current_dir(str(testdir))
                self.assertEqual(dlg.main_list.GetItemCount(), 1)
            dlg.close_dialog()

        # The link list shows small icons in every view of the file list
        dlg = pathdialog.PathDialog(
            self.frame, defaultDir=str(testdir), config={}
        )
        dlg.main_list.set_view_style(wx.LC_ICON)
        path = str(testdir / "file.txt")
        index = dlg.get_link_icon(path)
        small = dlg.buf.get_icon_and_ftype(path, dlg.small_icon_size)[1]
        self.assertEqual(index, small)
        imglist = dlg.list3.GetImageList(wx.IMAGE_LIST_SMALL)
        self.assertLess(index, imglist.GetImageCount())
        self.assertEqual(imglist.GetSize(index), dlg.small_icon_size)
        dlg.close_dialog()

    def test_file_list(self):
        testdir = CACHE_DIR / "pathdialog_list"
        testdir.mkdir(parents=True, exist_ok=True)
        for name in ("a.txt", "b.txt", "c.txt"):
            (testdir / name).write_text(name, encoding="utf-8")
        dlg = pathdialog.PathDialog(
            self.frame,
            defaultDir=str(testdir),
            style=pathdialog.OPEN | pathdialog.MULTIPLE,
            config={},
        )
        lst = dlg.main_list
        names = [info.base for info in lst.get_all_data()]
        self.assertEqual(names, ["a.txt", "b.txt", "c.txt"])
        self.assertEqual(lst.get_data_from_index(1).base, "b.txt")

        # The selection and the focus are kept, if the sort order changes
        dlg.set_selection_by_name(lst, ["a.txt", "b.txt"])
        lst.SetItemState(0, wx.LIST_STATE_FOCUSED, wx.LIST_STATE_FOCUSED)
        lst.SortListItems(0, 0)  # descending
        names = [info.base for info in lst.get_all_data()]
        self.assertEqual(names, ["c.txt", "b.txt", "a.txt"])
        self.assertEqual(dlg.get_selection_ids(lst), [1, 2])
        self.assertEqual(
            sorted(info.base for info in lst.find_data()), ["a.txt", "b.txt"]
        )
        self.assertEqual(lst.GetFocusedItem(), 2)
        lst.SortListItems(0, 1)

        # Append and remove items
        info = pathdata.PathInfo.from_path(str(testdir / "a.txt"), dlg.buf)
        self.assertEqual(lst.append_data(info), 3)
        self.assertEqual(lst.GetItemCount(), 4)
        lst.delete_items([0, 3])
        names = [info.base for info in lst.get_all_data()]
        self.assertEqual(names, ["b.txt", "c.txt"])
        self.assertEqual(lst.GetItemCount(), 2)
        self.assertEqual(lst.get_view_style(), wx.LC_REPORT)
        dlg.close_dialog()

    def test_path_buttons(self):
        self.assertTrue(
            pathctrl.is_part_of(pathctrl.split_path("/home/a"), "/home/a/c")
        )
        self.assertTrue(
            pathctrl.is_part_of(pathctrl.split_path("/home/a"), "/home/a")
        )
        self.assertFalse(
            pathctrl.is_part_of(pathctrl.split_path("/home/a"), "/home/ab/c")
        )
        self.assertFalse(
            pathctrl.is_part_of(pathctrl.split_path("/home/a"), "")
        )

        base = CACHE_DIR / "pathctrl"
        (base / "ab" / "c").mkdir(parents=True, exist_ok=True)
        (base / "a").mkdir(parents=True, exist_ok=True)
        ctrl = pathctrl.PathCtrl(self.frame, path=str(base / "ab" / "c"))
        ctrl.set_path(str(base / "a"))
        labels = [ctrl.buttons[i][0].GetLabel() for i in sorted(ctrl.buttons)]
        self.assertEqual(labels[-1], "a")
        self.assertEqual(len(labels), len(pathctrl.split_path(str(base / "a"))))
        ctrl.Destroy()


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
