"""Tests for the CLI help / version additions in 0.11.0."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout

from wei_data_shu import __version__
from wei_data_shu.cli import main

_TOP_LEVEL_COMMANDS = (
    "help",
    "password",
    "colors",
    "date",
    "excel",
    "convert",
    "md",
    "files",
    "md2html",
    "text",
    "table",
    "data",
    "plot",
    "mail",
    "db",
)


def _run(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class TestMainHelp(unittest.TestCase):
    def test_help_flag_lists_every_command(self):
        code, output, _ = _run(["--help"])
        self.assertEqual(code, 0)
        for command in _TOP_LEVEL_COMMANDS:
            with self.subTest(command=command):
                self.assertIn(command, output)

    def test_no_arguments_prints_help(self):
        code, output, _ = _run([])
        self.assertEqual(code, 0)
        self.assertIn("wei-data-shu", output)

    def test_help_command_without_topic_prints_help(self):
        code, output, _ = _run(["help"])
        self.assertEqual(code, 0)
        self.assertIn("命令", output)

    def test_main_help_contains_examples(self):
        code, output, _ = _run(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("常用示例", output)


class TestHelpForCommand(unittest.TestCase):
    def test_help_for_top_level_command(self):
        code, output, _ = _run(["help", "plot"])
        self.assertEqual(code, 0)
        self.assertIn("usage: wei-data-shu plot", output)
        self.assertIn("-k", output)

    def test_help_for_nested_command(self):
        code, output, _ = _run(["help", "excel", "info"])
        self.assertEqual(code, 0)
        self.assertIn("usage: wei-data-shu excel info", output)

    def test_help_for_unknown_command_returns_error(self):
        code, output, _ = _run(["help", "nope"])
        self.assertEqual(code, 1)
        self.assertIn("未知命令", output)

    def test_dash_help_matches_help_subcommand(self):
        _, direct, _ = _run(["plot", "--help"])
        _, subcommand, _ = _run(["help", "plot"])
        self.assertEqual(direct, subcommand)


class TestVersion(unittest.TestCase):
    def test_version_flag_prints_package_version(self):
        code, output, _ = _run(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(output.strip(), f"wei-data-shu {__version__}")

    def test_short_version_flag(self):
        code, output, _ = _run(["-V"])
        self.assertEqual(code, 0)
        self.assertTrue(output.startswith("wei-data-shu "))


class TestCliMailCcBcc(unittest.TestCase):
    def test_dry_run_lists_cc_and_bcc(self):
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
                "--to",
                "a@example.com",
                "--cc",
                "b@example.com",
                "--bcc",
                "c@example.com",
                "--subject",
                "日报",
                "--body",
                "正文",
                "--dry-run",
            ]
        )
        self.assertEqual(code, 0)
        for address in ("a@example.com", "b@example.com", "c@example.com"):
            with self.subTest(address=address):
                self.assertIn(address, output)


if __name__ == "__main__":
    unittest.main()
