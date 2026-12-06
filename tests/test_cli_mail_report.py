"""Tests for `mail send --to-file` and `report --mail` (0.15.0)."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from wei_data_shu.cli import main

try:
    import pandas  # noqa: F401

    _PANDAS_OK = True
except ImportError:  # pragma: no cover
    _PANDAS_OK = False

_SKIP_REASON = "analysis extras 未安装或不可用（pip install wei-data-shu[analysis]）"


def _run(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


def _write_csv(directory: Path) -> Path:
    path = directory / "sales.csv"
    path.write_text("月份,销售额\n1月,100\n2月,120\n", encoding="utf-8")
    return path


def _write_recipients(directory: Path) -> Path:
    path = directory / "to.csv"
    path.write_text("email\na@example.com\nb@example.com\n", encoding="utf-8")
    return path


class TestMailSendToFile(unittest.TestCase):
    def test_dry_run_lists_recipients_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            recipients = _write_recipients(Path(tmp))
            code, output, _ = _run(
                [
                    "mail",
                    "send",
                    "--host",
                    "smtp.example.com",
                    "--user",
                    "me@example.com",
                    "--password",
                    "secret",
                    "--to-file",
                    str(recipients),
                    "--subject",
                    "日报",
                    "--body",
                    "正文",
                    "--dry-run",
                ]
            )
        self.assertEqual(code, 0)
        for address in ("a@example.com", "b@example.com"):
            with self.subTest(address=address):
                self.assertIn(address, output)

    def test_missing_recipients_reports_error(self):
        code, output, _ = _run(
            [
                "mail",
                "send",
                "--host",
                "smtp.example.com",
                "--user",
                "me@example.com",
                "--password",
                "secret",
                "--subject",
                "日报",
                "--body",
                "正文",
            ]
        )
        self.assertEqual(code, 1)
        self.assertIn("缺少收件人", output)

    def test_bad_recipients_file_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.txt"
            bad.write_text("not-an-email\n", encoding="utf-8")
            code, output, _ = _run(
                [
                    "mail",
                    "send",
                    "--host",
                    "smtp.example.com",
                    "--user",
                    "me@example.com",
                    "--password",
                    "secret",
                    "--to-file",
                    str(bad),
                    "--subject",
                    "日报",
                    "--body",
                    "正文",
                    "--dry-run",
                ]
            )
        self.assertEqual(code, 1)
        self.assertIn("读取收件人失败", output)


class _FakeMailer:
    instances: list["_FakeMailer"] = []

    def __init__(self, host, port, user, password, **kwargs):
        self.host = host
        self.port = port
        self.user = user
        self.receivers: list[str] = []
        self.cc: list[str] = []
        self.bcc: list[str] = []
        self.body = None
        self.files = None
        self.is_html = False
        self.subject = None
        self.sent = False
        _FakeMailer.instances.append(self)

    def add_receiver(self, address):
        self.receivers.append(address)

    def add_cc(self, address):
        self.cc.append(address)

    def add_receivers_from_file(self, path, column="email"):
        from wei_data_shu.mail import read_recipients

        self.receivers.extend(read_recipients(path, column))

    def set_email_content(self, subject, body, file_paths=None, file_names=None, is_html=False, html_body=None):
        self.subject = subject
        self.body = body
        self.files = file_paths
        self.is_html = is_html

    def send_email(self):
        self.sent = True


@unittest.skipUnless(_PANDAS_OK, _SKIP_REASON)
class TestReportMail(unittest.TestCase):
    def setUp(self):
        _FakeMailer.instances = []

    def test_html_report_is_sent_as_body_and_attachment(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            target = Path(tmp) / "report.html"
            with patch("wei_data_shu.mail.report.DailyEmailReport", _FakeMailer):
                code, output, _ = _run(
                    [
                        "report",
                        str(source),
                        "-o",
                        str(target),
                        "--mail",
                        "--mail-host",
                        "smtp.example.com",
                        "--mail-user",
                        "me@example.com",
                        "--mail-password",
                        "secret",
                        "--mail-to",
                        "boss@example.com",
                    ]
                )
        self.assertEqual(code, 0)
        mailer = _FakeMailer.instances[-1]
        self.assertTrue(mailer.sent)
        self.assertTrue(mailer.is_html)
        self.assertIn("<!DOCTYPE html>", mailer.body)
        self.assertEqual(mailer.files, [str(target)])
        self.assertEqual(mailer.receivers, ["boss@example.com"])
        self.assertIn("已发送", output)

    def test_non_html_report_is_attached_with_plain_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            target = Path(tmp) / "report.md"
            with patch("wei_data_shu.mail.report.DailyEmailReport", _FakeMailer):
                code, _, _ = _run(
                    [
                        "report",
                        str(source),
                        "-o",
                        str(target),
                        "--mail",
                        "--mail-host",
                        "smtp.example.com",
                        "--mail-user",
                        "me@example.com",
                        "--mail-password",
                        "secret",
                        "--mail-to",
                        "boss@example.com",
                    ]
                )
        self.assertEqual(code, 0)
        mailer = _FakeMailer.instances[-1]
        self.assertFalse(mailer.is_html)
        self.assertIn("详见附件", mailer.body)
        self.assertEqual(mailer.files, [str(target)])

    def test_recipients_file_is_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            recipients = _write_recipients(Path(tmp))
            with patch("wei_data_shu.mail.report.DailyEmailReport", _FakeMailer):
                code, _, _ = _run(
                    [
                        "report",
                        str(source),
                        "-o",
                        str(Path(tmp) / "report.html"),
                        "--mail",
                        "--mail-host",
                        "smtp.example.com",
                        "--mail-user",
                        "me@example.com",
                        "--mail-password",
                        "secret",
                        "--mail-to-file",
                        str(recipients),
                    ]
                )
        self.assertEqual(code, 0)
        self.assertEqual(_FakeMailer.instances[-1].receivers, ["a@example.com", "b@example.com"])

    def test_missing_mail_credentials_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            code, output, _ = _run(
                ["report", str(source), "-o", str(Path(tmp) / "r.html"), "--mail", "--mail-to", "a@example.com"]
            )
        self.assertEqual(code, 1)
        self.assertIn("缺少邮件参数", output)

    def test_missing_recipients_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            with patch("wei_data_shu.mail.report.DailyEmailReport", _FakeMailer):
                code, output, _ = _run(
                    [
                        "report",
                        str(source),
                        "-o",
                        str(Path(tmp) / "r.html"),
                        "--mail",
                        "--mail-host",
                        "smtp.example.com",
                        "--mail-user",
                        "me@example.com",
                        "--mail-password",
                        "secret",
                    ]
                )
        self.assertEqual(code, 1)
        self.assertIn("缺少收件人", output)


if __name__ == "__main__":
    unittest.main()
