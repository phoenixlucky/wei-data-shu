"""Tests for the 0.11.0 mail enhancements: Cc/Bcc, attachments, alternative bodies, retries."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wei_data_shu.mail import DailyEmailReport, MailError


class _FakeSMTP:
    """Minimal ``smtplib.SMTP_SSL`` stand-in recording what was sent."""

    instances: list["_FakeSMTP"] = []
    failures_remaining = 0

    def __init__(self, host, port, *, context=None, timeout=None):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sent = []
        _FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        self.credentials = (user, password)

    def sendmail(self, sender, recipients, message):
        if _FakeSMTP.failures_remaining > 0:
            _FakeSMTP.failures_remaining -= 1
            raise OSError("temporary failure")
        self.sent.append((sender, recipients, message))


class MailTestCase(unittest.TestCase):
    def setUp(self):
        _FakeSMTP.instances = []
        _FakeSMTP.failures_remaining = 0

    def make_report(self, **kwargs):
        defaults = {"timeout": 5.0, "retries": 0, "retry_backoff": 0.0}
        defaults.update(kwargs)
        return DailyEmailReport("smtp.example.com", 465, "me@example.com", "secret", **defaults)

    def send_with_fake(self, report):
        with patch("wei_data_shu.mail.report.smtplib.SMTP_SSL", _FakeSMTP):
            report.send_email()


class TestCcAndBcc(MailTestCase):
    def test_cc_appears_in_header_and_bcc_only_in_envelope(self):
        report = self.make_report()
        report.add_receiver("a@example.com")
        report.add_cc("b@example.com")
        report.add_bcc("c@example.com")
        report.set_email_content("日报", "正文")

        self.send_with_fake(report)

        _, recipients, _ = _FakeSMTP.instances[-1].sent[0]
        self.assertEqual(recipients, ["a@example.com", "b@example.com", "c@example.com"])
        self.assertEqual(report.msg["Cc"], "b@example.com")
        self.assertIsNone(report.msg["Bcc"])


class TestAttachments(MailTestCase):
    def test_attachment_accepts_full_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            attachment = Path(tmp) / "report.txt"
            attachment.write_text("data", encoding="utf-8")
            report = self.make_report()
            report.add_receiver("a@example.com")
            report.set_email_content("主题", "正文", file_paths=[str(attachment)])

        payload = report.msg.get_payload()
        self.assertEqual(payload[-1].get_filename(), "report.txt")

    def test_attachment_missing_full_path_raises(self):
        report = self.make_report()
        with self.assertRaises(FileNotFoundError):
            report.set_email_content("主题", "正文", file_paths=["/nonexistent/report.txt"])

    def test_file_names_without_paths_raises(self):
        report = self.make_report()
        with self.assertRaises(ValueError):
            report.set_email_content("主题", "正文", file_names=["a.txt"])


class TestBodies(MailTestCase):
    def test_html_body_builds_alternative_part(self):
        report = self.make_report()
        report.set_email_content("主题", "纯文本", html_body="<h1>HTML</h1>")
        payload = report.msg.get_payload()
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0].get_content_type(), "multipart/alternative")
        self.assertEqual([part.get_content_type() for part in payload[0].get_payload()], ["text/plain", "text/html"])

    def test_recomposing_replaces_previous_body(self):
        report = self.make_report()
        report.set_email_content("第一版", "正文一")
        report.set_email_content("第二版", "正文二")
        self.assertEqual(len(report.msg.get_payload()), 1)
        self.assertEqual(report.msg["Subject"], "第二版")

    def test_plain_and_html_single_body(self):
        report = self.make_report()
        report.set_email_content("主题", "<b>正文</b>", is_html=True)
        self.assertEqual(report.msg.get_payload()[0].get_content_type(), "text/html")


class TestRetries(MailTestCase):
    def test_transient_failure_is_retried(self):
        _FakeSMTP.failures_remaining = 1
        report = self.make_report(retries=1)
        report.add_receiver("a@example.com")
        report.set_email_content("主题", "正文")

        self.send_with_fake(report)

        self.assertEqual(len(_FakeSMTP.instances), 2)
        self.assertEqual(len(_FakeSMTP.instances[-1].sent), 1)

    def test_retries_exhausted_raises_mail_error(self):
        _FakeSMTP.failures_remaining = 5
        report = self.make_report(retries=1)
        report.add_receiver("a@example.com")
        report.set_email_content("主题", "正文")

        with self.assertRaises(MailError):
            self.send_with_fake(report)
        self.assertEqual(len(_FakeSMTP.instances), 2)

    def test_send_email_accepts_overrides(self):
        report = self.make_report(retries=0)
        report.add_receiver("a@example.com")
        report.set_email_content("主题", "正文")

        with patch("wei_data_shu.mail.report.smtplib.SMTP_SSL", _FakeSMTP):
            report.send_email(timeout=1.5, retries=0)

        self.assertEqual(_FakeSMTP.instances[-1].timeout, 1.5)


if __name__ == "__main__":
    unittest.main()
