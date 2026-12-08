# ============================================================================ #
# Author and Copyright © Harald Hanöfner
# MIT License
# ============================================================================ #

"""
Contains tests to the designated module.
"""

import unittest

from ablib import cfgtoml
from tests import CACHE_DIR, RESOURCES_DIR

BASE = (RESOURCES_DIR / "cfgtoml_base.toml").resolve()
USER = (RESOURCES_DIR / "cfgtoml_user.toml").resolve()


class AppConfig(cfgtoml.Config):
    CONVERTERS = {
        "editor": lambda v: v.data or "nano",
        "work_dir": cfgtoml.expand_path,
        "server": {
            "port": lambda v: int(v.data),
            "timeout": lambda v: v.data or 30,
        },
    }


class BaseTests(unittest.TestCase):
    def test_base_only(self):
        cfg = AppConfig(base_files=[BASE])
        self.assertEqual(cfg.map["editor"], "nano")
        self.assertEqual(cfg.map["work_dir"], RESOURCES_DIR.resolve() / "work")
        self.assertEqual(
            cfg.map["server"],
            {"host": "localhost", "port": 8080, "timeout": 30},
        )
        self.assertEqual(cfg.org_map["editor"], "")

    def test_merge_and_overwrite(self):
        cfg = AppConfig(base_files=[BASE])
        cfg.load([USER, USER])  # duplicates are read once
        self.assertEqual(cfg.map["editor"], "vim")
        self.assertEqual(cfg.map["server"]["host"], "localhost")
        self.assertEqual(cfg.map["server"]["port"], 9090)
        self.assertEqual(cfg.map["colors"], {"fg": "green"})  # '!' overwrites

    def test_source_info(self):
        cfg = AppConfig(base_files=[BASE])
        cfg.load([USER])
        info = cfg.source_info
        self.assertEqual(info["editor"], USER)
        self.assertEqual(info["server"], {"host": BASE, "port": USER})
        self.assertEqual(info["colors"], {"fg": USER})

    def test_update(self):
        cfg = AppConfig(base_files=[BASE])
        cfg.load()
        cfg.load([USER], update=True)
        self.assertEqual(cfg.map["server"]["port"], 9090)
        cfg.load()
        self.assertEqual(cfg.map["server"]["port"], 8080)

    def test_converter_error(self):
        cfg = cfgtoml.Config([BASE], converters={"server": {"host": int}})
        with self.assertRaises(cfgtoml.ConfigCustomizationError):
            cfg.load()

    def test_invalid_toml(self):
        path = CACHE_DIR / "invalid.toml"
        path.write_text("key = ", encoding="utf-8")
        with self.assertRaises(cfgtoml.ConfigError):
            cfgtoml.Config([path]).load()

    def test_template(self):
        path = CACHE_DIR / "cfgtoml" / "user.toml"
        path.unlink(missing_ok=True)
        cfgtoml.create_user_config_template(path, "Test Configuration")
        text = path.read_text(encoding="utf-8")
        self.assertIn("# Test Configuration", text)
        self.assertEqual(cfgtoml.Config([path]).load(), {})


# ============================================================================ #

if __name__ == "__main__":
    unittest.main()
