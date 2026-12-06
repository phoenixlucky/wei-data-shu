"""Tests for personalized bulk mail (0.17.0)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wei_data_shu.mail import (
    DailyEmailReport,
    MailError,
    read_recipient_records,
    read_recipients,
    render_template,
)


class TestRenderTemplate(unittest.TestCase):
    def test_replaces_variables(self):
        self.assertEqual(render_template("{{name}} 的日报", {"name": "张三"}), "张三 的日报")

    def test_missing_variable_becomes_empty(self):
        self.assertEqual(render_template("你好 {{name}}！", {}), "你好 ！")

    def test_css_braces_are_untouched(self):
        template = "<style>body { color: red; }</style>{{name}}"
        self.assertEqual(render_template(template, {"name": "张三"}), "<style>body { color: red; }</style>张三")


class TestRecipientRecords(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_csv_keeps_other_columns(self):
        path = self.tmp / "team.csv"
        path.write_text("email,name\na@example.com,张三\nb@example.com,李四\n", encoding="utf-8")
        records = read_recipient_records(path)
        self.assertEqual(records[0]["email"], "a@example.com")
        self.assertEqual(records[0]["name"], "张三")
        self.assertEqual(len(records), 2)

    def test_chinese_email_header(self):
        path = self.tmp / "team.csv"
        path.write_text("邮箱,姓名\na@example.com,张三\n", encoding="utf-8")
        self.assertEqual(read_recipient_records(path)[0]["email"], "a@example.com")

    def test_json_records(self):
        path = self.tmp / "team.json"
        path.write_text(json.dumps([{"email": "a@example.com", "name": "张三"}]), encoding="utf-8")
        self.assertEqual(read_recipient_records(path)[0]["name"], "张三")

    def test_txt_records(self):
        path = self.tmp / "team.txt"
        path.write_text("a@example.com\nb@example.com\n", encoding="utf-8")
        self.assertEqual(
            [record["email"] for record in read_recipient_records(path)], ["a@example.com", "b@example.com"]
        )

    def test_duplicates_are_removed(self):
        path = self.tmp / "team.txt"
        path.write_text("a@example.com\na@example.com\n", encoding="utf-8")
        self.assertEqual(len(read_recipient_records(path)), 1)

    def test_missing_email_raises(self):
        path = self.tmp / "team.json"
        path.write_text(json.dumps([{"name": "张三"}]), encoding="utf-8")
        with self.assertRaises(ValueError):
            read_recipient_records(path)

    def test_read_recipients_still_works(self):
        path = self.tmp / "team.csv"
        path.write_text("email,name\na@example.com,张三\n", encoding="utf-8")
        self.assertEqual(read_recipients(path), ["a@example.com"])


class TestSendBulk(unittest.TestCase):
    def make_reporter(self):
        return DailyEmailReport("smtp.example.com", 465, "me@example.com", "secret", retries=0)

    def test_each_record_gets_its_own_message(self):
        reporter = self.make_reporter()
        records = [
            {"email": "a@example.com", "name": "张三"},
            {"email": "b@example.com", "name": "李四"},
        ]
        sent: list[tuple[str, str]] = []

        def capture():
            sent.append((reporter.receivers[0], reporter.msg["Subject"]))

        with patch.object(reporter, "send_email", side_effect=capture):
            summary = reporter.send_bulk(records, "{{name}} 的日报", "你好 {{name}}", delay=0)

        self.assertEqual(summary["sent"], ["a@example.com", "b@example.com"])
        self.assertEqual(summary["failed"], [])
        self.assertEqual(sent, [("a@example.com", "张三 的日报"), ("b@example.com", "李四 的日报")])
        self.assertEqual(reporter.receivers, [])  # 发送后恢复原状态

    def test_failure_is_collected_and_others_continue(self):
        reporter = self.make_reporter()
        records = [{"email": "a@example.com"}, {"email": "b@example.com"}]
        with patch.object(reporter, "send_email", side_effect=[MailError("boom"), None]):
            summary = reporter.send_bulk(records, "日报", "正文")
        self.assertEqual(summary["sent"], ["b@example.com"])
        self.assertEqual(summary["failed"][0]["email"], "a@example.com")
        self.assertIn("boom", summary["failed"][0]["error"])

    def test_stop_on_error(self):
        reporter = self.make_reporter()
        records = [{"email": "a@example.com"}, {"email": "b@example.com"}]
        with patch.object(reporter, "send_email", side_effect=MailError("boom")):
            summary = reporter.send_bulk(records, "日报", "正文", stop_on_error=True)
        self.assertEqual(summary["sent"], [])
        self.assertEqual(len(summary["failed"]), 1)

    def test_html_template(self):
        reporter = self.make_reporter()
        captured: list[str] = []
        with patch.object(
            reporter,
            "send_email",
            side_effect=lambda: captured.append(reporter.msg.get_payload()[0].get_content_type()),
        ):
            reporter.send_bulk([{"email": "a@example.com"}], "日报", "纯文本", html_body="<h1>{{email}}</h1>")
        self.assertEqual(captured, ["multipart/alternative"])


if __name__ == "__main__":
    unittest.main()
