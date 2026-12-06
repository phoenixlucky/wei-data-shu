"""Tests for Excel report formatting helpers (0.16.0)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

try:
    from openpyxl import load_workbook

    from wei_data_shu.excel import ExcelManager

    _EXCEL_OK = True
except ImportError:  # pragma: no cover
    _EXCEL_OK = False

_SKIP_REASON = "excel extras 未安装或不可用（pip install wei-data-shu[excel]）"


def _rows():
    return [["月份", "销售额"], ["1月", 100], ["2月", 150], ["3月", 120]]


def _rules(sheet) -> list:
    return [rule for block in sheet.conditional_formatting for rule in block.rules]


@unittest.skipUnless(_EXCEL_OK, _SKIP_REASON)
class TestFreezePanes(unittest.TestCase):
    def test_freeze_first_row_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.xlsx"
            with ExcelManager(path) as workbook:
                workbook.write_sheet("S", _rows())
                workbook.freeze_panes("S")
            self.assertEqual(load_workbook(path)["S"].freeze_panes, "A2")

    def test_freeze_rows_and_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.xlsx"
            with ExcelManager(path) as workbook:
                workbook.write_sheet("S", _rows())
                workbook.freeze_panes("S", rows=2, cols=1)
            self.assertEqual(load_workbook(path)["S"].freeze_panes, "B3")

    def test_zero_clears_freeze(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.xlsx"
            with ExcelManager(path) as workbook:
                workbook.write_sheet("S", _rows())
                workbook.freeze_panes("S")
                workbook.freeze_panes("S", rows=0, cols=0)
            self.assertIsNone(load_workbook(path)["S"].freeze_panes)

    def test_negative_values_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "a.xlsx") as workbook:
                workbook.write_sheet("S", _rows())
                with self.assertRaises(ValueError):
                    workbook.freeze_panes("S", rows=-1)

    def test_missing_sheet_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "a.xlsx") as workbook:
                with self.assertRaises(ValueError):
                    workbook.freeze_panes("Nope")


@unittest.skipUnless(_EXCEL_OK, _SKIP_REASON)
class TestAutoFilter(unittest.TestCase):
    def test_filter_covers_data_range_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.xlsx"
            with ExcelManager(path) as workbook:
                workbook.write_sheet("S", _rows())
                workbook.auto_filter("S")
            self.assertEqual(load_workbook(path)["S"].auto_filter.ref, "A1:B4")

    def test_explicit_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.xlsx"
            with ExcelManager(path) as workbook:
                workbook.write_sheet("S", _rows())
                workbook.auto_filter("S", "A1:B3")
            self.assertEqual(load_workbook(path)["S"].auto_filter.ref, "A1:B3")

    def test_remove_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.xlsx"
            with ExcelManager(path) as workbook:
                workbook.write_sheet("S", _rows())
                workbook.auto_filter("S")
                workbook.remove_auto_filter("S")
            self.assertIsNone(load_workbook(path)["S"].auto_filter.ref)


@unittest.skipUnless(_EXCEL_OK, _SKIP_REASON)
class TestConditionalFormatting(unittest.TestCase):
    def _sheet(self, path, *args, **kwargs):
        with ExcelManager(path) as workbook:
            workbook.write_sheet("S", _rows())
            for call in args:
                workbook.conditional_formatting("S", *call, **kwargs)
        return load_workbook(path)["S"]

    def test_data_bar(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = self._sheet(Path(tmp) / "a.xlsx", ("B2:B4", "data_bar"))
        self.assertEqual(_rules(sheet)[0].type, "dataBar")

    def test_color_scale(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = self._sheet(Path(tmp) / "a.xlsx", ("B2:B4", "color_scale"))
        self.assertEqual(_rules(sheet)[0].type, "colorScale")

    def test_greater_than_uses_cell_is_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = self._sheet(Path(tmp) / "a.xlsx", ("B2:B4", "greater_than"), value=140)
        rule = _rules(sheet)[0]
        self.assertEqual(rule.type, "cellIs")
        self.assertEqual(rule.operator, "greaterThan")
        self.assertEqual(rule.formula, ["140"])

    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = self._sheet(Path(tmp) / "a.xlsx", ("A2:A4", "duplicate"))
        self.assertEqual(_rules(sheet)[0].type, "duplicateValues")

    def test_top_and_bottom(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = self._sheet(Path(tmp) / "a.xlsx", ("B2:B4", "top"), rank=2)
        self.assertEqual(_rules(sheet)[0].type, "top10")
        self.assertEqual(_rules(sheet)[0].rank, 2)

    def test_multiple_rules_are_grouped(self):
        with tempfile.TemporaryDirectory() as tmp:
            sheet = self._sheet(
                Path(tmp) / "a.xlsx",
                ("B2:B4", "data_bar"),
                ("B2:B4", "greater_than"),
                ("A2:A4", "duplicate"),
                value=140,
            )
        self.assertEqual(len(_rules(sheet)), 3)

    def test_unknown_kind_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "a.xlsx") as workbook:
                workbook.write_sheet("S", _rows())
                with self.assertRaises(ValueError):
                    workbook.conditional_formatting("S", "B2:B4", "sparkline")

    def test_missing_value_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "a.xlsx") as workbook:
                workbook.write_sheet("S", _rows())
                with self.assertRaises(ValueError):
                    workbook.conditional_formatting("S", "B2:B4", "greater_than")

    def test_empty_range_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "a.xlsx") as workbook:
                workbook.write_sheet("S", _rows())
                with self.assertRaises(ValueError):
                    workbook.conditional_formatting("S", "", "data_bar")


@unittest.skipUnless(_EXCEL_OK, _SKIP_REASON)
class TestPrintSetup(unittest.TestCase):
    def test_landscape_fit_and_repeat_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.xlsx"
            with ExcelManager(path) as workbook:
                workbook.write_sheet("S", _rows())
                workbook.print_setup("S", repeat_rows="1:1", margins={"left": 0.3})
            sheet = load_workbook(path)["S"]
            self.assertEqual(sheet.page_setup.orientation, "landscape")
            self.assertEqual(str(sheet.page_setup.paperSize), sheet.PAPERSIZE_A4)
            self.assertTrue(sheet.sheet_properties.pageSetUpPr.fitToPage)
            self.assertEqual(int(sheet.page_setup.fitToWidth), 1)
            self.assertEqual(int(sheet.page_setup.fitToHeight), 0)
            self.assertEqual(sheet.print_title_rows, "$1:$1")
            self.assertAlmostEqual(sheet.page_margins.left, 0.3)

    def test_portrait_and_letter(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.xlsx"
            with ExcelManager(path) as workbook:
                workbook.write_sheet("S", _rows())
                workbook.print_setup("S", orientation="portrait", paper_size="letter")
            sheet = load_workbook(path)["S"]
            self.assertEqual(sheet.page_setup.orientation, "portrait")
            self.assertEqual(str(sheet.page_setup.paperSize), sheet.PAPERSIZE_LETTER)

    def test_invalid_orientation_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "a.xlsx") as workbook:
                workbook.write_sheet("S", _rows())
                with self.assertRaises(ValueError):
                    workbook.print_setup("S", orientation="diagonal")

    def test_invalid_paper_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "a.xlsx") as workbook:
                workbook.write_sheet("S", _rows())
                with self.assertRaises(ValueError):
                    workbook.print_setup("S", paper_size="A0")

    def test_invalid_margin_name_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ExcelManager(Path(tmp) / "a.xlsx") as workbook:
                workbook.write_sheet("S", _rows())
                with self.assertRaises(ValueError):
                    workbook.print_setup("S", margins={"centre": 1.0})


if __name__ == "__main__":
    unittest.main()
