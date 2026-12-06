"""Tests for embedded figures and the HTML output target (0.12.0)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from wei_data_shu.docs import Document, convert, render_html, render_html_page
from wei_data_shu.docs.model import WRITABLE_SUFFIXES, Image

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _MPL_OK = True
except ImportError:  # pragma: no cover
    _MPL_OK = False

try:
    import docx  # noqa: F401
    import pptx  # noqa: F401

    _OFFICE_OK = True
except ImportError:  # pragma: no cover
    _OFFICE_OK = False

_MPL_SKIP = "matplotlib 未安装（pip install wei-data-shu[analysis]）"
_OFFICE_SKIP = "docs extras 未安装（pip install wei-data-shu[docs]）"

_PNG_BYTES = b"\x89PNG\r\n\x1a\nfake"


class TestHtmlTarget(unittest.TestCase):
    def test_html_is_a_writable_suffix(self):
        self.assertIn(".html", WRITABLE_SUFFIXES)
        self.assertIn(".htm", WRITABLE_SUFFIXES)

    def test_save_writes_full_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.html"
            Document(title="月报").add_heading("概览", 1).add_paragraph("正文").save(path)
            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("<!DOCTYPE html>"))
            self.assertIn("<title>月报</title>", text)
            self.assertIn("<h1>概览</h1>", text)
            self.assertIn("<p>正文</p>", text)

    def test_convert_md_to_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "report.md"
            source.write_text("# 月报\n\n正文\n", encoding="utf-8")
            target = Path(tmp) / "report.html"
            convert(source, target)
            self.assertTrue(target.read_text(encoding="utf-8").startswith("<!DOCTYPE html>"))

    def test_page_title_is_escaped(self):
        page = render_html_page(Document(title="<script>alert(1)</script>"))
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertNotIn("<script>", page)

    def test_render_html_page_can_skip_title(self):
        page = render_html_page(Document(title="标题").add_paragraph("正文"), include_title=False)
        self.assertNotIn("<h1>标题</h1>", page)


class TestImageNode(unittest.TestCase):
    def test_image_requires_path_or_data(self):
        with self.assertRaises(ValueError):
            Image()

    def test_data_must_be_bytes(self):
        with self.assertRaises(TypeError):
            Image(data="not-bytes")  # type: ignore[arg-type]

    def test_html_embeds_data_uri(self):
        html = render_html(Document().add(Image(None, "图", _PNG_BYTES)))
        self.assertIn("data:image/png;base64,", html)
        self.assertIn("<figcaption>图</figcaption>", html)

    def test_markdown_embeds_data_uri(self):
        text = Document().add(Image(None, "图", _PNG_BYTES)).to_markdown()
        self.assertIn("![图](data:image/png;base64,", text)


@unittest.skipUnless(_MPL_OK, _MPL_SKIP)
class TestAddFigure(unittest.TestCase):
    def _figure(self):
        figure = plt.figure()
        plt.plot([1, 2, 3], [2, 4, 9])
        return figure

    def test_html_contains_rendered_png(self):
        figure = self._figure()
        try:
            html = render_html(Document().add_figure(figure, caption="趋势"))
        finally:
            plt.close(figure)
        self.assertIn("data:image/png;base64,", html)
        self.assertIn("趋势", html)

    def test_markdown_contains_data_uri(self):
        figure = self._figure()
        try:
            text = Document().add_figure(figure).to_markdown()
        finally:
            plt.close(figure)
        self.assertIn("data:image/png;base64,", text)


@unittest.skipUnless(_MPL_OK and _OFFICE_OK, _MPL_SKIP)
class TestFigureInOfficeFiles(unittest.TestCase):
    def _document(self):
        figure = plt.figure()
        plt.plot([1, 2, 3], [2, 4, 9])
        return Document(title="报告").add_heading("趋势", 2).add_figure(figure, caption="趋势"), figure

    def test_docx_contains_inline_picture(self):
        import docx

        document, figure = self._document()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "report.docx"
                document.save(path)
                self.assertEqual(len(docx.Document(str(path)).inline_shapes), 1)
        finally:
            plt.close(figure)

    def test_pptx_contains_picture(self):
        from pptx import Presentation

        document, figure = self._document()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "report.pptx"
                document.save(path)
                prs = Presentation(str(path))
                pictures = [shape for slide in prs.slides for shape in slide.shapes if shape.shape_type == 13]
                self.assertEqual(len(pictures), 1)
        finally:
            plt.close(figure)


if __name__ == "__main__":
    unittest.main()
