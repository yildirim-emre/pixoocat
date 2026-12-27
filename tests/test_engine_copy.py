"""The Home Assistant integration carries a copy of the code in pixoocat/. It must not drift apart."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import sync_engine  # noqa: E402


class EngineCopy(unittest.TestCase):
    def test_copy_is_up_to_date(self):
        expected = sync_engine.expected()
        self.assertEqual({p.name for p in sync_engine.ENGINE.glob("*.py")}, set(expected))
        for name, text in expected.items():
            with self.subTest(name):
                self.assertEqual((sync_engine.ENGINE / name).read_text(encoding="utf-8"), text,
                                 "run: python3 tools/sync_engine.py")

    def test_folder_name_is_the_domain(self):
        manifest = json.loads((sync_engine.ENGINE.parent / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["domain"], sync_engine.ENGINE.parent.name)


if __name__ == "__main__":
    unittest.main()
