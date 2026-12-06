"""Tests for the `data describe` / `data export` CLI commands and md -> html conversion."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from wei_data_shu.cli import main

try:
    import pandas  # noqa: F401

    _PANDAS_OK = True
except ImportError:  # pragma: no cover
    _PANDAS_OK = False

try:
    from openpyxl import load_workbook

    _OPENPYXL_OK = True
except ImportError:  # pragma: no cover
    _OPENPYXL_OK = False

_SKIP_REASON = "analysis extras 未安装或不可用（pip install wei-data-shu[analysis]）"


def _run(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


def _write_csv(directory: Path) -> Path:
    path = directory / "sales.csv"
    path.write_text("月份,销售额\n1月,100\n2月,200\n3月,300\n", encoding="utf-8")
    return path


@unittest.skipUnless(_PANDAS_OK, _SKIP_REASON)
class TestDataDescribe(unittest.TestCase):
    def test_prints_summary_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_csv(Path(tmp))
            code, output, _ = _run(["data", "describe", str(path)])
        self.assertEqual(code, 0)
        for header in ("数量", "均值", "缺失率"):
            with self.subTest(header=header):
                self.assertIn(header, output)

    def test_columns_option_limits_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_csv(Path(tmp))
            code, output, _ = _run(["data", "describe", str(path), "-c", "销售额"])
        self.assertEqual(code, 0)
        self.assertIn("销售额", output)

    def test_unknown_column_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_csv(Path(tmp))
            code, output, _ = _run(["data", "describe", str(path), "-c", "不存在"])
        self.assertEqual(code, 1)
        self.assertIn("统计失败", output)


@unittest.skipUnless(_PANDAS_OK, _SKIP_REASON)
class TestDataExport(unittest.TestCase):
    def test_export_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            target = Path(tmp) / "copy.csv"
            code, output, _ = _run(["data", "export", str(source), "-o", str(target)])
            self.assertEqual(code, 0)
            self.assertIn("已生成", output)
            self.assertTrue(target.read_bytes().startswith(b"\xef\xbb\xbf"))

    @unittest.skipUnless(_OPENPYXL_OK, _SKIP_REASON)
    def test_export_xlsx(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            target = Path(tmp) / "copy.xlsx"
            code, _, _ = _run(["data", "export", str(source), "-o", str(target)])
            self.assertEqual(code, 0)
            self.assertEqual(load_workbook(target).sheetnames, ["Sheet1"])

    def test_unsupported_target_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            code, output, _ = _run(["data", "export", str(source), "-o", str(Path(tmp) / "copy.pdf")])
        self.assertEqual(code, 1)
        self.assertIn("导出失败", output)


class TestConvertToHtml(unittest.TestCase):
    def test_md_to_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "report.md"
            source.write_text("# 月报\n\n正文\n", encoding="utf-8")
            target = Path(tmp) / "report.html"
            code, output, _ = _run(["convert", str(source), "-o", str(target)])
            self.assertEqual(code, 0)
            self.assertIn("已生成", output)
            self.assertTrue(target.read_text(encoding="utf-8").startswith("<!DOCTYPE html>"))


if __name__ == "__main__":
    unittest.main()
