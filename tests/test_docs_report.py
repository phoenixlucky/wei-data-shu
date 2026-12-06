"""Tests for the Report template (0.13.0)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from wei_data_shu.docs import DEFAULT_CSS, Document, Report

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _MPL_OK = True
except ImportError:  # pragma: no cover
    _MPL_OK = False

try:
    import docx  # noqa: F401

    _DOCX_OK = True
except ImportError:  # pragma: no cover
    _DOCX_OK = False

_MPL_SKIP = "matplotlib 未安装（pip install wei-data-shu[analysis]）"
_DOCX_SKIP = "docs extras 未安装（pip install wei-data-shu[docs]）"


def _figure():
    figure = plt.figure()
    plt.plot([1, 2, 3], [2, 4, 9])
    return figure


class TestReportStructure(unittest.TestCase):
    def test_chain_builds_document(self):
        report = (
            Report("月报", subtitle="数据截至 2026-12-03")
            .add_metrics({"销售额": 12580.0, "订单数": 320})
            .add_table([["渠道", "销售额"], ["电商", 12580]], title="分渠道")
            .add_bullets(["环比 +12%"], title="结论")
            .add_note("数据来源：业务库")
        )
        document = report.to_document()
        self.assertIsInstance(document, Document)
        text = report.to_markdown()
        self.assertIn("# 月报", text)
        self.assertIn("数据截至 2026-12-03", text)
        self.assertIn("| 指标 | 数值 |", text)
        self.assertIn("| 销售额 | 12580 |", text)  # 整数化浮点
        self.assertIn("### 分渠道", text)
        self.assertIn("- 环比 +12%", text)
        self.assertIn("> 数据来源：业务库", text)

    def test_metrics_none_becomes_empty(self):
        text = Report("t").add_metrics({"缺失": None}).to_markdown()
        self.assertIn("| 缺失 |  |", text)

    def test_page_break(self):
        self.assertIn("---", Report("t").add_page_break().to_markdown())


class TestReportHtml(unittest.TestCase):
    def test_save_html_injects_default_css(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.html"
            Report("月报").add_metrics({"销售额": 1}).save(path)
            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("<!DOCTYPE html>"))
            self.assertIn("<style>", text)
            self.assertIn("<title>月报</title>", text)
            self.assertIn(DEFAULT_CSS.splitlines()[0], text)

    def test_custom_css_replaces_default(self):
        report = Report("月报", css="body { color: red; }")
        html = report.to_html()
        self.assertIn("body { color: red; }", html)
        self.assertNotIn(DEFAULT_CSS.splitlines()[0], html)

    def test_parent_directories_are_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "report.html"
            Report("月报").save(path)
            self.assertTrue(path.is_file())


@unittest.skipUnless(_MPL_OK, _MPL_SKIP)
class TestReportChart(unittest.TestCase):
    def test_section_embeds_figure(self):
        figure = _figure()
        try:
            html = Report("月报").add_section("趋势", text="环比 +12%", chart=figure, caption="趋势").to_html()
        finally:
            plt.close(figure)
        self.assertIn("data:image/png;base64,", html)
        self.assertIn("<figcaption>趋势</figcaption>", html)
        self.assertIn("环比 +12%", html)


@unittest.skipUnless(_DOCX_OK and _MPL_OK, _DOCX_SKIP)
class TestReportOfficeOutput(unittest.TestCase):
    def test_save_docx(self):
        figure = _figure()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "report.docx"
                Report("月报").add_section("趋势", chart=figure).save(path)
                import docx

                document = docx.Document(str(path))
                self.assertEqual(len(document.inline_shapes), 1)
        finally:
            plt.close(figure)


if __name__ == "__main__":
    unittest.main()
