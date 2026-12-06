"""Tests for Excel chart / image insertion (0.12.0)."""

from __future__ import annotations

import base64
import tempfile
import unittest
from pathlib import Path

try:
    from openpyxl import load_workbook

    from wei_data_shu.excel import ExcelManager

    _EXCEL_OK = True
except ImportError:  # pragma: no cover
    _EXCEL_OK = False

try:
    from PIL import Image  # noqa: F401

    _PIL_OK = True
except ImportError:  # pragma: no cover
    _PIL_OK = False

_SKIP_REASON = "excel extras 未安装或不可用（pip install wei-data-shu[excel]）"

#: 1x1 透明 PNG，避免测试依赖 matplotlib
_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _rows():
    return [["月份", "销量"], ["1月", 3], ["2月", 5]]


@unittest.skipUnless(_EXCEL_OK, _SKIP_REASON)
class TestAddChart(unittest.TestCase):
    def test_bar_chart_is_inserted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "chart.xlsx"
            with ExcelManager(path) as workbook:
                workbook.write_sheet("S", _rows())
                workbook.add_chart("S", "bar", "B1:B3", title="销量", anchor="D2", categories_range="A2:A3")
            sheet = load_workbook(path)["S"]
            self.assertEqual(len(sheet._charts), 1)

    def test_line_and_pie_are_supported(self):
        for chart_type in ("line", "pie"):
            with self.subTest(chart_type=chart_type), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "chart.xlsx"
                with ExcelManager(path) as workbook:
                    workbook.write_sheet("S", _rows())
                    workbook.add_chart("S", chart_type, "B1:B3", categories_range="A2:A3")
                self.assertEqual(len(load_workbook(path)["S"]._charts), 1)

    def test_unknown_chart_type_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "chart.xlsx") as workbook:
                workbook.write_sheet("S", _rows())
                with self.assertRaises(ValueError):
                    workbook.add_chart("S", "radar", "B1:B3")

    def test_empty_data_range_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "chart.xlsx") as workbook:
                workbook.write_sheet("S", _rows())
                with self.assertRaises(ValueError):
                    workbook.add_chart("S", "bar", "")

    def test_missing_sheet_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "chart.xlsx") as workbook:
                with self.assertRaises(ValueError):
                    workbook.add_chart("Nope", "bar", "B1:B3")


@unittest.skipUnless(_EXCEL_OK and _PIL_OK, _SKIP_REASON)
class TestAddImage(unittest.TestCase):
    def test_image_from_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "image.xlsx"
            with ExcelManager(path) as workbook:
                workbook.write_sheet("S", _rows())
                workbook.add_image("S", _PNG, anchor="D2")
            self.assertEqual(len(load_workbook(path)["S"]._images), 1)

    def test_image_from_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            image_path = Path(tmp) / "dot.png"
            image_path.write_bytes(_PNG)
            path = Path(tmp) / "image.xlsx"
            with ExcelManager(path) as workbook:
                workbook.write_sheet("S", _rows())
                workbook.add_image("S", image_path)
            self.assertEqual(len(load_workbook(path)["S"]._images), 1)

    def test_missing_sheet_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "image.xlsx") as workbook:
                with self.assertRaises(ValueError):
                    workbook.add_image("Nope", _PNG)


if __name__ == "__main__":
    unittest.main()
