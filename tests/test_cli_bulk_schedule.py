"""Tests for `mail bulk` and `schedule` CLI commands (0.17.0)."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from wei_data_shu.cli import main


def _run(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class TestMailBulkCli(unittest.TestCase):
    def test_dry_run_renders_templates(self):
        with tempfile.TemporaryDirectory() as tmp:
            recipients = Path(tmp) / "team.csv"
            recipients.write_text("email,name\na@example.com,张三\nb@example.com,李四\n", encoding="utf-8")
            code, output, _ = _run(
                [
                    "mail",
                    "bulk",
                    "--host",
                    "smtp.example.com",
                    "--user",
                    "me@example.com",
                    "--password",
                    "secret",
                    "--to-file",
                    str(recipients),
                    "--subject",
                    "{{name}} 的日报",
                    "--body",
                    "你好 {{name}}",
                    "--dry-run",
                ]
            )
        self.assertEqual(code, 0)
        self.assertIn("a@example.com", output)
        self.assertIn("张三 的日报", output)
        self.assertIn("b@example.com", output)
        self.assertIn("李四 的日报", output)

    def test_missing_body_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            recipients = Path(tmp) / "team.txt"
            recipients.write_text("a@example.com\n", encoding="utf-8")
            code, output, _ = _run(
                [
                    "mail",
                    "bulk",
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
                ]
            )
        self.assertEqual(code, 1)
        self.assertIn("缺少正文", output)

    def test_bad_recipients_file_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            recipients = Path(tmp) / "team.txt"
            recipients.write_text("not-an-email\n", encoding="utf-8")
            code, output, _ = _run(
                [
                    "mail",
                    "bulk",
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
        self.assertEqual(code, 1)
        self.assertIn("读取收件人失败", output)


class TestScheduleCli(unittest.TestCase):
    def test_daily_outputs_cron_and_schtasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            # CLI 会 resolve 工作目录：Windows runner 的 %TEMP% 是 8.3 短路径（RUNNER~1），
            # 断言前先规范化，避免短/长路径写法不同导致误报。
            expected_cwd = str(Path(tmp).resolve())
            code, output, _ = _run(
                ["schedule", "--daily", "08:30", "--cwd", tmp, "--", "wei-data-shu", "report", "a.csv"]
            )
        self.assertEqual(code, 0)
        self.assertIn("30 8 * * *", output)
        self.assertIn("schtasks /Create /SC DAILY /ST 08:30", output)
        self.assertIn("wei-data-shu report a.csv", output)
        self.assertIn(expected_cwd, output)

    def test_cron_expression_is_passed_through(self):
        code, output, _ = _run(["schedule", "--cron", "*/15 * * * *", "--", "echo", "hi"])
        self.assertEqual(code, 0)
        self.assertIn("*/15 * * * *", output)
        self.assertIn("Windows 不支持", output)

    def test_invalid_daily_time_reports_error(self):
        code, output, _ = _run(["schedule", "--daily", "25:00", "--", "echo", "hi"])
        self.assertEqual(code, 1)
        self.assertIn("--daily 格式", output)

    def test_missing_time_reports_error(self):
        code, output, _ = _run(["schedule", "--", "echo", "hi"])
        self.assertEqual(code, 1)
        self.assertIn("请指定", output)

    def test_missing_command_reports_error(self):
        code, output, _ = _run(["schedule", "--daily", "08:30"])
        self.assertEqual(code, 1)
        self.assertIn("缺少命令", output)


if __name__ == "__main__":
    unittest.main()
