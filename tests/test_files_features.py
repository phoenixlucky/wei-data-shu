"""Tests for the file-management fixes in 0.11.0 (logging, creation time, return values)."""

from __future__ import annotations

import io
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from wei_data_shu.files import FileManagement


class TestFindLatestFolder(unittest.TestCase):
    def test_picks_newest_created_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "old").mkdir()
            time.sleep(0.03)
            (base / "new").mkdir()
            self.assertEqual(FileManagement().find_latest_folder(base), base / "new")

    def test_returns_none_for_missing_directory(self):
        self.assertIsNone(FileManagement().find_latest_folder("./does-not-exist-anywhere"))

    def test_returns_none_for_empty_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(FileManagement().find_latest_folder(tmp))

    def test_ignores_plain_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "folder").mkdir()
            time.sleep(0.03)
            (base / "file.txt").write_text("x", encoding="utf-8")
            self.assertEqual(FileManagement().find_latest_folder(base), base / "folder")


class TestFileManagementLogging(unittest.TestCase):
    def test_copy_files_logs_instead_of_printing(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            src.mkdir()
            (src / "a.txt").write_text("x", encoding="utf-8")
            dest = Path(tmp) / "dest"
            stdout = io.StringIO()
            with redirect_stdout(stdout), self.assertLogs("wei_data_shu.files.manager", level="INFO"):
                FileManagement().copy_files(src, dest, ["a.txt"])
            self.assertEqual(stdout.getvalue(), "")
            self.assertTrue((dest / "a.txt").is_file())

    def test_missing_source_logs_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertLogs("wei_data_shu.files.manager", level="WARNING"):
                FileManagement().copy_files(tmp, Path(tmp) / "dest", ["missing.txt"])

    def test_create_new_folder_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            stdout = io.StringIO()
            with redirect_stdout(stdout), self.assertLogs("wei_data_shu.files.manager", level="INFO"):
                FileManagement().create_new_folder(Path(tmp) / "reports")
            self.assertEqual(stdout.getvalue(), "")


class TestDeleteReturnsBool(unittest.TestCase):
    def test_delete_file_returns_true(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "old.txt"
            target.write_text("x", encoding="utf-8")
            with self.assertLogs("wei_data_shu.files.manager", level="INFO"):
                self.assertTrue(FileManagement().delete_folder_or_file(target))
            self.assertFalse(target.exists())

    def test_delete_folder_returns_true(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "archive"
            (target / "nested").mkdir(parents=True)
            with self.assertLogs("wei_data_shu.files.manager", level="INFO"):
                self.assertTrue(FileManagement().delete_folder_or_file(target))
            self.assertFalse(target.exists())

    def test_delete_missing_path_returns_false(self):
        with self.assertLogs("wei_data_shu.files.manager", level="WARNING"):
            self.assertFalse(FileManagement().delete_folder_or_file("./does-not-exist-anywhere.txt"))


if __name__ == "__main__":
    unittest.main()
