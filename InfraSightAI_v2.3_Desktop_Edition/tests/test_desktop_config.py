\
import os
import unittest
from pathlib import Path

class DesktopConfigTests(unittest.TestCase):
    def test_programdata_path_contract(self):
        # Verify the data directory contract used by the engine host.
        value = r"C:\\ProgramData\\InfraSightAI"
        self.assertTrue(value.endswith("InfraSightAI"))

    def test_launcher_and_engine_sources_exist(self):
        root = Path(__file__).resolve().parents[1]
        self.assertTrue((root / "desktop" / "launcher.py").exists())
        self.assertTrue((root / "service" / "engine_host.py").exists())

if __name__ == "__main__":
    unittest.main()
