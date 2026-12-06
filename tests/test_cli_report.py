"""Tests for the one-shot `report` CLI command (0.13.0)."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from wei_data_shu.cli import _parse_chart_spec, main

try:
    import matplotlib  # noqa: F401

    _MPL_OK = True
except ImportError:  # pragma: no cover
    _MPL_OK = False

try:
    import pandas  # noqa: F401

    _PANDAS_OK = True
except ImportError:  # pragma: no cover
    _PANDAS_OK = False

try:
    import docx  # noqa: F401

    _DOCX_OK = True
except ImportError:  # pragma: no cover
    _DOCX_OK = False

_PANDAS_SKIP = "analysis extras 未安装或不可用（pip install wei-data-shu[analysis]）"
_MPL_SKIP = "matplotlib 未安装（pip install wei-data-shu[analysis]）"


def _run(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


def _write_csv(directory: Path) -> Path:
    path = directory / "sales.csv"
    path.write_text("月份,销售额,订单\n1月,100,10\n2月,120,12\n3月,150,15\n", encoding="utf-8")
    return path


class TestChartSpecParsing(unittest.TestCase):
    def test_x_and_y(self):
        self.assertEqual(_parse_chart_spec("月份:销售额"), ("月份", "销售额", "line"))

    def test_kind(self):
        self.assertEqual(_parse_chart_spec("月份:销售额:bar"), ("月份", "销售额", "bar"))

    def test_category_only(self):
        self.assertEqual(_parse_chart_spec("渠道::pie"), ("渠道", None, "pie"))

    def test_empty_spec(self):
        self.assertEqual(_parse_chart_spec(""), (None, None, "line"))


@unittest.skipUnless(_PANDAS_OK, _PANDAS_SKIP)
class TestReportCommand(unittest.TestCase):
    def test_markdown_report_with_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            target = Path(tmp) / "report.md"
            code, output, _ = _run(["report", str(source), "-o", str(target), "--table", "2", "--note", "来源: 测试"])
            self.assertEqual(code, 0)
            self.assertIn("已生成", output)
            text = target.read_text(encoding="utf-8")
            self.assertIn("# 数据分析报告", text)
            self.assertIn("前 2 行明细", text)
            self.assertIn("来源: 测试", text)

    def test_unsupported_output_suffix_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            code, output, _ = _run(["report", str(source), "-o", str(Path(tmp) / "report.pdf")])
        self.assertEqual(code, 1)
        self.assertIn("生成失败", output)

    @unittest.skipUnless(_MPL_OK, _MPL_SKIP)
    def test_html_report_with_describe_and_chart(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            target = Path(tmp) / "report.html"
            code, output, _ = _run(
                [
                    "report",
                    str(source),
                    "-o",
                    str(target),
                    "--describe",
                    "--chart",
                    "月份:销售额",
                    "--table",
                    "--note",
                    "来源: 测试",
                ]
            )
            self.assertEqual(code, 0)
            self.assertIn("已生成", output)
            text = target.read_text(encoding="utf-8")
            self.assertIn("<style>", text)
            self.assertIn("描述统计", text)
            self.assertIn("data:image/png;base64,", text)
            self.assertIn("前 3 行明细", text)

    @unittest.skipUnless(_MPL_OK, _MPL_SKIP)
    def test_invalid_chart_kind_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            code, output, _ = _run(
                ["report", str(source), "-o", str(Path(tmp) / "r.html"), "--chart", "月份:销售额:radar"]
            )
        self.assertEqual(code, 1)
        self.assertIn("生成失败", output)

    @unittest.skipUnless(_MPL_OK and _DOCX_OK, _MPL_SKIP)
    def test_docx_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = _write_csv(Path(tmp))
            target = Path(tmp) / "report.docx"
            code, _, _ = _run(["report", str(source), "-o", str(target), "--chart", "月份:销售额"])
            self.assertEqual(code, 0)
            self.assertEqual(len(docx.Document(str(target)).inline_shapes), 1)


if __name__ == "__main__":
    unittest.main()
