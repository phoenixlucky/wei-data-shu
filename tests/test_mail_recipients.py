"""Tests for recipient-list loading (0.15.0)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from wei_data_shu.mail import DailyEmailReport, read_recipients


class TestReadRecipients(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def write(self, name: str, text: str) -> Path:
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_txt_skips_comments_blanks_and_duplicates(self):
        path = self.write("list.txt", "a@example.com\n# 注释\n\nb@example.com\na@example.com\n")
        self.assertEqual(read_recipients(path), ["a@example.com", "b@example.com"])

    def test_csv_with_email_header(self):
        path = self.write("list.csv", "email,name\na@example.com,A\nb@example.com,B\n")
        self.assertEqual(read_recipients(path), ["a@example.com", "b@example.com"])

    def test_csv_with_chinese_header(self):
        path = self.write("list.csv", "邮箱,姓名\na@example.com,A\n")
        self.assertEqual(read_recipients(path), ["a@example.com"])

    def test_csv_without_header_uses_first_column(self):
        path = self.write("list.csv", "a@example.com,A\nb@example.com,B\n")
        self.assertEqual(read_recipients(path), ["a@example.com", "b@example.com"])

    def test_tsv(self):
        path = self.write("list.tsv", "email\tname\na@example.com\tA\n")
        self.assertEqual(read_recipients(path), ["a@example.com"])

    def test_json_string_array(self):
        path = self.write("list.json", json.dumps(["a@example.com", "b@example.com"]))
        self.assertEqual(read_recipients(path), ["a@example.com", "b@example.com"])

    def test_json_object_array(self):
        path = self.write("list.json", json.dumps([{"email": "a@example.com"}, {"email": "b@example.com"}]))
        self.assertEqual(read_recipients(path), ["a@example.com", "b@example.com"])

    def test_json_recipients_wrapper(self):
        path = self.write("list.json", json.dumps({"recipients": ["a@example.com"]}))
        self.assertEqual(read_recipients(path), ["a@example.com"])

    def test_invalid_email_raises(self):
        path = self.write("list.txt", "a@example.com\nnot-an-email\n")
        with self.assertRaises(ValueError):
            read_recipients(path)

    def test_empty_file_raises(self):
        path = self.write("list.txt", "\n# only comment\n")
        with self.assertRaises(ValueError):
            read_recipients(path)

    def test_missing_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            read_recipients(self.tmp / "nope.txt")


class TestDailyEmailReportRecipients(unittest.TestCase):
    def test_add_receivers_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "list.csv"
            path.write_text("email\na@example.com\nb@example.com\n", encoding="utf-8")
            report = DailyEmailReport("smtp.example.com", 465, "u", "p")
            report.add_receivers_from_file(path)
            self.assertEqual(report.receivers, ["a@example.com", "b@example.com"])


if __name__ == "__main__":
    unittest.main()
