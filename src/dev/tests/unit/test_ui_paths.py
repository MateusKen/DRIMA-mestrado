import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ui import paths

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]


class ProjectRootTest(unittest.TestCase):
    def test_source_checkout_root_is_the_repository(self):
        self.assertEqual(paths.project_root(), REPOSITORY_ROOT)
        self.assertTrue((paths.project_root() / "src" / "main.py").is_file())

    def test_frozen_build_root_is_the_executable_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            executable = Path(folder) / "DRIMA.exe"
            with mock.patch.object(sys, "frozen", True, create=True), \
                    mock.patch.object(sys, "executable", str(executable)):
                self.assertEqual(paths.project_root(), executable.resolve().parent)


class DataPathsTest(unittest.TestCase):
    def test_data_files_live_under_the_data_folder(self):
        self.assertEqual(paths.DATA_DIR, REPOSITORY_ROOT / "data")
        self.assertEqual(paths.CONFIG_PATH, paths.DATA_DIR / "drima.json")
        self.assertEqual(paths.WORLDS_DIR, paths.DATA_DIR / "worlds")
        self.assertEqual(paths.EXPORTS_DIR, paths.DATA_DIR / "exports")

    def test_ensure_data_dirs_creates_every_folder_and_can_run_twice(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / "nested" / "data"
            with mock.patch.object(paths, "DATA_DIR", data), \
                    mock.patch.object(paths, "WORLDS_DIR", data / "worlds"), \
                    mock.patch.object(paths, "EXPORTS_DIR", data / "exports"):
                paths.ensure_data_dirs()
                (data / "worlds" / "keep.gz").write_bytes(b"x")
                paths.ensure_data_dirs()

            self.assertTrue((data / "worlds").is_dir())
            self.assertTrue((data / "exports").is_dir())
            self.assertEqual((data / "worlds" / "keep.gz").read_bytes(), b"x")


if __name__ == "__main__":
    unittest.main()
